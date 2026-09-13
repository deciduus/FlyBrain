# Runtime probe provenance

The simulation scaffold and controller loop follow FlyGym 2.1's official
[turning controller tutorial](https://neuromechfly.org/tutorials/4d_turning_controller/).
The probe and local HTTP runtime are original integration code; no upstream source
files were copied into this project.

Runtime package: `flygym==2.1.0`, Apache-2.0. Its installed
`flygym_demo.complex_terrain` package supplies the `HybridTurningController`,
preprogrammed steps, fly construction helper, and action adapter used here. The
packaged `single_steps_untethered.pkl` contains stepping trajectories extracted by
the FlyGym project from recorded behavior. Before distributing those trajectories
outside the local experiment, review the exact upstream asset provenance and
notices as part of the dependency audit.

Physics package: `mujoco==3.9.0`, Apache-2.0. The PNG and browser JPEGs are direct
offscreen renders of the compiled NeuroMechFly MuJoCo model. They are simulation
output rather than copied presentation assets.

The controller is a procedural coupled-oscillator/hybrid locomotion baseline. No
connectome is loaded, and neither the images nor motion demonstrate learning.
