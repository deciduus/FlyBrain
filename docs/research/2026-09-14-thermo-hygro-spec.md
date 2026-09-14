# Declared interface: a thermosensory and hygrosensory door for the arena

September 14, 2026. Written before any code in `flybrain/thermo_hygro.py` ran.
This declares how arena temperature and humidity become current on the
thermosensory and hygrosensory neurons of the retained 166,700-neuron MaleCNS
graph. It is the thermo/hygro counterpart of the
[olfactory door](../../flybrain/odor_world.py): world geometry and body pose in,
a per-neuron current vector out, nothing else. No learning rule, decoder,
reward, action or cue label takes part. No full-brain run is scheduled here; the
module is exercised by `scripts/validate_thermo_hygro.py` over the real graph
and by the synthetic sample inside it. Every DOI below was verified through
PubMed before it was written here.

## 1. Cell populations, from the connectome's own annotations

Grouping is by the annotation `class` joined to the graph ids on `bodyId`
(`.runtime/brain/data/annotations.feather` over
`.runtime/brain/source/outputs/doom/malecns_v1/graph.npz`). The retained graph
annotates **25 `thermosensory` cells** and **66 `hygrosensory` cells**, all
entering on the antennal nerve (`entryNerve == AN`), superclass `cb_sensory`.
Types (`type` column):

| Class | Type | Cells | rootSide L / R / unknown |
| --- | --- | ---: | --- |
| thermosensory | `TRN_VP2` | 7 | 4 / 3 / 0 |
| thermosensory | `TRN_VP3a` | 6 | 3 / 3 / 0 |
| thermosensory | `TRN_VP3b` | 1 | 0 / 1 / 0 |
| thermosensory | `TRN_VP1m` | 11 | 5 / 6 / 0 |
| hygrosensory | `HRN_VP4` | 28 | 13 / 14 / 1 |
| hygrosensory | `HRN_VP1d` | 18 | 10 / 8 / 0 |
| hygrosensory | `HRN_VP5` | 12 | 4 / 8 / 0 |
| hygrosensory | `HRN_VP1l` | 8 | 2 / 6 / 0 |

`subclass` and `somaSide` are unset for all 91 cells, so the split uses `type`
(the VP antennal-lobe glomerulus) and `rootSide` for laterality.

## 2. Measured valence: the hot/cold and moist/dry split

Adult *Drosophila* thermo- and hygrosensory neurons sit on the third antennal
segment (arista and sacculus) and project to ventroposterior (VP) glomeruli of
the antennal lobe (Sayeed and Benzer 1996, doi:10.1073/pnas.93.12.6079, first
localised these senses to the antenna). Each VP glomerulus has a measured or
proposed valence; the definitive map is Marin et al. 2020
(doi:10.1016/j.cub.2020.06.028, Figure 1P and Results), which reconstructed
every VP sensory neuron and projection neuron:

- **Hot** — aristal **heating-responsive** neurons expressing the gustatory
  receptor Gr28b.d project to **VP2**. Hot- and cold-sensing antennal cells form
  a labeled line onto distinct adjacent glomeruli (Gallio et al. 2011,
  doi:10.1016/j.cell.2011.01.028; hot/cold projection neurons imaged in Frank et
  al. 2015, doi:10.1038/nature14284).
- **Cold** — aristal **cooling-responsive** neurons expressing the ionotropic
  receptor Ir21a project to **VP3** (Gallio 2011; Frank 2015; Marin 2020). The
  graph splits VP3 into `TRN_VP3a` and `TRN_VP3b`; both are cold.
- **Dry** — saccular **dry-air-responsive** neurons expressing Ir40a (with
  Ir93a and Ir25a) project to **VP4** (Enjin et al. 2016,
  doi:10.1016/j.cub.2016.03.049, calcium imaging of Ir40a neurons responding to
  dry air; Knecht et al. 2016, doi:10.7554/eLife.17879, the Ir40a+Ir93a+Ir25a
  dry-cell combination; Marin 2020).
- **Moist** — saccular **humid-air-responsive** neurons expressing Ir68a project
  to **VP5** (Marin 2020, Figure 1P).

