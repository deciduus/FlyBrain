# Presynaptic inhibition, resting-tone cap and PN-to-eLN strength: rest too active, odor still invisible

September 13, 2026. Three declared runs on the resting configuration. No
learning rule, body, encoder or observer participated.

| Run | Change | Rest PN / KC / LN / MBON, Hz | Odor: PN Hz | KC responders (shared / union) | MBON11 L |
| --- | --- | --- | ---: | --- | ---: |
| [rest + conductance](../../outputs/olfactory-route/20260913T233622511762Z-311b503e/run.json) | (comparator) | 3.0 / 0.0 / 16 / 1.9 | 2 | 0 | 0 |
| [presyn + cap](../../outputs/olfactory-route/20260913T235120875818Z-2fc37dfa/run.json) | slow conductance capped at G 0.44 (Nagel 2015 resting tone); divisive presynaptic factor on ORN terminals (Olsen 2008, Nagel 2015, Olsen 2010) | 33 / 1.0 / 82 / 7.7 | 32 | 177 to 213 (132 / 352) | 0 |
| [+ PN-to-eLN 0.55](../../outputs/olfactory-route/20260913T235859213258Z-abf19fb9/run.json) | PN-to-eLN edges at the measured 0.6 mV per 100 ms burst (Huang 2010) | 24 / 0.5 / 44 / 4.8 | 17 to 26 | 203 to 274 (115 / 484) | 0 |

Targets: PN 3 to 5 Hz, KC about 0, LN 2 to 10 Hz, MBON 5 to 10 Hz; odor
should raise the driven glomerulus's PNs to 50 to 200 Hz.

## What this shows

- Capping the postsynaptic slow inhibition at its measured resting effect
  removes the shunt that blocked odors, but the lobe then drives itself at
  rest: PNs 33 Hz, local neurons 82 Hz. Resting drive onto eLNs was 736,000
  units per 200 ms from PNs and onto iLNs 1.1 million from eLNs; ORN input
  was a tenth of either.
- Setting PN-to-eLN to the measured strength (about 8 times weaker than the
  graph) lowers rest to PN 24 Hz, LN 44 Hz, still 5 to 8 times the targets,
  and the odor still does not change PN rates: the lobe's own loop, now
  PN-to-PN (380,000 units per 200 ms at rest) and eLN-to-iLN (1.1 million),
  sets the rate, not the sensors.
- The Kenyon cells that fire during an odor are mostly the same cells that
  fire at rest (115 of 484 shared, KC rest 0.5 Hz), so this is not an odor
  code.

## Interpretation

A pattern is now clear across the day's antennal-lobe corrections. Every
within-lobe class pair the paired recordings have measured (ORN-to-PN,
eLN-to-PN, eLN-to-eLN, PN-to-eLN) came out either right (ORN-to-PN) or
several times too strong in the graph-derived proxy, because the source's
single per-contact gain treats all contacts alike while these local
synapses are weak, partly electrical, or modulatory. The remaining resting
drivers, PN-to-PN and eLN-to-iLN, have not been measured here, and the
current evidence cannot say whether they are overestimated in the same way.
The systematic next step is an audit table of every antennal-lobe class
pair: graph contact count and unitary size in the proxy against any paired
recording in the literature, so that each remaining edge class is either
matched to a measurement or explicitly left at the source gain. No
parameter is changed by this finding; the calibrated comparator for
conditioning remains `benchmarks/olfactory-route-measured-slow.json` with
the modulator-zero variant.
