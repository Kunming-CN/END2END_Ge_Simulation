# Unified event viewer and ring-contact 10K delivery

Both ring campaigns and their four-detector viewer were published on 2026-10-03.

## Fixed scope

- Merge the maintained `viewers/ge-positive.html` and
  `viewers/geant4-assembly.html` into one **GeSignal event viewer**, canonical path `viewers/events.html`, with one detector/event/pulse-group
  selection and display controls for assembly context and Ge-positive overlays.
- Reuse the completed AK02 and SAP22 10K data. Add GeRC02 and KMRC01, each with
  **10,000 initial Cs137 decays**, including zero-Ge events. The final current
  presentation covers four detectors and 40,000 initial decays across campaigns;
  this does not mean 40,000 detector pulses or a simultaneous acquisition.
- The owner corrected the Li target: **GeRC02 changes from 280 deg C / 30 min
  to 280 deg C / 50 min** in a separately identified campaign variant.
  KMRC01 retains the current `KMRC01_candidate` model, including its candidate
  qualification. The original GeRC02 30-minute snapshot stays unchanged.
- Keep the current nominal Cs137 source, outer cryostat and synthetic electronics.
  Record and check the ring-detector mounting and coordinate transform explicitly.
  This remains an engineering scenario, not an experimentally surveyed replica.

## Verified starting point

GeRC02 has a PtypePNjunction Li profile at 553.15 K / 30minute, bulk impurity
-1.05e10 cm^-3, 78 K model temperature, ring/readout contact 1 at 0 V and Li contact 2
at +240 V. KMRC01_candidate has constant +2.54e10 cm^-3 impurity, 78 K model
temperature, ADL drift, contact 1 at 0 V and outside contact 2 at -370 V; it has no
Li annealing input. Do not apply GeRC02's Li model to KMRC01.

Both ring models currently have geometry viewing support but
`lbnl_execution_implemented=false` in `scenarios/detector-capabilities.json`.
Existing producer, native consumer, campaign verifier and display contracts
contain AK02/SAP22-specific restrictions. Adding dropdown options alone does
not make the ring models executable.

The two requested live links successfully load AK02/event 213/group 0 and
SAP22/event 5930. They identify different primaries. The all-event reader retains
10,000/model; the Ge-positive overlay contains 121 AK02 and 115 SAP22 primaries.
The old response campaign records one native failed group per model. Retain its
exact data, failure accounting, hashes and historical identity.

## Pilot and production results

Both 500-decay pilots completed transport, native response and readout.
transport/native/readout stages. GeRC02 Li50min passed with21 groups/19 accepted;
KMRC01_candidate has3 complete negative-charge groups, all rejected by the frozen
positive-peak electronics. The owner has authorized a KM-only fixed linear -1
electronics input wiring plus independent negative injection calibration. KM is
not promoted solely from the original positive-peak result. Its saved-only
fixed-wiring derivative now passes: all 500 primaries, 497 zeros and 3 accepted
groups; 220 raw signed samples and the original three rejects remain preserved.
Production ran from 2026-10-02T21:53:56Z to 21:59:25Z with 10,000 initial decays,
9,769 zeros,
231 groups,230 accepted,0 native failures and1 electronics reject. Original
positive-peak electronics retains0 accepted/231 rejects. Native159.058s,
field22.554s, derivative10.363s, negative injection0.325s, remage6.289s;
supervisor328.431s is separate. Both workers exited and terminal checks pass.

GeRC02's guarded 10K launched2026-10-02T17:28:41Z and finished18:05:09Z:
10,000 primaries, 9,703 zeros, 297 groups, 231 accepted, 4 native failures and
62 electronics rejects. The terminal and all44 source pins were independently
verified after the application update. This is processing completion, not Li CCE
validation. Keep original science/source bindings; finish the equal four-detector
saved public presentation using completed data only.
Do not run a second native worker. A saved-only readout correction does not
require repeating the completed KM radiation, field or native500 stages.

