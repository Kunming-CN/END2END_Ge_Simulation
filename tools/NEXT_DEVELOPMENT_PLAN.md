# GeSignal development plan

## Objective and priority after the one-time review

The owner requested this one-time progress and direction review on December 3,
2026, followed by continued development in a new chat in the same project.
This document is the current delivery order. It replaces the accumulated research
queue; it does not create recurring audits or another approval process.

Deliver a usable GeGI workflow: configure an acquisition, obtain the 34 electrode
signals, reconstruct supported interaction positions and energies from measured
readout, combine multiple candidates into a directional image, and inspect the
result and its supporting data in Control. Develop quantitative source inference
on top of that workflow. A finite source distance from one event is not a
prerequisite for delivering interaction reconstruction or directional analysis.

The main implementation route is the existing Python/Julia code and Control UI.
Reuse accepted solvers, candidate storage, calibration admission and image tools.
Do not replace them with another frontend, solver or general workflow framework.

## One-time assessment of the actual state

| Area | Completed evidence | Remaining delivery gap |
|---|---|---|
| Student installation and operation | Windows/macOS launchers, prerequisite checks, language/package guide, run/stop/resume, saved results and run recycling exist. | Verify changed paths during each release; keep the setup guide and package requirements visible. Do not restart onboarding work without an actual defect. |
| Physical acquisition and signals | Joint chronological sources, delayed daughters, shared readout, all 34 channels, candidate retention and resume are implemented. The original five-second acquisition has 1,109,875 new parents, 867,305 initial daughters and 14,909 candidates. | Preserve its 1,971 native-unavailable groups and 4.03436758 s qualified history; it is an older, separately bound numerical/calibration baseline. |
| Corrected native response | Boundary/precision corrections reach new acquisitions and a matching calibration. The corrected 100-parent normal-entry acceptance is complete. | Repair failures that affect an active use case; do not rerun the original five-second acquisition or convert its calibration identity. |
| Interaction positions | Saved all-34-ADC fitting, direct native refinement and position interfaces exist. Eight fresh physical positions generated 28 ADC controls; compatible fits reached 28/28, and same-40-site RMS improved from 0.159591 to 0.125035 mm. | Make this supported reconstruction usable through the student's own candidate run and Control. Eight physical positions and 28 correlated observations do not establish calibrated global uncertainty. |
| Existing maps and analysis | Control already has candidate analysis and range routes. The retained five-second reconstruction has 8,232 distinct mapped IDs, including processed shared-strip candidates. | Reuse these entries; connect corrected measured-position results and their alternatives without silently mixing old/new banks or rebuilding the whole imaging UI. |
| Quantitative source inference | Passive transmission, both photon orders, photon-line mixtures, conditional ADC likelihood and matched finite-anchor selection have working research implementations. | They are not yet a stable, validated multi-candidate source estimator ready for general student claims. Single-event range remains open or boundary limited. |
| Latest S0/S1 numerical control | The declared source-distance comparison completed guided128/KN128, with 1,552 noise trials and independent read-only verification. Two native unknowns remain explicit. | S1 numerator relative MC error is 97.48%; one history supplies 97.52%. This is a specific integration limitation, not evidence that the whole software is unusable. |

The recent single-event integration work found real issues and produced reusable
components, but it has become disproportionate to the next student deliverable.
The active plan was also mixing completed work, old blockers and new tasks across
more than a thousand lines. Keep the scientific evidence; change the delivery
order. The small unknown-response envelope in the last control does not justify
making those two histories a gate for the entire product.

## Delivery sequence

### M1 — Connect supported interaction reconstruction to a normal user run

**Outcome:** a user opens a completed candidate acquisition, selects an original
candidate and obtains its measured waveforms, fitted positions/energies and any
remaining alternatives in the existing Control interface.

Use the corrected normal-entry archive and its compatible bank first. Reuse
existing completed fits when the inputs and versions match. Accept a run and
candidate ID as inputs; do not build another trigger-4-only demonstration or
require the developer's private absolute paths in a student workflow.

Implementation order:

1. Follow the current candidate result route and identify the precise missing
   connection to saved ADC fitting and the position interface. Keep the existing
   candidate map/range routes intact.
