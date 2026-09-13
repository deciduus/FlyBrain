# First experiment: a body we can measure

Decision date: September 12, 2026. Runtime results belong in the probe output and README; this document records the intended experiment.

## Question

Can we run one articulated fly locally, change its locomotion input, and observe a repeatable physical response through the browser?

This establishes the environment in which later brain models can be compared. The initial locomotion baseline uses a coupled-oscillator controller and measured/preprogrammed stepping patterns. It does not load a whole-brain connectome or train weights.

## Selected direction

Try FlyGym 2.1.0 and its native MuJoCo CPU backend. The official current release supports Python 3.12 and publishes Windows CI. The turning tutorial supplies a left/right descending-signal interface, a controller, and a physical model with 42 actuated leg degrees of freedom. Actual compatibility and throughput must be established locally.

The first viewer displays frames from MuJoCo's own renderer. This preserves the physical geometry and avoids building a second renderer before the simulation works. A separate Three.js frontend remains an option when independent cameras and synchronized multiplayer become useful.

The browser and the simulation communicate through a small local HTTP interface. The simulation owns its state and renderer on one thread. Pause and reset should produce acknowledged state changes. The frontend must distinguish a running simulation, a paused trial, initial loading, and a lost connection.

## Trial

1. Reset to a fixed initial pose and controller seed.
2. Run the forward signal for a fixed amount of simulated time.
3. Record displacement, elapsed wall time, and a real rendered frame.
4. Reset and run asymmetric left/right signals for the same simulated duration.
5. Confirm that the physical trajectories differ and that reset reproduces the baseline.
6. Verify that pause freezes simulation time and that stopping/restarting the viewer does not fabricate progress.

A passing result is controllable, finite physical motion and repeatable state. It is not evidence of intelligence, natural fly decision-making, or learning. Record a failure such as falling or numerical instability instead of replacing motion with animation.

## Next scientific branch

After this baseline, select one explicit connectome experiment. MaleCNS is the preferred candidate dataset for possible future commercial reuse. Start by choosing an input/output pathway and an appropriate negative control, then measure what the wiring contributes. Do not assume that activity from arbitrary neurons already means hunger, intent, or a motor command.

Potential comparisons include fixed wiring versus shuffled wiring, sensory stimulus versus no stimulus, and a connectome controller versus this locomotion baseline. These are experiment ideas, not claims that an integration already exists.

## Sources

- [FlyGym source and license](https://github.com/NeLy-EPFL/flygym)
- [Current installation guide](https://neuromechfly.org/installation/)
- [Hybrid turning controller tutorial](https://neuromechfly.org/tutorials/4d_turning_controller/)
- [MaleCNS data and licensing](https://male-cns.janelia.org/download/)
- [DOOMFLY model and experimental limitations](https://github.com/nftechie/doomfly)

## Hardware context

The local machine reports an AMD Ryzen AI Max+ 395, 32 logical CPUs, and approximately 47.65 GiB OS-visible RAM through Node's operating-system API. The user notes that this machine has adjustable shared/hybrid GPU memory. That RAM figure is a current operating-system view, not a GPU-memory limit or proof of a CPU bottleneck.

The possible future Ergod host has an approximately 8 GB VRAM budget. An eventual integration should leave CPU and GPU headroom for the existing agent service. This is a future deployment constraint, not a reason to add optimization or hosting work to the first experiment.

Track physics stepping, controller computation, graphics rendering, and any neural-model inference separately where practical. The first CPU physics path is a compatibility baseline; it does not exclude GPU rendering or a later accelerated simulator. GPU backend compatibility and actual resource consumption remain to be measured.