Production MUST use `tools/ring_production.py start --directory
.local/ring-cs137-v1 --model GeRC02`. The separately accepted KM case will use
its additive fixed-polarity entry after saved-pilot admission. This
maintained entry itself checks and launches the real500-derived10K. It rejects
known test-only receipts/non-HDF5 placeholders, binds model-specific VERIFIED and
four actual execution stages to the frozen sources/commands and recorded
supervisor exit. The frozen `ring_run.py --phase production` option is internal,
not the maintained production entry. Verify actual workers and any owned lock
before launch; a failed combined supervisor does not invalidate Ge's separately
verified completed stages. No original campaign source/configuration is rewritten.

| Milestone | Work | Completion evidence |
|---|---|---|
| M13a: one maintained viewer | Build one canonical page using the existing canvas/data readers. One selection controls assembly, STEP/deposit layers, Ge-positive overlay, classification and exact-row details. Preserve both old deep links through compatible entry pages, their default display modes and requested identities, including legacy assembly group return-context. | AK02/213/group 0 and SAP22/5930 resolve exactly; event 0, zero-Ge, missing groups, category misses, strict duplicate/unknown-parameter rejection, late async results and Back/Forward behave explicitly. Unavailable selection retains its requested identity without silently selecting another event. Radiation-only/zero/native-failure/no-charge cases remain valid geometry-viewing states. Existing raw bundles unchanged. Desktop/mobile, keyboard and offline-localhost checks pass. Publish and verify live. |
| M13b: model and mounting contracts | Define a GeRC02 Li50min variant binding original bytes plus the exact annealing-time delta and effective model hash. KMRC01 remains unchanged. Prepare checked ring placements/contours/electrodes/units/source geometry and versioned campaign inputs. | Independent checks confirm unchanged geometry, bulk impurity, bias, contacts and all non-time model settings. Native overlap/membership and transform checks pass. New effective-model field/cache bindings prevent reuse of 30min fields as 50min. No unrecorded fitting or layer-thickness substitution. |
| M13c: bounded full-chain integration | Extend the existing transport -> SSD -> preamp -> analog shaper -> peak ADC -> Erec contracts for the two explicit ring cases. Keep one orchestration/output root, streaming truth and serial workers. | Small named runs retain every primary/row/group/time/identity; separate injection calibration passes; signed charge/current/voltage/ADC units and readout polarity are checked. Existing bounded/saved/mock original-model regressions pass without changing inputs or numerical gates; old 10K/1M campaigns are not rerun. Historical source-bound receipts remain verifiable. |
| M13d: 500-decay pilots | Run each new detector serially with 500 initial decays and frozen production settings. Measure potential solve, native response, electronics, orchestration, memory and storage separately. | Full census/energy/geometry/calibration/artifact checks and clean pilot promotion gates pass, including actual positive native integration. Preserve a zero-hit or failed pilot as such; do not retune seeds, invent pulses or loosen acceptance to pass. Report a concrete impediment before a large run if promotion is unavailable. |
| M13e: two 10K campaigns | Run GeRC02 Li50min then unchanged KMRC01_candidate, each 10,000 initial decays, using the matching accepted pilot. Record exact software, seeds, model/config hashes, resource limits and stage receipts. | Complete truth census and every eligible group accounted for; zeros, finite trajectory limits, native failures and electronics rejections remain distinct. Successful groups have the full electronics chain; unknown quantities stay null. Resume reuses only fully hash-verified terminal stages; incomplete transport/native output or uncertain child intent requires inspection, not automatic rerun. Existing v1 has no general native-group resume. |
| M13f: equal public coverage | Export only completed hash-checked results; extend the current results hub, unified viewer, spectrum comparison and per-detector response/data entries to all four cases. Consolidate navigation and common controls; keep campaign/variant differences visible. | A four-detector coverage matrix has no missing current equivalent; full-precision ledgers and downloads match sources, including all zeros/failures. Relevant site/contact/viewer/spectrum checks, desktop/mobile/offline checks, local validation and exact live validation pass. Local commits and GitHub agree. |

