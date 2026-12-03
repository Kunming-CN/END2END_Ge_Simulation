# GeSignal current handoff

## Current objective and ownership

The owner requested a one-time review of progress and the future development
plan, specifically to avoid narrow research loops and defensive development.
That review is complete. The active delivery order is
[tools/NEXT_DEVELOPMENT_PLAN.md](tools/NEXT_DEVELOPMENT_PLAN.md); the review is
not a recurring task or another approval gate.

Start the new chat in this same project with **M1: connect the accepted corrected
34-channel ADC interaction fitter to the student's own candidate run and existing
Control result view**. Then deliver supported multi-candidate directional results.
The saved ordinal124 importance-weight analysis belongs to the quantitative
source-inference accuracy track; it is not a prerequisite for M1/M2.

The existing candidate analyze/range routes and image tools already work within
their documented scope. Reuse them. The missing connection is the latest measured
candidate fitting/native refinement and position-interface result in the normal
student route. Reuse tools/gegi_candidate_blind_fit.py,
tools/gegi_native_local_fit.py, tools/gegi_candidate_control.py,
tools/gegi_saved_control.py and the existing local UI. Do not substitute the
static tools/gegi_reconstruction_display.py exhibit for a runtime feature.

The first acceptance uses the existing supported corrected trigger4 and a
distinct original candidate ID, preserving unsupported/ambiguous outcomes where
appropriate. It must not hard-code trigger4 or launch a full-archive refit. Reopen
the saved result in the actual desktop browser, verify its original IDs, units,
34 channels and compatible calibration, then publish the usable runtime change.
The plan gives the full implementation and acceptance sequence.

PR9–37 are merged; the pre-review synchronized main is
8bf3b17be444abc56fe140b80bdaf1c7d501e734. The planning update's publication is
recorded in `.local/gegi-reconstruction-v1/development-plan-dec03/delivery.json`.
Inspect actual Git state and `.local/autonomy/state.json` before continuing.
No scientific worker was running when this handoff was prepared. All previous
source-distance sessions have exited; no new tail-proposal samples were launched.
The old chat releases only its own lock before the new chat starts.

The existing `gegi` development reminder is moved to the new chat at a twenty-minute
cadence; do not create a second active supervisor timer. Completed changes are
committed, pushed and merged automatically after relevant checks and diff review,
including exact-head administrator merge when needed, without changing protection.
Use the recorded model assignments, no silent substitutions and no resets.

## What is already usable, and what remains research

| Area | Retained state |
|---|---|
| Student route | Windows/macOS launchers, prerequisite checks, setup/package guide, configurable runs, stop/resume, data/waveform browsing and run recycling exist. Preserve these while changing the reconstruction path. |
| Acquisition/readout | Joint chronological sources, delayed daughters, all34 signed electrode channels, shared electronics, candidate storage and resume are implemented. |
| Corrected interaction reconstruction | Corrected normal-entry100 acceptance, saved trigger4 blind/native fits and eight fresh physical positions/28 ADC controls are complete. Compatible fits reach28/28; same40-site RMS improves0.159591→0.125035 mm. Covariance coverage is not calibrated and optimizer stopping status remains separate. |
| Existing maps | The old five-second analysis retains8,232 distinct mapped IDs including processed shared-strip candidates. Reuse its supported routes; it is not validation of the corrected numerical/calibration generation. |
| Quantitative source inference | Point/profile and full conditional-ADC research tools run. Finite source distance and reliable multi-candidate source uncertainty remain unestablished. Supported directional analysis can be delivered independently. |

The published student runtime is `student-runtime-ede1bef4b601` (December2),
built from ede1bef4b601fa7752361b24271581718aa898c0. Its release record includes
the primary-clock correction,264 source files, exact-byte/dependency verification,
desktop Control with11 prerequisites ready and enabled Start controls. This
one-time review checked the release metadata; it did not repeat those tests or
claim a fresh macOS installation. Later source-inference research is not all
part of that student package, which is why M1 includes runtime publication.

The original five-second joint acquisition remains untouched: 1,109,875 new
parents, 867,305 initial daughters, 14,909 candidates, 1,971 native-unavailable
groups and4.03436758 s qualified history. Keep its original native/calibration
pair. The corrected100-parent acceptance has92 zero and8 nonzero parents; its
unavailable event88 and all original inputs remain. Trigger4 maps to parent79,
with both physical photon-order alternatives retained in reconstruction.

## Latest source-distance evidence — complete, do not rerun

Evidence directory: `.local/gegi-reconstruction-v1/source-distance-dec02/`.
`run-COMPLETE.json` SHA-256
1e37b78df21c44aa29325cd0e94def2ee0736a6ed893941825001f8c980b2e0e
and `run-delivery.json` retain the actual comparison and PR37 publication.
The older `COMPLETE.json`/`delivery.json` in the same directory describe PR36's
preparation software and must not be overwritten. All60 scientific sources were
frozen. The six preparation unit tests are reused; no unchanged tests need reruns.