Declared assignment table (in `THERMO_VALENCE` / `HYGRO_VALENCE`):

| Type | Pole | Receptor | Basis |
| --- | --- | --- | --- |
| `TRN_VP2` | hot | Gr28b.d | measured, Gallio 2011 / Marin 2020 |
| `TRN_VP3a`, `TRN_VP3b` | cold | Ir21a | measured, Gallio 2011 / Frank 2015 / Marin 2020 |
| `HRN_VP4` | dry | Ir40a | measured, Enjin 2016 / Knecht 2016 / Marin 2020 |
| `HRN_VP5` | moist | Ir68a | measured, Marin 2020 |
| `HRN_VP1d` | dry (stand-in) | Ir40a | see below |
| `HRN_VP1l` | ambiguous (no drive) | Ir21a | see below |
| `TRN_VP1m` | ambiguous (no drive) | Ir68a | see below |

## 3. Declared stand-ins and honest gaps

Marin 2020 split the old "VP1" into three adjacent glomeruli (VP1d, VP1l, VP1m)
whose valences are proposed from receptor markers and are stated to be
"awaiting confirmation". This module does not assert an unconfirmed valence:

- **`HRN_VP1d` -> dry (stand-in).** Ir40a-positive, grouping with the
  definitively dry VP4 line; Marin 2020 designates it the original VP1 and reports
  weak/ambiguous responses to cooling, dry air or ammonia (possible evaporative
  cooling). It is assigned **dry** as a declared stand-in and flagged in the
  output record; treat its 18 cells as provisional.
- **`HRN_VP1l` -> ambiguous, no directional drive.** The connectome classes it
  hygrosensory, but Marin 2020 finds Ir21a expression and proposes putative
  *cooling* (a thermal, not a humidity, valence). The conflict is unresolved, so
  its 8 cells are counted but receive **zero** current.
- **`TRN_VP1m` -> ambiguous, no directional drive.** The connectome classes it
  thermosensory, but Marin 2020 finds Ir68a expression and proposes putative
  *humidity*. Its 11 cells are counted but receive **zero** current.

So 14 of 25 thermosensory cells (hot 7 + cold 7) and 40 of 66 hygrosensory cells
(dry VP4 28 + moist VP5 12) carry measured valence; VP1d adds 18 dry cells as a
stand-in; 19 cells (VP1l 8 + VP1m 11) are carried undriven pending confirmation.
Broadly-tuned cells that respond to both heating and cooling (Frank 2015) are
not modelled at this first-order layer. Palp/aristal-vs-saccular sub-origin,
adaptation kinetics and the sacculus chamber I/II assignment are not modelled.

## 4. Arena sources and the field model

A source is a position in arena millimetres, a modality (`temperature` or
`humidity`), a signed amplitude A, a diffusivity D and a source radius r0. The
field is the steady point-source Laplace solution, identical in form to the
odor plume:

    value(r) = ambient + A / (4 pi D max(r, r0)).

Steady heat conduction and steady vapour diffusion obey the same Laplace
equation as the continuous odor point source (Crank, *The Mathematics of
Diffusion*, 2nd ed., 1975, ch. 3; textbook), so the same arena machinery works.
A is **signed**: a warm or moist spot has A > 0 and raises the local value near
it; a cool or dry spot has A < 0 and lowers it. Fields of one modality superpose
by adding their offsets to one ambient far-field value. There is no wind,
turbulence, boundary reflection or time dependence; the units of temperature (C)
and humidity are the arena's own declared units, and A, D, ambient and the set
points are declared per run, not fitted. This is a monotonic gradient chosen for
having one physical constant per source, mirroring `odor_world`.

## 5. Transduction: deviation to drive current

Two declared steps, the second reused verbatim from the olfactory door.

**Deviation to rectified signal.** With a preferred value P (the fly's comfort
set point), each pole is driven only on its aversive side:

    hot:   s = max(value - P, 0)      cold: s = max(P - value, 0)
    moist: s = max(value - P, 0)      dry:  s = max(P - value, 0)