2. Add the smallest callable operation around the accepted fitting/refinement
   functions. Reuse the job state, completed-artifact handling and stop/resume
   behavior already present. Write a derivative result, preserving the acquisition.
3. Expose one clear reconstruction action and result view in Control. Show the
selected original ID, measured energy, positions in mm, onset in ns, model alternatives and
   availability. Put detailed method/provenance information in the detail view.
4. Include only the required runtime modules and calibration references in the
   student package. Update the maintained setup/use route if commands or packages
   actually change.

**Acceptance:** exercise the generic route with the existing supported trigger 4
and a distinct original candidate. The second candidate may correctly report
unsupported data; distinguish that from a successful reconstruction and retain
its place in the census. Demonstrate that changing IDs actually changes the input.
Verify all 34 channels, units, original identity, calibration compatibility and
preserved ambiguity. Open the result in the real Windows desktop browser. The
first delivery does not require all 216 lateral calibration grids or a source fit.

**Reuse:** tools/gegi_candidate_control.py, tools/gegi_candidate_blind_fit.py,
tools/gegi_native_local_fit.py, tools/gegi_saved_control.py, tools/local_ui.py and
tools/local_workflow.js. Use the existing position-interface output instead of
inventing a parallel result format unless a concrete missing field requires it.

### M2 — Deliver a useful multi-candidate directional result

**Outcome:** users can select a documented supported subset of their acquisition,
view its reconstructed interaction/cone contributions and the combined directional
or declared-plane image, and inspect which original candidates contributed.

Connect M1 results to the existing candidate records, shared-topology and imaging
adapters. Choose the subset by measured readout and stated model assumptions,
never by truth source location or a truth photon order. Preserve both supported
orders, alternatives and unresolved weight; do not count one event multiple times.
Begin with the available compatible event class and geometry rather than requiring
all isotopes, all overlaps and every topology at once.

**Acceptance:** reuse a completed compatible archive and selected original IDs;
check event accounting, per-event contributions and the combined map. Compare the
result with the existing method on the same IDs and inputs. Show uncertainty or
an open range profile as data where supported. A directional compatibility image
must not be relabeled as a calibrated source probability or a precise 3D position.
Publish the usable feature without waiting for a finite distance estimate.

**Reuse:** tools/gegi_candidate_records.py, tools/gegi_candidate_imaging.py,
tools/gegi_candidate_shared_topology.py, tools/gegi_joint_imaging.py,
tools/gegi_candidate_range.py and their existing Control routes.

### M3 — Make quantitative source inference reliable on an explicit subset

**Outcome:** a declared multi-candidate model supplies consistent source scores
and direction/radius profiles with numerical error and unresolved contributions.
This work can proceed alongside M1/M2 when it does not compete for their resources.

The latest S1 ordinal124 concentration is a focused accuracy task here, not the
new chat's first delivery. If it blocks the chosen source estimator, decompose its
saved physical target, continuous/atomic proposal density and ADC likelihood
against ordinals120/123 and comparable histories. Use that cause to choose one
small, separately declared proposal check. Reuse saved responses and scores;
only a genuinely new history needs a new response. Do not run repeated sample-size
ladders, more KN noise or new source points merely because the last estimate is noisy.

Keep numerator and selection under the same geometry, measurement response,
thresholds, event class, photon-line/order measure and observation clock. Use
the actual ADC selection in a result that claims to include it; the older Gaussian
energy-selection diagnostic must not be relabeled as the full ADC model. Add
cascade, overlap and passive-scattering terms to the active subset when retained
data show that omitting them changes its interpretation. Cases outside the model
remain identified; their treatment is not an excuse to block supported results.

**Acceptance:** use independent numerical streams and an explicit accuracy target
appropriate to the source comparison being reported. A declared refinement must
show that integration error is small enough for that decision, or leave the
quantitative result visibly unresolved. Check several eligible candidates with
one common model; different source targets are not pooled. Profile direction at
each radius and include the far-field/open-profile outcome. Do not manufacture
range identification by changing physical inputs or selecting a favorable seed.

**Reuse:** tools/gegi_candidate_empirical_prepare.py,
tools/gegi_candidate_empirical_score.py, tools/gegi_saved_candidate_profile.py,
tools/gegi_conditional_normalization.py and the retained source-distance evidence.

### M4 — Freeze the supported estimator and test independent cases

