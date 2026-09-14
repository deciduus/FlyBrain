// FlyBrain damped kernel: the pinned DOOMFLY LIF kernel (doom/kernel.cpp,
// MIT License, Copyright (c) 2026 nftechie and DOOMFLY contributors) plus two
// universal activity-dependent terms declared in
// docs/research/2026-09-13-damping-spec.md:
//   1. presynaptic short-term depression: resource x per neuron, x *= factor at
//      each delivered spike, recovers toward 1 with tau_rec;
//   2. spike-frequency adaptation current a per neuron, a += b at each spike,
//      decays with tau_adapt, subtracts from the membrane drive;
//   3. subthreshold electrical coupling: for each declared gap edge j->i with
//      coefficient c (a measured coupling ratio), neuron i receives current
//      c*(v_j - v_i) every tick, held over the tick. Coupled cells are evolved
//      every tick, so the coupling also acts as an electrical load;
//   4. slow inhibitory component: edges flagged slow deliver a fraction f of
//      their weight into a second synaptic variable g2 with time constant
//      tau_slow instead of the 5 ms variable (GABA-B share on PNs, measured);
//   5. inhibitory reversal floor: the membrane cannot be driven below v_floor by
//      synaptic input (current-based inhibition has no reversal; a floor is the
//      declared stand-in for the GABA reversal potential);
//   6. conductance mode for the slow inhibitory variable: when slow_conductance
//      is nonzero, g2 acts as a conductance G = -g2*slow_conductance relative to
//      leak, with reversal v_floor: dv/dt = (-(v-rest) + I + G*(v_floor - v))/tau.
//      Cells with g2 != 0 are then evolved every tick (G held over the tick);
//      G is capped at slow_conductance_max (measured resting tone);
//   7. presynaptic inhibition of flagged (ORN) outgoing edges: a population
//      trace L of flagged inhibitory-source (LN) spikes with a 25 ms rise and a
//      slow decay scales delivered weight by f = f_min + (1-f_min)/(1+(L/L_half)^1.5);
//   8. graded (non-spiking) cells: never cross threshold; every tick their
//      outgoing edges deliver weight * graded_rate * max(v - rest, 0) * dt, a
//      continuous release proportional to depolarization (APL, Amin 2020).
// With factor == 1 and b == 0 the kernel must reproduce the pinned kernel
// exactly; that parity is tested on the full graph.
#include <cmath>
#include <cstdint>
extern "C" void neural_advance_damped(
 int n,const int64_t* ptr,const int32_t* post,const float* weight,
 float* v,float* g,int16_t* refractory,const float* drive,float* previous_drive,
 int32_t* queue,int32_t* queue_count,int64_t* clock,int steps,float dt,int32_t* counts,
 int32_t* active,uint8_t* flags,int32_t* nactive,int64_t* last,
 float* resource,int64_t* resource_time,float depress_factor,float tau_rec,
 float* adapt,float adapt_b,float tau_adapt,const float* adapt_b_cell,
 int ngap,const int32_t* gap_cells,const int64_t* gap_ptr,const int32_t* gap_post,const float* gap_coef,float* gap_current,
 const uint8_t* slow_flag,float slow_fraction,float tau_slow,float* g2,float v_floor,float slow_conductance,
 float slow_conductance_max,const uint8_t* presyn_edge,const uint8_t* ln_cell,float* ln_trace,
 float tau_rise,float tau_decay,float f_min,float l_half,float ln_count,
 int ngraded,const int32_t* graded_cells,const uint8_t* graded_flag,float graded_rate) {
 const int delay=std::lround(1.8f/dt),rfc=std::lround(2.2f/dt),slots=delay+1;
 // adapt_b is the global increment; adapt_b_cell (may be null) overrides it per neuron.
 const bool adapting=(adapt_b!=0.f)||(adapt_b_cell!=nullptr),slow=slow_fraction>0.f,conductance=slow&&slow_conductance>0.f;
 const bool presyn=presyn_edge!=nullptr && ln_cell!=nullptr && l_half>0.f;
 const bool graded=ngraded>0 && graded_flag!=nullptr;
 // ln_trace[0]: fast rising state, ln_trace[1]: slow population activity (Hz per LN cell), ln_trace[2]: current factor f.
 const float er=std::exp(-dt/tau_rise),ed=std::exp(-dt/tau_decay);
 float av[1024],ag[1024],aw[1024],as[1024];
 for(int i=0;i<1024;i++){av[i]=std::exp(-dt*i/20.f);ag[i]=std::exp(-dt*i/5.f);aw[i]=adapting?std::exp(-dt*i/tau_adapt):1.f;as[i]=slow?std::exp(-dt*i/tau_slow):1.f;}
 const float cs=slow?tau_slow/(20.f-tau_slow):0.f;
 // Adaptation kernel coefficient: tau_a/(tau_m - tau_a), same closed form as the
 // synaptic term whose coefficient is 5/(20-5) = 1/3.
 const float cw=adapting?tau_adapt/(20.f-tau_adapt):0.f;
 auto evolve=[&](int i,int64_t now,float current){
   int64_t d=now-last[i];if(d<=0)return;
   const int frozen=refractory[i]>0?refractory[i]-1:0;
   const int skip=(int)(d<frozen?d:frozen);
   refractory[i]=d>=refractory[i]?0:refractory[i]-d;d-=skip;
   if(d>0){const float a=d<1024?av[d]:std::exp(-dt*d/20.f),b=d<1024?ag[d]:std::exp(-dt*d/5.f);
     float next=-52.f+(v[i]+52.f)*a+current*(1.f-a)+g[i]*(a-b)/3.f;
     if(adapting){const float w=d<1024?aw[d]:std::exp(-dt*d/tau_adapt);next-=adapt[i]*cw*(a-w);adapt[i]*=w;}
     if(slow && !conductance){const float s2=d<1024?as[d]:std::exp(-dt*d/tau_slow);next+=g2[i]*cs*(a-s2);g2[i]*=s2;}
     else if(conductance && g2[i]!=0.f){
       // Conductance form, exact for G held constant over the interval: v relaxes to
       // (rest + I + G*E)/(1+G) with time constant tau/(1+G); synaptic g term as before.
       float G=-g2[i]*slow_conductance;if(slow_conductance_max>0.f && G>slow_conductance_max)G=slow_conductance_max;const float E=v_floor;
       const float ac=d<1024?std::exp(-dt*d*(1.f+G)/20.f):std::exp(-dt*d*(1.f+G)/20.f);
       const float vinf=(-52.f+current+G*E)/(1.f+G);
       // Recompute next from the pre-update voltage with the faster relaxation, keeping the
       // synaptic-g contribution computed above as an additive term (a first-order treatment).
       const float base=-52.f+(v[i]+52.f)*a+current*(1.f-a);
       next=next-base+vinf+(v[i]-vinf)*ac;
       const float s2=d<1024?as[d]:std::exp(-dt*d/tau_slow);g2[i]*=s2;}
     if(next<v_floor)next=v_floor;
     v[i]=next;g[i]*=b;}
   last[i]=now;
 };
 auto recovered=[&](int i,int64_t now){
   // Resource recovers toward 1 between deliveries; exact for constant tau_rec.
   const int64_t d=now-resource_time[i];
   if(d>0){resource[i]=1.f-(1.f-resource[i])*std::exp(-dt*(float)d/tau_rec);resource_time[i]=now;}
   return resource[i];
 };
 auto awaken=[&](int i){if(!flags[i]){flags[i]=1;active[(*nactive)++]=i;}};
 for(int i=0;i<n;i++)if(drive[i]!=previous_drive[i]){
   evolve(i,*clock-1,previous_drive[i]);previous_drive[i]=drive[i];awaken(i);
 }
 for(int t=0;t<steps;t++,(*clock)++){
   const int slot=*clock%slots,future=(*clock+delay)%slots;
   if(presyn){
     // Two-stage filter: spikes enter a 25 ms rising state which feeds a slow decaying activity trace.
     // ln_trace[1] is in Hz per LN cell: each spike adds 1000/(ln_count*tau_decay) so a steady rate r gives L = r.
     const float delivered=ln_trace[0]*(1.f-er);
     ln_trace[1]=ln_trace[1]*ed+delivered;
     ln_trace[0]*=er;
     const float ratio=ln_trace[1]/l_half;const float x=std::pow(ratio,1.5f);
     ln_trace[2]=f_min+(1.f-f_min)/(1.f+x);
   }
   // Coupled cells: settle to this tick under last tick's coupling current,
   // then recompute the coupling current from the settled voltages.
   for(int q=0;q<ngap;q++){const int i=gap_cells[q];evolve(i,*clock,drive[i]+gap_current[i]);awaken(i);}
   if(conductance){for(int i=0;i<n;i++)if(g2[i]!=0.f){evolve(i,*clock,drive[i]+gap_current[i]);awaken(i);}}
   for(int q=0;q<ngap;q++){
     const int i=gap_cells[q];float total=0.f;
     for(int64_t e=gap_ptr[q];e<gap_ptr[q+1];e++){const int j=gap_post[e];total+=gap_coef[e]*(v[j]-v[i]);}
     gap_current[i]=total;
   }
   if(graded){
     for(int q=0;q<ngraded;q++){
       const int i=graded_cells[q];evolve(i,*clock,drive[i]+gap_current[i]);awaken(i);
       const float depol=v[i]+52.f;if(depol<=0.f)continue;
       const float r=graded_rate*depol*dt;
       for(int64_t e=ptr[i];e<ptr[i+1];e++){
         const int j=post[e];evolve(j,*clock,drive[j]+gap_current[j]);
         if(refractory[j]==0){
           const float wx=weight[e]*r;
           if(slow && slow_flag[e]){g[j]+=wx*(1.f-slow_fraction);g2[j]+=wx*slow_fraction;}
           else g[j]+=wx;
           awaken(j);}
       }
     }
   }
   int kept=0,original=*nactive;
   for(int k=0;k<original;k++){
     const int i=active[k];evolve(i,*clock,drive[i]+gap_current[i]);
     const bool is_graded=graded && graded_flag[i];
     if(!is_graded && refractory[i]==0 && v[i]>-45.f){queue[future*n+queue_count[future]++]=i;counts[i]++;}
     // The excitation bound is unchanged for uncoupled cells: depression only
     // lowers delivered weight and adaptation only lowers voltage. Coupled
     // cells never sleep; their current changes every tick.
     // g2 is inhibitory only (negative), so it never raises the excitation bound.
     const bool can_fire=is_graded || v[i]>-45.f || drive[i]>7.f || drive[i]+g[i]>7.f || gap_current[i]!=0.f || (conductance && g2[i]!=0.f);
     if(can_fire)active[kept++]=i;else flags[i]=0;
   }
   *nactive=kept;
   for(int q=0;q<queue_count[slot];q++){
     const int i=queue[slot*n+q];
     const float x=recovered(i,*clock);
     for(int64_t e=ptr[i];e<ptr[i+1];e++){
       const int j=post[e];evolve(j,*clock,drive[j]+gap_current[j]);
       if(refractory[j]==0){
         const float wx=(presyn && presyn_edge[e])?weight[e]*x*ln_trace[2]:weight[e]*x;
         if(slow && slow_flag[e]){g[j]+=wx*(1.f-slow_fraction);g2[j]+=wx*slow_fraction;}
         else g[j]+=wx;
         awaken(j);}
     }
     resource[i]=x*depress_factor;
   }
   queue_count[slot]=0;
   for(int q=0;q<queue_count[future];q++){
     const int i=queue[future*n+q];v[i]=-52.f;g[i]=0.f;if(slow)g2[i]=0.f;refractory[i]=rfc;
     if(presyn && ln_cell[i])ln_trace[0]+=1000.f/(ln_count*tau_decay);
     if(adapting)adapt[i]+=adapt_b_cell?adapt_b_cell[i]:adapt_b;
   }
 }
 for(int i=0;i<n;i++)evolve(i,*clock-1,drive[i]+gap_current[i]);
}
