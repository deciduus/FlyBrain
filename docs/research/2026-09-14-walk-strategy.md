# Learn-to-walk: strategy synthesis from three critics

September 14, 2026. Three adversarial reviews (control pathway, learning algorithms, reward/sensing) of why the brain-driven fly does not walk, and what is worth running for. They converge on one diagnosis and one honest path.

## The diagnosis: three blockers, ranked

1. **The controller cannot express a gait (root blocker).** The map sets each joint to a held angle (`ctrl = neutral + gain*net`). Walking is a limit cycle, a repeating rhythm; a held offset can only pick a distorted posture. The reference walker instead drives a time-varying, leg-phased trajectory. And the connectome run as plain leaky-integrate-and-fire does not oscillate (tripods co-active, `2026-09-14-gait-frontier.md`). Collapsing flexor and extensor into one signed net also cancels the timing walking needs. No gain or sign tuning fixes this. Forward is not reachable through the current control.

2. **The search space is unlearnable (147k weights, tiny population).** Population evolution at pop 12 is 100 to 1000x too few for a 147,351-dim search; the perturbation size is 10 to 30x too large; no antithetic sampling. The single-fly plasticity additionally has a sign error: its eligibility is always non-negative, so it can never strengthen an inhibitory synapse (the majority). Verdict: stop optimizing raw synapses; learn a few meaningful knobs.

3. **The reward makes standing the winner.** World +x is genuinely forward, so backward-scoot is NOT a direction bug (refuted). The problem: the upright-gated forward reward plus a variance baseline makes "stand still, stay upright" a near-zero, low-variance optimum that beats any noisy gait attempt. The chemotaxis smell gradient is numerically dead: the left-right concentration difference is 0.1 to 1.3 percent, far below spiking noise, so it carries no steering signal.

## Reframe: the gait is innate, not learned

A real fruit fly does not learn to walk. It walks minutes after eclosion, because the ventral nerve cord's stepping circuit is innate, built by the genome, not acquired by trial. What a fly learns is *where* to walk: toward food, away from harm, faster or slower. So "learn to walk from scratch" was the wrong goal. The honest division:

- **The gait is machinery to complete, not a behavior to learn.** Give the connectome's own nerve-cord neurons their measured cell properties (post-inhibitory rebound, spike-frequency adaptation, reciprocal-inhibition timing) so its circuit steps the way a newborn fly's does. These are the cell's real properties (its ion channels), not a restriction on the search, not a chosen gait, and not a scaffold to remove -- permanent, like a real cell's channels. This does not scar: it adds real biology, it does not force a pattern.
- **Learning rides on top.** The goal-directed layer -- steer toward what you want -- is the genuine learning, and it is the layer real flies actually learn. A gait *template* that restricts the search (impose six leg phases) would be programming in disguise and would scar; it is dropped.

## The honest path (matches the owner's constraints)

Keep the brain controlling its legs; complete its innate gait machinery from measurement; let learning be the goal-directed layer on top; a reward template (what coordinated motion is) grades that learning without naming a gait. All three reviews support this shape:

- **Not a puppeteer oscillator.** The rhythm must come from the brain's own cells. The fix is to complete the nerve-cord cell physiology with the measured rhythm-generating properties real fly neurons have (post-inhibitory rebound, spike-frequency adaptation, reciprocal-inhibition timing), the same measured-mechanism approach that fixed the antennal lobe. These are few parameters, they keep the brain in control, and they make the connectome's own circuit able to oscillate.
- **Learn few knobs, not 147k weights.** The low-dimensional, honest knobs are those cell-dynamics parameters (plus a small readout), on which population evolution at pop 64 to 256, antithetic, sigma ~0.03 becomes tractable.
- **A reward template that defines a walk without naming one** (measurable, gait-agnostic, from the reference gait's real foot-falls): (a) legs must cycle (temporal variance of per-leg stance), (b) stay statically stable (>=3 tarsi down, centre of mass inside their support polygon), (c) phase consistency (low variance of pairwise leg phase differences: "repeat whatever coordination you found"). Plus forward projected onto the live heading, not fixed world-x.

## What to run for, in order

0. **Reachability diagnostic** (cheap, decisive): can any input through the control pathway produce forward + coordinated motion? Expected: no, under held-angle control, which confirms blocker 1. Also fix the controller to drive a moving target (rate to velocity, or separate flexor/extensor channels) so a rhythm can be expressed at all.
1. **Complete the VNC cell dynamics so the connectome's own circuit oscillates.** The measured mechanism (`docs/research/2026-09-14-leg-cpg-dynamics.md`): reciprocal inhibition between antagonist premotor pools is directly measured (Ruthe, Mantziaris and Buschges 2024; 5 of 6 leg motor pools patterned by phasic inhibition), and combined with the proxy's existing spike-frequency adaptation and slow GABA-B (the "escape" that flips a half-center) it suffices to oscillate. Post-inhibitory rebound is NOT measured for insect leg circuits, so it is only added if declared as assumed. Target rhythm: Drosophila per-leg stepping 5 to 12 Hz (period 80 to 200 ms), swing ~60 ms roughly constant, speed set by stance duration (DeAngelis 2019, Mendes 2013). Tune the reciprocal-inhibition decay (declared as fitted, not measured) to land in that band. A real central rhythm exists in isolated ganglia, but sensory feedback dominates inter-leg coordination in slow walkers, so expect proprioceptive feedback to be needed for correct timing. Highest leverage; the innate gait machinery, not learned.
2. **Reward template** from the reference gait's foot-fall structure (cycling + support-polygon stability + phase consistency), forward projected onto the live heading. This grades goal-directed learning without naming a gait.
3. **Goal-directed learning on top** (the real learning layer): reward the fly for walking toward what it wants. Small, low-dimensional (steer/speed via the descending command and its modulation), so evolution at pop 64+ / antithetic / sigma 0.03, or reward-modulated plasticity with the sign fix, is tractable. Not raw 147k weights.
4. **Fix the senses** for goal-directed walking: a usable smell gradient (biological antenna separation ~0.3-0.4 mm, steeper falloff, drive ORNs by the left-minus-right difference); later a moving-landmark "follow another fly" reward (cheap via the existing ray-cylinder landmark path; true image vision is a large build).

## Drop / keep

- Drop: raw-147k-weight plasticity (sign bug + dimensionality), the current chemotaxis gradient (numerically dead), any puppeteer oscillator.
- Keep/build: measured VNC rhythm dynamics (brain makes its own rhythm), the coordination reward template, fixed low-dimensional evolution, the scaffold-and-remove retention test.