**Outcome:** measured performance for the supported interaction and source
workflow, including ordinary, ambiguous and unavailable results.

The interaction-estimator track can proceed from delivered M1 while M3 source
precision remains unresolved. Reuse its applicable independent-position evidence;
source-estimator validation still requires a frozen, numerically supported M3
estimator. The completed fixed tail-component check failed its declared precision
target: retain that result and do not continue a per-outlier component or sample
ladder as a prerequisite for validating the already usable interaction workflow.

The bounded six-cell interaction check is now complete in
`.local/gegi-reconstruction-v1/m4-six-cell-dec03/`:6 new positions,10 cases,
20 conditional ADCs,18 compatible fits and2 retained missing-topology unknowns.
RMS over28 conditional site observations is0.0118861 mm; the6 independent
single/phase0 cases do not establish calibrated95 coverage. Reuse this evidence,
the prior eight-position controls and actual26/30/31 Control acceptance. The
corrected workflow now connects the existing selected-direction route directly
to sealed M1 results for corrected26/30/31, without a prerequisite source map or
new fits. The protected HTTP acceptance gives2 projected and1 unresolved nominal
trigger units, with30 retained as unknown; individual maps sum exactly to the
combined map and all5000-parent/70-trigger/25-candidate denominators remain.
Evidence is `.local/gegi-reconstruction-v1/corrected-selected-direction-dec03/`.
Reuse these results and the existing imaging engine. This does not clear M3 or
M4 source accuracy. Next measure the delivered workflow's cold/warm resource
costs from existing data under M6 before choosing an optimization; do not restart
source-tail experiments or launch production to obtain a timing estimate.

Freeze the relevant estimator/model/selection before choosing the evaluation
results. Use fresh physical positions and seeds within the supported region,
covering single-site, unequal-energy two-site and shared-strip cases as applicable.
Use separate source directions/distances for the source estimator. Repeated noise
or ADC phase realizations remain conditional controls, not independent positions.
Reuse the existing eight-position result wherever its inputs and estimator remain
applicable; new tests must answer a gap introduced by the delivered change.

**Acceptance:** report bias/error quantiles, direction error, open-range outcomes,
wrong-topology and unknown rates with their full denominators. If intervals are
shown, evaluate their coverage with uncertainty at the independent-case level.
Truth can score sealed fits but cannot choose sources, orders, starts or event cuts.
A failed case is a result to diagnose, not a reason to change the physics or search
seeds until it passes. Release the supported capability with its measured scope.

### M5 — Extend the supported source scenarios

**Outcome:** the supported source analysis covers the declared cobalt two-line
mixture and then the joint Cs-137/Co-60 scenario, with directional results and
distance or source-strength estimates only where the data identify them.

Reuse the existing joint chronological source generation and common readout.
Retain exact 661.657-keV Cs support separately from historical 662-keV studies.
Add the cascade, overlap, background and passive-scattering treatment required
by the selected scenario, without treating a two-line single-photon mixture as
a complete Co decay or merging separate replay libraries into a production run.

**Acceptance:** compare the extended model with the simpler supported case on
the same eligible inputs, then check the new scenario on separately declared
independent cases. Keep open/multiple range solutions and source confusion in
the result. Direction, distance, activity and interval coverage are separate
claims with separate evidence; a finite radius is not a required successful
output. Reuse unaffected M4 evidence and retest what the extension changes.

### M6 — Improve measured performance and decide production readiness

**Outcome:** the delivered workflow has measured runtime, memory and storage costs
and a practical resumable production recipe.

Profile the actual delivered path before optimizing. Reuse existing native resident
workers, calibration/field caches and readout reducers. Prioritize demonstrated
costs such as data transfer, repeated immutable-input hashing or serial native
work; do not assume a bottleneck from an aggregate timer. Independent CPU work can
run in parallel only with adequate measured memory and preserved event order.

**Acceptance:** compare before/after on the same retained inputs, retaining exact
identities, signed channel data, original counts and necessary numerical parity.
Record cold/warm time, peak memory and storage, and reuse accepted stop/resume
checks unless the change affects them. Simulation duration and count remain user
configuration, without artificial execution ceilings.

