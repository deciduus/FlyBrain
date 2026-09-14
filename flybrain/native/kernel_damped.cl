// FlyBrain damped kernel, OpenCL port of flybrain/native/kernel_damped.cpp.
//
// One persistent work-group (256 lanes) advances a whole bin (steps ticks) of one
// brain in a single launch; a batched launch runs one work-group per brain
// (get_group_id -> slot_map -> brain index), every brain with its own private
// state and weight array at brain * stride, all brains sharing the read-only
// graph. Brains never interact, so work-group barriers suffice. Every floating-point operation reproduces the CPU binary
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
#define MODE_SNAPSHOT 1
#define MODE_RESTORE 2
#define ALIGN8(x) ((((size_t)(x)) + 7) & ~(size_t)7)
#define COPY_N(dst, src, count) for (size_t k_ = lid; k_ < (size_t)(count); k_ += W) (dst)[k_] = (src)[k_];

typedef struct {
  int n; int steps; int delay; int rfc; int slots;
  float dt; float depress_factor; float tau_rec; float adapt_b; float tau_adapt;
  int adapting; int has_adapt_cell; int ngap; int slow; int conductance;
  float slow_fraction; float one_minus_sf; float tau_slow; float v_floor; float slow_conductance; float slow_conductance_max;
  int presyn; float er; float ed; float one_minus_er; float f_min; float one_minus_fmin; float l_half; float ln_inc;
  int graded; int ngraded; float graded_rate; float cs; float cw;
  int nchanged; int dmax; long snap_stride;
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

// Plastic weight edits for one brain: weight[offset + idx[k]] = val[k] (host rules edit a few thousand edges per bin).
__kernel void scatter_weights(__global float* weight, __global const long* idx, __global const float* val, int count, long offset) {
  const int gid = get_global_id(0);
  if (gid < count) weight[offset + idx[gid]] = val[gid];
}

// ---- per-cell state in registers: loads are issued together, the arithmetic runs on the copy, stores follow.
typedef struct { float v, g, adapt, g2; int refr; } Cell;
typedef struct { __local const float* av; __local const float* ag; __local const float* aw; __local const float* as; } Tables;

#define GPTR(T, name) __global T* restrict name
#define CELL_ARRAYS GPTR(float, v), GPTR(float, g), GPTR(short, refractory), GPTR(float, adapt), GPTR(float, g2)
#define CELL_ARGS v, g, refractory, adapt, g2

inline Cell load_cell(const Params* P, int i, CELL_ARRAYS) {
  Cell c; c.v = v[i]; c.g = g[i]; c.refr = refractory[i]; c.adapt = P->adapting ? adapt[i] : 0.f; c.g2 = P->slow ? g2[i] : 0.f; return c;
}

inline void store_cell(const Params* P, int i, const Cell* c, CELL_ARRAYS) {
  v[i] = c->v; g[i] = c->g; refractory[i] = (short)c->refr; if (P->adapting) adapt[i] = c->adapt; if (P->slow) g2[i] = c->g2;
}

// Exact port of the CPU lambda `evolve` (d > 0 already established by the caller), fusion sites included.
inline void evolve_cell(const Params* P, const Tables* T, Cell* S, float current, long d) {
  const int r = S->refr;
  const int frozen = r > 0 ? r - 1 : 0;
  const int skip = (int)(d < (long)frozen ? d : (long)frozen);
  S->refr = d >= (long)r ? 0 : r - (int)d; d -= skip;
  if (d > 0) {
    const float dtneg = -P->dt;
    const float a = d < 1024 ? T->av[d] : expf_musl(dtneg * (float)d / 20.f);
    const float b = d < 1024 ? T->ag[d] : expf_musl(dtneg * (float)d / 5.f);
    const float vi = S->v;
    float next = fma(vi + 52.f, a, -52.f);
    next = fma(current, 1.f - a, next);
    next = next + ((a - b) * S->g) / 3.f;
    if (P->adapting) {
      const float w = d < 1024 ? T->aw[d] : expf_musl(dtneg * (float)d / P->tau_adapt);
      const float ad = S->adapt;
      next = fma(-(a - w), ad * P->cw, next);
      S->adapt = w * ad;
    }
    if (P->slow && !P->conductance) {
      const float s2 = d < 1024 ? T->as[d] : expf_musl(dtneg * (float)d / P->tau_slow);
      const float g2i = S->g2;
      next = fma(g2i * P->cs, a - s2, next);
      S->g2 = s2 * g2i;
    } else if (P->conductance && S->g2 != 0.f) {
      const float g2i = S->g2;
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
      const float s2 = d < 1024 ? T->as[d] : expf_musl(dtneg * (float)d / P->tau_slow);
      S->g2 = g2i * s2;
    }
    next = fmax(P->v_floor, next);
    S->v = next; S->g = b * S->g;
  }
}

// Phases whose neuron indices are unique within the phase (no lane races).
inline void evolve(const Params* P, const Tables* T, int i, long now, float current, GPTR(long, last), CELL_ARRAYS) {
  const long d = now - last[i]; if (d <= 0) return;
  Cell c = load_cell(P, i, CELL_ARGS); evolve_cell(P, T, &c, current, d); store_cell(P, i, &c, CELL_ARGS);
  last[i] = now;
}

// Phases where several lanes may touch the same neuron (delivery targets): the lane that
// claims `last` evolves it; the others see d <= 0. The CPU calls evolve repeatedly with the
// same `now`, a no-op after the first call, so one evolution per neuron per tick is identical.
inline void evolve_shared(const Params* P, const Tables* T, int i, long now, float current, GPTR(long, last), CELL_ARRAYS) {
  const long d = now - atom_max(&last[i], now); if (d <= 0) return;
  Cell c = load_cell(P, i, CELL_ARGS); evolve_cell(P, T, &c, current, d); store_cell(P, i, &c, CELL_ARGS);
}

inline float recovered(const Params* P, GPTR(float, resource), GPTR(long, resource_time), int i, long now) {
  const long d = now - resource_time[i];
  if (d > 0) {
    const float e = expf_musl(((float)d * (-P->dt)) / P->tau_rec);
    resource[i] = fma(-(1.f - resource[i]), e, 1.f);
    resource_time[i] = now;
  }
  return resource[i];
}

#ifdef PROFILE
#define PROF(k) if (lid == 0) { const ulong now_ = __builtin_amdgcn_s_sendmsg_rtnl(0x83); prof[k] += now_ - l_prev; l_prev = now_; }
#else
#define PROF(k)
#endif
#define KEY(epoch, pos) ((((ulong)(epoch)) << 32) | (0xFFFFFFFFul - (ulong)(pos)))
#define BARRIER barrier(CLK_LOCAL_MEM_FENCE | CLK_GLOBAL_MEM_FENCE)
#define ITEMS 2  // entries per lane per block; 8 spills registers on gfx1151 and was slower
#define LIST_MAX 64
#define QOFF_LOCAL 2048

// One delivery (weight wx on a slow-flagged or fast edge) applied to a target, exactly as the CPU does it.
inline void deliver(const Params* P, GPTR(float, g), GPTR(float, g2), int j, float wx, uchar s) {
  if (s) { g[j] = fma(wx, P->one_minus_sf, g[j]); g2[j] = fma(wx, P->slow_fraction, g2[j]); }
  else g[j] = wx + g[j];
}

// A cell whose slow variable just left zero joins the conductance list (evolved every tick, T2).
inline void note_conductance(const Params* P, GPTR(const float, g2), GPTR(uchar, cflag), GPTR(int, clist),
                             __local int* ccount, int j, float g2_before) {
  if (P->conductance && g2_before == 0.f && g2[j] != 0.f && cflag[j] == 0) { cflag[j] = 1; clist[atomic_inc(ccount)] = j; }
}

__kernel __attribute__((reqd_work_group_size(W, 1, 1)))
void advance_bin(__global const Params* restrict Pp,
  GPTR(const long, ptr), GPTR(const int, post), GPTR(const float, weight),
  GPTR(float, v), GPTR(float, g), GPTR(short, refractory), GPTR(float, drive),
  GPTR(const int, changed), GPTR(const float, changed_drive),
  GPTR(int, queue), GPTR(int, queue_count), GPTR(long, clock_g), GPTR(int, counts),
  GPTR(int, active), GPTR(uchar, flags), GPTR(int, nactive_g), GPTR(long, last),
  GPTR(float, resource), GPTR(long, resource_time), GPTR(float, adapt), GPTR(const float, adapt_b_cell),
  GPTR(const int, gap_cells), GPTR(const long, gap_ptr), GPTR(const int, gap_post), GPTR(const float, gap_coef), GPTR(float, gap_current),
  GPTR(const int, gap_order), GPTR(const int, gap_cell_of_edge), GPTR(float, gap_x),
  GPTR(const uchar, slow_flag), GPTR(float, g2), GPTR(const uchar, presyn_edge), GPTR(const uchar, ln_cell), GPTR(float, ln_trace),
  GPTR(const int, graded_cells), GPTR(const uchar, graded_flag), GPTR(const long, graded_off),
  GPTR(const float, tables),
  GPTR(ulong, akey), GPTR(int, head), GPTR(int, nxt), GPTR(int, touched),
  GPTR(int, del_j), GPTR(float, del_w), GPTR(uchar, del_s), GPTR(long, del_e), GPTR(int, del_q),
  GPTR(int, clist), GPTR(int, ccount), GPTR(uchar, cflag),
  GPTR(long, qoff), GPTR(float, xq), GPTR(float, trace_log), GPTR(const float, f_override), GPTR(int, status), GPTR(ulong, prof),
  int b0, GPTR(const int, slot_map), int mode, GPTR(const int, changed_off), GPTR(char, snap))
{
  const int lid = get_local_id(0);
  __local float l_tables[4096];
  __local int l_qoff[QOFF_LOCAL];  // offsets fit in int (D <= dmax)
  __local int l_nactive, l_carry, l_qc, l_ntouched, l_D, l_status, l_ccount, l_maxD;
  __local long l_qtotal;
  __local float l_ln_f;
  __local int l_gr_on[MAXGRADED]; __local float l_gr_r[MAXGRADED]; __local long l_goff[MAXGRADED + 1];
  const Params P = *Pp;
  const int n = P.n;
  const int ngap_edges = P.ngap > 0 ? (int)gap_ptr[P.ngap] : 0;
  // ---- this work-group's brain: every private array lives at brain * stride
  const int b = slot_map[b0 + (int)get_group_id(0)];
  {
    const size_t bn = (size_t)b * (size_t)n;
    v += bn; g += bn; refractory += bn; drive += bn; counts += bn; active += bn; flags += bn; last += bn;
    resource += bn; resource_time += bn; adapt += bn; gap_current += bn; g2 += bn; akey += bn; head += bn;
    cflag += bn; clist += bn; xq += bn;
    qoff += (size_t)b * (size_t)(n + 1);
    weight += (size_t)b * (size_t)ptr[n];
    queue += (size_t)b * (size_t)P.slots * (size_t)n; queue_count += (size_t)b * (size_t)P.slots;
    clock_g += b; nactive_g += b; ccount += b; status += 2 * b; ln_trace += 3 * b;
    gap_x += (size_t)b * (size_t)ngap_edges;
    const size_t bd = (size_t)b * (size_t)P.dmax;
    nxt += bd; touched += bd; del_j += bd; del_w += bd; del_s += bd; del_e += bd; del_q += bd;
    trace_log += (size_t)b * 2 * (size_t)P.steps; f_override += (size_t)b * (size_t)P.steps;
    prof += 32 * b;
  }
  for (int k = lid; k < n; k += W) counts[k] = 0;
  if (mode != 0) {
    // ---- bin-start snapshot of the private state (MODE_SNAPSHOT) or its restore (MODE_RESTORE), same layout as the host
    __global char* sp = snap + (size_t)b * (size_t)P.snap_stride;
    #define SECTION(T, name, count) __global T* s_##name = (__global T*)sp; sp += ALIGN8(sizeof(T) * (size_t)(count));
    SECTION(float, v, n) SECTION(float, g, n) SECTION(float, g2, n) SECTION(short, refractory, n) SECTION(long, last, n)
    SECTION(float, adapt, n) SECTION(float, resource, n) SECTION(long, resource_time, n) SECTION(float, gap_current, n)
    SECTION(uchar, flags, n) SECTION(int, active, n) SECTION(int, queue, (size_t)P.slots * n) SECTION(int, queue_count, P.slots)
    SECTION(float, ln_trace, 3) SECTION(long, clock, 1) SECTION(float, drive, n) SECTION(int, clist, n) SECTION(uchar, cflag, n)
    SECTION(int, nactive, 1) SECTION(int, ccount, 1)
    #undef SECTION
    if (mode == MODE_SNAPSHOT) {
      COPY_N(s_v, v, n) COPY_N(s_g, g, n) COPY_N(s_g2, g2, n) COPY_N(s_refractory, refractory, n) COPY_N(s_last, last, n)
      COPY_N(s_adapt, adapt, n) COPY_N(s_resource, resource, n) COPY_N(s_resource_time, resource_time, n)
      COPY_N(s_gap_current, gap_current, n) COPY_N(s_flags, flags, n) COPY_N(s_active, active, *nactive_g)
      for (int q = 0; q < P.slots; q++) { COPY_N(s_queue + (size_t)q * n, queue + (size_t)q * n, queue_count[q]) }
      COPY_N(s_queue_count, queue_count, P.slots) COPY_N(s_ln_trace, ln_trace, 3) COPY_N(s_drive, drive, n)
      COPY_N(s_clist, clist, *ccount) COPY_N(s_cflag, cflag, n)
      if (lid == 0) { s_clock[0] = *clock_g; s_nactive[0] = *nactive_g; s_ccount[0] = *ccount; }
    } else {
      COPY_N(v, s_v, n) COPY_N(g, s_g, n) COPY_N(g2, s_g2, n) COPY_N(refractory, s_refractory, n) COPY_N(last, s_last, n)
      COPY_N(adapt, s_adapt, n) COPY_N(resource, s_resource, n) COPY_N(resource_time, s_resource_time, n)
      COPY_N(gap_current, s_gap_current, n) COPY_N(flags, s_flags, n) COPY_N(active, s_active, s_nactive[0])
      for (int q = 0; q < P.slots; q++) { COPY_N(queue + (size_t)q * n, s_queue + (size_t)q * n, s_queue_count[q]) }
      COPY_N(queue_count, s_queue_count, P.slots) COPY_N(ln_trace, s_ln_trace, 3) COPY_N(drive, s_drive, n)
      COPY_N(clist, s_clist, s_ccount[0]) COPY_N(cflag, s_cflag, n)
      for (int k = lid; k < n; k += W) { akey[k] = 0; head[k] = -1; }
      if (lid == 0) { *clock_g = s_clock[0]; *nactive_g = s_nactive[0]; *ccount = s_ccount[0]; }
    }
    BARRIER;
  }
  const int ch0 = changed_off[b], nchanged = changed_off[b + 1] - ch0;
  for (int k = lid; k < 4096; k += W) l_tables[k] = tables[k];
  if (lid <= P.ngraded) l_goff[lid] = P.graded ? graded_off[lid] : 0;
  Tables T; T.av = l_tables; T.ag = l_tables + 1024; T.aw = l_tables + 2048; T.as = l_tables + 3072;
  if (lid == 0) { l_nactive = *nactive_g; l_status = STATUS_OK; l_carry = 0; l_ccount = *ccount; l_maxD = 0; }
  BARRIER;
  long c = *clock_g;
#ifdef PROFILE
  ulong l_prev = __builtin_amdgcn_s_sendmsg_rtnl(0x83);
#endif

  // ---- bin start: drive changes (index order, host-sorted), lazy evolve under the old drive
  for (int base = 0; base < nchanged; base += W) {
    const int k = base + lid; int is_new = 0; int i = -1;
    if (k < nchanged) {
      i = changed[ch0 + k];
      evolve(&P, &T, i, c - 1, drive[i], last, CELL_ARGS);
      drive[i] = changed_drive[ch0 + k];
      is_new = flags[i] == 0;
    }
    const int pos = work_group_scan_exclusive_add(is_new);
    if (is_new) { flags[i] = 1; active[l_nactive + pos] = i; }
    BARRIER;
    if (lid == W - 1) l_nactive += pos + is_new;
    BARRIER;
  }
  // presynaptic trace for the first tick (later ticks update it at the end of the previous tick)
  if (lid == 0) {
    if (P.presyn) {
      const float delivered = ln_trace[0] * P.one_minus_er;
      ln_trace[1] = fma(ln_trace[1], P.ed, delivered);
      ln_trace[0] *= P.er;
      const float ratio = ln_trace[1] / P.l_half;
      float x; const float ov = f_override[0];
      if (ov == ov) x = ov; else { const double r = (double)ratio; x = (float)(r * sqrt(r)); }
      ln_trace[2] = P.f_min + P.one_minus_fmin / (1.f + x);
      trace_log[0] = ratio; trace_log[1] = x;
    }
    l_ln_f = ln_trace[2];
    l_qc = queue_count[(int)(c % P.slots)];
  }
  BARRIER;
  PROF(0);

  for (int t = 0; t < P.steps; t++, c++) {
    const int slot = (int)(c % P.slots), future = (int)((c + P.delay) % P.slots);
    const ulong epochA = (ulong)(3 * c + 1), epochB = (ulong)(3 * c + 2);
    // ---- T1+T2: coupled cells and cells with a slow conductance settle under the previous coupling current.
    // The two sets may overlap, so both claim `last` atomically; the conductance list drops cells whose g2 is 0.
    for (int q = lid; q < P.ngap; q += W) {
      const int i = gap_cells[q]; evolve_shared(&P, &T, i, c, drive[i] + gap_current[i], last, CELL_ARGS);
      atom_max(&akey[i], KEY(epochA, q));
    }
    if (P.conductance) {
      const int nc = l_ccount; int kept_total = 0;
      for (int base = 0; base < nc; base += W * ITEMS) {
        int ii[ITEMS]; int keep[ITEMS]; int nk = 0;
        const int k0 = base + lid * ITEMS;
        for (int m = 0; m < ITEMS; m++) {
          const int k = k0 + m; keep[m] = 0; ii[m] = -1;
          if (k < nc) { const int i = clist[k]; ii[m] = i; if (g2[i] != 0.f) { evolve_shared(&P, &T, i, c, drive[i] + gap_current[i], last, CELL_ARGS); keep[m] = 1; } else cflag[i] = 0; nk += keep[m]; }
        }
        const int kpos = work_group_scan_exclusive_add(nk);
        BARRIER;
        int kp = kept_total + kpos;
        for (int m = 0; m < ITEMS; m++) if (keep[m]) clist[kp++] = ii[m];
        kept_total += work_group_broadcast(kpos + nk, W - 1);
        BARRIER;
      }
      if (lid == 0) l_ccount = kept_total;
    }
    BARRIER;
    PROF(1);
    // ---- T3: coupling currents from the settled voltages: gather the voltage differences, then chain per cell
    #pragma unroll 4
    for (int e = lid; e < ngap_edges; e += W) gap_x[e] = v[gap_post[e]] - v[gap_cell_of_edge[e]];
    BARRIER;
    for (int k = lid; k < P.ngap; k += W) {
      const int q = gap_order[k]; const int i = gap_cells[q]; float total = 0.f;
      const long e0 = gap_ptr[q], e1 = gap_ptr[q + 1];
      #pragma unroll 8
      for (long e = e0; e < e1; e++) total = fma(gap_x[e], gap_coef[e], total);
      gap_current[i] = total;
    }
    BARRIER;
    PROF(2);
    // ---- T4/T5: graded cells release onto every target. Targets are unique within a cell's CSR row,
    // so each row is applied directly, rows in cell order, which is the CPU's delivery order.
    if (P.graded) {
      if (lid < P.ngraded) {
        const int q = lid, i = graded_cells[q];
        evolve_shared(&P, &T, i, c, drive[i] + gap_current[i], last, CELL_ARGS);
        atom_max(&akey[i], KEY(epochA, (ulong)P.ngap + (ulong)l_goff[q]));
        const float depol = v[i] + 52.f;
        l_gr_on[q] = depol > 0.f; l_gr_r[q] = P.graded_rate * depol * P.dt;
      }
      BARRIER;
      for (int q = 0; q < P.ngraded; q++) {
        if (!l_gr_on[q]) continue;
        const int i = graded_cells[q]; const long p0 = ptr[i], p1 = ptr[i + 1]; const float r = l_gr_r[q];
        const long posbase = (long)P.ngap + l_goff[q] + 1;
        for (long base = p0; base < p1; base += W * ITEMS) {
          int jj[ITEMS]; long dd[ITEMS]; Cell cc[ITEMS]; float cur[ITEMS];
          const long e0 = base + (long)lid * ITEMS;
          for (int m = 0; m < ITEMS; m++) { const long e = e0 + m; jj[m] = e < p1 ? post[e] : -1; }
          for (int m = 0; m < ITEMS; m++) { dd[m] = jj[m] >= 0 ? c - atom_max(&last[jj[m]], c) : 0; }
          for (int m = 0; m < ITEMS; m++) if (dd[m] > 0) { cc[m] = load_cell(&P, jj[m], CELL_ARGS); cur[m] = drive[jj[m]] + gap_current[jj[m]]; }
          for (int m = 0; m < ITEMS; m++) if (dd[m] > 0) { evolve_cell(&P, &T, &cc[m], cur[m], dd[m]); store_cell(&P, jj[m], &cc[m], CELL_ARGS); }
          for (int m = 0; m < ITEMS; m++) {
            const int j = jj[m]; if (j < 0) break;
            const long e = e0 + m;
            if (refractory[j] == 0) {
              const float g2_before = g2[j];
              deliver(&P, g, g2, j, weight[e] * r, (P.slow && slow_flag[e]) ? 1 : 0);
              note_conductance(&P, g2, cflag, clist, &l_ccount, j, g2_before);
              atom_max(&akey[j], KEY(epochA, (ulong)(posbase + (e - p0))));
            }
          }
        }
        BARRIER;
      }
    }
    PROF(3);
    // ---- append phase-A awakenings in CPU order: gap cells, then each graded cell and its targets
    if (lid == 0) l_carry = 0;
    barrier(CLK_LOCAL_MEM_FENCE);
    {
      const long total = (long)P.ngap + (P.graded ? l_goff[P.ngraded] : 0);
      for (long base = 0; base < total; base += W * ITEMS) {
        int jj[ITEMS]; int nw[ITEMS]; int cnt = 0;
        const long k0 = base + (long)lid * ITEMS;
        for (int m = 0; m < ITEMS; m++) {
          const long k = k0 + m; nw[m] = 0; jj[m] = -1;
          if (k < total) {
            int j = -1;
            if (k < P.ngap) j = gap_cells[k];
            else {
              const long p = k - P.ngap;  // position within the graded segments
              int q = 0; while (q + 1 < P.ngraded && l_goff[q + 1] <= p) q++;
              const long off = p - l_goff[q];
              if (off == 0) j = graded_cells[q];
              else if (l_gr_on[q]) j = post[ptr[graded_cells[q]] + off - 1];
            }
            if (j >= 0 && akey[j] == KEY(epochA, (ulong)k) && flags[j] == 0) { nw[m] = 1; jj[m] = j; cnt++; }
          }
        }
        const int pos = work_group_scan_exclusive_add(cnt);
        int p = l_nactive + l_carry + pos;
        for (int m = 0; m < ITEMS; m++) if (nw[m]) { flags[jj[m]] = 1; active[p++] = jj[m]; }
        const int block = work_group_broadcast(pos + cnt, W - 1);
        BARRIER;
        if (lid == 0) l_carry += block;
        barrier(CLK_LOCAL_MEM_FENCE);
      }
    }
    if (lid == 0) { l_nactive += l_carry; l_carry = 0; }
    BARRIER;
    PROF(4);
    // ---- P4: active list: evolve, threshold, keep/drop (stable in-place compaction), queue spikes in list order
    {
      const int na = l_nactive; int kept_total = 0, spiked_total = 0;
      const int qc0 = queue_count[future];
      for (int base = 0; base < na; base += W * ITEMS) {
        int ii[ITEMS]; int keep[ITEMS], spike[ITEMS]; long dd[ITEMS]; Cell cc[ITEMS]; float di[ITEMS], gc[ITEMS]; int nk = 0, ns = 0;
        const int k0 = base + lid * ITEMS;
        for (int m = 0; m < ITEMS; m++) { const int k = k0 + m; ii[m] = k < na ? active[k] : -1; }
        for (int m = 0; m < ITEMS; m++) { const int i = ii[m]; if (i >= 0) { dd[m] = c - last[i]; cc[m] = load_cell(&P, i, CELL_ARGS); di[m] = drive[i]; gc[m] = gap_current[i]; } }
        for (int m = 0; m < ITEMS; m++) {
          const int i = ii[m]; keep[m] = spike[m] = 0;
          if (i >= 0) {
            if (dd[m] > 0) { evolve_cell(&P, &T, &cc[m], di[m] + gc[m], dd[m]); store_cell(&P, i, &cc[m], CELL_ARGS); last[i] = c; }
            const int is_graded = P.graded && graded_flag[i];
            spike[m] = !is_graded && cc[m].refr == 0 && cc[m].v > -45.f;
            keep[m] = is_graded || cc[m].v > -45.f || di[m] > 7.f || di[m] + cc[m].g > 7.f || gc[m] != 0.f || (P.conductance && cc[m].g2 != 0.f);
            nk += keep[m]; ns += spike[m];
          }
        }
        const int kpos = work_group_scan_exclusive_add(nk);
        const int spos = work_group_scan_exclusive_add(ns);
        BARRIER;  // every read of active[] in this block precedes the writes below
        int kp = kept_total + kpos, sp = qc0 + spiked_total + spos;
        for (int m = 0; m < ITEMS; m++) {
          if (ii[m] < 0) break;
          if (spike[m]) { queue[(long)future * n + sp] = ii[m]; sp++; counts[ii[m]]++; }
          if (keep[m]) active[kp++] = ii[m]; else flags[ii[m]] = 0;
        }
        kept_total += work_group_broadcast(kpos + nk, W - 1);
        spiked_total += work_group_broadcast(spos + ns, W - 1);
        BARRIER;
      }
      if (lid == 0) { l_nactive = kept_total; queue_count[future] = qc0 + spiked_total; l_qtotal = 0; l_ntouched = 0; }
      BARRIER;
    }
    PROF(5);
    // ---- P5: deliver the spikes due this tick (queue order, then edge order)
    {
      const int qc = l_qc;
      for (int base = 0; base < qc; base += W) {
        const int q = base + lid; long deg = 0;
        if (q < qc) { const int i = queue[(long)slot * n + q]; xq[q] = recovered(&P, resource, resource_time, i, c); deg = ptr[i + 1] - ptr[i]; }
        const long pos = work_group_scan_exclusive_add(deg);
        if (q < qc) { qoff[q] = l_qtotal + pos; if (q < QOFF_LOCAL) l_qoff[q] = (int)(l_qtotal + pos); }
        BARRIER;
        if (lid == W - 1) l_qtotal += pos + deg;
        BARRIER;
      }
      if (lid == 0) { l_D = (int)l_qtotal; if (l_qtotal > P.dmax) l_status = STATUS_DELIVERY_OVERFLOW; if (l_D > l_maxD) l_maxD = l_D; }
      BARRIER;
      if (l_status != STATUS_OK) break;
      const int D = l_D;
      PROF(6);
      for (int base = 0; base < D; base += W * ITEMS) {  // pass 1: every target settles to this tick (one lane per target)
        int jj[ITEMS]; long dd[ITEMS]; Cell cc[ITEMS]; float cur[ITEMS];
        const int f0 = base + lid * ITEMS;
        for (int m = 0; m < ITEMS; m++) {
          const int f = f0 + m; jj[m] = -1;
          if (f < D) {
            int lo = 0, hi = qc - 1;  // largest q with qoff[q] <= f
            if (qc <= QOFF_LOCAL) { while (lo < hi) { const int mid = (lo + hi + 1) >> 1; if (l_qoff[mid] <= f) lo = mid; else hi = mid - 1; } }
            else { while (lo < hi) { const int mid = (lo + hi + 1) >> 1; if (qoff[mid] <= (long)f) lo = mid; else hi = mid - 1; } }
            const int q = lo; const int i = queue[(long)slot * n + q]; const long e = ptr[i] + ((long)f - qoff[q]);
            jj[m] = post[e]; del_j[f] = jj[m]; del_e[f] = e; del_q[f] = q;
          }
        }
        for (int m = 0; m < ITEMS; m++) { dd[m] = jj[m] >= 0 ? c - atom_max(&last[jj[m]], c) : 0; }
        for (int m = 0; m < ITEMS; m++) if (dd[m] > 0) { cc[m] = load_cell(&P, jj[m], CELL_ARGS); cur[m] = drive[jj[m]] + gap_current[jj[m]]; }
        for (int m = 0; m < ITEMS; m++) if (dd[m] > 0) { evolve_cell(&P, &T, &cc[m], cur[m], dd[m]); store_cell(&P, jj[m], &cc[m], CELL_ARGS); }
      }
      BARRIER;
      PROF(7);
      for (int f = lid; f < D; f += W) {  // pass 2: link each delivery to its non-refractory target
        const int j = del_j[f];
        if (refractory[j] == 0) {
          const long e = del_e[f];
          float wx = weight[e] * xq[del_q[f]];
          if (P.presyn && presyn_edge[e]) wx = wx * l_ln_f;
          del_w[f] = wx; del_s[f] = (P.slow && slow_flag[e]) ? 1 : 0;
          atom_max(&akey[j], KEY(epochB, f));
          const int old = atomic_xchg(&head[j], f); nxt[f] = old;
          if (old < 0) touched[atomic_inc(&l_ntouched)] = j;
        } else del_j[f] = -1;
      }
      for (int q = lid; q < qc; q += W) { const int i = queue[(long)slot * n + q]; resource[i] = xq[q] * P.depress_factor; }
      BARRIER;
      PROF(8);
      {  // apply each target's deliveries in flat (CPU) order
        const int nt = l_ntouched;
        for (int k = lid; k < nt; k += W) {
          const int j = touched[k];
          int fs[LIST_MAX]; int cnt = 0; int f = head[j]; int overflow = 0;
          while (f >= 0) { if (cnt < LIST_MAX) fs[cnt] = f; else overflow = 1; cnt++; f = nxt[f]; }
          const float g2_before = g2[j];
          if (!overflow) {
            for (int a = 1; a < cnt; a++) { const int fk = fs[a]; int b = a - 1; while (b >= 0 && fs[b] > fk) { fs[b + 1] = fs[b]; b--; } fs[b + 1] = fk; }
            for (int a = 0; a < cnt; a++) deliver(&P, g, g2, j, del_w[fs[a]], del_s[fs[a]]);
          } else {  // very long list: repeatedly take the smallest remaining flat index
            int prev = -1;
            for (int a = 0; a < cnt; a++) {
              int best = 0x7fffffff; for (int x = head[j]; x >= 0; x = nxt[x]) if (x > prev && x < best) best = x;
              deliver(&P, g, g2, j, del_w[best], del_s[best]); prev = best;
            }
          }
          note_conductance(&P, g2, cflag, clist, &l_ccount, j, g2_before);
          head[j] = -1;
        }
      }
      BARRIER;
      PROF(9);
      // ---- append phase-B awakenings in delivery order; reset the cells that spiked this tick; next trace
      if (lid == 0) l_carry = 0;
      barrier(CLK_LOCAL_MEM_FENCE);
      for (int base = 0; base < D; base += W * ITEMS) {
        int jj[ITEMS]; int nw[ITEMS]; int cnt = 0;
        const int k0 = base + lid * ITEMS;
        for (int m = 0; m < ITEMS; m++) {
          const int f = k0 + m; nw[m] = 0; jj[m] = -1;
          if (f < D) { const int j = del_j[f]; if (j >= 0 && akey[j] == KEY(epochB, f) && flags[j] == 0) { nw[m] = 1; jj[m] = j; cnt++; } }
        }
        const int pos = work_group_scan_exclusive_add(cnt);
        int p = l_nactive + l_carry + pos;
        for (int m = 0; m < ITEMS; m++) if (nw[m]) { flags[jj[m]] = 1; active[p++] = jj[m]; }
        const int block = work_group_broadcast(pos + cnt, W - 1);
        BARRIER;
        if (lid == 0) l_carry += block;
        barrier(CLK_LOCAL_MEM_FENCE);
      }
      const int qf = queue_count[future];
      for (int q = lid; q < qf; q += W) {
        const int i = queue[(long)future * n + q];
        v[i] = -52.f; g[i] = 0.f; if (P.slow) g2[i] = 0.f; refractory[i] = (short)P.rfc;
        if (P.adapting) adapt[i] += P.has_adapt_cell ? adapt_b_cell[i] : P.adapt_b;
      }
      if (lid == 0) {
        l_nactive += l_carry; l_carry = 0; queue_count[slot] = 0;
        if (P.presyn) {
          float t0 = ln_trace[0];
          for (int q = 0; q < qf; q++) if (ln_cell[queue[(long)future * n + q]]) t0 += P.ln_inc;
          ln_trace[0] = t0;
          if (t + 1 < P.steps) {  // the next tick's trace (CPU: start of the next tick)
            const float delivered = ln_trace[0] * P.one_minus_er;
            ln_trace[1] = fma(ln_trace[1], P.ed, delivered);
            ln_trace[0] *= P.er;
            const float ratio = ln_trace[1] / P.l_half;
            float x; const float ov = f_override[t + 1];
            if (ov == ov) x = ov; else { const double r = (double)ratio; x = (float)(r * sqrt(r)); }
            ln_trace[2] = P.f_min + P.one_minus_fmin / (1.f + x);
            trace_log[2 * (t + 1)] = ratio; trace_log[2 * (t + 1) + 1] = x;
          }
        }
        l_ln_f = ln_trace[2];
        l_qc = queue_count[(int)((c + 1) % P.slots)];
      }
      BARRIER;
      PROF(10);
    }
  }
  // ---- bin end: settle every cell to the last tick
  if (l_status == STATUS_OK) {
    for (int base = 0; base < n; base += W * ITEMS) {
      int ii[ITEMS]; long dd[ITEMS]; Cell cc[ITEMS]; float cur[ITEMS];
      const int i0 = base + lid * ITEMS;
      for (int m = 0; m < ITEMS; m++) { const int i = i0 + m; ii[m] = i < n ? i : -1; dd[m] = i < n ? (c - 1) - last[i] : 0; }
      for (int m = 0; m < ITEMS; m++) if (dd[m] > 0) { cc[m] = load_cell(&P, ii[m], CELL_ARGS); cur[m] = drive[ii[m]] + gap_current[ii[m]]; }
      for (int m = 0; m < ITEMS; m++) if (dd[m] > 0) { evolve_cell(&P, &T, &cc[m], cur[m], dd[m]); store_cell(&P, ii[m], &cc[m], CELL_ARGS); last[ii[m]] = c - 1; }
    }
  }
  BARRIER;
  PROF(11);
  if (lid == 0) { *nactive_g = l_nactive; *clock_g = c; status[0] = l_status; status[1] = l_maxD; *ccount = l_ccount; }
}
