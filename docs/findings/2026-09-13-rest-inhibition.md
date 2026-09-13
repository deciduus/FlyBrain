# Rest holds; resting inhibition blocks the odor response by a factor of seven

September 13, 2026. Three declared runs on the resting configuration (spontaneous
ORN drive 5 to 10 Hz, modulator wires silent, spikelet kicks removed,
adaptation only in measured classes). No learning rule, body, encoder or
observer participated.

| Run | Change | Rest: PN / KC / LN / MBON Hz | Odor: KC responders | MBON11 L |
| --- | --- | --- | ---: | ---: |
| [rest](../../outputs/olfactory-route/20260913T232359471734Z-3f03215a/run.json) | spontaneous ORN drive | 3.0 / 0.0 / 9.9 / 1.9 | 0 to 5 | 0 |
| [rest + floor](../../outputs/olfactory-route/20260913T233007089747Z-9ea66dd9/run.json) | inhibitory reversal floor -57.25 | 3.5 / 0.0 / 15.7 / 1.5 | 0 | 0 |
| [rest + conductance](../../outputs/olfactory-route/20260913T233622511762Z-311b503e/run.json) | slow inhibition as a conductance with that reversal | 3.0 / 0.0 / 16.1 / 1.9 | 0 | 0 |

Measured targets (docs/research/2026-09-13-whole-brain-targets.md): PN 3 to
5 Hz, KC about 0, LN 5 to 10 Hz, MBON-gamma1pedc 5 to 10 Hz. The resting
state is stable in every run, without runaway or collapse, and PN and KC
rest match; LN rest overshoots the target by half once the floor or
conductance is in place.

## Why the odor does nothing

Driven glomerulus DM5 under the conductance run, per 100 ms: ORN input
raises the projection neurons' fast synaptic variable to about 90 units,
which alone would drive them far above threshold (7 units). The slow
inhibitory variable accumulated from 420 local neurons idling at 16 Hz
holds at 220 to 350 units, an inhibitory conductance 40 to 65 times leak
with reversal 5.25 below rest. Escape needs about 620 units of excitation;
the odor supplies 90. The projection neurons sit 3 mV below rest through
the entire odor and never fire.

Both sides of this balance are an order of magnitude above threshold: the
proxy's per-contact gain, validated at ORN-to-PN, makes odor excitation
about 13 times threshold, and the same gain applied to GABAergic contacts
with the measured 54 percent slow share and 400 ms time constant makes
resting inhibition larger still. In the fly, resting local neuron activity
does not silence odor responses, which points at the placement and form of
the slow inhibition rather than its existence: the dominant slow GABA-B
action in the antennal lobe is presynaptic, on ORN terminals, where it scales
release divisively and saturates (Olsen and Wilson 2008; Root et al. 2008),
not a somatic conductance on the projection neuron. That is the next
measured structure to source and declare. The three runs are kept as
comparators; no parameter is changed here.