After model/selection and supported-use validation settle, update the existing
production resource estimate. The 90.09-second/20-million-parent acquisition still
requires the owner's launch decision; it is not started by a timer or this plan.
Missing experimental data limits experimental claims, not software delivery.

### Publication and teaching delivery — part of every usable milestone

After the relevant tests, actual result checks, diff inspection and current
handoff update, commit, push and merge automatically. Exact-head administrator
merge is authorized when required review would otherwise block these changes;
leave branch protection unchanged. Do not request routine approval again.

For runtime changes, build and verify the existing software-only Windows/Mac
student package and its separate compatible calibration download. Exercise the
changed normal workflow and relevant macOS path using existing environments;
do not install a new environment on the owner's computer. Keep prerequisites,
programming languages, versions and package/lock-file links in README and the
maintained tools/site_guide.html route. Preserve the prerequisite detection UI.

Publish research examples, figures and comparisons through the existing Pages
generator rather than bundling demonstrations into the student download. Run the
required site checks only for site changes and verify the deployed files. Inspect
UI/presentation changes in the actual desktop browser without clicking Download
or Save As. Classroom instructions should follow installation -> one small run ->
waveforms -> reconstructed interactions -> directional result -> saved files.

## Development discipline and stop conditions

- Deliver one complete user workflow before expanding it. Each task states its
  input, output, necessary checks and finish condition. A completed phase is not
  reopened because a chat changed or another review is possible.
- This is a one-time audit. No recurring reviewer agents, repeated broad audits,
  report piles or approval layers are created from it.
- Avoid defensive development: no hypothetical fallback trees, speculative
  compatibility layers, duplicate validation in hot paths, arbitrary sample caps
  or exception frameworks without an observed need. Add a check for an actual
  failure or a material scientific interface, then reuse its verified result.
- Keep essential units, frames, timing, energy/charge bookkeeping, 34-channel
  identities, original denominators and failure/unknown accounting. Preserving
  these is part of correctness; it does not require perfect detector physics
  before delivering a clearly scoped feature.
- Resolve uncertain or unsupported states once where they affect interpretation.
  Product screens should explain the result and next action, with methods in a
  detail view rather than repeated warnings or internal development commentary.
- The original five-second archive, corrected native/calibration data, unique
  failures and previous results remain immutable. Never mix an archive with a
  different numerical/calibration generation merely to make it run.
- Use measured resource needs and reuse applicable outputs. No duplicate worker,
  field solve, expensive rerun, global package change or reset is authorized.

The first usable release boundary is M1 plus the supported M2 workflow and its
relevant checks, documentation and runtime publication. M3/M4 extend scientific
claims; they do not retrospectively make earlier functional software unavailable.
When a chosen milestone passes its acceptance, publish it and move to the next
outcome. If a local research issue does not block that outcome, record it briefly
in the accuracy queue and continue the product work.

## Chat handoff and recurring development

The new chat continues in the same local project, from synchronized main, starting
with M1. It reads this plan and PROGRESS.md, inspects processes/state/ownership,
and reuses completed work. One supervisor owns project writes; implementation
agents may work on independent files or calculations with explicit ownership.
Use the project's recorded model assignments without silently substituting them.

Move the existing gegi reminder to the new chat and keep its twenty-minute
cadence; do not leave a second supervisor timer active in the old chat. Each
activation advances the current deliverable or reuses a running worker. It is not
a prompt to repeat this audit, restart simulations or create another plan.
Notify for a delivered milestone, material failure or needed decision. Keep the
single current handoff concise and merge completed changes automatically.

## Retained evidence and historical plans

The compact [current handoff](../PROGRESS.md) identifies exact current receipts.
Original local data remain under .local/ according to tools/DATA_RETENTION.md.
The [complete pre-review plan at 8bf3b17](https://github.com/Kunming-CN/END2END_Ge_Simulation/blob/8bf3b17be444abc56fe140b80bdaf1c7d501e734/tools/NEXT_DEVELOPMENT_PLAN.md)
and [pre-review progress record](https://github.com/Kunming-CN/END2END_Ge_Simulation/blob/8bf3b17be444abc56fe140b80bdaf1c7d501e734/PROGRESS.md)
preserve detailed historical rationale, counts and links. They are evidence,
not competing active task queues. Consult a historical section only for a
specific dependency or scientific assumption needed by the current milestone.
