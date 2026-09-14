// FlyBrain damped kernel, OpenCL port of flybrain/native/kernel_damped.cpp.
//
// One persistent work-group (256 lanes) advances a whole bin (steps ticks) in a
// single launch. Every floating-point operation reproduces the CPU binary
// (.runtime/brain/flybrain-native/libneural_damped.dll) bit for bit:
//   * the 19 fused multiply-adds the CPU compiler emitted are written as
//     explicit fma() at the same sites, and FP_CONTRACT is OFF elsewhere;
//   * expf is the musl algorithm the CPU binary inlines (single precision,
//     no table), reproduced below; division is correctly rounded on both sides;
//   * the only host-libm call the CPU makes at run time, UCRT powf(ratio, 1.5f),
//     is evaluated as ratio*sqrt(ratio) in double and rounded; the ratio and the
//     value used are logged per tick so the host can verify them against UCRT
//     and replay the bin with the UCRT value when they differ (f_override).
// Ordering: lazy per-neuron evolution, the active-list order, the delivery
// queue order and the accumulation order into g/g2 follow the CPU kernel
// exactly (see docs/findings/2026-09-14-gpu-kernel.md).
#pragma OPENCL EXTENSION cl_khr_fp64 : enable
#pragma OPENCL EXTENSION cl_khr_int64_base_atomics : enable
#pragma OPENCL EXTENSION cl_khr_int64_extended_atomics : enable
#pragma OPENCL FP_CONTRACT OFF

#define W 256
#define MAXGRADED 16
#define STATUS_OK 0
#define STATUS_DELIVERY_OVERFLOW 1
#define STATUS_GRADED_OVERFLOW 2

typedef struct {
  int n; int steps; int delay; int rfc; int slots;
  float dt; float depress_factor; float tau_rec; float adapt_b; float tau_adapt;
  int adapting; int has_adapt_cell; int ngap; int slow; int conductance;
  float slow_fraction; float one_minus_sf; float tau_slow; float v_floor; float slow_conductance; float slow_conductance_max;
  int presyn; float er; float ed; float one_minus_er; float f_min; float one_minus_fmin; float l_half; float ln_inc;
  int graded; int ngraded; float graded_rate; float cs; float cw;
  int nchanged; int dmax; int pad0; int pad1;
} Params;

// ---- musl expf (src/math/expf.c, FreeBSD lineage), the routine inlined in the CPU binary.
__constant float EXP_HALF[2] = {0.5f, -0.5f};
#define LN2HI 6.9314575195e-1f
#define LN2LO 1.4286067653e-6f
#define INVLN2 1.4426950216e+0f
#define EXP_P1 1.6666625440e-1f
#define EXP_P2 -2.7667332906e-3f

inline float scalbnf_musl(float x, int n) {
  float y = x;
  if (n > 127) { y *= 0x1p127f; n -= 127; if (n > 127) { y *= 0x1p127f; n -= 127; if (n > 127) n = 127; } }
  else if (n < -126) { y *= 0x1p-126f * 0x1p24f; n += 126 - 24; if (n < -126) { y *= 0x1p-126f * 0x1p24f; n += 126 - 24; if (n < -126) n = -126; } }
  return y * as_float((uint)(0x7f + n) << 23);
}

inline float expf_musl(float x) {
  uint hx = as_uint(x); int sign = hx >> 31; hx &= 0x7fffffffu;
  if (hx >= 0x42aeac50u) {
    if (hx > 0x7f800000u) return x;
    if (!sign) { if (hx >= 0x42b17218u) return x * 0x1p127f; }
    else if (hx >= 0x42cff1b5u) return 0.0f;
  }
  float hi, lo; int k;
  if (hx > 0x3eb17218u) {
    if (hx > 0x3f851592u) k = (int)(INVLN2 * x + EXP_HALF[sign]);
    else k = 1 - sign - sign;
    hi = x - (float)k * LN2HI; lo = (float)k * LN2LO; x = hi - lo;
  } else if (hx > 0x39000000u) { k = 0; hi = x; lo = 0.0f; }
  else return 1.0f + x;
  float xx = x * x;
  float c = x - xx * (EXP_P1 + xx * EXP_P2);
  float y = 1.0f + (x * c / (2.0f - c) - lo + hi);
  if (k == 0) return y;
  return scalbnf_musl(y, k);
}

