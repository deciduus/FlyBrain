# Plan: walking driven by the brain's own motor neurons

September 14, 2026. Declared before any run, in the project's measured-first style. This is the path from "the body walks on a hand-coded gait the brain nudges" to "the leg motion is produced by the connectome's own motor neurons."

## What already exists (do not rebuild)

- A physical body: FlyGym 2.1.0 on MuJoCo 3.9.0 (`.runtime/flygym` venv), `make_locomotion_fly`, 67 joints (66 leg hinges, 11 per leg), flat ground, contact sensing. Body afferent interface spec: `docs/research/2026-09-13-body-afferents-spec.md`.
- A live brain-to-body loop with recorded evidence: `docs/findings/2026-09-13-live-neural-body.md`. The full 166,700-cell graph advanced the body through 8.5 s of simulated time, displacement about 39.5 mm, at about 0.34 simulated seconds per wall second.
- Sensory-in adapters: `flybrain/body_afferents.py` (leg mechanosensory), `flybrain/photoreceptor.py` (vision), `flybrain/odor_world.py` (olfaction).
- The connectome contains the leg-control machinery: three thoracic leg neuromeres (T1 5,074 cells, T2 5,074, T3 3,973), 708 VNC motor neurons, 1,314 descending command neurons, 6,370 VNC sensory neurons, 1,846 ascending neurons.

## The actual gap

In the live loop the brain outputs only two gait amplitudes; a procedural controller supplies the leg coordination. The 708 motor neurons do not move the body. That is the one predefined behavior left in the locomotion path.

Reachability is not the blocker. On the calibrated all-afferent lobe at rest (`outputs/long-rest/20260914T041604003065Z-d181c128`):

| population | n | rest mean | active >0.5 Hz | silent |
|---|---|---|---|---|
| descending neurons | 1314 | 3.0 Hz | 350 | 816 |
| VNC motor | 708 | 7.7 Hz | 349 | 299 |
| CB motor | 107 | 6.9 Hz | 42 | 51 |

Named steering/walking descending neurons are present and driven: DNa02 3.3 Hz, DNa01 2.4 Hz, MDN (backward walking) 0.9 Hz, DNp09 0.08 Hz. Descending neurons receive mostly from central-brain intrinsic cells (299k edges), so the brain-to-VNC command path is intact.

## Steps, each declared and measured, none predefining the gait

1. **Motor-output interface (mirror of the afferent spec).** Map each of the 708 VNC motor neurons to the FlyGym actuator it drives, using only annotation fields (`subclass`, `entryNerve` = ProLN/MesoLN/MetaLN for T1/T2/T3, target muscle where annotated) and cited leg-muscle anatomy. Motor-neuron firing rate over a bin becomes actuator activation. Leave unmapped any motor neuron without a justified muscle target; record it. Declared before any body run, like the afferent spec.

2. **Replace the procedural gait with motor-neuron drive, one segment first.** Drive one leg's actuators from its motor neurons while the other five stay procedural; measure whether the leg moves within joint ranges and whether contact timing is physically possible. A moving leg is not yet a gait; a null result is recorded.

3. **Close the proprioceptive loop.** Feed leg load and joint angle back through `body_afferents.py` to the VNC sensory neurons, so the motor neurons receive the consequences of their own output. This is the sense-act-sense circle for one leg before all six.

4. **Ground the leg-coordination circuit.** Real inter-leg timing comes from VNC intrinsic circuits (13,161 cells). Check whether these produce coordinated motor-neuron phase at rest and under a tonic descending command, before adding any hand-coded phase. If the VNC circuit does not coordinate on its own, that is a measured finding about the connectome or the proxy, not a license to hand-code the gait.

5. **Command walking from the brain.** Give a declared descending command (e.g. drive MDN for backward walking, a measured cell-behavior link) and measure whether the body walks in that mode. This tests the command path end to end without predefining the leg pattern.

## Calibration dependencies (shared with the olfactory work)

- The central-complex heading ring rests too hot (PEN 178 Hz, EPG 63 Hz, Delta7 44 Hz). Steering uses this ring; it needs the same measured-rest calibration the antennal lobe got before turning behavior is meaningful.
- The per-glomerulus ORN-to-PN scaling fix (`docs/research/2026-09-14-orn-pn-scaling.md`, in progress) is unrelated to legs but is the current gate on finishing clean conditioning.

## Honest status line

The fly has a working, learning olfactory brain and a physical body that walks. The walking is not yet produced by its own motor neurons; that is steps 1 to 5. None of the pieces are missing; the motor-output map and the VNC coordination check are the real unknowns.