S0=[59.43806966287984,14.29710980684942,-23.60502468373513] mm;
S1=[85.58393091760612,9.445512416650445,-51.008609460182925] mm.
S1 doubles the source distance from saved reference fit slot1 while preserving
its ray. Slot1 is not an assumed physical first scatter: the swapped order has
real parallax and different conditional atom energies/probabilities. Every history
uses its own target/q. Preserve[-40,20] ns onset and[0,L12/c] deposit offsets;
there is no independent source-emission clock or additional waveform shift.

| S1 result | Verified values |
|---|---|
| Guided numerator | 128 histories:96 native-qualified,32 physical zeros,0 unknown. logN=-3837.408032530228; relative MC standard error97.4807%. |
| KN selection | 128 histories:97 qualified,29 zeros,2 native unknowns. log known Z=-7.246031715173534; relative MC standard error43.1385%. |
| Actual noise | M16 with active `experiment.future_selection`, seed2026124300+ordinal;1552 trials=360 selected+1192 nonselected. Copied older selection settings are inactive. |
| Conditional score | log(N/Z)=-3830.1620008150544, first-order log MCSE1.0659928032103747. Finite-MC unknown envelope[-3830.280785622515,-3830.1620008150544], not a confidence interval or global bound. |
| S1−S0 comparison | Delta log conditional=-2.9377683155407794; independent first-order MCSE1.16541802949353. The common contract differs only in source coordinates;332 declared streams are distinct. |
| Concentration | Ordinal124, line1 escape/component1 contributes97.5209358%; top two98.9588896%, ESS1.05122515. Numerator supplies83.6235% of first-order log variance. |
| Resources | Serial native54.613/57.561 s, peak native RSS3,447,488,512/3,453,190,144 bytes. Cached fields; no new transport, field solve or extended-native control. |

Unknown12 has three unfinished carriers and requires right knot971 ns; its
multiple-carrier authentic support is not established by the existing proof.
Unknown53 needs right knot1005 ns, beyond saved grid1000/authentic support997 ns.
Their original noise seeds were not drawn. Preserve both failures and original
N; neither is a physical zero. Their finite-MC envelope is smaller than the
observed numerator sampling variation and does not block M1/M2.

`comparison.json` SHA-256
56103affd8420762948cb055113865f3ce0cdd2b36126b8d308e9e4983c1946c
contains independent row/component arithmetic. `run-acceptance.json` SHA-256
b78a3201768a1c357ea0c5fe13bcf92f4ddfdbe50ab3cacbebb37e26344bfd7e
verifies all1552 saved ADC/groups/readout/cards, both128-row identities and weights;
all260 checked files retained bytes/mtime. This is a completed numerical control,
not calibrated range identification or experimental validation. Raw probabilities
underflow; retain logarithms and finite unknown contributions.

S0's saved guided704/KN160 result is in `normalization-dec02/`: logN=-3833.950584496125,
logZ=-6.726351996611814, log conditional=-3827.224232499513 and log MCSE0.4710186057606971.
Its `COMPLETE.json` SHA-256
650d426e5efda89b9c6f319aa994ff26d9947ccf112e3bb01c9558156c35dd25
binds the original data. Do not pool different sources or incompatible proposals,
or count a base aggregate again with its replacement.

## Required working and publication context

Use the existing Windows ParaView pvpython for native collection and full-context
mean preparation where exact crop-byte compatibility requires it. Scoring/selection
use the existing WSL Ubuntu24.04 transport/workflow.sh environment
(Python3.13.15/NumPy2.5.3/SciPy1.18.1). Direct tools CLIs use -B without -P;
local scripts explicitly add tools before imports. Measure memory before new
native work; recent native RSS is about3.45 GB. Never restart completed work
because a chat changed, or install another environment to repeat acceptance.

Keep README as the short entry and tools/site_guide.html as the maintained setup
and use guide, including languages, packages and platform differences. Runtime
changes publish the software-only student package and separate compatible
calibration; research exhibits use the existing Pages generator and its required
checks. UI changes require actual desktop use. Do not hand-edit docs/ or click
Download/Save As during browser acceptance. This planning-only update changes
neither student runtime nor Pages and requires no new physics runs.

Original scientific data, failure evidence and previous complete plans remain.
The [full pre-review progress record](https://github.com/Kunming-CN/END2END_Ge_Simulation/blob/8bf3b17be444abc56fe140b80bdaf1c7d501e734/PROGRESS.md)
and [full pre-review development plan](https://github.com/Kunming-CN/END2END_Ge_Simulation/blob/8bf3b17be444abc56fe140b80bdaf1c7d501e734/tools/NEXT_DEVELOPMENT_PLAN.md)
preserve earlier numerical details, publication receipts and links. Read them
only for a concrete dependency; this file and the revised plan govern current work.