// ---- tables: av[i]=exp(-dt*i/20), ag: /5, aw: /tau_adapt (or 1), as: /tau_slow (or 1); [4096]=er, [4097]=ed
__kernel void init_tables(__global const Params* Pp, __global float* tables, __global const float* extra) {
  const Params P = *Pp;
  const int gid = get_global_id(0);
  if (gid < 1024) {
    const float i = (float)gid;
    tables[gid] = expf_musl(-P.dt * i / 20.f);
    tables[1024 + gid] = expf_musl(-P.dt * i / 5.f);
    tables[2048 + gid] = P.adapting ? expf_musl(-P.dt * i / P.tau_adapt) : 1.f;
    tables[3072 + gid] = P.slow ? expf_musl(-P.dt * i / P.tau_slow) : 1.f;
  }
  if (gid == 0) { tables[4096] = expf_musl(-P.dt / extra[0]); tables[4097] = expf_musl(-P.dt / extra[1]); }
}

// expf probe used by the host-side self-test of the port.
__kernel void probe_expf(__global const float* x, __global float* y, int count) {
  const int gid = get_global_id(0);
  if (gid < count) y[gid] = expf_musl(x[gid]);
}

typedef struct {
  __global float* v; __global float* g; __global short* refractory; __global long* last; __global float* adapt;
  __global float* g2; __local const float* av; __local const float* ag; __local const float* aw; __local const float* as;
} State;

// Exact port of the CPU lambda `evolve`, fusion sites included. `d` is the tick
// distance already claimed by the caller (see evolve_unique / evolve_shared).
inline void evolve_body(const Params* P, const State* S, int i, long now, float current, long d) {
  const int r = S->refractory[i];
  const int frozen = r > 0 ? r - 1 : 0;
  const int skip = (int)(d < (long)frozen ? d : (long)frozen);
  S->refractory[i] = (short)(d >= (long)r ? 0 : r - (int)d); d -= skip;
  if (d > 0) {
    const float dtneg = -P->dt;
    const float a = d < 1024 ? S->av[d] : expf_musl(dtneg * (float)d / 20.f);
    const float b = d < 1024 ? S->ag[d] : expf_musl(dtneg * (float)d / 5.f);
    const float vi = S->v[i];
    float next = fma(vi + 52.f, a, -52.f);
    next = fma(current, 1.f - a, next);
    next = next + ((a - b) * S->g[i]) / 3.f;
    if (P->adapting) {
      const float w = d < 1024 ? S->aw[d] : expf_musl(dtneg * (float)d / P->tau_adapt);
      const float ad = S->adapt[i];
      next = fma(-(a - w), ad * P->cw, next);
      S->adapt[i] = w * ad;
    }
    if (P->slow && !P->conductance) {
      const float s2 = d < 1024 ? S->as[d] : expf_musl(dtneg * (float)d / P->tau_slow);
      const float g2i = S->g2[i];
      next = fma(g2i * P->cs, a - s2, next);
      S->g2[i] = s2 * g2i;
    } else if (P->conductance && S->g2[i] != 0.f) {
      const float g2i = S->g2[i];
      float G = (-g2i) * P->slow_conductance;
      if (P->slow_conductance_max > 0.f && G > P->slow_conductance_max) G = P->slow_conductance_max;
      const float E = P->v_floor;
      const float onepG = G + 1.f;
      const float ac = expf_musl(((P->dt * (float)d) * onepG) / (-20.f));
      const float vinf = fma(G, E, current + (-52.f)) / onepG;
      float base = fma(vi + 52.f, a, -52.f);
      base = fma(current, 1.f - a, base);
      const float t = vinf + (next - base);
      next = fma(vi - vinf, ac, t);
      const float s2 = d < 1024 ? S->as[d] : expf_musl(dtneg * (float)d / P->tau_slow);
      S->g2[i] = g2i * s2;
    }
    next = fmax(P->v_floor, next);
    S->v[i] = next; S->g[i] = b * S->g[i];
  }
}