M13a needs no new physics and proceeds first. Adapter/configuration work must be
frozen before pilots. A verified 500 pilot with the identical effective inputs is
required before each 10K run. Timings will be estimated from these new pilots,
not copied from the much larger ICPC geometries or tool/review waiting time.

## Page coverage and preserved history

Current full ring bundle is complete and permanent at
`.local/ring-publication-v1/bundle` (manifest e9ff0c6c1272d258dcfdd109055b8642587caf3ad1cde5fed2cb3334a03503d6).
Its standalone files exceed GitHub hosting limits. M13f therefore makes a
lossless web derivative: gzip all200 event chunks, retaining original decoded
SHA/bytes, and deliver large redundant ledger files in their complete exact ZIPs.
Preserve full local science, every event/sample/value/flag/null and both original
KM rejections and fixed-wiring output. The final site must fit1GB and95MiB/file.
Initial full exports and stopped oversized staging remain evidence; no physics
is repeated to change serialization. WEB manifest773e9529ad19b5ff0c48113957248e15d0754429026d7f09d4774332632b6860
has225payload files/211149029bytes. It is installed through `build_site.py` in
local build677031855afa9c2b80643b0fc3d26b5fc703010979e352d487b7574fffd3aa48,
979165418payload bytes/100HTML pages/2888local links. Every generated stage byte,
all200decoded event chunks and every ZIP member remain exact. Original full
bundle and failed derivatives remain in `.local/ring-delivery-v1/`. The published
snapshot at commit `0709447d215f8394224ebf2455ba76dfe04f6410` totaled
979,504,351 bytes including the manifest.

The initial direct 10K inventory is nine HTML pages:

1. `viewers/ge-positive.html` and `viewers/geant4-assembly.html` (current readers).
2. `results/cs137-10k/index.html` (current result entry).
3. `spectra/cs137-10k.html` (current spectrum display).
4. `examples/cs137-10k/comparison.html` (saved original response comparison).
5. `examples/cs137-10k/AK02/response/summary.html` and the SAP22 equivalent.
6. `examples/cs137-10k-geometry/geometry.html` (original all-event display).
7. `examples/cs137-10k-hits/hit_event_view.html` (original positive-event display).

Current equivalents will cover all four models: event assembly/Ge-positive
layers, classification/evidence, truth and reconstructed spectra, individual
response traces/summary, counts/settings/provenance and exact downloads. Common
presentation is merged where useful; new ring response/data leaves still provide
the same functions as the two existing ICPC leaves. Check all inbound result and
detector-page links during implementation. The two historical signed display
bundles and old response bundle retain their bytes; current source adapters give
them clear archive links rather than falsely adding new results to old receipts.

Each model option binds a unique dataset/run/effective-model variant through the
checked manifest. Retain the simple model/event/group address contract; do not
add a competing dataset selector or silently mix campaigns. Show GeRC02's 50min
variant and KMRC01's candidate qualification in the visible model label/settings.
Response-page parity follows the existing first-four trace-example policy plus
complete truth/scalar/endpoint ledgers and downloads. Do not create fabricated
waveforms for zero-deposit or failed groups.

## Interpreting the results

Transport retains all Ge deposits. The semiconductor model applies charge loss
once, using the stated impurity and depletion assumptions. The stored model uses
78 K, the native run uses 77 K, and annealing uses 553.15 K. Annealing time alone
does not specify a dead-layer thickness.

KMRC01 uses signed native charge and independent injection calibration. Every
ledger includes all 10,000 initial identities, including primaries with no pulse.
The finite windows retain daughter timing. Native failures have a recorded error
and null charge/readout. Threshold decisions change the accepted count only.
Numerical parcel sampling cannot determine physical noise, Fano broadening,
energy resolution or calibrated Li charge-collection efficiency.