i.e. hot cells fire when it is warmer than preferred, cold when cooler; moist
when more humid than preferred, dry when drier. This is the rule stated in the
task and matches the labeled-line logic of Gallio 2011 (dedicated hot and cold
lines) and the dry/moist opponency of Enjin 2016 / Knecht 2016. The preferred
temperature is ~25 C and humidity preference is intermediate (Sayeed and Benzer
1996, doi:10.1073/pnas.93.12.6079); exact set points are declared per run
(`DEFAULT_PREFERRED = 25 C, 70` as placeholders).

**Signal to rate to current.** `rate(s) = RATE_MAX * s / (s + K)`, a saturating
first-order curve (Hill exponent 1), where K is the half-maximal **deviation**
(in C for temperature, in the humidity unit for humidity) — the declared gain of
this door, one value per modality. Rate to current is the exact inverse of the
Shiu et al. 2024 leaky integrate-and-fire proxy (doi:10.1038/s41586-024-07763-9)
already used by every olfactory probe, imported unchanged from `odor_world`:
`x = (1000/rate - 2.2)/20`, `I = 7 e^x/(e^x - 1)`, `RATE_MAX = 200 Hz`, with a
linear map below the 10 Hz floor so zero deviation gives zero current. The two
doors are therefore dimensionally identical downstream.

## 6. Bilateral sampling and output contract

Thermo- and hygrosensory sensilla sit on the third antennal segment, so the door
reuses `odor_world.antenna_positions`: the body pose supplies the left and right
funiculus world positions (FlyGym bodies `l_funiculus` / `r_funiculus`,
Wang-Chen et al. 2024, doi:10.1038/s41592-024-02497-y). `rootSide` L cells of a
type receive the left value, R cells the right, and unknown-side cells the mean
(declared; 1 cell, in `HRN_VP4`). Output is a C-contiguous float32 vector over
all graph neurons, zero except on driven cells, accepted unchanged by
`flybrain.conditioning.step_with_current`. Each call returns a record with the
model name, per-source distances and offsets, per-group local values,
deviations, rates, currents, cell counts, the ambiguous/stand-in flags and the
declared limits.

## Verified sources

- Gallio, Ofstad, Macpherson, Wang, Zuker 2011, *Cell* 144:614-624, doi:10.1016/j.cell.2011.01.028 (hot/cold antennal receptors, labeled line, thermotopic map).
- Frank, Jouandet, Kearney, Macpherson, Gallio 2015, *Nature* 519:358-361, doi:10.1038/nature14284 (hot/cold projection neurons; broadly tuned cells).
- Enjin, Zaharieva, Frank, Mansourian, Suh, Gallio, Stensmyr 2016, *Current Biology* 26:1352-1358, doi:10.1016/j.cub.2016.03.049 (Ir40a saccular dry-air neurons; humidity preference).
- Knecht, Silbering, Ni, Klein, Budelli, Bell, Abuin, Ferrer, Samuel, Benton, Garrity 2016, *eLife* 5:e17879, doi:10.7554/eLife.17879 (Ir40a+Ir93a+Ir25a dry cells; Ir93a/Ir25a shared with thermosensation).
- Marin, Buld, Theiss, ... Garrity, Jefferis 2020, *Current Biology* 30:3167-3182, doi:10.1016/j.cub.2020.06.028 (VP-glomerulus valence map: VP2 heating, VP3 cooling, VP4 dry, VP5 humid; VP1d/VP1l/VP1m proposed).
- Sayeed, Benzer 1996, *PNAS* 93:6079-6084, doi:10.1073/pnas.93.12.6079 (behavioural temperature and humidity preference; antennal localisation).
- Shiu et al. 2024, *Nature*, doi:10.1038/s41586-024-07763-9 (leaky IF rate/current proxy, reused).

## Not done here

No confirmed valence for VP1d/VP1l/VP1m, no broadly-tuned line, no adaptation or
onset transient, no sacculus chamber split, no wind or time-dependent field, no
calibration against downstream VP projection-neuron responses, no full-graph
run. Each is a separate declared step.