// For phases whose neuron indices are unique within the phase (no lane races).
inline void evolve(const Params* P, const State* S, int i, long now, float current) {
  const long d = now - S->last[i]; if (d <= 0) return;
  evolve_body(P, S, i, now, current, d);
  S->last[i] = now;
}

// For phases where several lanes may touch the same neuron (delivery targets):
// the lane that claims `last` evolves it; the others see d <= 0. The CPU calls
// evolve repeatedly with the same `now`, which is a no-op after the first call,
// so one evolution per neuron per tick is the same arithmetic.
inline void evolve_shared(const Params* P, const State* S, int i, long now, float current) {
  const long old = atom_max(&S->last[i], now);
  const long d = now - old; if (d <= 0) return;
  evolve_body(P, S, i, now, current, d);
}

inline float recovered(const Params* P, __global float* resource, __global long* resource_time, int i, long now) {
  const long d = now - resource_time[i];
  if (d > 0) {
    const float e = expf_musl(((float)d * (-P->dt)) / P->tau_rec);
    resource[i] = fma(-(1.f - resource[i]), e, 1.f);
    resource_time[i] = now;
  }
  return resource[i];
}

#define KEY(epoch, pos) ((((ulong)(epoch)) << 32) | (0xFFFFFFFFul - (ulong)(pos)))
#define BARRIER barrier(CLK_LOCAL_MEM_FENCE | CLK_GLOBAL_MEM_FENCE)

// Deliveries del_[0, D) (flat CPU order) are bucketed per target and applied in that order.
// Requires touched[0, ntouched) and dcount[] filled by the caller; resets dcount/dfill.
inline void apply_deliveries(const Params* P, int lid, int D, __local int* l_ntouched, __local int* l_carry,
                             __global int* touched, __global int* dcount, __global int* dstart, __global int* dfill,
                             __global const int* del_j, __global const float* del_w, __global const uchar* del_s,
                             __global int* bucket_f, __global float* bucket_w, __global uchar* bucket_s,
                             __global float* g, __global float* g2) {
  if (lid == 0) *l_carry = 0;
  barrier(CLK_LOCAL_MEM_FENCE);
  const int nt = *l_ntouched;
  for (int base = 0; base < nt; base += W) {
    const int k = base + lid; int cnt = 0; int j = -1;
    if (k < nt) { j = touched[k]; cnt = dcount[j]; }
    const int pos = work_group_scan_exclusive_add(cnt);
    if (j >= 0) dstart[j] = *l_carry + pos;
    BARRIER;
    if (lid == W - 1) *l_carry += pos + cnt;
    barrier(CLK_LOCAL_MEM_FENCE);
  }
  for (int f = lid; f < D; f += W) {
    const int j = del_j[f];
    if (j >= 0) { const int p = atomic_inc(&dfill[j]); const int b = dstart[j] + p; bucket_f[b] = f; bucket_w[b] = del_w[f]; bucket_s[b] = del_s[f]; }
  }
  BARRIER;
  for (int k = lid; k < nt; k += W) {
    const int j = touched[k]; const int cnt = dcount[j]; const int s0 = dstart[j];
    for (int a = 1; a < cnt; a++) {  // insertion sort by flat index
      const int fk = bucket_f[s0 + a]; const float wk = bucket_w[s0 + a]; const uchar sk = bucket_s[s0 + a]; int b = a - 1;
      while (b >= 0 && bucket_f[s0 + b] > fk) { bucket_f[s0 + b + 1] = bucket_f[s0 + b]; bucket_w[s0 + b + 1] = bucket_w[s0 + b]; bucket_s[s0 + b + 1] = bucket_s[s0 + b]; b--; }
      bucket_f[s0 + b + 1] = fk; bucket_w[s0 + b + 1] = wk; bucket_s[s0 + b + 1] = sk;
    }
    float gj = g[j], g2j = g2[j];
    for (int a = 0; a < cnt; a++) {
      const float wx = bucket_w[s0 + a];
      if (bucket_s[s0 + a]) { gj = fma(wx, P->one_minus_sf, gj); g2j = fma(wx, P->slow_fraction, g2j); }
      else gj = wx + gj;
    }
    g[j] = gj; g2[j] = g2j; dcount[j] = 0; dfill[j] = 0;
  }
  BARRIER;
}

