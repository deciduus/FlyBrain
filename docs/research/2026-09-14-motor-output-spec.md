# Motor-output interface specification

September 14, 2026. Declared before any run. Step 1 of the walking plan
(`docs/research/2026-09-14-walking-plan.md`). The mirror of the body-afferent
spec (`docs/research/2026-09-13-body-afferents-spec.md`): afferents map body
state onto sensory neurons as an input current; this maps motor-neuron firing
onto the body's leg joints as an output. Module: `flybrain/motor_output.py`.

## Question

Which annotated leg motor neurons can drive a FlyGym leg actuator under a rule
that uses only annotation fields and the muscle's named function, and which must
stay unmapped until a justified body signal exists?

## What the connectome exposes

From `annotations.feather` restricted to the graph ids: 708 VNC motor neurons,
of which 500 sit in the three leg neuromeres T1, T2, T3 (front, middle, hind
segments). All 500 have a `somaSide` (L or R) and a leg `subclass` (fl front,
ml middle, hl hind). Their `type` names the muscle by function. The remaining
208 motor neurons are abdominal, or wing/haltere/neck muscles (subclass wm 67,
nm 24, hm 16), which have no joint on the current body.

## What the body exposes

FlyGym `make_locomotion_fly` (FlyGym 2.x on MuJoCo, `.runtime/flygym`): 42
POSITION actuators, 7 per leg for legs lf lm lh rf rm rh:

- `c_thorax-<leg>_coxa-yaw`, `-pitch`, `-roll` (thorax-coxa, 3)
- `<leg>_coxa-<leg>_trochanterfemur-pitch`, `-roll` (coxa-trochanterfemur, 2)
- `<leg>_trochanterfemur-<leg>_tibia-pitch` (femur-tibia, 1)
- `<leg>_tibia-<leg>_tarsus1-pitch` (tibia-tarsus, 1)

## Mapping rule (annotation-only)

A leg motor neuron is mapped when its `type` is a function-named muscle in the
table below, its `subclass` is a leg, and its `somaSide` is L or R. The leg is
`somaSide` + (`subclass` fl/ml/hl to f/m/h). The muscle name gives the joint DOF
and a sign: a flexor, depressor, adductor, retractor or posterior rotator
decreases the joint angle (-1); its antagonist increases it (+1). A joint is
driven by the sign-weighted net of its motor neurons' firing rates.

| muscle `type` | joint DOF | sign |
|---|---|---|
| Ti flexor / Acc. ti flexor / ltm1-tibia MN | femur-tibia pitch | -1 |
| Ti extensor MN | femur-tibia pitch | +1 |
| Tr flexor / Acc. tr flexor MN | coxa-trochanterfemur pitch | -1 |
| Tr extensor MN | coxa-trochanterfemur pitch | +1 |
| Fe reductor / ltm2-femur MN | coxa-trochanterfemur roll | -1 |
| Ta depressor MN | tibia-tarsus pitch | -1 |
| Ta levator MN | tibia-tarsus pitch | +1 |
| Sternal anterior rotator / Tergopleural promotor MN | thorax-coxa yaw | +1 |
| Sternal posterior rotator MN | thorax-coxa yaw | -1 |
| Pleural remotor/abductor MN | thorax-coxa roll | +1 |
| Sternal adductor MN | thorax-coxa roll | -1 |
| Sternotrochanter MN | thorax-coxa pitch | -1 |
| Tergotr. MN | thorax-coxa pitch | +1 |

## Coverage (measured)

307 of the 500 leg motor neurons map by function name, across all six legs, to
38 of the 42 leg actuators. Verified: every actuator name the module emits
exists in the body's actuator list. The 193 unmapped leg motor neurons are
generically named (MNxx##) or name a muscle not yet placed on a DOF; they are
recorded, never guessed. Four actuators have no function-named motor neuron and
stay undriven for now.

## Boundaries

- This maps identity only. The gain from motor-neuron firing rate to joint
  activation, and the antagonist balance, are a calibration the body-loop
  driver must set and measure, not asserted here.
- A single joint has one position actuator; real legs have antagonist muscle
  pairs. The sign-weighted net is the declared stand-in.
- Wing, haltere, neck and abdominal motor neurons are unmapped: no matching
  joint on this body.

## Next

Step 2 of the walking plan: drive one leg's actuators from its mapped motor
neurons (the rest procedural), and measure whether the leg moves within joint
range with physically possible contact timing. A null result is recorded.