__kernel __attribute__((reqd_work_group_size(W, 1, 1)))
void advance_bin(__global const Params* Pp,
  __global const long* ptr, __global const int* post, __global const float* weight,
  __global float* v, __global float* g, __global short* refractory, __global float* drive,
  __global const int* changed, __global const float* changed_drive,
  __global int* queue, __global int* queue_count, __global long* clock_g, __global int* counts,
  __global int* active, __global uchar* flags, __global int* nactive_g, __global long* last,
  __global float* resource, __global long* resource_time, __global float* adapt, __global const float* adapt_b_cell,
  __global const int* gap_cells, __global const long* gap_ptr, __global const int* gap_post, __global const float* gap_coef, __global float* gap_current,
  __global const uchar* slow_flag, __global float* g2, __global const uchar* presyn_edge, __global const uchar* ln_cell, __global float* ln_trace,
  __global const int* graded_cells, __global const uchar* graded_flag, __global const long* graded_off,
  __global const float* tables,
  __global ulong* akey, __global int* dcount, __global int* dstart, __global int* dfill, __global int* touched,
  __global int* del_j, __global float* del_w, __global uchar* del_s, __global long* del_e, __global int* del_q,
  __global int* bucket_f, __global float* bucket_w, __global uchar* bucket_s,
  __global long* qoff, __global float* xq, __global float* trace_log, __global const float* f_override, __global int* status)
{
  const int lid = get_local_id(0);
  __local float l_tables[4096];
  __local int l_nactive, l_carry, l_qc, l_ntouched, l_D, l_status;
  __local long l_qtotal;
  __local float l_ln_f;
  __local int l_gr_on[MAXGRADED]; __local float l_gr_r[MAXGRADED]; __local long l_goff[MAXGRADED + 1];
  const Params P = *Pp;
  const int n = P.n;
  for (int k = lid; k < 4096; k += W) l_tables[k] = tables[k];
  State S; S.v = v; S.g = g; S.refractory = refractory; S.last = last; S.adapt = adapt; S.g2 = g2;
  S.av = l_tables; S.ag = l_tables + 1024; S.aw = l_tables + 2048; S.as = l_tables + 3072;
  if (lid == 0) { l_nactive = *nactive_g; l_status = STATUS_OK; l_carry = 0; }
  BARRIER;
  long c = *clock_g;

  // ---- bin start: drive changes (index order, host-sorted), lazy evolve under the old drive
  for (int base = 0; base < P.nchanged; base += W) {
    const int k = base + lid; int is_new = 0; int i = -1;
    if (k < P.nchanged) {
      i = changed[k];
      evolve(&P, &S, i, c - 1, drive[i]);
      drive[i] = changed_drive[k];
      is_new = flags[i] == 0;
    }
    const int pos = work_group_scan_exclusive_add(is_new);
    if (is_new) { flags[i] = 1; active[l_nactive + pos] = i; }
    BARRIER;
    if (lid == W - 1) l_nactive += pos + is_new;
    BARRIER;
  }

  for (int t = 0; t < P.steps; t++, c++) {
    const int slot = (int)(c % P.slots), future = (int)((c + P.delay) % P.slots);
    const ulong epochA = (ulong)(3 * c + 1), epochB = (ulong)(3 * c + 2);
    // ---- T0: presynaptic population trace (scalar recurrence)
    if (lid == 0) {
      if (P.presyn) {
        const float delivered = ln_trace[0] * P.one_minus_er;
        ln_trace[1] = fma(ln_trace[1], P.ed, delivered);
        ln_trace[0] *= P.er;
        const float ratio = ln_trace[1] / P.l_half;
        float x;
        const float ov = f_override[t];
        if (ov == ov) x = ov;  // host-verified UCRT powf value for this tick
        else { const double r = (double)ratio; x = (float)(r * sqrt(r)); }
        ln_trace[2] = P.f_min + P.one_minus_fmin / (1.f + x);
        trace_log[2 * t] = ratio; trace_log[2 * t + 1] = x;
      }
      l_ln_f = ln_trace[2];
      l_qc = queue_count[slot];
      l_ntouched = 0; l_carry = 0;
    }
    BARRIER;
    // ---- T1: coupled cells settle under the previous coupling current
    for (int q = lid; q < P.ngap; q += W) {
      const int i = gap_cells[q]; evolve(&P, &S, i, c, drive[i] + gap_current[i]);
      atom_max(&akey[i], KEY(epochA, q));
    }
    BARRIER;
    // ---- T2: cells with a slow conductance settle (all of them are on the active list)
    if (P.conductance) {
      const int na = l_nactive;
      for (int k = lid; k < na; k += W) { const int i = active[k]; if (g2[i] != 0.f) evolve(&P, &S, i, c, drive[i] + gap_current[i]); }
      BARRIER;
    }
    // ---- T3: coupling currents from the settled voltages
    for (int q = lid; q < P.ngap; q += W) {
      const int i = gap_cells[q]; const float vi = v[i]; float total = 0.f;
      for (long e = gap_ptr[q]; e < gap_ptr[q + 1]; e++) total = fma(v[gap_post[e]] - vi, gap_coef[e], total);
      gap_current[i] = total;
    }
    BARRIER;
    // ---- T4/T5: graded cells release onto every target this tick
    if (P.graded) {
      if (lid < P.ngraded) {
        const int q = lid, i = graded_cells[q];
        evolve(&P, &S, i, c, drive[i] + gap_current[i]);
        atom_max(&akey[i], KEY(epochA, (ulong)P.ngap + (ulong)graded_off[q]));
        const float depol = v[i] + 52.f;
        l_gr_on[q] = depol > 0.f; l_gr_r[q] = P.graded_rate * depol * P.dt;
      }
      BARRIER;
      if (lid == 0) {
        long off = 0;
        for (int q = 0; q < P.ngraded; q++) { l_goff[q] = off; if (l_gr_on[q]) off += ptr[graded_cells[q] + 1] - ptr[graded_cells[q]]; }
        l_goff[P.ngraded] = off; l_D = (int)off; if (off > P.dmax) l_status = STATUS_GRADED_OVERFLOW;
      }
      BARRIER;
      if (l_status != STATUS_OK) break;
      for (int q = 0; q < P.ngraded; q++) {  // pass 1: every target settles to this tick (one lane per target)
        if (!l_gr_on[q]) continue;
        const int i = graded_cells[q]; const long p0 = ptr[i], p1 = ptr[i + 1];
        for (long e = p0 + lid; e < p1; e += W) {
          const int j = post[e]; evolve_shared(&P, &S, j, c, drive[j] + gap_current[j]);
          del_j[(int)(l_goff[q] + (e - p0))] = j;
        }
      }
      BARRIER;
      for (int q = 0; q < P.ngraded; q++) {  // pass 2: release onto non-refractory targets
        if (!l_gr_on[q]) continue;
        const int i = graded_cells[q]; const long p0 = ptr[i], p1 = ptr[i + 1]; const float r = l_gr_r[q];
        const long posbase = (long)P.ngap + graded_off[q] + 1;
        for (long e = p0 + lid; e < p1; e += W) {
          const int f = (int)(l_goff[q] + (e - p0)); const int j = del_j[f];
          if (refractory[j] == 0) {
            del_w[f] = weight[e] * r; del_s[f] = (P.slow && slow_flag[e]) ? 1 : 0;
            if (atomic_inc(&dcount[j]) == 0) touched[atomic_inc(&l_ntouched)] = j;
            atom_max(&akey[j], KEY(epochA, (ulong)(posbase + (e - p0))));
          } else del_j[f] = -1;
        }
      }
      BARRIER;
      apply_deliveries(&P, lid, l_D, &l_ntouched, &l_carry, touched, dcount, dstart, dfill, del_j, del_w, del_s, bucket_f, bucket_w, bucket_s, g, g2);
    }
    // ---- append phase-A awakenings in CPU order: gap cells, then each graded cell and its targets
    if (lid == 0) l_carry = 0;
    barrier(CLK_LOCAL_MEM_FENCE);
    for (int base = 0; base < P.ngap; base += W) {
      const int q = base + lid; int is_new = 0; int j = -1;
      if (q < P.ngap) { j = gap_cells[q]; is_new = (akey[j] == KEY(epochA, q)) && flags[j] == 0; }
      const int pos = work_group_scan_exclusive_add(is_new);
      if (is_new) { flags[j] = 1; active[l_nactive + l_carry + pos] = j; }
      BARRIER;
      if (lid == W - 1) l_carry += pos + is_new;
      barrier(CLK_LOCAL_MEM_FENCE);
    }
    if (P.graded) {
      for (int q = 0; q < P.ngraded; q++) {
        const int i = graded_cells[q]; const long p0 = ptr[i];
        const long posbase = (long)P.ngap + graded_off[q];
        const long count = 1 + (l_gr_on[q] ? (ptr[i + 1] - p0) : 0);
        for (long base = 0; base < count; base += W) {
          const long k = base + lid; int is_new = 0; int j = -1;
          if (k < count) {
            j = k == 0 ? i : post[p0 + k - 1];
            is_new = (akey[j] == KEY(epochA, (ulong)(posbase + k))) && flags[j] == 0;
          }
          const int pos = work_group_scan_exclusive_add(is_new);
          if (is_new) { flags[j] = 1; active[l_nactive + l_carry + pos] = j; }
          BARRIER;
          if (lid == W - 1) l_carry += pos + is_new;
          barrier(CLK_LOCAL_MEM_FENCE);
        }
      }
    }
    if (lid == 0) { l_nactive += l_carry; l_carry = 0; }
    BARRIER;
    // ---- P4: active list: evolve, threshold, keep/drop (stable in-place compaction), queue spikes in list order
    {
      const int na = l_nactive; int kept_total = 0, spiked_total = 0;
      const int qc0 = queue_count[future];
      for (int base = 0; base < na; base += W) {
        const int k = base + lid; int keep = 0, spike = 0; int i = -1;
        if (k < na) {
          i = active[k]; evolve(&P, &S, i, c, drive[i] + gap_current[i]);
          const int is_graded = P.graded && graded_flag[i];
          const float vi = v[i], di = drive[i];
          spike = !is_graded && refractory[i] == 0 && vi > -45.f;
          keep = is_graded || vi > -45.f || di > 7.f || di + g[i] > 7.f || gap_current[i] != 0.f || (P.conductance && g2[i] != 0.f);
        }
        const int kpos = work_group_scan_exclusive_add(keep);
        const int spos = work_group_scan_exclusive_add(spike);
        BARRIER;  // every read of active[] in this block precedes the writes below
        if (k < na) {
          if (spike) { queue[(long)future * n + qc0 + spiked_total + spos] = i; counts[i]++; }
          if (keep) active[kept_total + kpos] = i; else flags[i] = 0;
        }
        kept_total += work_group_broadcast(kpos + keep, W - 1);
        spiked_total += work_group_broadcast(spos + spike, W - 1);
        BARRIER;
      }
      if (lid == 0) { l_nactive = kept_total; queue_count[future] = qc0 + spiked_total; l_qtotal = 0; l_ntouched = 0; }
      BARRIER;
    }
    // ---- P5: deliver the spikes due this tick (queue order, then edge order)
    {
      const int qc = l_qc;
      for (int base = 0; base < qc; base += W) {
        const int q = base + lid; long deg = 0;
        if (q < qc) { const int i = queue[(long)slot * n + q]; xq[q] = recovered(&P, resource, resource_time, i, c); deg = ptr[i + 1] - ptr[i]; }
        const long pos = work_group_scan_exclusive_add(deg);
        if (q < qc) qoff[q] = l_qtotal + pos;
        BARRIER;
        if (lid == W - 1) l_qtotal += pos + deg;
        BARRIER;
      }
      if (lid == 0) { l_D = (int)l_qtotal; if (l_qtotal > P.dmax) l_status = STATUS_DELIVERY_OVERFLOW; }
      BARRIER;
      if (l_status != STATUS_OK) break;
      const int D = l_D;
      for (int f = lid; f < D; f += W) {  // pass 1: every target settles to this tick (one lane per target)
        int lo = 0, hi = qc - 1;  // largest q with qoff[q] <= f
        while (lo < hi) { const int mid = (lo + hi + 1) >> 1; if (qoff[mid] <= (long)f) lo = mid; else hi = mid - 1; }
        const int q = lo; const int i = queue[(long)slot * n + q]; const long e = ptr[i] + ((long)f - qoff[q]);
        const int j = post[e]; evolve_shared(&P, &S, j, c, drive[j] + gap_current[j]);
        del_j[f] = j; del_e[f] = e; del_q[f] = q;
      }
      BARRIER;
      for (int f = lid; f < D; f += W) {  // pass 2: deliver to non-refractory targets
        const int j = del_j[f];
        if (refractory[j] == 0) {
          const long e = del_e[f];
          float wx = weight[e] * xq[del_q[f]];
          if (P.presyn && presyn_edge[e]) wx = wx * l_ln_f;
          del_w[f] = wx; del_s[f] = (P.slow && slow_flag[e]) ? 1 : 0;
          if (atomic_inc(&dcount[j]) == 0) touched[atomic_inc(&l_ntouched)] = j;
          atom_max(&akey[j], KEY(epochB, f));
        } else del_j[f] = -1;
      }
      for (int q = lid; q < qc; q += W) { const int i = queue[(long)slot * n + q]; resource[i] = xq[q] * P.depress_factor; }
      BARRIER;
      apply_deliveries(&P, lid, D, &l_ntouched, &l_carry, touched, dcount, dstart, dfill, del_j, del_w, del_s, bucket_f, bucket_w, bucket_s, g, g2);
      // append phase-B awakenings in delivery order
      if (lid == 0) l_carry = 0;
      barrier(CLK_LOCAL_MEM_FENCE);
      for (int base = 0; base < D; base += W) {
        const int f = base + lid; int is_new = 0; int j = -1;
        if (f < D) { j = del_j[f]; is_new = j >= 0 && (akey[j] == KEY(epochB, f)) && flags[j] == 0; }
        const int pos = work_group_scan_exclusive_add(is_new);
        if (is_new) { flags[j] = 1; active[l_nactive + l_carry + pos] = j; }
        BARRIER;
        if (lid == W - 1) l_carry += pos + is_new;
        barrier(CLK_LOCAL_MEM_FENCE);
      }
      if (lid == 0) { l_nactive += l_carry; l_carry = 0; queue_count[slot] = 0; }
      BARRIER;
    }
    // ---- P6: reset the cells that spiked this tick
    {
      const int qf = queue_count[future];
      for (int q = lid; q < qf; q += W) {
        const int i = queue[(long)future * n + q];
        v[i] = -52.f; g[i] = 0.f; if (P.slow) g2[i] = 0.f; refractory[i] = (short)P.rfc;
        if (P.adapting) adapt[i] += P.has_adapt_cell ? adapt_b_cell[i] : P.adapt_b;
      }
      if (lid == 0 && P.presyn) {
        float t0 = ln_trace[0];
        for (int q = 0; q < qf; q++) if (ln_cell[queue[(long)future * n + q]]) t0 += P.ln_inc;
        ln_trace[0] = t0;
      }
      BARRIER;
    }
  }
  // ---- bin end: settle every cell to the last tick
  if (l_status == STATUS_OK) {
    for (int i = lid; i < n; i += W) evolve(&P, &S, i, c - 1, drive[i] + gap_current[i]);
  }
  BARRIER;
  if (lid == 0) { *nactive_g = l_nactive; *clock_g = c; *status = l_status; }
}
