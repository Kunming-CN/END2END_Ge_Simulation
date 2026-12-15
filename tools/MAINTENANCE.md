# Maintaining the project

For a maintained-guide-only change, run `python -B tools/build_site.py --guide-only`.
It updates the guide and its file inventory using the saved site assets. Other presentation changes retain the existing generator modes.

The website and the local workflow have different jobs. The public site is a
saved-results browser; `Control.cmd` is the primary local application. The older
generic `Run.cmd` calculation route remains distinct.

Source studies use `gegi_study_control.py` through the existing workflow lease
and Control routes. `gegi_study_artifacts.py` reads registered study configuration,
saved source results and independent evidence. A `gegi_source_study_v1` manifest
binds `acquisition` (run directory, report, candidate archive and selected original
trigger IDs), `source_model`, declared `source_points`, `stages` and `artifacts`.
File bindings use project-relative `ref` and `sha256`; studies may contain only
saved artifacts and no executable stages. Registration preserves the declared
configuration. Numerator, selection and normalization stages reuse the existing
full-context ADC implementations and completed outputs. Stop takes effect at a
stage boundary, and Resume keeps the original recipe. This adapter consumes
prepared physical histories and also dispatches explicitly configured history
preparation and native-response stages. Saving a plan never starts those stages.
The preparation API accepts `source_points` as a list of `{id, source_mm}` records;
the form saves all declared hypotheses in one study. Comparison summaries use
existing saved conditional diagnostics and keep the common modeled subset distinct
from all selected original IDs. Missing and unsupported cases remain visible.
No transport, native-response, ADC or score stage runs to refresh a summary.

When a newly declared numerical proposal retains identical scientific inputs,
`gegi_saved_native_reuse.py` can seed its existing native store from explicitly
bound completed prefixes. It requires identical complete injection-group bytes,
ordinal and native/channel identity; original successful and failed responses
are copied with an exact provenance receipt. It starts no worker. The existing
collector computes only missing groups and preserves its ordinary resume rules.

`gegi_full_context_integral.py prepare --reuse-score PATH` (repeatable) binds
completed full-context scores for exact ADC response reuse. Observed codes,
times, onset support, target/likelihood producer identities and full signal mean
bytes must match. `gegi_saved_conditional_response.py` returns only the saved
conditional response, including unknown states. The existing scoring function
then applies the new history's proposal weight and original denominator; old
weighted terms or summaries are never copied. Row-level source/ordinal/mean
bindings and reuse counts remain in checkpoints and results. Existing saved
studies are unchanged; an undeclared or nonmatching response is evaluated normally.
`gegi_source_comparison.py` aggregates saved conditional MCSE only when the
directly bound experiment/plan/selection records establish distinct numerical
streams for the relevant sum or contrast. It reads each direct binding once per
comparison, retains independent-stream differences, and seals compact evidence
with the result. The results reader displays that saved summary; it does not
re-run stream inspection on each page read. Missing evidence leaves error
unavailable. Numerical independence does not establish physical-event independence
or calibrated source probabilities. The existing failed precision and unknown
cases remain unresolved.
Job completion and scientific status are separate: unresolved numerical estimates,
unknown original candidates and unavailable physical terms remain visible.

`gegi_paired_source_execution.py` prepares a fresh two-source study through the
existing workflow, preserving all selected original IDs and unsupported cases.
Its request has kind `gegi_paired_source_study_request_v1`, `study` containing the
existing source-preparation request with exactly two distinct `source_points`
(declared order is left/right), and optional `selection_samples_per_stratum`
and `replicate_ids` (default `['A','B']`). The original seed base fixes the full
sampling recipe before execution. From the project root, use:

```text
python -B tools/gegi_paired_source_execution.py prepare .local/my-paired-study --declaration .local/my-paired-request.json
python -B tools/gegi_paired_source_execution.py run .local/my-paired-study
python -B tools/gegi_paired_source_execution.py stop .local/my-paired-study
python -B tools/gegi_paired_source_execution.py resume .local/my-paired-study
python -B tools/gegi_paired_source_execution.py status .local/my-paired-study
python -B tools/gegi_paired_source_execution.py complete .local/my-paired-study
```

Prepare saves/registers metadata without scientific draws. Run uses the existing
single study worker; Stop requests its stage boundary, and Resume retains
completed work. Parent and child dispatch resolve only the current stage through
`gegi_study_artifacts.stage_result`, using the same output/hash/identity checks
as the full results view. Full result views and final completion accounting still
visit every stage; they are not rebuilt for each single-stage dispatch decision.

Sources share declared complete PCG64 initial states within
each physical stratum/batch; replicates and strata retain independent streams.
Source-dependent rejection and inner noise remain inside that whole-batch unit,
not ordinal paired histories or extra replicates. Complete authenticates the
actual `executed-streams` records and per-event receipts before calling
`gegi_paired_source_contrast.py`; it does not repeat normalization. Run also
calls Complete when its stages finish. The saved-only contrast CLI is
`python -B tools/gegi_paired_source_contrast.py --declaration CONTRAST_DECLARATION --output NEW_RESULT`.
Complete also saves `group-result.json`, keeping the complete original-ID order
and separate full-group/modeled-subset numerical scores. Cross-event variance
is added only when authenticated executed stream domains do not overlap;
missing, unsupported and unknown factors remain explicit. A group score does
not assert a physical joint likelihood.
Its declaration binds both saved diagnostics, the predeclared execution and its
actual receipt. Matching integer seeds alone cannot establish pairing or turn
old independent runs into a paired execution. All proposal denominators, zeros,
unknowns and complete multimode densities remain intact. These interfaces are
implemented; no actual paired execution or error improvement has yet been
established. Pairing supplies a numerical contrast, not physical-event
independence, source accuracy or coverage.

`gegi_multimode_latent_proposal.py` admits a sealed native ledger through
`inspect_modes(root, {kind:gegi_multimode_native_fit_v1, complete:{ref,sha256},
original_trigger_id:ID})`. Actual preparation uses the same declaration as its
measured fit and proposal kind `gegi_multimode_latent_proposal_v1`, with positive
declared mode masses or `uniform_distinct_native_clusters_v1`. All distinct
clusters, including those outside the M1 residual cutoff, enter one numerical
mixture. Its joint continuous/atom density is the sum of each mode's complete
weighted density; the physical photon kernel and the event's total N denominator
are each used once. Original fit states remain separate from proposal eligibility.
Saved cross-batch normalization treats `iid_mixture` as one complete sampling
distribution per physical line/branch. Pool original terms with no component
allocation shift; compute its sample variance over the full N, including zeros
and unknowns. Random mode/order labels are auxiliary draws, not fixed component
quotas. The original fixed-component signatures and allocation corrections remain
on their existing path. This distinction applies to saved pooling and concentration
statistics as well as the single-batch integral.
Missing positive metrics or unsupported topology remain unavailable; no covariance
is invented. The old single-mode path and sealed scientific results remain intact.

`gegi_multimode_full_context.py` exports a separate complete-mode numerical shape
bundle, kind `gegi_multimode_full_context_flight_shapes_v1`. Its API is
`build(root, declaration, archive)`, where `declaration` is the sealed
`gegi_multimode_native_fit_v1` mapping and `archive` is its original candidate
SQLite archive. The API returns the bound artifact without writing it. The CLI
writes a new project-local `.local` JSON file; choose either a declaration file
or an existing experiment whose `measured_fit` contains that declaration:

```text
python -B tools/gegi_multimode_full_context.py --declaration MULTIMODE_DECLARATION_JSON --archive ORIGINAL_CANDIDATE_SQLITE --output NEW_SHAPE_JSON
python -B tools/gegi_multimode_full_context.py --experiment EXISTING_EXPERIMENT_JSON --archive ORIGINAL_CANDIDATE_SQLITE --output NEW_SHAPE_JSON
```

The producer reuses the existing full-context `Inputs`, `SavedResponses` and
ordered-shape implementation. It reads only sealed native nodes, their declared
reuse sources and the original all34-channel81-sample ADC context. Each distinct
mode retains both photon orders, the two-pole nuisance projection and the finite
second-interaction delay `L/c`, with onset at the first interaction. No transport,
native worker, fitter, history sampler, noise, ADC score or normalization runs.
Input/array hashes, sample clock, units, native model identity, original initial
mode ledger and all stopping/unknown states remain bound.

The artifact's `mode_ids` and `modes` keep the exact distinct-mode packet order.
Each mode supplies its two original `order_shapes`; `numerical_shape` contains
their full9 means/metrics only when both orders are available. Missing saved
nodes or unavailable guidance remain explicit. The bundle is `available` only
when the complete packet and every mode/order are available; an incomplete
subset is not dropped or renormalized. Availability is numerical guidance,
not promotion of an unknown or stopped M1 result to `fitted`.

The current `gegi_multimode_latent_proposal.py` and source-study preparation do
not yet consume this bundle. Exporting it does not change an existing source
study or its saved proposal. Source-study admission of the separate complete-ledger
consumer below, source-constrained native relinearization and joint mode/order/atom proposal coverage are separate
remaining work; this producer alone establishes neither stable source integration
nor calibrated uncertainty. The student archive uses the explicit
`source_study_runtime` manifest entry for this module, not a file glob.

`gegi_multimode_bounded_shapes.py` derives a new consumer-compatible bundle from
an already saved full-context bundle; reuse that export rather than rebuilding
its shapes. Its API is `build(root, {ref,sha256})`. For every original mode/order,
the existing bounded least-squares helper minimizes `(theta-mu).T C^-1 (theta-mu)`
inside that exact mode's original M1 fit/cell bounds, using the saved full9 mean
and covariance. Cholesky whitening supplies the residual/Jacobian; no native
response, fit, noise, ADC score or sampling runs. The original bounds constrain
only the numerical center. Covariance, full Student-t support, physical target,
all mode/order masses and positive floors remain unchanged; no truncation or
density renormalization is introduced. Unknown/stopped M1 outcomes remain so.

```text
python -B tools/gegi_multimode_bounded_shapes.py --shapes-ref SAVED_SHAPE_PROJECT_REF --shapes-sha256 DECLARED_SHAPE_SHA256 --output NEW_BOUNDED_SHAPE_JSON
```

The derived bundle retains the full-context kind and complete input identities,
with `numerical_guidance_method=bounded_mean_only`, its exact parent binding,
unbounded means, original bounds and solver records. Full rank, original solver
KKT tolerance, an unshortened radial step and original closed-box feasibility
remain required. The physical-coordinate post-gradient is a diagnostic: floating
coordinate reconstruction is a different residual expression from the solver's
scaled displacement, so it does not add a duplicate hard KKT gate. Other failed
guidance remains unavailable; no mode/order subset is dropped or renormalized.

For a saved bounded derivative rejected only by that former duplicate post-center
certificate, `recertify(root, {ref,sha256})` reuses already available order records
exactly and restores eligible saved solver centers. This separate entry performs
no QP solve or covariance factorization, retains the old failure/diagnostic state
and binds the original artifact. It is not a general refit or a reason to repeat
completed QPs:

```text
python -B tools/gegi_multimode_bounded_shapes.py --bounded-ref SAVED_BOUNDED_PROJECT_REF --bounded-sha256 DECLARED_BOUNDED_SHA256 --output NEW_RECERTIFIED_SHAPE_JSON
```

`gegi_multimode_shaped_proposal.py` is the independent consumer for that bound
bundle, including the bounded-mean derivative above. The executable preparation
path is saved full-context shapes, a separately bound bounded-mean derivative,
then the shaped model consumer. `build_model(packet, branch, config=..., kernel=..., incident_keV=...,
source_mm=..., bundle_binding={ref,sha256})` authenticates the complete original
mode order, both photon orders, fit/ADC/native identities and the full sample
clock before composing one numerical model. `prepare(experiment_path,
bundle_binding)` returns every original line/branch model for that experiment.
It uses the existing normalized per-mode and photon-order masses unchanged.
The same per-mode ordered shape enters both `base_model.numerical_shape` for
conditional atom guidance and the atom-aware continuous source projection;
positive physical-atom and continuous base floors retain the original settings.
There is no raw-shape fallback or incomplete-mode renormalization.

The pure model-preparation CLI writes one new artifact per existing experiment:

```text
python -B tools/gegi_multimode_shaped_proposal.py --experiment EXISTING_EXPERIMENT_JSON --shapes-ref BOUNDED_SHAPE_PROJECT_REF --shapes-sha256 DECLARED_BOUNDED_SHA256 --output NEW_MODELS_JSON
```

It binds the existing source, line/branch configuration and physical kernel,
constructs/saves numerical models, and executes none of the experiment's N or
seeds. No sampling, native response fit, noise, ADC score, normalization or study
registration runs. The module reuses `gegi_multimode_latent_proposal`'s
`sample_stratum`, `atom_distribution`, `continuous_terms` and `log_joint_q`
contracts, including the exact complete-mixture density. Old histories keep
their old q and scores. Current source-study preparation is still not switched
to these new models; the independent consumer is not source-native waveform
relinearization, complete joint mode/atom coverage or evidence of stable source
inference. The module has its own explicit student runtime manifest entry.

`gegi_multimode_source_native.py` extends that path with metadata preparation
and conversion of an existing native result. `prepare(output, models_binding,
archive, config, config_binding=...)` reads the saved shaped models without
rebuilding them and writes `plan.json` plus the original full34x81 observation.
Every mode, incident line and photon order has an exact case mapping, original
fit/cell bounds, atom identity and full9 source-constrained energy embedding.
The original M1 point supplies the numerical start; its common onset is only
an initial first-interaction time guess, while response calculations retain
the actual ordered flight delay. All original modes, unknowns, masses, atoms,
positive floors and absorption models remain bound. Configuration explicitly
contains the existing solver's four fields; preparing it starts no native work.

```text
python -B tools/gegi_multimode_source_native.py prepare --models-ref SAVED_MODELS_REF --models-sha256 DECLARED_MODELS_SHA256 --archive ORIGINAL_CANDIDATE_SQLITE --config DECLARED_CONFIG_JSON --output NEW_PLAN_ROOT
python -B tools/gegi_multimode_source_native.py shapes --plan EXISTING_PLAN_JSON --result EXISTING_NATIVE_RUN_COMPLETE_JSON --output NEW_NATIVE_SHAPES_JSON
```

`build_shapes(output, plan_path, result_path)` converts only a complete existing
native result; it never runs missing cases. Any unknown or unavailable case
keeps the complete new model set unavailable. Its `run` and `checked` APIs alias
the existing `gegi_source_native_proposal` functions rather than adding another
worker. The current declared28-case plan is limited to saved-node local-step
derivation; it does not authorize invoking that native runner. Original source
studies and producers remain frozen and are not switched to these artifacts.

`gegi_source_constrained_saved_step.py` provides
`linearize_and_step(latent8, case, plan, observed_volts, sample_times_ns,
site_response)` for local matrices/diagnostics and `derive(output,
plan_binding)` for a separately saved `result.json`/`arrays.npz`. Derivation
reads exactly qualified saved central/difference nodes and the original full
ADC/clock, using the existing two-pole projection, ordered flight linearizer
and analytic full9-to-latent8 source embedding. Original fit/cell boxes constrain
optimization points and trials; they do not alone invalidate a saved qualified
difference node. Missing/unqualified responses remain unavailable, and the
derivation never requests a new native node.

```text
python -B tools/gegi_source_constrained_saved_step.py --plan-ref EXISTING_PLAN_PROJECT_REF --plan-sha256 DECLARED_PLAN_SHA256 --output NEW_SAVED_STEP_ROOT
```

This operation computes new local matrices and one existing bounded linear
subproblem per available case, retaining the old unconstrained direction for
comparison. Its bound applies to the latent8 step; exact full9 energy/geometry
and original-box checks are separate for each existing backtrack fraction.
These are local proposals: no trial native residual, accepted native step,
noise, ADC score, history draw or fit update is supplied. The saved-step result
cannot substitute for `RUN_COMPLETE.json` in native shape conversion. M1 unknown
states, nonlinear/native convergence, joint mode/atom coverage and quantitative
source accuracy remain unresolved. Both modules have explicit
`source_study_runtime` entries.

The saved28-case derivation has complete rank8 local matrices: none of the old
four-fraction unconstrained directions has a full9-feasible trial, while every
bounded full step is full9-feasible with positive predicted decrease. This is
saved local-direction evidence; no trial native residual or accepted native
step has been established by that calculation.

`gegi_source_constrained_bounded_fit.py` adds an independent opt-in `solve_case`
with the existing arguments/return arrays and algorithm identity
`bounded_latent8_actual_native_backtracking_v1`. It reuses the saved-step local
interface, existing bounded directions, unit scaled radius and four backtrack
fractions. Exact source embedding and original strict full9 bounds apply before
every trial; only actual native projected chi2 decrease accepts a point. A
qualified difference-node query is decided by the response provider, without
the old fit-box stencil early exit. Unavailable native responses retain unknown
results and the last accepted point.

Actual native raw/projected gradients and local-QP KKT states remain separate.
The native latent-box projected gradient may establish constrained numerical
convergence only when the exact first energy is inactive under the existing
scaled floating-bound activity rule. Active first-energy constraints retain
`stopped_nonlinear_energy_kkt_unresolved` unless the raw gradient itself meets
the original tolerance; small steps or no decrease are stopped states. The
four existing configuration fields, including `max_steps`, scientific inputs,
producer and response identity stay bound across checkpoints/resume. Optional
`initial_saved_step={result:{ref,sha256},case_id:...}` reuses the sealed initial
matrices/direction without another linearization or QP. Original primitives,
free coordinates, ADC/clock, source/atom/order and response identity must match;
the derived first energy is recorded without a bitwise identity gate. Its saved
full9 evaluation remains attached to the reused local arrays.

`gegi_multimode_bounded_native.py` provides the separate driver,
kind `gegi_multimode_bounded_native_v1`, with
`prepare(output, source_plan_binding, saved_step_binding, execution_case_ids)`,
`run(output)` and `build_shapes(output, plan_binding, result_binding)`. Prepare
binds the saved source plan, local-step result, full observation, declared
configuration and all original cases. The explicit unique execution-case list
is a subsequence of that original order; cases outside it remain `not_executed`,
without fabricated native results or subset-density renormalization. Preparation
starts no native work. Solver/driver identities and source hashes are saved
separately from the unchanged old producer; their plan kinds cannot be silently
interchanged. Run resumes only unfinished declared cases/checkpoints through
the existing response worker/store, using the new bounded `solve_case`.

```text
python -B tools/gegi_multimode_bounded_native.py prepare --source-plan-ref SOURCE_PLAN_REF --source-plan-sha256 SOURCE_PLAN_SHA256 --saved-step-ref SAVED_STEP_REF --saved-step-sha256 SAVED_STEP_SHA256 --case-id EXACT_CASE_ID --output NEW_BOUNDED_RUN_ROOT
python -B tools/gegi_multimode_bounded_native.py run --output EXISTING_BOUNDED_RUN_ROOT
python -B tools/gegi_multimode_bounded_native.py shapes --plan-ref BOUNDED_PLAN_REF --plan-sha256 BOUNDED_PLAN_SHA256 --result-ref BOUNDED_RESULT_REF --result-sha256 BOUNDED_RESULT_SHA256 --output NEW_BOUNDED_NATIVE_SHAPES_JSON
```

Repeat `--case-id` to declare the intended complete execution range. Native
acceptance requires a separately invoked run; these interfaces are implemented,
not evidence that a native trial has run or succeeded. Pending, unknown and
unavailable original cases remain visible and prevent an incomplete new shape
mixture from being supplied. The original study remains frozen. Both bounded
modules are explicitly included in `source_study_runtime`; no original M1
status, physical target, source accuracy or calibrated uncertainty is promoted.

`gegi_bounded_native_shape_centers.py` derives bounded numerical centers from a
complete raw bounded-native shape artifact and its exact plan/run bindings.
`build(output, shapes_binding, plan_binding, result_binding)` uses each actual
accepted native full9 point as the feasible start for the existing box-LS
center algorithm, with its updated local covariance and the unchanged original
fit/cell box. It then reuses the complete-atom model builder to project the new
center/covariance into numerical atom shapes and normalized numerical weights.
The full9 covariance, physical atom anchors, mode/order masses, exact positive
base floors, base atom guidance and absorption branches remain unchanged.
Bounds constrain only centers, without truncating full-support Student-t
distributions or the physical target. No new native response, fit, sample,
noise or ADC score is evaluated.

```text
python -B tools/gegi_bounded_native_shape_centers.py --shapes-ref RAW_NATIVE_SHAPES_REF --shapes-sha256 RAW_NATIVE_SHAPES_SHA256 --plan-ref BOUNDED_PLAN_REF --plan-sha256 BOUNDED_PLAN_SHA256 --result-ref BOUNDED_RESULT_REF --result-sha256 BOUNDED_RESULT_SHA256 --output NEW_CENTERED_SHAPES_JSON
```

The result retains the complete bounded-native shape family kind for direct
history preparation below, with separate `derivation_kind`,
`numerical_center_algorithm`, parent-shape/source bindings and this producer's
source hashes. Its native run/solver identity remains the original identity;
the center calculation is not relabeled as that earlier producer. Original M1
unknowns and native stopping states remain. Any unavailable center leaves the
whole new model set unavailable; no mode/order subset is renormalized.

`gegi_saved_multimode_prepare.py` connects the complete saved bounded-native
models to the existing history/native/full-context route. Its API is
`prepare(output, experiment_path, shapes_binding={ref,sha256})`. This prepare
does sample new histories: the new experiment fixes every stratum's N and seeds
and binds the complete shape artifact before drawing. It accepts only
`gegi_multimode_bounded_native_v1_shapes`, including the explicitly identified
bounded-center derivative above, with `status=available` and all original
modes, photon orders and physical strata. Pending, unknown or incomplete models
are rejected as a whole, with no fallback, model rebuild or subset normalization.

```text
python -B tools/gegi_saved_multimode_prepare.py --experiment NEW_EXPERIMENT_JSON --shapes-ref COMPLETE_BOUNDED_SHAPES_REF --shapes-sha256 DECLARED_SHA256 --output NEW_ROOT
```

The output `observation-plan.json` and `plan.json` retain the generic candidate
latent-integral contract plus the new preparation kind, shape/algorithm and
source provenance. Existing `gegi_candidate_latent_integral.py collect --output
NEW_ROOT` and `gegi_full_context_integral.py` prepare/score continue from those files.
The adapter uses the saved complete model directly instead of the old
multimode branch's `build_model`; original histories and producers stay unchanged.
Every draw, physical zero, unknown, complete-mixture q and declared N denominator
remain attributable. This step performs no fit, native response, noise, ADC score
or study registration. Shape creation and new history sampling are separate
operations; a completed native run supplies neither automatically. Its runtime entry is explicit in
`source_study_runtime`.

`gegi_annealed_importance.py` supplies fixed-schedule Annealed Importance
Sampling (AIS); `gegi_tempered_source_evaluation.py` connects it to the saved
source numerator. The configuration explicitly binds `experiment`, `shapes`
and `full_context` by ref/SHA256, includes every original line/branch stratum,
and declares each independent path's ID/seed, strictly increasing
`betas` from0 to1, `moves_per_temperature`, `q_refresh_probability` and fixed
`random_walk_covariance` or per-temperature `random_walk_covariances` in that
stratum's original coordinates. No N, seed or schedule is inferred. `declare`
writes bound metadata only; it neither draws paths nor evaluates native/ADC
responses.

```text
python -B tools/gegi_tempered_source_evaluation.py declare --configuration NEW_CONFIG_JSON --output NEW_ROOT
python -B tools/gegi_tempered_source_evaluation.py run --output NEW_ROOT
```

Running again with the same output resumes the declared checkpoints and exact
evaluation/native-history cache; `COMPLETE.json` reopens its bound result instead
of recomputing it. Configure `native_command` explicitly as the existing native
Python launcher plus this module's path; Run appends `serve-native` and bound
plan arguments. On Windows, the existing WSL scientific Python communicates
through persistent standard input/output with the existing ParaView/Julia native
runtime; macOS/Linux use their existing native runtime. One resident native
process retains loaded fields and actual-energy two-site responses, while the
durable exact-history cache retains qualified responses and unique failures.
Fields are reuse-only: no new environment or second field solve is introduced.

The target retains all34×81 original Analog-to-Digital Converter (ADC) codes and
clock, conditioning on all pre-signal codes with the existing two homogeneous
pole states. AIS applies each beta weight increment before the new-temperature
Metropolis-Hastings (MH) moves. When only the integral is required, the declared
move count at beta1 may be0 because its final weight increment is already
accumulated. Unknown native/physical/quadrature evaluations make the path
unavailable; they are neither MH rejections nor physical zeros. Every original
stratum retains its declared independent-path `/N`, including zeros/unknowns;
chain moves do not enlarge it. This route estimates the
source numerator only, with no selection normalization, source posterior or
complete-parent physics and no accuracy/convergence claim.

The supported Cs-137661.657keV single-photon and Co-60 two-line single-photon
study models are distinct from the existing joint Cs-137/Co-60 acquisition
configuration. The current profile selects exact represented incident energies;
historical662keV input cannot be used as661.657keV by changing its label.

The additional `mixed_single_photon` profile combines exact661.657,1173.228
and1332.492keV inputs for independent photons at one common source point.
`gegi_photon_input_mixture.py` composes existing bound kernels and coefficient
inputs without generating samples: each selected incident group, original atom
index, denominator, seed and physical identity remains attributable to its input.
The user explicitly supplies three positive relative emitted-photon weights;
the original values/total and normalized line masses are saved. Activities and
branching yields are not inferred. Different isotope positions, cascades,
overlap, backgrounds and passive-scattered photons remain unsupported.

Control's source preparation exposes Create a Cs-137 / Co-60 single-photon
profile. It selects registered exact Cs and Co inputs, writes the new physical
profile and selects it in the existing study form without launching a worker.
The new API is `POST /api/workflow/gegi-studies/compose-model` with `name`,
`cs_profile_id`, `co_profile_id` and `photon_weights` in exact energy order.
`gegi_source_model_bundle.py` exports/imports this model separately from the
software and calibrations; portable provenance keeps original hashes and native
records without requiring the producer's private source paths.

Control also exposes Mix this study's saved source components on an existing
study. `POST /api/workflow/gegi-studies/mix-saved` accepts a new `name`, the
registered `source_study` and `photon_weights` containing one
`{source_id, photon_weight}` record for every declared source point. Every weight
is explicitly positive and measures relative emitted photons, not activity.
`gegi_mixed_source_likelihood.py` combines each original event's saved numerator
and selection estimates as `sum(w_j I_j) / sum(w_j S_j)` before conditioning;
it does not average the already conditioned component ratios. The action saves
an independent declaration/result/study under a new name, references original
diagnostics and keeps the original study unchanged. Reopening reads the saved
artifact, source positions/weights, per-ID numerical error and finite unknown
envelopes. Missing original30 remains unknown. This operation neither multiplies
physical events nor supplies a source posterior, full decay, cascade or overlap
likelihood. Its reader follows explicit declaration and diagnostic bindings,
without traversing native stores or re-running scientific producers.

`gegi_independent_event_likelihood.py` adds one explicitly chosen conditional
model, `conditionally_independent_isolated_single_photon_events_v1`, to a saved
spatial mixture. It declares independent photon histories and factorized
event-local residual electronics states; it does not infer independence from
different IDs, time gaps or numerical streams. `gegi_event_observation_partition.py`
reads original full ADC clocks, intervals and readout flags, without copying
waveforms or introducing a memory cutoff. Reused ADC variables and recorded
isolation conflicts prevent the product. The full selected-ID likelihood and
the explicitly modeled subset remain separate; any missing event factor keeps
the full result unavailable. Numerical covariance uses directly bound estimator
identities and streams, including exact estimator reuse. Physical-parent and
background metadata remain unknown where the acquisition does not establish
them. This conditional model supplies neither a source posterior nor calibrated
coverage, full cascades or ongoing background-current likelihood.
`POST /api/workflow/gegi-studies/independent-saved` accepts a new `name`, a
registered spatial-mixture `source_study` and that explicit `model_kind`.
It saves a separate observation partition, declaration, result and study,
using the original archive and full selected group without starting a worker.
The results reader exposes `full_joint`, `modeled_subset`, individual factors
and the original clock/flag evidence; it never presents the subset as a full
selected-group result.

`gegi_source_fraction_profile.py` evaluates an explicitly supplied finite grid
for two fixed source components. Weights are `(f,1-f)`, including exact0/1;
neither epsilon weights nor a new event subset are substituted. The profile
mixes physical numerators and selection masses before conditioning. Original
estimator fingerprints and signed sensitivities supply the complete grid
covariance and pairwise contrast errors. Finite-grid known-estimate maxima,
endpoints and exact grid flatness are separate from continuous optimization,
source truth, posterior probabilities and coverage. Control's
`POST /api/workflow/gegi-studies/fraction-profile` accepts a new `name`, bound
independent-model `source_study`, ordered `component_ids` and explicit increasing
`fractions` including0/1. It saves/reopens a separate analysis with full-group
unavailability and the fixed modeled subset shown separately.

`gegi_known_history_context.py` supplies a distinct fixed native-history
conditional model, keeping the original no-external-history producers unchanged.
Its declaration kind is `gegi_declared_known_native_history_v1`, role is
`fixed_external_history_excludes_trial`, and clock is `acquisition_absolute_ns`.
Every component binds its original `native_store`, `native_request`,
`native_ready`, `event_id`, `group_id`, `input_sha256` and `onset_absolute_ns`,
with a distinct `id`. There is no amplitude gain or tail cutoff. Original native
energy, all34 signed channels and internal deposition/flight times are retained.
Any unavailable component makes the whole known history unavailable.

The composed analog mean is `s_trial(t)+b_known(t)+B(t)a_residual`. The fixed
known history enters the full likelihood, pre-code normalization, posterior
sampler and prediction once. Homogeneous pole coefficients describe residual
unknown state. Trial inputs exclude the known contribution and remain exactly
zero before their declared onset support. This is a conditional known-input
model, not a background-only event-rate model or complete cascade likelihood.

`gegi_known_history_evaluation.py` prepares and evaluates both numerator and
fixed-anchor selection under that same bound target, reusing saved trial native
means and original physical histories. The prepare declaration has bindings
`numerator_full` and `selection_full` to original `prepared.json`, `archive`,
`known_history`, plus `noise` containing explicit `draws_per_history`,
`seed_base` and `batch_size`. Run `prepare --output NEW_ROOT --declaration FILE`,
then `pair --output NEW_ROOT`; `numerator`, `selection` and `combine` also work
separately and retain row checkpoints. Old scores/noise/normalizations are not
inputs. Physical-zero weights remain zero; failed native responses remain
unknown. Different target/provenance never overwrites an original result.
The saved result kind is `gegi_paired_known_history_evaluation_v1_result`,
registered with artifact role `known_history_diagnostic` in the usual study
manifest. The results reader exposes both new lanes, the fixed native history,
unknowns and unavailable ratios while retaining all selected original IDs.

`gegi_background_history_mixture.py` combines a finite explicitly declared
library as sum(pi D I)/sum(pi D S), with prior weights specified before the
observed pre codes. Saved per-contact pre integrals supply D in the same flat
two-pole state measure; the common LSB^68 scale cancels. The explicit legacy
zero-external-current adapter requires identical original observations, source
law and state coordinates. Unknown D is unavailable, never zero prior mass.
Log weights survive floating-point underflow. Original shared plan/history rows
are paired before variance, with independent batch/stratum/component variances
added; this finite-sample MCSE need not equal an older pooled-A/B estimate.
No native, score, noise or normalization stage runs when composing the library.

`GET /api/workflow/gegi-studies/background-case-options?name=BASE` lists only
compatible registered cases. `POST /api/workflow/gegi-studies/background-mixture`
takes `name`, `source_study` and explicit `cases` of `case_id`/`prior_weight`.
No case or weight is preselected. The separate saved result uses artifact role
`background_history_mixture`; it retains the complete original-ID group, covered
and missing cases, unknown bounds, pre evidence and paired numerical error.
This is a finite background library for one event, not a full stochastic
background rate, cascade model, source posterior or calibrated interval.

`gegi_parent_history_input.py` owns complete source-parent input export. It binds
an explicitly independent, completed single-isotope GeGI Cs-137 or Co-60 raw transport
root; it never discovers inputs from an observed candidate or chooses parents
using deposits or a fitted source. Use the existing locked transport Python
(WSL on Windows, the existing transport environment on macOS), from the project
root:

```text
python -B tools/gegi_parent_history_input.py declare --transport .local/my-independent-transport --library-id my-co60-parents --output .local/my-parent-model/declaration.json
python -B tools/gegi_parent_history_input.py export --declaration .local/my-parent-model/declaration.json --output .local/my-parent-model/library
python -B tools/gegi_empirical_parent_history.py --library-ref .local/my-parent-model/library/library.json --library-sha256 LIBRARY_SHA256 --output .local/my-parent-model/measure.json
```

The CLI is shared by the recorded at-rest source contracts
`co60_point_decay_v1` and `cs137_point_decay_v1`; the isotope comes from the
bound producer receipt, not a relabelled library name. Cs-137 requires the
original unlimited daughter tracking (`daughter_lifetime_limit_ns: -1`). A
Co-60 lifetime cap is admitted only with the saved stable daughter-ground and
prompt excited-state lifetime evidence. An initial daughter inventory is a
different source-family measure, admitted through the separate adapter below,
never by relabelling a Cs-137 parent library.

`gegi_cascade_physics_identity.py` reads effective gamma-cascade settings from
the original bound macro/runtime; new exports save the identity and old libraries
can be read in place without changing their physics inputs. The three archived
Co/Cs/Ba libraries have known pinned-default angular correlation enabled and
`gamma_two_j_max: 10` for the evidenced Linux remage1.1.0/Geant4-11.3.2 archive
pair: remage's effective default must not be confused with Geant4's lower-level
disabled default. Population admission rejects unknown or different settings.
The shared Windows/macOS software does not establish another build's identity,
validate a new macOS producer, or calibrate cascade angular distributions.

`gegi_photon_background_input.py` separately declares/exports complete independent
mono-gamma inputs with `source_family: external_emitted_mono_gamma_history`,
`root_entity: emitted_photon` and the full `emitted_photon_count` denominator.
Use `declare --transport RAW_ROOT --library-id ID --output DECLARATION`, then
`export --declaration DECLARATION --output LIBRARY_DIRECTORY`; neither starts
transport or native work. Every emitted photon retains1/N mass, including zero
Ge deposits, and missing or incompatible native support stays unknown even
when an older response uses the same field cache. The source rate must explicitly
use `emitted_photons_per_second` (photons/s), never `activity_Bq`; source position
and exact energy stay those of the raw run. This sets no background intensity,
alters no existing Cs/Co/Ba declaration and adds no background to the old M3
target; a662.0keV input is not relabelled as661.657keV Cs-137 or nuclear decay.
The two independent662.0keV pilot libraries were declared/exported and loaded
with their original positions and all500 emissions each: left474 zero/26
nonzero and right472 zero/28 nonzero, retaining all1000 and946 zero histories.
Their separate new native-bound derivatives qualified all54 responses with
0 unknowns using existing fields; old-producer native responses were not
substituted for the current model. No background rate was chosen and no new
population, noise, ADC score or old-M3 target was generated; source accuracy
is not established.

`declare` binds existing `prepared.json`, `run.json`, `truth.lh5`, geometry,
macro, runtime/data and original receipts. It does not run transport. `export`
uses the established `transport/gegi_source.py events()` iterator once to write
every original parent in0..N−1 order, including the actual tracks and emissions
of zero-Ge-deposit parents. The ordinary sparse event stream is not a complete
parent library. Output `library.json` binds `parents.jsonl`; each record retains
the parent clock, original event and every drift partition. Unprovided native
associations are explicit `native_binding:null`, not zero waveforms. The
independent physical library and raw outputs stay local and are not bundled
with the shared Windows/macOS software.

The first actual import used the preserved Co-60 pilot at[40,0,40]mm,
seed261017304, with all500 initial parents. Export and `load_measure()` both
completed:459 zero-deposit parents and41 nonzero parents/41 drift groups;
the positive zero-input aggregate has mass459/500=0.918, while all41 nonzero
responses were native-unknown in that original transport-only library. This was raw-data export and measure loading,
not new transport or native calculation. The original diagnostic labels
`Ni60_1173.239` and `Ni60_1332.514` remain unchanged; they are not relabelled as
the separate exact-line single-photon kernels. The local library receipt is
`.local/gegi-reconstruction-v1/m3-candidates-dec03/parent-history-model-dec05/library/library.json`.

The preserved independent Cs-137 input at[-40,0,40]mm, seed261017303, has also
completed export and `load_measure()`:500 initial parents comprise480
zero-Ge-deposit parents (positive mass0.96) and20 nonzero parents/20 drift
groups, retaining486 positive Ge rows. Their group onsets range from
8.385450158065233s to1154.3155881983428s after the original parent origin.
This is the deposited-group time range, not a new source activity or a
measurement of every emitted photon. The library is
`.local/gegi-reconstruction-v1/m3-candidates-dec03/cs137-forward-library-dec05/library/library.json`.
The transport-only export keeps20 unattached groups. A separately declared
native calculation has now completed all20 groups with qualified responses in
47.0213754s, reusing the existing fields. The derived native-bound library is
`cs137-forward-library-dec05/native/library.json` beside this input. It preserves
all500 parents and their original delays; it is not a completed source likelihood.
The original unlimited daughter policy remains. A short parent-onset interval
cannot be reused as a daughter-gamma arrival interval.

`gegi_empirical_parent_history.load_measure(root, library_binding)` gives each
original parent positive mass1/N, with no accepted-subset renormalization.
`iter_atoms()` may combine only identical zero-input response calls while
retaining their original parent IDs and mass. Initial daughter inventories are
not silently counted as new parents; the declared daughter-lifetime policy
must support the complete source family. Source/model/frame/seed and raw units
remain bound, and a finite library is a model at that original source position.
It is not a continuous source law, an activity/arrival model or source accuracy.

The declaration, library and loaded measure expose `temporal_contract` with
kind `gegi_complete_source_parent_internal_time_contract_v1`. It binds the
source/parent/daughter identities, original clock policy and daughter lifetime
limit. `parent_origin` is the original initial-ion vertex time, not a gamma's
birth time. Under the recorded `remage_initial_decay_secondaries_zero` policy,
only initial-decay secondaries share that model origin; all descendant delays
remain. A group is placed at
`declared_parent_onset_absolute_ns + (original_group.origin_time_ns - original_parent.vertex.time)`.
All terms use ns. The finite onset prior applies to this original parent
coordinate and must not rebase or clip delayed groups into its interval.
`time_census` retains photon-time and group-onset extrema and counts beyond the
legacy grouping horizon; `native_group_roster` retains every original group and
internal onset. Original isolated-readout reset/tail annotations are provenance,
not instructions to reset shared electronics or discard delayed signals.

Declare the source's parent-origin window and state at acquisition start
explicitly. A model restricted to newly declared parents in a finite recent
window excludes descendants of earlier parents; it cannot silently represent
an old source, equilibrium daughter population or pre-existing Ba-137m
inventory. Extending that physical history is a new source-population model,
not a change to the original observation's pre-code partition. These temporal
constraints are especially material for Cs-137's delayed daughter emission.

`gegi_parent_population.py` declares finite complete-parent or emitted-photon
populations from independent source components. The declaration kind is
`gegi_finite_parent_population_model_v1`, with
`clock: acquisition_absolute_ns` and a nonempty `sources` list. Each source has
`id`, an exact `library: {ref, sha256}`, a nonnegative typed rate, finite
absolute `parent_birth_interval_ns: [lo, hi]` with `lo < hi`, and
`initial_state: {kind: empty_before_declared_parent_birth_interval,
description: ...}`. Nuclear rates use `activity_Bq`; external photon rates use
`emitted_photons_per_second`, with the other unit forbidden. Here “birth” means
the emitted-photon origin for that family or the initial parent-decay origin,
not creation of a long-lived isotope followed by removal of its lifetime. The
rate is explicitly declared, not inferred from the finite library or observed ADC.
Libraries must retain their original source positions and share detector,
material, coordinate-transform and transport-physics identities.

```text
python -B tools/gegi_parent_population.py admit --declaration .local/my-population/model.json --output .local/my-population/admission.json
python -B tools/gegi_parent_population.py sample --declaration .local/my-population/model.json --output .local/my-population/roster.json --seed DECLARED_UINT64_SEED
```

The model JSON must be explicitly supplied. `admit(root, declaration_binding)`
loads its bound complete libraries without sampling. Only the explicit
`sample_population(root, declaration_binding, seed=...)` / `sample` command
draws a new roster. For each source it draws
`K ~ Poisson(source_rate_per_second * (hi - lo) * 1e-9)`, then K uniformly distributed
source-origin times and K independent complete-library marks with original mass
1/N, including zero-deposit histories. K=0 is valid, and no artificial K cap or
accepted-subset renormalization is applied. The saved
`gegi_saved_complete_parent_population_roster_v1` records each original
library-parent identity, source-local draw ordinal, absolute origin, zero/nonzero
census, seed and original PCG64 generator states. Chronological sorting changes
representation only; repeated draws of one library parent remain distinct
population members. Sampling this declared finite model is not new transport.

`PopulationResponseReader(root, declaration_binding, native_response_identity,
channels).sample(roster_binding, times_from_trigger_ns,
trigger_time_ns=...)` returns one receipt and full34-channel mean. The functional
`sample_roster` entry accepts the same bindings and native identity. It places
every complete parent's groups at absolute origin plus their unchanged internal
delays and sums all responses before residual electronic state, noise, ADC and
selection. A roster with zero parents has an actual zero mean; one missing or
failed required native response makes the whole population unknown, never a
partial sum. Reading/summing these saved responses starts no native worker.
Linear saved native/electronics responses are superposed; nonlinear carrier
interactions between parents are not recomputed.

`PopulationContext(receipt, mean_V, original_context_metadata,
onset_support_ns=ORIGINAL_PRE_FRAME_SUPPORT)` provides `log_likelihood()` and
explicit `draw(count=..., seed=..., batch_size=...)` for that one total roster.
`evaluate_selection(context, context_metadata, channels, anchor_index,
count=..., seed=..., batch_size=...)` applies the one original fixed-anchor
selector to shared total draws. Its new measurement identity is
`gegi_all_pre_codes_parent_population_adc_target_v1`. The prior population
mixture needs its own pre-evidence-weighted numerator and shared-selection
normalization; no old single-parent likelihood, normalizer or noise result may
be reused. The module supplies callable interfaces, with no new Control stage
or automatic noise/likelihood execution.

The explicit empty-before-interval state is a finite nuclear-family startup
assumption, not a stationary daughter inventory or an electronic quiet-state
claim. All Cs-137 seconds-scale descendant delays survive the interval; an
initial Ba-137m inventory is not generated. Independent Poisson sources and
independent empirical marks are declared model assumptions, not evidence that
selected observed events are physically independent. This finite-library
capability does not establish source accuracy or uncertainty coverage.

`gegi_daughter_history_input.py` exports a separate independent initial-Ba-137m
decay library from an explicitly selected, complete sealed forward block and
its retained prefix-acceptance receipt. It preserves all initial daughter roots
of that source family, including zero deposits, rather than choosing roots
against an observation or detector response. Its declaration kind is
`gegi_independent_initial_daughter_history_declaration_v1`; the resulting generic
library has `source_family: initial_Ba137m_inventory_decay`. The source-family
adapter keeps the pinned `transport/gegi_source_inventory.py` contract, original
scheduled clock/driver IDs and null new-Cs-parent identity. Its response origin
is the daughter death; internal descendants/deposits remain at their original
relative times, without sampling another Ba lifetime.

```text
python -B tools/gegi_daughter_history_input.py declare --block .local/my-independent-prefix/b000000 --acceptance .local/my-independent-prefix/acceptance.json --library-id my-initial-ba --output .local/my-initial-ba/declaration.json
python -B tools/gegi_daughter_history_input.py export --declaration .local/my-initial-ba/declaration.json --output .local/my-initial-ba/library
```

The APIs are `declare(root, block_directory, acceptance_binding, output,
library_id=...)` and `export_completed(root, declaration_binding, output)`.
The actual preselected500-root block retained all230 initial-Ba roots:
225 zero-deposit roots and5 nonzero roots/5 drift groups with97 positive Ge
rows; the complete original block's229 Cs/41 Co roots remain provenance, not
members of this daughter denominator. Export and measure loading completed.
A separate native calculation completed all5 groups with qualified responses
in42.3843693s using existing fields; it did not repeat Co/Cs native work or run
new transport, noise or scoring. The native-bound library is
`.local/gegi-reconstruction-v1/m3-candidates-dec03/initial-ba137m-library-dec05/native/library.json`.
All230 roots retain positive1/230 mark mass; missing required response remains
unknown. Neither this export nor its native support is a source likelihood.

`gegi_inventory_population.py` adds this initial stock to a separately bound
new-parent population. Its declaration kind is
`gegi_initial_inventory_and_parent_population_model_v1`, with
`clock: acquisition_absolute_ns`, `parent_population: {ref,sha256}` and
`inventories: [{id, associated_cs_source_id, library:{ref,sha256},
initial_time_ns, decay_interval_ns:[lo,hi]}]`. Each stock binds the original
pinned inventory contract and its Cs source activity/position; new Cs parents
start no earlier than its initialization. The original initial-stock mean
Nbar and decay rate lambda are reused, with no new nuclear data query. The
Poisson initial count is marginalized: expected deaths in the finite interval
are `Nbar * exp(-lambda*(lo-t0)) * [-expm1(-lambda*(hi-lo))]`, with times in ns.
The module draws that Poisson death count and its conditioned exponential
death times, then complete daughter marks including zeros. It does not draw an
initial count a second time or add another isomer lifetime. New Cs parents keep
their own delayed daughters, separately from the initial stock.

```text
python -B tools/gegi_inventory_population.py admit --declaration .local/my-inventory/model.json --output .local/my-inventory/admission.json
python -B tools/gegi_inventory_population.py sample --declaration .local/my-inventory/model.json --output .local/my-inventory/draw --seed DECLARED_UINT64_SEED
```

`admit(root, declaration_binding)` performs no sampling. Explicit
`sample_population(root, declaration_binding, output_directory, seed=...,
new_parent_roster_binding=None)` saves the joint roster with separate parent and
daughter identities/counts. `--new-parent-roster PATH` may explicitly reuse a
saved roster of the exact same new-parent model. `InventoryPopulationResponseReader`
has the same saved-roster `sample(..., times_from_trigger_ns, trigger_time_ns=...)`
shape as the parent reader, adding every complete family once before common
electronics/noise/ADC. Any missing family makes the entire response unknown.
`InventoryPopulationContext` and `evaluate_selection` are explicit per-window
conditional interfaces with their own target; startup/single-parent scores and
normalizers are not reused. Finite birth/death intervals omit undeclared
histories. A declared nuclear initial inventory does not establish a stationary
electronic history, a complete acquisition, source accuracy or coverage.

`gegi_population_joint_adc.py` supplies a different, given-population joint
finite-window target with deterministic quiet electronics. Explicitly pass
`electronic_initial_state={kind:'quiet_zero_at_t0',t0_ns:...}` to
`load_observations(root, archive_binding, all_selected_original_ids, ...)` and
`JointPopulationADC(root, observation, population_response_binding, mean_V, ...)`.
It binds all original windows, deduplicates absolute channel/sample variables
and requires overlapping codes to agree. Sample the authenticated complete
population on `observation['absolute_sample_times_ns']` (for example using
`trigger_time_ns=0`), then save/bind its receipt and unchanged mean. All parent
origins, inventory initialization/deaths and observed samples must be at or
after the independently declared electronic t0; it is not inferred from a
nuclear inventory. The original acquisition baseline is a fixed known selector
covariate; its full-acquisition estimation process is not reconstructed.
Factor receipts retain the exact full response-file binding, identity digest and
small clock/shape/mean/native/count summary; complete family identities remain
in that bound original response, with constructor checks unchanged.

`joint.log_likelihood()` evaluates each union exact ADC bin once, including all
original pre frames, with no per-event tail nuisance or D(pre) conditioning.
`joint.evaluate_selection(count=..., seed=..., batch_size=32)` explicitly draws
new shared union noise once, slices each original context, and keeps the
intersection of its original-anchor decisions: any False dominates; otherwise
any unknown remains unknown. It retains every per-draw/per-ID raw decision,
joint flag, union-code hash and original noise seed/states. Use
`save_factor(root, new_output, result)` to save new receipts. This new
`gegi_quiet_start_population_union_adc_target_v1` must not reuse old conditional
ratios, noise or normalization. Unknown population response makes the joint
factor unknown. These are callable factors for one population, not an
integrated source likelihood, physical-event product or whole-acquisition
selector; source integration and stable source-position inference remain open.

The actual finite initial-inventory/new-parent response retained4052 complete
families:1824 new Cs parents,364 new Co parents and1864 initial-Ba deaths,
with0 unknown family responses. Original26/30/31 contributed their full81-frame
windows to one34×243 observed union. One given-population ADC evaluation gave
log probability−2521619625.000161; the explicitly declared4 shared-noise draws
all rejected the joint anchor intersection, with0 unknown decisions. This is
one fixed population and a4-draw selection estimate, not a proved zero selection
probability, a source integral or source-accuracy evidence. The original
responses, decisions, seed and initial failed-interface snapshot are retained.

`gegi_population_onset_kernels.py` binds existing Co numerical onset kernels and
separately declared Ba-only proposal fits. It defines no physical population
law, activity, guide weight or population sample count. `prepare(output,
target_population, co_arrival_plans, ba_library, reused_family_id=...,
fitted_family_id=..., selected_original_trigger_ids=...,
guide_local_bounds_ns=..., fit_config=None)` saves explicit bindings and fixed
fit bounds/configuration; `fit_barium(output)` performs only the declared new
fits with saved response means, and `assemble(output)` binds the complete
`gegi_population_onset_kernel_index_v1` index. All source libraries, parent
IDs/1/N masses including zeros, activities and inventory laws remain in the
separate target declaration. Each saved kernel keeps its normalized density,
original finite support and original trigger-to-absolute-clock translation;
its inner uniform fit reference is not the physical population prior.

```text
python -B tools/gegi_population_onset_kernels.py prepare --output .local/my-population-guides --target-population PHYSICAL_MODEL_JSON --ba-library DAUGHTER_LIBRARY_JSON --co-arrival-plan SAVED_CO_ARRIVAL_PLAN_JSON --reused-family-id CO_FAMILY_ID --fitted-family-id BA_INVENTORY_ID --selected-original-id ORIGINAL_ID --guide-lo-ns LOCAL_LO --guide-hi-ns LOCAL_HI
python -B tools/gegi_population_onset_kernels.py fit-barium --output .local/my-population-guides
python -B tools/gegi_population_onset_kernels.py assemble --output .local/my-population-guides
```

Repeat `--co-arrival-plan` and `--selected-original-id` for the full declared
group. The actual original26/30/31 preparation bound123 old Co kernels read-only
and completed15 new Ba fits, all with available Gaussian residual guidance,
in57.389468496s using422 saved-waveform objective queries. It assembled138
kernels without new transport, native responses, noise, random population draws
or exact ADC-probability scores. This is numerical proposal support, not new
physical source evidence, activity inference or a completed source integral.

`gegi_population_importance.py` proposes complete populations for the unchanged
new-Cs/Co plus initial-Ba target. Its primary declaration kind is
`gegi_inventory_population_palm_proposal_v1`, with exact `target_population` and
saved union `observation` bindings, explicit `epsilon` strictly between0 and1,
`guides` and one `anchor_groups` entry per full selected original-ID group member.
Each guide has `id`, `family_kind` (`new_parent` or `initial_inventory`),
`family_id`, `library_parent_id` and its normalized saved `kernel` binding.
Each anchor group has `id`, `original_trigger_id` and normalized nonnegative
`components: [{guide_id,mass}]`. Different groups must have disjoint marked-time
supports; overlapping assignment cannot be replaced by a product. Palm guides
have mixture masses, not Poisson intensities or physical source activities.

```text
python -B tools/gegi_population_importance.py admit --proposal .local/my-importance/proposal.json --output .local/my-importance/admission.json
python -B tools/gegi_population_importance.py sample --proposal .local/my-importance/proposal.json --output .local/my-importance/draw --seed DECLARED_UINT64_SEED
python -B tools/gegi_population_importance.py weight --proposal .local/my-importance/proposal.json --roster .local/my-importance/draw/roster.json --output .local/my-importance/saved-weight.json
```

The primary proposal is `Q=epsilon*P+(1-epsilon)*(P plus one guide per anchor
group)`. Sampling first chooses that branch, then draws a fresh complete prior
population; the guided branch adds exactly one complete-family guide mark per
group. All original1/N library marks, including zeros, remain in physicalP.
For the complete unlabelled patternX, let
`R_k = sum_x_in_X sum_j_in_group_k mass_j*f_j(x)/lambda_p(x)`, where lambda_p
is the original marked source/death intensity including1/N. The full weight is
`log(dP/dQ)=-log[epsilon+(1-epsilon)*product_k R_k]`. Generated guide labels do
not choose which physical points enter this sum. Inner onset-kernel uniform
reference weights are not substituted for the population intensity. Physical
activities, source positions, finite intervals and initial inventory do not
change, and no per-history ratio or guide mass becomes a fitted source weight.

The APIs are `admit(root, proposal_binding)`, `sample(root, proposal_binding,
output_directory, seed=..., prior_roster_binding=None)` and
`weight(root, proposal_binding, joint_roster_binding)`. Only explicit `sample`
draws populations; `admit` and `weight` read bound metadata. The output saves
fresh prior/guide streams, branch, complete daughter/new-parent rosters,
`importance.json` and `COMPLETE.json`. The already-scored4052-family baseline is
not an eligible fresh prior draw: external `prior_roster_binding` returns an
unsupported-reuse result, while exact same-proposal/seed checkpoints can resume.
No native, ADC probability, noise, source integral or numerical MCSE is computed
by this module.

A separate optional declaration,
`gegi_inventory_population_importance_proposal_v1`, uses
`expected_extra_count` per guide and the Poisson intensity
`q=p+sum(g_j*f_j)`. Only this distinct scheme uses
`log(dP/dQ)=G+sum_points log(p/q)`, with `G=sum(g_j)` and total unlabelled
intensities. That compensator is never applied to the primary Palm mixture.
Both proposals preserve the same full physical target and require fresh
independent sampling; neither establishes source accuracy or coverage.

`gegi_population_importance_integral.summarize(root, declaration)` performs
ordinary paired-population importance arithmetic on saved factors only. Use
kind `gegi_population_importance_integral_declaration_v1`, exact `proposal` and
`execution` bindings, and all predeclared `rows` with `id`, `population_seed`,
`noise_seed`, `weight`, `numerator` and `selection` bindings. The execution kind
is `gegi_predeclared_population_importance_integral_execution_v1`; it fixes the
full original-ID group, quiet-clock state, population count, per-population
noise count, every path and independent seed before execution. Missing rows
are not a smaller sample and unknown factors remain in the full denominator.

```text
python -B tools/gegi_population_importance_integral.py --declaration .local/my-importance/integral-declaration.json --output .local/my-importance/integral-result.json
```

The estimates are `Nhat=mean(w_i*L_i)` and `Shat=mean(w_i*K_i/M)`, divided by
the declared population count, never by the sum of weights. The saved ratio
requires positive known N/S estimates. First-order log-ratio Monte Carlo
standard error (MCSE) uses paired independent complete-population covariance;
M noise draws within one population are not M additional population replicates.
Boundary0/M or M/M frequencies retain their conditional-noise limitations, and
unknown completion envelopes are finite-estimator accounting, not confidence
intervals. The result kind is `gegi_population_importance_integral_v1`, with
status `numerically_unresolved_finite_importance_diagnostic`. Saved-factor
execution does not establish convergence, source-position accuracy or coverage;
the arithmetic command starts no sampling, native worker, ADC score or noise.

Register an independent saved-study manifest with `stages: []`, artifact role
`population_importance_integral` and
`source_model: finite_inventory_parent_population_joint_adc_importance` to
reopen this result in the existing Control result view. Keep its original
acquisition/archive and full selected IDs. Source points must come from the
target's parent declaration: the current model has Cs at[-40,0,40]mm and Co
at[40,0,40]mm; initial Ba is inventory at the Cs point, not a third source.
Do not copy an older Co-only study's source-point list. The reader binds the
common observation/model/quiet-clock operator and paired input rows, and shows
known N/S, ratio availability, MCSE, unknowns and scope separately from execution
completion. This covers the original ADC observations, not an M1 reconstruction
recovery of an unknown interaction fit.

`gegi_population_importance_run.py` is the shared portable execution entry for
new user-declared population studies. Supply a configuration with kind
`gegi_population_importance_run_configuration_v1`, exact `proposal`, `archive`
and `native_reference` bindings, `selected_original_trigger_ids`, explicit
`electronic_initial_state`, independent `population_seeds` and `noise_seeds`
lists, and positive `noise_count`. Both seed lists have the same length and all
2N uint64 values are distinct. The native reference may be any matching saved
document containing `native_response_identity` and `native_channels`; no old
case, source point or path is hard-coded. Optional fields are
`noise_batch_size` (default32), a `resources_before_execution` binding
and `save_family_voltage_products` (default false). The last option
retains compact voltage products during the original response sum.
It adds no extra response or noise draws. A completed aggregate waveform
cannot supply the missing family products later.

```text
python -B tools/gegi_population_importance_run.py prepare .local/my-population-run --config .local/my-population-run-config.json
python -B tools/gegi_population_importance_run.py run .local/my-population-run
python -B tools/gegi_population_importance_run.py stop .local/my-population-run
python -B tools/gegi_population_importance_run.py resume .local/my-population-run
python -B tools/gegi_population_importance_run.py status .local/my-population-run
```

`prepare(output, configuration, configuration_binding=...)` seals the config,
runtime/source identities and `execution-declaration.json` without sampling.
Explicit `run(output, resume=False, stop_requested=None, on_progress=None)`
performs the new proposal samples, shared saved-native response, joint ADC and
noise selection, then saved integral arithmetic. It starts no transport or
native solve. `request_stop(output)` uses the existing `stop.request` marker;
stop is cooperative at row/scientific-stage boundaries. `resume` clears only
that run's marker and reopens exact completed checkpoints under the same frozen
inputs/seeds. `status(output)` reads progress; states include prepared, running,
stopped, failed and completed. Row outputs preserve population/response/mean/N/S
checkpoints and unique failures, with final `integral-result.json` and
`COMPLETE.json`. Unknowns remain in the full declared denominator.

This portable runner is implemented. The reported scientific evidence from the
separately frozen local four-population execution is not a fresh execution of
this CLI. Its final result uses the same existing saved-study registration and
result card described above; no new UI panel or stage framework is introduced.

The fixed local four-population execution completed4 joint ADC scores and16
shared-noise draws with0 unknowns. Its known numerator log estimate was
−1513779581.1193979; all16 draws rejected the joint anchor intersection, so no
positive known selection estimate, ratio or paired log-ratio MCSE was available.

`gegi_population_selection_importance.py` supplies a separate numerical noise
proposal for that unchanged quiet-start union-ADC selector. For the complete
analog vector, use `q = alpha*p + (1-alpha)*g`, where `p` is the original
independent Gaussian law and `g` has the same sigma with mean equal to the
original signed observed codes times the ADC LSB. Draw one global mixture
label per union, then apply the existing digitizer and every original-anchor
selector. The exact full-mixture ratio `p/q` is stored in log space and bounded
by `1/alpha`; the guide is neither a new physical noise law nor bin truncation.
Ordinary weighted sums use the complete declared draw denominator. Unknown
decisions retain their weights; weighted estimates are not binomial frequencies
and must not be clipped to one or self-normalized.

`gegi_population_selection_refinement.py` reuses a completed population integral's
exact completion record, all original population rows, saved means, responses,
numerator scores and outer weights. Its separate output declares new noise
streams, positive `floor_mass`, fixed `count`, and `guide_scale=1` before draws.
It does not sample populations, recompute native responses, score the original
ADCs again or modify the old selection results. For example, replace every
uppercase argument with your bound local path or predeclared value:

```text
python -B tools/gegi_population_selection_refinement.py prepare --root PROJECT_ROOT --output NEW_LOCAL_OUTPUT --old-complete OLD_INTEGRAL_COMPLETE --count FIXED_DRAWS --floor-mass PRIOR_FRACTION --guide-scale 1 --batch-size BATCH_SIZE --noise-seed NEW_SEED_FOR_FIRST_POPULATION --noise-seed NEW_SEED_FOR_SECOND_POPULATION
python -B tools/gegi_population_selection_refinement.py run --root PROJECT_ROOT --output NEW_LOCAL_OUTPUT
python -B tools/gegi_population_selection_refinement.py aggregate --root PROJECT_ROOT --output NEW_LOCAL_OUTPUT
```

Supply one distinct new seed per original population in its saved order; the
two seed options above illustrate the syntax, not a required population count.
Ctrl-C cooperatively stops at a draw boundary. Repeat `run` for the same sealed
output to restore completed draws. Each checkpoint retains analog volts,
digitized codes, original decisions and generator states. `aggregate` reads only
completed new selection factors. Both outer estimates retain the original
population denominator; paired covariance uses complete populations as the
independent units. Weighted inner-noise variance is reported separately and is
not added again to that paired variance. Zero observed variance and unknown
contributions retain their limitations. Saved-result reopening uses the existing
advanced study registration, with the same physical source locations and original
IDs. This algorithm and any finite execution do not establish convergence,
source-position accuracy or confidence coverage.
The saved integral registered and reopened bound in Control for all original
26/30/31 with `stages: []`; original M1 reconstruction states were unchanged.
This remains numerically unresolved, and the finite zero selection estimate
does not establish a true zero probability.

`gegi_population_observed_cell.py evaluate --declaration DECLARATION --output
NEW_RESULT` derives a separate result from one saved weighted-population
selection refinement. Bind `source_refinement`, `target_population`,
`observation`, `electronic_initial_state` and the full ordered
`selected_original_trigger_ids`, with admission
`evaluate_original_observed_union_at_all_fixed_anchors`. It evaluates the
original observed code union once against the same fixed-anchor selector and
covariates. Only a known-true intersection admits the exact decomposition
`P(A) = P(Y) + P(A outside the observed code cell)`: the saved numerator supplies
`P(Y)`, and the saved weighted noise draws contribute only outside that cell.
False or unknown admission remains unsupported and can still be reopened with
its decisions. This creates no new noise, native response or ADC score, changes
no physical target, and does not cap a ratio or establish convergence. Use the
existing saved-study registration with role `population_observed_cell` and
`stages: []`, preserving the original model, source points and all original IDs.
The saved three-anchor admission was known true and its independent result
registered and reopened as `corrected-population-observed-cell` for original
26/30/31. It remains `numerically_unresolved_observed_cell_selection`; reopening
does not repeat the admission or any saved noise selector.

`gegi_population_noise_factorization.py factorize --declaration DECLARATION
--output NEW_RESULT` reuses the saved `observed_cell` and `source_refinement`,
with the same target, observation, quiet state and complete original-ID group.
Declare estimator `distinct_original_noise_rows_component_marginals_with_observed_cell`.
Given each complete population, overlapping windows form connected components;
only disjoint ADC columns have independent target noise. The original joint
proposal can share a mixture label, so each component uses its actual marginal
proposal density. The product uses distinct original noise-row indices and the
falling-factorial denominator `(M)_K`. These tuples are saved-data combinations,
not new draws or independent populations: paired error still uses the original
outer population count. The exact observed-code cell and all unknowns remain.
Unsupported proposal/component/count conditions are saved explicitly. Register
with role `population_noise_factorization` and `stages: []`; no admission,
native response, ADC score, noise selector or old normalization is repeated.
This conditional noise decomposition does not assert physical event independence
or establish convergence or source accuracy.
The saved result has registered and reopened as
`corrected-population-noise-factorization`, retaining original26/30/31, three
components, four original noise rows per population and four outer populations.
Its status remains `numerically_unresolved_conditional_noise_factorization`.

`gegi_population_anchor_ownership.py certify --declaration DECLARATION --output
NEW_RESULT` exports the existing fixed-anchor metadata proof for every saved
population, original noise draw and anchor. Declare scope
`all_saved_population_noise_anchor_decisions`, the exact `source_refinement`,
target/observation/archive bindings, full ordered original IDs and quiet state.
The separate certificate retains every original flag, noise binding, seed and
selected/unknown/unattempted count. It neither runs the selector nor replaces
old flags, normalization sums, log ratios or Monte Carlo standard errors.
Save and reopen with role `population_anchor_ownership`, the existing model and
`stages: []`. A proved non-anchor is metadata evidence; this certificate alone
does not remove unknown contributions from any sealed scientific estimate or
establish source accuracy.
The metadata certificate saved and reopened as
`corrected-population-anchor-ownership` retains four populations, 16 original
noise draws and 48 anchors. One originally unknown anchor is proved not to be
the original anchor; 47 known decisions are unchanged. The certificate has zero
remaining unknown anchor decisions, while all sealed scientific sums and error
estimates remain unchanged.

`gegi_population_anchor_refinement.py refine --declaration DECLARATION --output
NEW_RESULT` separately consumes the saved noise-factorization `source_result`
and `anchor_ownership` certificates. Only complete native/noise coverage with
every original unknown component slot certified false can remove a population's
unknown selection upper; partial or missing evidence preserves its old upper.
Known numerator/selection terms, point log ratio, concentration and the entire
paired-error snapshot are copied unchanged. The historical paired error is not
a new convergence result. Register role `population_anchor_refinement` with
`stages: []` and all original IDs. This path repeats no proof, marginal density,
dynamic program, selector, noise, native response or old normalization; a tighter
unknown envelope still does not establish source accuracy or coverage.
The separate result registered and reopened as
`corrected-population-anchor-refinement` for original26/30/31 has no remaining
unknown population upper; its known point and complete historical paired-error
snapshot are unchanged, with status
`anchor_selection_boundary_refined_numerically_unresolved`.

`gegi_population_projected_noise_runner.py` prepares and runs a separately
declared noise proposal on the same saved complete populations. `prepare`
requires `--output`, exact `--source-refinement-ref/--source-refinement-sha256`
and `--observed-cell-ref/--observed-cell-sha256` pairs, explicit positive
`--count`, `--floor-mass` strictly between zero and one, `--batch-size`, and one
`--noise-seed POPULATION_ID=UINT64` per original population. Use
`run --output OUTPUT`, `stop --output OUTPUT`, and `run --output OUTPUT --resume`
to continue only that plan; saved completed draws and generator states are reused.
The API is `prepare(root, output, *, source_refinement, observed_cell, count,
floor_mass, noise_seeds, batch_size)` and `run(root, output, *, stop=None,
resume=False)`. The global full-support Gaussian mixture projects only its
guidance mean onto the original two face sums; covariance, all34 channels,
quantization and the full selector remain unchanged. This is the distinct
`gaussian_floor_face_sum_projected_union_shift_v1` proposal. It keeps the exact
saved observed-code mass and estimates only its outside-cell remainder using
new explicitly seeded noise; no old noise is reweighted and no native mean or
ADC numerator is recalculated. Native-unknown populations retain their full
unknown bound. Reopen completed results with role `population_projected_noise`
and `stages: []`; the result binds its plan. Paired error still uses complete
populations, and a projected guidance mean alone establishes neither variance
improvement, convergence nor source accuracy.
The fixed four-population, 16-new-draw result has registered and reopened as
`corrected-population-projected-noise` for original26/30/31. It retains
`numerically_unresolved_projected_noise_selection`; saved small error values
are not precision or stability evidence.

`gegi_paired_log_moments.py refine --declaration DECLARATION --output NEW_RESULT`
reads an explicitly bound completed projected-noise `source_result`. It keeps
all original populations, rows, numerator/selection estimates, point ratio and
concentration, while saving a separate paired-error correction and the original
error snapshot. The derived `numerical_error` is the correction;
`original_numerical_error` is the unchanged historical object. Relative
max-shift normalization and signed-log influences
avoid subtracting huge absolute log means; logarithmic variance/MCSE and linear
underflow remain distinct from a genuinely zero empirical variance. Reopen with
role `paired_log_moments` and `stages: []`. No scientific draw, score, selector,
proof, dynamic program or old normalization is repeated. Tiny empirical error
or linear underflow still does not establish calibrated precision or convergence.
The separate correction registered and reopened as
`corrected-population-projected-stable-paired` for original26/30/31 retains
`numerically_unresolved_stable_paired_log_moments`. Its finite logarithmic error
and true linear-underflow flag are preserved; empirical variance is not zero.

`gegi_population_activity_profile.py profile --declaration DECLARATION --output
NEW_RESULT` computes an explicit finite activity grid from one completed saved
weighted-population selection refinement. Its declaration kind is
`gegi_saved_population_activity_profile_v1_declaration`, with exact bindings
`source_refinement` and `target_population`, the full ordered
`selected_original_trigger_ids`, and `activity_grid` entries
`{id, source_activity_scales:[{source_id, scale}]}`. Supply a positive scale for
every nuclear source in original order and include the all-one baseline.
Activities are reported in Bq. Initial Ba inventory scales only with its
declared associated Cs source.

If the original target includes external monoenergetic photon backgrounds,
each grid point also needs `photon_rate_scales` with one `{source_id, scale}`
entry per emission source in its original order. Keep both lists separate.
Each photon scale multiplies its own saved positive emission rate in
photons per second. Retain the original photon energy, position, emission
origin, complete mark library, zero deposits and failures. The legacy
population count `new_source_parent_decays` includes all new origins.
Use the separate families for decay and emission counts. An isotope-only
population cannot acquire a new background by rate scaling. The existing
zero-mark marginal operator also requires its original support and executed
code evidence. It cannot silently replace a missing joint target.
Control exposes `Save joint rate profile` only on a registered weighted
selection result with both nuclear and external photon components. Enter
a new study name and add explicitly named positive multipliers for all
sources. The fixed all-one row preserves the original rates. Reopening
the saved result reads the declared grid and its complete populations.

An optional `background_prior` integrates uncertainty in the photon
rates. Use kind `common_external_rate_prior_before_observation` and
`components` containing `photon_rate_scales` and a positive `mass` for
each distinct vector. The masses sum to one. Declare this law before
observing the group. In Control the option is initially off. Fill the
complete grid with the same set of two or more external rate vectors for
every nuclear setting. One vector applies to the whole acquisition.
The density ratio for each saved population is the prior-weighted sum
of the complete component density ratios, including the compensator for
each rate. Apply it to numerator, selection and both unknown bounds before
dividing the original population means. Keep individual component results
and the shared-population covariance. The zero-mark consumer inherits the
same law and uses its own nonzero intensities. No nominal rate is inferred.
The complete marked-Poisson density ratio includes all zero and nonzero marks
and inventory counts, reweighting both numerator and selection against the
unchanged original proposal and population denominator. No population, native,
ADC score or noise is generated again, and conditioned ratios are not averaged.
The API is `summarize(root, declaration)` or
`write_profile(root, declaration_path, output)` for a separately saved result.
Register it through the existing Advanced saved-study entry with role
`population_activity_profile`, `stages: []`, the original acquisition/source
points and `finite_inventory_parent_population_joint_adc_importance` model.
Control retains every original ID, explicit activity point, known/unknown terms,
paired population error and cross-grid covariance. Grid points share the same
saved samples. The baseline preserves original rows and aggregates exactly.
For new profiles the grid comparison shifts the original log contributions
before adding the count-dependent rate corrections. Common compensators
cancel only inside the conditional contrasts and normalized influences.
Subtract influences within each original population in signed log space
before summing their squares. A missing linear value with an underflow
flag retains its natural logarithm. Historical grids keep their original
covariance and numerical limits. Never regenerate them to change this field.
This remains a numerically unresolved finite-grid diagnostic, without a best
source, activity estimate or uncertainty/coverage claim.
The fixed five-point saved profile has been registered and reopened as
`corrected-population-activity-profile` for original26/30/31 with `stages: []`;
no new populations, native responses, noise or ADC scores were generated.

`gegi_population_zero_marginal.py profile --declaration DECLARATION --output
NEW_RESULT` separately integrates the zero-deposit Poisson marks from the saved
activity profile when the bound proposal guides contain only nonzero marks and
the shared response depends only on their summed mean. Bind the original
`activity_profile`, `source_refinement`, `target_population`, full ordered IDs
and unchanged finite activity grid. Every original zero ID and census remains
recorded; rate correction then uses the complete nonzero count and integrated
nonzero intensity. Failed or unavailable nonzero responses remain unknown, and
late nonzero groups are not deleted. Save and reopen with the existing model,
`stages: []` and artifact role `population_zero_marginal`. This is exact analytic
marginalization under the bound model, not evidence of improved convergence,
source precision or coverage, and it creates no new simulated populations or
native/noise/ADC calculations.
The fixed five-point saved result has registered and reopened as
`corrected-population-zero-marginal` for the complete original26/30/31 group;
its scientific status remains `numerically_unresolved_zero_marginal_activity_profile`.

`gegi_photon_chain_prepare.py prepare --declaration DECLARATION --output NEW_JSON`
prepares one caller-declared ordered single-photon chain. The declaration kind
is `gegi_ordered_photon_chain_preparation_v1_declaration`; bind
`physical_context_experiment`, its exact `geometry`, and an existing
`native_request`, then explicitly supply `source_mm`, `source_id`,
`incident_keV`, `vertices_mm`, `atom_index`, `branch`, `history_id`, `event_id`,
`group_id`, `horizon_ns` and `azimuth_samples` (`last_deposit_keV` for escape).
The API is `prepare(root, declaration_path, output)`. It reuses the existing
physical-context loader's kernel, rates, GDML and passive-source inputs without
loading the old measured fit or ADC. Every vertex, energy and cumulative L/c
clock stays in the artifact; the explicit horizon must cover the whole chain.
Native-group metadata requires the actual geometry/model coordinate proof;
physical-zero or unavailable inputs never receive fabricated waveforms.
Reopen with role `photon_chain_preparation`, model
`fixed_order_empirical_first_kn_single_photon_chain` and `stages: []`.
Original IDs attached to the study are context provenance only. This prepares
neither a new native/transport/ADC run nor a chain-length/order mixture, complete
nuclear decay, observed-event reconstruction or source inference.

`gegi_photon_chain_native.py collect --prepared PREPARED_JSON --output NEW_ROOT`
is the explicit single-worker native step; API `collect(root, prepared_path,
output)`. It reads only the sealed prepared metadata and exact existing native
request, with reuse-only cached fields and the original model/coordinate proof.
The Windows native host needs no photon-density/SciPy import. Each complete
group is one normal event-store transaction; the same input hash reuses saved
success or failure without a new worker. Terminal completion and the existing
pulse preparation qualify all34 signals. Zero or unsupported input starts no
worker and creates no zero waveform; native-unavailable results stay unknown.
The independent root contains plan/request, native.sqlite, actual readiness when
a worker ran, progress and COMPLETE provenance. No transport, noise or ADC runs.
Reopen role `photon_chain_native` with the same fixed-chain model and `stages: []`;
native qualification does not resolve a physically unknown density or reconstruct
the context candidate IDs.

`gegi_photon_chain_adc.py score --declaration DECLARATION --output NEW_ROOT`
explicitly evaluates one fixed-chain conditional factor; API
`score(root, declaration_path, output)`. Declaration kind
`gegi_fixed_photon_chain_adc_factor_v1_declaration` requires exact
`native_complete` and `full_context_prepared` bindings, the same
`original_trigger_id`, explicit `first_interaction_onset_absolute_ns`, original
`onset_support_ns`, increasing `quadrature_orders` and positive
`quadrature_log_tolerance`. The existing candidate reader and observed-context
arrays retain all34 original ADC channels, pre frames, clock, anchor, readout
covariates and native/calibration identity. The chain response includes its
known pre-frame mean once; saved pre evidence is extracted from the same
quadrature. `arrays.npz` keeps the codes/times and only an available real mean;
missing native input stays unknown with no mean, and unreadable observations
retain the declared ID without fabricated arrays. Use the existing SciPy
environment for this explicit score command. Imports and saved-result
registration never run it. Reopen role `photon_chain_adc` with the fixed-chain
model, original acquisition bindings/IDs and `stages: []`. Physical density and
all priors remain metadata: no source ratio, event recovery, group product,
posterior or accuracy is inferred. This entry is implemented without a new
score/noise/native execution as a release requirement.

`gegi_passive_photon_prepare.py` supplies a separate declared passive-scatter
route. Its declaration kind is
`gegi_declared_passive_photon_chain_preparation_v1_declaration`, with
`source_model: one_passive_compton_then_active_kn_absorption_chain` and
`branch: absorption`. Required inputs are exact `geometry`,
`physical_context_experiment` (including every original Ge `rate_tables`
binding), `passive_rates` as an explicit list of receipts, and `native_request`.
Declare `source_mm`, one Al/air `passive_mm`, ordered `active_vertices_mm`
(N>=1), `incident_keV`, `source_id`, `history_id`, `event_id`, `group_id` and
`horizon_ns`. The horizon must cover all active native step offsets. The
canonical asset/geometry and original external-source screen are reused;
unknown boundaries, missing rates and native failures are not zero inputs.

```text
python -B tools/gegi_passive_photon_prepare.py prepare --declaration PASSIVE_CHAIN_DECLARATION_JSON --output NEW_PREPARED_JSON
python -B tools/gegi_photon_chain_native.py collect --prepared NEW_PREPARED_JSON --output NEW_NATIVE_ROOT
python -B tools/gegi_photon_chain_adc.py score --declaration FIXED_ADC_DECLARATION_JSON --output NEW_ADC_ROOT
```

Reopen prepared/native artifacts through `passive_photon_preparation` and
`passive_photon_native`, using that distinct source model and all study IDs.
The collector and response reader accept their real passive prepared/native
kinds; no artifact is relabeled as an empirical-first active-only chain.
The fixed ADC declaration keeps the existing
`gegi_fixed_photon_chain_adc_factor_v1_declaration` contract above. For this
route, `first_interaction_onset_absolute_ns` explicitly means the first ACTIVE
Ge interaction. The native pulse already includes the later active L/c offsets;
do not add source/passive-to-active flight or the original trigger twice.
The native history clock is `first_active_interaction_relative_ns`, with N
active interaction offsets.
The complete passive energy loss, all positions and the full flight clock stay
in the physical ledger, while only active Ge deposits enter native drift.

The same explicit preparation command accepts a distinct
`source_model: one_passive_compton_then_active_kn_directed_escape_chain`
with `branch: escape` and `escape_direction` as a three-component unit vector
in the canonical world frame. The last active interaction now deposits only
its Compton recoil. The outgoing photon must survive from there to the first
world face through every traversed material. The exit endpoint is a boundary
crossing, never an additional interaction. The resulting density is against
the same spatial measure times outgoing solid angle, in
`mm^(-3*(N+1)) sr^(-1)`. Multiply the terminal Compton rate by its normalized
angular density and exit survival. There is no additional inverse-square
factor at the boundary. The outgoing flight time stays outside native drift.
Integrate over exit directions before comparing with a spatial absorption
measure. A single directed density cannot be used as an escape probability.

To reuse a known absorption path, also bind its `incidence_prepared` by
reference and SHA256, preserve the complete input tables and source, and
declare a different history ID. All original incident legs and preterminal
scatters are read directly. The final absorption deposit and old native
waveform cannot substitute for an escape response. Reopen using the passive
roles above and the directed escape model. A known all-zero active recoil
ledger retains its separate no-native-input status.

For uncollided incidence use the same explicit preparation interface
with `passive_mm` set to JSON null **and** the distinct source model
`uncollided_incidence_active_kn_absorption_chain` or
`uncollided_incidence_active_kn_directed_escape_chain`. The direct model
retains the complete material attenuation even along the first leg. Its
first point is already active Ge at relative time zero. There is no
passive interaction rate, volume element, recoil or negative time index.
For N active vertices the density is per emitted photon per mm^(3N)
before any outgoing angle or energy measure. Do not add spatial densities
of different dimensions before integrating the extra vertex. Keep the
older empirical first-atom model separate. The direct terminal response
and integral use `uncollided_incidence_active_kn_competing_terminals`.
For a single active vertex the incoming axis begins at the source.

For the same saved recoil, `gegi_passive_escape_energy.py` integrates the
unobserved azimuth by periodic quadrature. Use a declaration of kind
`gegi_passive_fixed_escape_energy_v1_declaration` with `directed_prepared`
(ref and SHA256), the exact saved `outgoing_keV` and integer
`azimuth_points`. The prepared ray supplies phase zero. The other rays
rotate about the final incoming direction using the same energy and all
material paths to the world boundary. The factor converting per steradian
to per keV is 2π times the electron rest energy divided by outgoing energy
squared, applied to the unattenuated density before averaging survival.
Unknown survival contributes [0,1] with the original quadrature weight.
The resulting bounds exclude discretization error. Register the saved result
as `passive_escape_energy` with its directed source model and `stages: []`.

```text
python -B tools/gegi_passive_escape_energy.py --declaration EXIT_ENERGY_DECLARATION_JSON --output NEW_ENERGY_JSON
```

To compare absorption and fixed-energy escape on a shared analog clock,
use `gegi_passive_terminal_response_v1_declaration` with `absorption_native`
and a nonempty `escape_nodes` array. Each node binds `native` (the matching
COMPLETE.json) and `energy` (the azimuth result) by ref and SHA256. Use
distinct increasing outgoing energies at the same saved incidence. Set
`first_active_absolute_ns`, `reference_time_ns` and the full increasing
`sample_times_from_reference_ns`. Both the source flight and the outgoing
flight stay outside the active clock. Each response retains its separate
receipt and 34-channel mean in volts, or an explicit unknown. Node 0 is
absorption. All later nodes are differential in outgoing keV. No implicit
bin widths or branch probabilities are assigned. Reopen the saved result
as `passive_terminal_response` with model
`one_passive_compton_then_active_kn_competing_terminals` and `stages: []`.

```text
python -B tools/gegi_passive_terminal_response.py --declaration TERMINAL_DECLARATION_JSON --output NEW_TERMINAL_JSON
```

For one measured context, first bind `anchor_admission` by ref and SHA256 to
the original full-context selection plan or the saved finite parent-history
plan. Supply the exact `original_trigger_id`, `full_context_prepared` binding
and `onset_support_ns`. The latter defines the pre-frame partition. It is
not a source onset prior. The parent plan can refer to another ID for its
native channels and cutoff. The selected ID always supplies its own codes,
trigger time, acquisition baseline and observed anchor. No selection
probability or source law from either earlier calculation is reused.

```text
python -B tools/gegi_passive_terminal_integral.py --declaration ANCHOR_JSON --clock-only
```

Use the resulting `reference_time_ns` and `sample_times_from_reference_ns`
in a separately specified physical terminal calculation, with an explicit
absolute first-active onset. The clock supplies no emission or vertex data.
For the score command, extend the anchor declaration with kind
`gegi_passive_terminal_integral_v1_declaration`, a bound `terminal_result`,
`outgoing_edge_fractions`, `quadrature_orders`, `quadrature_log_tolerance`,
`draws_per_node` and distinct uint64 `noise_seeds` in node order. Optionally
set `noise_batch_size` (default 256). The first seed is for absorption.

At incoming terminal energy E, map increasing edge fractions from 0 to 1
linearly onto [E/(1+2E/(m_e c²)), E] using the model's canonical electron
rest energy in keV. Every bin needs one explicit interior outgoing energy,
its full azimuth result and matching native waveform. Each per-keV density
is multiplied by its physical bin width once. Absorption has no bin width.
This is a tagged Riemann sum with unmeasured integration error. Do not
assign post hoc widths to the saved forward example.

For each node with physical weight w and scaled pre evidence D, sum w D P
for the full conditional ADC probability P and w D K/M for the fixed-anchor
selection frequency. Divide after adding all nodes. Keep unknown decisions
in M and retain missing D as unbounded. Empty sampled selection gives no
ratio. Finite results retain unresolved numerical and source status.

```text
python -B tools/gegi_passive_terminal_integral.py --declaration TERMINAL_INTEGRAL_JSON --output NEW_LOCAL_DIRECTORY
```

The same command resumes the identical plan with saved per-node conditional
factors, noise arrays and original-anchor decisions. Reopen COMPLETE.json
as `passive_terminal_integral` with the competing-terminal model, the same
candidate archive and selected IDs. Only the declared ID contributes to
that result. Neither a full group nor an independent-event model is implied.

For measured three-site incidence run each stage separately with
`python -B tools/gegi_incident_path_integral.py STAGE --declaration JSON --output LOCAL_PATH`.
Use bound project references (`ref`, `sha256`). Declaration kinds below
append the indicated suffix to `gegi_measured_incident_path_integral_v1`.

* `prepare` (`_declaration`, new directory) needs the measured finite-N
  initialization, original ID list and anchors, physical context, source
  points and provenance, positive normalized single-photon line masses,
  three active sites, direct/Al/air families, uniform time bounds relative
  to the trigger for either source emission or first active arrival, and
  proposal count, seed, position sigma, radial scale and mixture fraction.
  Model `fixed_three_active_direct_and_once_scattered_kn` uses all saved
  starts for numerical guidance. It assigns no physical mass to starts.
  Sum over six orderings with reciprocal summed proposal density
  1/sum(q(permuted positions)), retaining the original per-ID count.
  Direct paths use d³r for each active point. A single passive scatter
  additionally uses d³r at that vertex with its own proposal correction.
  Exterior samples retain zero mass. The uniform time density cancels
  its own proposal and source flight enters once.
  Optionally add a nonempty top-level `measured_position_guides` list.
  Each entry gives `original_trigger_id`, the bound `hypothesis_result`,
  its zero-based `alternative_index` and a bound `completion` for one
  measured position/onset fit. Each original alternative can be updated
  once. Omit the list to use the unchanged center mixture. Keep the entire
  original trigger group in either case.

  The fit records xyz in flight order. Preparation puts each xyz back in
  its original slot by index, even for repeated strip pairs. The plan
  retains the original center, the active proposal mean, the measured
  stopping status and the complete roster. Both sampling and the full
  six-permutation density use the updated mixture. The measured onset,
  energies and voltage residual supply no time draw, weight or selection
  factor. By default all three fitted sites must be active. For a
  partial proposal update declare `active_slots` on that entry, using
  the sorted zero-based original slot indices with positive energy.
  For example, `[1, 2]` updates only the last two numerical means
  and keeps the original centre for slot zero. That centre remains
  unmeasured. A mismatch with the actual positive slots, a missing
  completion or an ineligible fit leaves the group unavailable before
  sampling. Physical chain starts still require all three active sites.
  Conflicting identities and duplicate updates are refused. Resume and
  Control reopen the same bindings. The `position_guidance` summary follows
  the incidence, combined, phase and site-fit results.

  To allocate a separate share of draws to the listed fits, supply
  `proposal.measured_component` with a numerical `mass` strictly between
  zero and one and a positive `position_sigma_mm`. Each trigger needs a
  listed fit. The component samples these fits uniformly. The new scale
  applies only to their positive slots. Held slots retain the original
  centre and broad Gaussian width. The remaining mass uses the complete
  Gaussian and radial proposal. Each of the six ordered densities includes
  both components, regardless of which generated the point. Omit the
  component to keep the existing sampling stream. A saved draw keeps its
  original density.
* `requirements` (`_requirements_declaration`, new JSON file) takes
  `prepared` pointing to prepared.json and `passive_rates` receipts.
  Initialize only explicitly declared missing energies separately.
* `incidence` (`_incidence_declaration`, resumable directory) binds the
  same `prepared`, `requirements`, all original and added `passive_rates`,
  `native_request` and `horizon_ns`. Reopen COMPLETE.json in Control as
  `measured_incident_inputs`. A ready absorption input has no ADC score.
* `combine` (`_combination`) consumes `prepared` and a `factors` list
  of distinct original `index` and bound terminal COMPLETE.json under
  `terminal`. A missing factor remains unknown. Combine the pre-evidence
  weighted ADC and selection lanes separately before their ratio.
  Use `dependence=retain_dependence` for separate event factors. Only
  `isolated_independent_photons` with the original `observation_partition`
  and applicable isolation conditions permits the conditional product.
  Reopen as `measured_incident_integral`. No calibrated source uncertainty
  or physical independence is inferred by this operation.

### Shared Ge signals and measured terminal integration

Use a new local directory for each stage. Every declaration binds its
inputs by reference and SHA256. Preserve old plans and all failed nodes.
For a stopped calculation resume the same directory at its last saved
boundary with identical sources and inputs.

```text
pvpython -B tools/gegi_photon_chain_site_basis.py prepare --declaration SITE_JSON --output BASIS_DIR
pvpython -B tools/gegi_photon_chain_site_basis.py collect --output BASIS_DIR
python -B tools/gegi_incident_terminal.py prepare --declaration COLUMNS_JSON --output COLUMNS_DIR
python -B tools/gegi_incident_terminal.py score --declaration SCORE_JSON --output SCORE_DIR
python -B tools/gegi_incident_path_integral.py combine --declaration COMBINE_JSON --output SUM_JSON
python -B tools/gegi_incident_phase.py --declaration PHASE_JSON --output PHASE_DIR
```

Use the native Windows environment for the first two commands and the
existing scientific Python environment for subsequent arithmetic.
SITE_JSON kind `gegi_measured_incident_site_basis_v1_declaration`
takes `preparation_result` (incidence COMPLETE.json), `native_request`
and the original `horizon_ns`. The collector shares one cached-field
worker. Use `stop` with the same output directory to request a group
boundary stop and `collect --resume` to resume. The old complete-atom
declaration remains separate. Site reuse requires exact coordinates and
one native identity with diffusion and self-repulsion disabled. One real
500 keV deposition at time zero supplies all 34 signed channels per site.
Only the signal for that site scales by its own active deposit / 500 keV.
Never decompose a summed native group. Keep failures attached to every
affected path and all passive energy outside Ge drift.

COLUMNS_JSON kind `gegi_measured_incident_terminals_v1_prepare_declaration`
takes `site_basis` (basis COMPLETE.json), `energy_order` and
`azimuth_points`. At the original absolute first-active clock plus
each internal flight, the linear signal in volts is
`fixed_V + terminal_recoil_keV * last_V_per_keV`. Keep all samples including
the pre frames. Absorption deposits all remaining energy E. An escaping
photon with energy u deposits E − u in the last interaction. The open
energy interval is (E/(1+2E/m), E) with electron rest energy m in keV.
Use Gauss–Legendre weights in keV and periodic equal azimuths. The angular
density per steradian is converted with |d cos(theta)/du| = m/u². Replace
the last photoelectric coefficient by the Compton coefficient and include
exit attenuation to the world boundary. Unknown rays have survival in
[0,1]. The absorption point mass has no energy width. The columns output
lists new outgoing energies for the separately declared exact material
initializer. Never substitute a neighbouring key.

SCORE_JSON kind `gegi_measured_incident_terminals_v1_score_declaration`
binds `columns` (columns COMPLETE.json), original `prepared` draws and
extended `passive_rates`. Declare `first_noise_seed`, `draws_per_node`,
`quadrature_orders` and `quadrature_log_tolerance`. The latter pair
controls the residual-pole integration. Seed ordinals are
`first_noise_seed + (energy_order + 1) * original_term_index + node_index`
including reserved exterior indices. Apply the full nonlinear ADC and
original-anchor selection separately to each complete signal. Transfer
the exact `factors` and `prepared` entries of score COMPLETE.json to
COMBINE_JSON together with the explicit dependence choice above. An
empty sampled selection denominator makes the ratio unavailable.

PHASE_JSON kind `gegi_measured_incident_phase_v1_declaration` binds
`original` (SUM_JSON under retain_dependence), `scores` (score COMPLETE.json)
and `prepared`. Declare `dependence` as above with an explicit original
partition for the optional isolated-photon model. The per-event results
are always retained. This consumer applies only to a uniform first-active
onset spanning a whole number of ADC periods, with zero signal throughout
the same original pre frames. Conditional on the sampled phase within a
period, the whole-period index is discrete uniform. Include its original
contribution exactly once and average all indices separately in each
lane before division. Only the analog signal moves. Evaluate any exposed
tail from the sealed pulses. Reuse the existing pre integrals, residual
state and noise at each fixed sample, then quantize and evaluate the
original anchor for changed signals. Never shift observed ADC codes or
adopt a nearby trigger. The translated terms share noise and spatial
draws. Reopen phase COMPLETE.json as `measured_incident_phase`. No
new independent histories or evidence of convergence follow.

### Common-source positions and numerical uncertainty

In Control, open Results for a study bound to one measured period sum
or its site-energy comparison. Choose a separate study name and select
`Save common-source evidence`. This explicit action reads the original
integral and its period sum, saves a derived study and opens its results.
Reopening reuses the saved result. It starts no detector, noise or
selection job. The command-line equivalent for the result file is

```
python -B tools/gegi_incident_source.py --phase-result PHASE_DIR/COMPLETE.json --output NEW_JSON
```

The role is `measured_incident_common_source`. Bind the original archive,
ordered ID group, incident model and source points. Each row of the
source table holds one position fixed across every trigger. Positions are
in world mm and distances are Euclidean distances to the crystal centre
in the bound detector geometry. They describe the tested hypotheses.
The original and period-summed factors share draws. Keep them separate.
Only the declared isolated-photon model with a valid observation partition
and all event factors can give a joint conditional log ratio.

The numerical errors use one contribution per original outer draw in
each lane. Sum over orders, families, lines and terminals within each
draw before computing the paired log-ratio moments. Unknown terms keep
their original indices. Within one estimator, different trigger IDs use
separate numerical streams. Source comparisons subtract the two signed
influences at each shared draw before forming the variance. A single
outer draw cannot provide this error. No log difference is reported when
the paired error is unavailable. A numerical error on a log ratio supplies
no statistical interval on source location. This diagnostic preserves
unavailable location and uncertainty fields alongside the reasons.

For a separate conditional analysis, open the registered common-source
study. Control offers a finite estimate only when paired errors and another
saved common-source study exist. Supply a new name and explicitly select
the independent calculation on the same observations. Confirm exhaustive
support and enter each prior mass conditional on selection of the group and
the observed pre-trigger frames. Enter the requested probability in (0,1].
No prior or check is selected automatically.

The equivalent command is
`python -B tools/gegi_incident_finite_source.py --declaration DECLARATION --output NEW_JSON`.
Use kind `gegi_measured_incident_finite_source_v1_declaration`. The fields
`primary` and `independent_check` bind the two common-source results by
`ref` and `sha256`. Set `conditioned_prior.kind` to
`exhaustive_positions_given_selected_group_and_pre_frames`, include
`credible_mass` and supply `points` with each original `id`, `source_mm`
and positive `mass` in order, summing to one. A null prior or check
records unavailability. Reopen as `measured_incident_finite_source`.

Both runs need complete isolated-event factors, separate numerical
streams and the same observation and physical model. Compare each event,
joint log factor and paired source contrast. Individual Monte Carlo
standard errors must be positive and at most one. Differences must be
within twice the combined error. The check contributes no likelihood.
The primary period sum enters once per group with one prior mass per
position. Results retain unresolved pairs, the mean position and covariance,
mean crystal-centred distance and standard deviation, and discrete credible
sets including ties. Combine equal radii before constructing distance sets.
The mean distance can differ from the distance to the mean position.
Both runs use the same terminal quadrature. Its bias remains unassessed.
No continuous interval or experimental coverage follows from this analysis.

**Evidence from each original trigger** compares the first declared
position with each alternative. The log evidence is the log numerator
difference minus the log selection difference. For each lane keep
the saved offset, maximum shifted row and log relative sum separate
until summing all signed terms. This preserves small changes alongside
large common log factors within the precision of the saved terms.
The first position fixes the additive offset only. The posterior keeps
the declared prior and every trigger. The table also shows each trigger
stream's contribution to the numerical variance of the mean coordinates
and distance. Combine variances across streams, keeping paired positions
within a draw. These contributions describe integration noise.

For the complete population model the numerator and selection apply
to the entire sample union. A saved rate-grid contrast omits the
unchanged baseline maxima within one position. Restore each position's
own two maxima before forming any cross-position difference. Keep
the original conditional ratio, unknown bounds and row counts. The
shared readout supplies no independent per-trigger error components.
For comparisons between rate vectors, center each weighted population
column on a supported original row. Keep its baseline log weight and
rate correction apart until comparing totals. Use the same reference
rule independently for selection and readout, then apply the declared
pre-selection masses once.

**Position uncertainty at equal and different distances** groups the
original world positions at identical distances. The total mean squared
position spread equals the weighted sum of the within-radius position
variances and the variance of the conditional centres. The latter
depends on direction as well as distance. The distance variance uses
the actual radii, even when a conditional centre lies between positions.
The three covariances with distance use world x, y and z in that order.
The two integrations use their own conditional masses.

Open **Incidence, absorption and escape** on an eligible isolated-photon
result to compare the distribution after anchor selection with the one
after observing the codes. For each original trigger the six cells cross
direct incidence, aluminium scatter and air scatter with absorption and
escape. Multiple incident lines also give a joint line and path table.
The declared masses refer to emitted photons. Inferring isotope activities
requires the parent model. No cell assigns a path to a measured trigger.

For several triggers and several emitted energies, **Emission lines
and paths** gives the probability that every photon has one particular
energy, plus the probability of at least two distinct energies. These
alternatives partition the group. A common line may come from many
decays. Both location distributions use all six path cells at every
trigger and all original positions. The comparison keeps the same
selected-group prior and the same original denominators.

**Photon energy balance** uses the original physical node ledger in
keV. Absorption has zero outgoing energy. Escape retains the actual
outgoing photon energy and its original quadrature weight. Each shifted
clock uses the same physical ledger with its own readout and selection
mass. For each trigger the emitted energy equals the active Ge deposit,
passive recoil and escaping energy combined, up to rounding.

For the whole group, add the conditional means and variances at a
fixed source position under the isolated-photon assumption. Then mix
over positions, retaining the variance of those conditional means.
The numerical errors on means and changes use the original paired
draws, including the effects of every trigger on the common position.
They exclude the systematic error of the fixed integration rule.

Each term already contains the emitted line weight. Split its saved
period sum between absorption and escape using the relative node masses
in that lane. The escape energy width is already in the node. Sum all
orders, shifts and nodes within their original draw. For a group, form
the probability of at least one passive scatter or at least one escape
at each shared position before averaging over positions. Selection uses
the declared conditioned prior. Observed codes update both the path
fractions and the position weights. Paired errors retain these effects
on each original draw across positions. A one-sided sample leaves the
class probability numerically unresolved. The second integration
provides a separate estimate and shares the fixed quadrature rule.

Open **Position by incidence across the group** or **Position by terminal
outcome across the group** for the two conditional comparisons. All
direct and at least one passive scatter partition the first comparison.
All absorbed and at least one escape partition the second. Multiply
each position probability by its corresponding group fraction after
readout and normalize across the same positions. The second state
minus the first uses both estimates on the same original draw. Vary
one trigger's contribution at a time and retain the other triggers'
mean factors at that position. Both states retain the initial selection
denominator. No term supplies a measured path label or an extra event.
When either state lacks numerical support, the marginal result stays
available independently of this comparison.

**Which photons scatter and escape?** uses the six joint path masses
of each trigger at each position. A group can have neither process,
scattering only, escape only, both on distinct photons only, or at
least one photon with both processes. A photon with both takes
precedence even when other photons in the group scatter or escape.
One trigger in this isolated-photon model cannot realize the
distinct-photons alternative.

For the shared-photon probability given both processes, divide the
last mass by the sum of the last two after mixing positions. Each
position keeps its own selection denominator. The same draw contributes
to both alternatives and both integration stages before the variance
is formed. The conditional position summaries retain the joint masses
before normalizing across positions. These comparisons are descriptive
within the declared isolated-photon model.

The distance result also gives a central credible interval with endpoints
on the declared radii. Group equal radii first. Retain an entire boundary
atom when its cumulative probability reaches the tail limit. Each omitted
tail has at most half the probability outside the requested level. The
interval can include a low-probability radius absent from the highest-mass
set. The mass between endpoints comes solely from the declared support.

Both finite-position models also report the first-order Monte Carlo
standard error of the primary posterior means for X, Y, Z and distance
in mm. For a quantity f at position i, the derivative of its mean with
respect to the log likelihood is `p_i (f_i - mean(f))`. Multiply by the
saved paired influence of the original numerical draw, subtracting the
same reference influence from every position before summing. Add variances
only across separate numerical streams. Preserve zero empirical variance
and underflow as unavailable, except that a coordinate fixed by the
declared support is exactly constant. The check contributes no extra
observation or increase in sample size. These errors measure numerical
integration and stay separate from the posterior covariance and width.

### Projected selection on a saved rate grid

In a registered activity or zero-marginal profile open `Find matching
selections`. Choose a stable projected-noise result on the same original
populations and give the new study a distinct name. The read-only lookup
requires both inputs to be registered. Only `Save projected rates` forms
the derived quantities. Neither opening a study nor picking an option
launches transport, native response, a noise stream or a selector.

The file-based entry is
`python -B tools/gegi_population_rate_selection.py --declaration DECLARATION --output NEW_JSON --study NEW_STUDY_JSON`.
The declaration contains only `kind=gegi_saved_population_rate_selection_v1_declaration`,
`rate_profile` and `stable_selection`. Bind each input by project-relative
`ref` and `sha256`. The optional manifest registers as
`population_rate_selection` on the original acquisition.

The original complete or zero-marginal population factors and ADC numerators
remain fixed. A projected selection row already contains the admitted ADC
cell once and the weighted outside estimate over all declared noise draws.
Apply the saved population density ratio to the entire selection and its
unknown upper term. The same ratio is already in the saved numerator.
Preserve the projected noise count, streams and unknowns independently of
the original profile. The unit-rate point copies the projected result and
its stable paired error. Other points use the same population order and
signed influences for covariance and contrasts. An existing external-rate
marginal supplies its saved per-population mixture factors. Zero-mark
conditioning also requires the matching original response proof and
executed mean-only noise operator. A small error underflow or a log ratio
of zero cannot establish quantitative precision.

### A designated source on a shared population readout

Use this path when several decays or emissions contribute on the same
clock. Open a saved joint population study in Control and choose
`Load registered positions`. Select one observation and a designated
family. For a source containing several isotopes, select the families
at the same location before entering masses. Each position comes from
the source table of a registered calculation. Specify the primary result
and independent check per position.
Missing evidence remains visible. One projection, its stable error result
and rate points built on the same populations cannot count as independent
integrations. Other source locations stay fixed. Moving a Cs source also
requires a separately simulated initial Ba inventory at its new location.
Use `Record an unavailable position` for declared alternatives with no
registered calculation. Their absence keeps quantitative output unavailable.

The default `numerical_coupling` is `disjoint`. An explicitly declared
`paired_by_population` design instead requires the same ordered original
population IDs, population seeds, noise seeds and inner counts across
positions within each run. It subtracts the signed influences for each
paired population before estimating contrast uncertainty. Keep the actual
rosters and forward libraries distinct. The primary run and its independent
check still require disjoint streams across all positions. Partial matches,
missing paired errors or zero empirical contrast variance stay unresolved.

For an explicit roster, use
`python -B tools/gegi_population_position.py --declaration DECLARATION --output NEW_JSON --study NEW_STUDY_JSON`.
Register the optional manifest as a separate study. Use declaration kind
`gegi_joint_population_source_position_v1_declaration`. Set `family_id`
to the physical parent family ID. Bind `observation` to the original
deduplicated ADC observation, and `anchor_admission` to the existing
observed-cell result on the same selector or null if absent. Every file
binding uses project-relative `ref` and `sha256`. Each ordered member of
`positions` has a distinct hypothesis `id`, actual world `source_mm`,
`primary` and `independent_check`. Each lane contains a `result` binding
or an explicit `unavailable_reason`. For an activity profile, also name
one `rate_point_id` or `background_marginal_id`. Keep the complete
declared source roster and all original IDs, even when no result exists.

The optional `co_located_sources` lists the additional parents by
`family_id` and isotope `source_id`. Each needs its own complete forward
library at the declared point in both integrations. They share one
position prior and one observed readout. Preserve every separate decay
clock, rate and initial inventory. Omitting the list keeps the original
single-family comparison.

For unknown source strength choose `integrate the full rate grid` for
every available lane. Enter a positive prior mass for each saved rate
vector, summing to one. Missing positions remain explicit. All positions
and both runs must use the same physical rates and masses. In a file
declaration set `integrate_rates=true` beside each available `result`
and add a top-level `joint_rate_prior` with
`kind=common_joint_rate_prior_before_anchor_selection` and ordered
`components`. Each entry names its rate point `id`, `mass`,
`source_activities_Bq` (each `source_id`, `activity_Bq`) and
`photon_rates` (each `source_id`, `energy_keV`,
`emitted_photons_per_second`, or an empty list for nuclear-only inputs).
Use the original physical family IDs in both lists.

The rate law describes one whole acquisition at each position before
anchor selection. For each population, sum prior mass times the saved
density ratio over all rates. Multiply both original lanes and unknown
upper terms by that sum, then divide the two population means. This keeps
the rate dependence of the selection probability. The connected initial
Ba process follows its Cs rate in every component. If an external-rate
law already exists, its conditional masses must be preserved and enter
only once. The separately declared position prior below is conditional
on selection under this rate law.

If the coordinate is known independently, choose **Known location**
under **Position model**. Select the full grid and enter its prior
masses and the requested credible probability. The file equivalent
uses one entry in `positions`, a null `conditioned_prior`, disjoint
streams and a `known_position` object containing the matching
`position_id` and `credible_mass`. Supply the same `joint_rate_prior`
as above. A lone registered position never selects this mode implicitly.

Here the complete accepted codes imply selection. At the supplied site,
the posterior weight of a rate vector is proportional to its original
prior mass times its numerator. The selection-only distribution uses
the same masses times the selection factors. Do not divide each rate
weight by its own selection probability again. Missing admission or
independent evidence leaves rates unavailable. Optional library errors
apply to activities and history probabilities. The supplied coordinate
and distance do not enter position estimates or position coverage.

To compare a parent or external photon source with zero rate, select
**Add a zero-rate alternative** under the full rate grid. Choose a saved
vector, a new ID and the families to switch off. Enter a positive prior mass
for every vector, including the original grid. For a position comparison
only fixed backgrounds may be switched off. At a supplied location
the designated parent may also be switched off. In a file, append the complete vector
to `joint_rate_prior.components`, set `base_rate_id` to the original ID
and set the specified rates to zero Bq or zero photons/s. Keep every other rate,
energy and family in its original order. If an external photon prior
exists, it fixes the photon support. Include its entire support and
conditional masses at each new nuclear vector. Use at least two
distinct vectors in total.

For a disabled family with original integrated intensity Λ, the density
ratio against the original population is exp(Λ) for count zero and
exactly zero otherwise. The full model counts all marks. The saved
zero-marginal model uses its nonzero count and nonzero integrated
intensity, including nonzero marks outside the windows. Apply this rule
separately to the associated initial Ba deaths when switching off Cs.
The saved population, all original unknowns and both denominators stay
intact. No compatible samples in either lane leaves the comparison
unavailable. Control shows these counts even when no estimate is returned.

For each isotope that can be absent, sum over all rates and positions
where any parent of this isotope has positive activity. The resulting
probability includes the specified prior. **Compare complete rate vectors**
also shows the two alternatives and their log odds. The decision uses
the same paired errors and independent comparison as the full grid.
A vector with no active parents has undefined isotope shares. Its
probability and the presence comparisons remain in the calculation.
When several families use one isotope, the named on/off rows also
isolate each switchable family. A fixed background can therefore be
compared even when the localized source always emits the same isotope.
The pooled and named rows describe the same populations. Do not add them.
Photon emission is compared separately for each family at its bound
energy. A nonzero rate can still produce zero emissions in the window.
With deposits enabled, each optional source has three states. Its rate
is zero, its rate is positive without a deposit, or its rate is positive
with at least one deposit. Only the latter two depend on the selected
window or union. Include linked initial Ba deposits with Cs. Each original
population contributes its rate weights to the appropriate states.
Supporting row counts can overlap across the two no-deposit states.
Probabilities sum to one in each integration.

The separate conditional row gives the probability of a deposit given
a positive rate and the full recorded signal. Combine the positive-rate
terms over all positions before normalizing. The error uses the same
population for both terms and includes the selection weight. For the
zero-marginal law, the library error also accounts for changes in the
relative rates inside a population as the nonzero mark mass changes.
One-sided support leaves the empirical precision unresolved. These rows
describe simulated histories and do not identify the cause of a trigger.

For spatial estimates open **Compare complete rate vectors** to see
the position with and without each optional background. Sum the joint
probability over all matching rate cells at each site, then normalize
over positions within that state. The original priors and selection
already enter those cells. Differences between the two mean locations
and mean radii use the same underlying populations and shared libraries.
Each state retains its own position probabilities, covariance, central
distance interval and comparison with the second integration. These
are conditional results on the declared grid. Correlations in the prior
can also move the conditional means.

To study a saved rate point at a known location, select the original
model, one fixed point or a saved external-rate marginal. Request deposit
coincidences, readout timing or both. Use only `position_id` inside
`known_position` and omit `joint_rate_prior` and `credible_mass`.
Both integrations must describe the same rate model. The display keeps
the physical units, original population counts, unknowns and source
bindings. The complete rows remain in the saved result.
The all-one rate point retains the original population law. It can be
compared with a direct estimate of that law only on independent streams.
Reopening the same original populations under two names adds no evidence.

When comparing unknown positions, use a null `conditioned_prior` for
diagnostics. For a quantitative position result
use `kind=exhaustive_positions_given_joint_anchor_selection` and provide
the ordered `points` and `credible_mass` as in the finite-source workflow.
Here all observed pre-trigger samples enter the joint ADC factor. The
prior conditions only on joint anchor acceptance. The isolated-photon
prior conditions on pre-trigger frames as well and cannot be substituted.
The second numerical integration never contributes another observation.

The numerical checks retain all unknown bounds and disallow promotion
of missing, concentrated or incompatible evidence. A known log cell ratio
above zero stays recorded, with its physical inconsistency flagged.
Only stable paired errors on complete populations can support quantitative
output. Compare the joint scores and position contrasts with the existing
numerical limits. Inference is conditional on finite forward libraries.

When the original transport design supports it, set
`library_sampling_law=independent_uniform_complete_mark_libraries`.
`gegi_population_library_error.py` propagates finite library sampling
error to the position and distance means. At fixed proposal, the score
for original parent j is M times its count minus the family total for
a library of size M. The zero-marginal version uses the positive marks
and the rate-dependent exposure term from the saved zero proof. A
shared library contributes once across all positions and families.
For position log odds, difference the two effects of each original
mark before squaring. The radius comparison pools its positions first.
Distinct libraries that share a seed, truth file or record set leave
this error unavailable. Keep it separate from integration error and
posterior spread. Experimental accuracy remains unassessed.

For simulated deposit coincidences, tick **Show coincident energy
deposits** or set `deposit_coincidences=true` in a joint position
declaration. This optional summary uses the complete population histories
and the original position posterior. An unavailable position keeps the
summary unavailable. The first and last actual sample instants delimit
each closed span in ns. Earlier pulses still enter the saved readout.
The summaries count positive Ge deposits in those spans, without
attributing a measured trigger to any of them.

**Energy deposited in germanium** averages the original positive steps
in keV for each complete family. Include zero-deposit draws. A step in
two windows enters each window and only once in the union. Total energy
is formed within each population before estimating its sampling error.
These energies come directly from the saved transport marks and require
no voltage products.
For cobalt, the two original photon lines, unresolved line ancestry
and all remaining steps partition each family total. Without common
birth windows only the family total is available. For new Cs-137 the
energy partition separates direct branches, explicit Ba-137m
descendants and the remaining steps. The initial inventory has a
separate family total, including when it shares an activity parameter
with a new Cs source. A secondary shower stays on its original branch.
Only the family totals enter the combined energy.

Each drawn parent, external photon or initial inventory death counts
once per span. Drawing the same mark twice represents two occurrences.
Within one history, the photon count tracks distinct photon branches
emitted along the nuclear chain. Secondary showers keep their ancestral
branch. This measures simulated ancestry, not cascade calibration.

The designated group includes the named source, its co-located
families and linked initial inventories. For an unknown location,
compare the positions conditional on any designated deposit in the
union and on none. With timing enabled a second comparison requires
the deposited step to be in the original response group still in
drift at that window's trigger. Use steps through the trigger only.
A population enters each side at most once. Reweight its readout
numerator and retain the original joint selection denominator.
Both comparisons keep the marginal result and use the paired
populations for changes in coordinates and distance. An unsupported
state at any location leaves the comparison unavailable.

For multiple families, every population falls into one of three cases
within each window or its union. It has no deposit, deposits from one
specified family alone, or deposits from multiple families. Repeated
births of the same family still count as one family. New Cs parents and
initial Ba daughters keep distinct identities even though their rates
are linked. Rows for a family together with others can overlap. Presence
in every window allows different occurrences of that family. None of
these indicators requires the drift spans to overlap at one sample.
For a new Cs-137 parent only an explicit Ba-137m ancestor (1000561371)
of the depositing track identifies a daughter descendant. Among other
steps, the direct branch requires a non-ion child of the original Cs
track. Descendants of that child stay on the branch. An untagged step
alone gives no timing or branch assignment.

For each later window the Cs rows combine all earlier windows whose
last sample precedes its first sample. The selector lists their original
IDs. Compare the direct branches in those earlier spans with the later
Ba descendants using the new parent occurrence IDs. The same population
can contain both same-parent and different-parent pairs. Initial Ba
deaths have a separate row and use their sampled death time once.

The conditional Cs row asks whether at least one direct branch and a
later identified Ba descendant share a new parent. Its denominator is
the union of the ordered pair indicators, including initial inventory.
A population with several pairings enters once. The cobalt row uses
only resolved populations with deposits from both lines, including
populations that exhibit both shared and separate parents. Each
conditional probability combines the numerator and denominator over
all positions before division. A missing denominator stays unavailable.
Keep the numerical and shared library errors on this same ratio.

For a spatial study, the shared-parent and other-parent centres use
the absolute mass of each eligible state at each position. Normalize
across positions within the state. A population without an eligible
pair contributes to the original selection denominator and to neither
state numerator. The marginal estimate still includes the full roster.

The cobalt ancestry range places all unresolved mass first in the
separate-parent class and then in the shared-parent class. If only
unresolved line histories have support, the range spans zero to one
and the resolved probability remains unavailable. These extremes
describe ambiguous ancestry at the sampled weights. They provide no
sampling confidence level or measured event assignment.

With readout timing enabled, the cobalt drift rows require each
step's original group to be in drift at one shared trigger sample.
Use only deposits from that window's first sample through this trigger.
The group combines qualifying triggers after matching each separately.
A single parent can have several response groups. The condition does
not decompose measured charge into individual photon signals.
Each group row counts a population once across all qualifying pairs.
Touching or overlapping windows can share a step and cannot form an
ordered pair. The group still reports shared steps separately.

When cobalt-60 is present, the result also partitions simulated
populations by which of its two diagnostic lines contribute deposits.
Use the closed emission windows in the bound source contract. Trace
each step back through secondary showers to the original photon created
by RadioactiveDecay. Count the population occurrence rather than the
library record, so drawing a record twice gives two different parents.
A population can have line pairs from the same parent, different
parents, or both. The other categories retain single lines, neither
line and unresolved ancestry. These categories are exclusive within
each window and the group. No energy cut is applied to observed samples.

For timing alone, select **Show overlapping drift times** or set
`readout_timing=true` independently of `deposit_coincidences`. This reads
the saved responses one population at a time. For each group a sample
is in its drift span from onset inclusive to the last native knot
exclusive. Overlap requires two distinct histories at the same actual
sample. The calculation merges intervals within a history, skips gaps
in the recorded union and uses each original trigger column exactly.
For each trigger, compare the physical onset of every active drift
group with the first sample in that trigger's own window. A group
starting exactly on the first sample belongs to the window. Earlier
and in-window groups can come from the same parent. Overlapping groups
from one occurrence count as one history. The table reports this
overlap separately from overlap between different histories. Reaching the
final native knot ends the drift span even if the voltage persists.
At an anchor with no active drift span, a nonzero saved mean on any
channel comes from free decay under the quiet-start model. A zero sum
can include cancellation. Timing alone gives no per-parent amplitude
or measured trigger assignment. A missing response leaves timing
unavailable while separately requested deposit results remain usable.
For mixed origins, both spans must include the same trigger sample.
The group takes the union over these per-trigger coincidences. Source
families of the same isotope count as one isotope. Initial daughter
inventory and external photons remain separate from new decays.

When both integrations saved `save_family_voltage_products` on
every population, **Source voltages on the selected samples** shows
the expected mean square of each family's signed response and twice
the mean product for each pair. Each average uses the 34 channels
and all samples of the selected window, including tails. The union
counts shared columns once. New parents, initial inventories and
external photons have separate terms. A negative pair term reduces
the total, and a positive one increases it. These quantities have
units of V². They describe signal overlap before noise, digitization
and selection, conditioned on the complete observation. They do not
measure deposited energy or assign a measured pulse to one family.

The designated group includes its linked initial inventories.
With other families present, compare the group, the other families,
and their signed cross term. The final difference adds the group
mean square and cross term within each population before propagating
errors. It keeps the original selection and readout weights. A
zero-activity hypothesis requires the separate population rate law.

The total comes directly from the summed response. The saved closure
difference compares it with the sum of all diagonal and doubled pair
terms before averaging populations. Errors use each original weighted
population once with its own selection contribution. The optional
library error retains shared marks. Missing products withhold only
this view. Never regenerate an old response to populate it.

With both controls selected, the drift comparison counts positive Ge
steps from the first sample through the trigger time, including both
endpoints. It joins on the parent or inventory occurrence and family.
Among histories drifting at that trigger, all, some or none may have
deposited energy in this span. The disjoint row requires two nonempty
sets with no shared occurrence at that trigger. The group counts the
union of those cases. Later deposits still enter the full-window rows.
An occurrence can contain several physical interaction groups.

The group view evaluates the joint indicator on each complete population.
It never multiplies per-window estimates. At each position use the
weighted observed-cell numerator to average indicators. Average those
fractions with the position probabilities. Numerical errors include the
paired selection term through the position weights. Optional library
errors combine the contributions from the same original mark before
squaring. Each integration retains the original population counts and
positive and matching row counts by position. Paired positions share
sampling units. One-sided samples, unresolved errors and disagreement between
integrations stay visible. Empirical zeros and ones do not prove certainty.

With a common pre-selection rate prior, `summary.joint_strength` combines
the position probabilities with rate probabilities at each position.
The latter are proportional to the prior times the observed-code numerator.
The observed cell already implies selection, so there is no second
selection divisor. The two numerical runs must agree on the conditional
probabilities and paired rate contrasts. Unresolved rates leave a usable
position intact. The mean, standard deviation and covariance with distance
retain Bq for parent activity and photons per second for photon emission.
Pool equal rates across the other source and background settings before
forming the discrete credible set at the declared mass. Include ties and
report the probability actually returned. A fixed input has no rate set.
The pairwise covariance uses the full rate vectors, in the product of
the two reported units. Correlations are dimensionless and undefined for
a fixed rate. They describe the joint posterior including its prior.

For each variable rate or defined isotope share, open **Position and
distance correlations**. Each integration uses every position and
complete rate vector once. The cross moment averages the product of
the centred coordinate and centred rate. Coordinates include the
radius itself. Rates use Bq, photons/s or an activity fraction from
zero to one. A fixed coordinate has zero covariance and no correlation.
The standard errors refer to covariance. The two integrations and
any shared library estimate retain their separate sampling units.
Known locations supply no spatial moments.

Open **Compare complete rate vectors** to see the original combinations
of Bq and photons per second. The credible set includes all ties.
Where several photon rates share a parent vector, a second table sums
their probabilities before comparing nuclear activities. The reference
is the largest primary probability. Each alternative stays unresolved
unless the log odds favour the reference by more than two numerical
standard errors in both integrations and the paired contrasts meet the
usual agreement limits. This comparison conditions on the fixed forward
libraries. Any library sampling error appears separately.

**Joint choice** compares the most probable combination of location
and parent activities with all other declared combinations, retaining
the same samples across each log odds comparison. Pool the photon
settings within each combination. For distance, also pool all sites
at the same radius. The marginal winners need not form the joint
winner. A fixed location or radius supplies no choice on that axis.

For variable parent activities, expand **How selection and readout
change the activity probabilities**. Select one position or keep
**All positions combined** to include location uncertainty. Each vector
has three probabilities. The first is its specified mass before anchor
selection. The second weights each rate point by its joint acceptance
probability. The third weights the original mass by the probability of
the observed codes. Normalize each column at this position and pool the
external photon settings for the same nuclear vector. The change from
column two to three isolates the readout contribution. Dividing the
third column by acceptance again would change the result.

The combined acceptance column averages over the declared position
prior conditional on acceptance. The combined readout column instead
sums the joint posterior over positions. Keep each selection law
normalized at its own position. For the readout use a single normalizer
over all positions and rates. Within a shared stream, combine the
influences of the contributing positions before estimating the error.

Under **All positions combined**, expand the joint position or
distance rows. The reference mass of a position and activity vector
is the accepted position prior times the activity probability after
acceptance at that position. The readout mass sums the corresponding
posterior cells. For tied distances, sum each law over the contributing
positions before taking the log change. The joint error uses the same
population or library mark for the selection term and the observation
normalizer. Held-out scores read the true combination only after
sealing these laws. An unresolved comparison stays out of the mean
score and in the original denominator.

The two changes use natural logarithms. Their errors share the original
population draws. Subtract the stored rate-specific log ratio influence
from the joint rate influence to recover the selection term. Apply the
same intensity correction to the two lanes of each rate when propagating
empirical library error. Old grids without paired moments retain their
original summaries. A concentrated or unresolved selection term leaves
the changes descriptive and does not invalidate a usable position.

For an isotope share, sum the parent activities of its families in each
rate vector and divide by that vector's total parent activity. Average
the resulting fractions using the joint probabilities. Exclude the
initial daughter inventory and external photon rates. This quantity
describes source activity, not the fraction of accepted triggers.

For total activity in Bq, sum inside each complete vector before
averaging. Report a subtotal for each repeated isotope and a combined
total across isotopes. Count every new parent once. A vector with no
active parent still contributes its zero total even when the share is
undefined. The same joint weights determine the spread of the sum,
location covariance, credible set and numerical error.

The joint parent activity set contains complete vectors in the displayed
family order, in Bq. Sum over positions and external photon rates for
each distinct vector before selecting the set. Combining separate marginal
sets could introduce activity vectors absent from the declared model.
For holdout containment, exactly one vector must match all configured
active isotopes, locations and activities. Ambiguous family assignments stay
unavailable. The joint containment is descriptive.

For varying activity vectors, the position and activity set retains
each position ID with its actual vector. The distance and activity set
also pools positions at the same radius before selecting members. Both
sum out the external photon rates at each combination. The errors
use a separate membership indicator on every position and rate cell.
Control lists each included combination and its probability. A single
fixed radius supplies no independent distance choice.

For variable parent activities and inferred geometry, first pool the
external photon settings within each complete nuclear vector. The
position variance in mm² is the mean squared displacement around the
conditional centres plus the weighted squared displacements of those
centres from the marginal mean. Apply the same rule to radius itself.
The numerical error of the second term includes the movement of the
conditional centres. Use separate estimates for the two integrations.

Each mean and returned region has its own primary integration error.
For joint strength, add the conditional rate and position log influences
of each original population before estimating the variance. The optional
library estimate combines contributions from the same simulated parent
across positions, rates and families before squaring. Keep the two errors
separate from posterior spread. Mean errors use the axis units. Region
errors are dimensionless and hold the original membership fixed.
The second integration uses the same observations and prior. It reports
the probability inside the original region and which values enter or
leave when the region is constructed again.

Control shows the declared conditional prior, posterior and natural
logarithm of their posterior-to-prior ratio. For an equal radius, sum
both masses across all member positions before taking the log ratio.
A single declared radius has zero change by design. Large study records
and tables are rendered when opened.

### Held-out source positions

Freeze a separate `gegi_source_position_holdout_v1_roster` before inspecting
estimation outcomes. Use `coordinate_frame=canonical_transport_world_mm`,
`crystal_center_mm=[0,0,0]` and the same explicit `conditioned_prior` as
above. Record `held_out_from_development=true` only for independently held
cases. List all development acquisition report bindings under
`development_acquisitions`. Each ordered entry in `cases` has a unique
`case_id`, an `acquisition` binding to the completed candidate-acquisition.json,
`selected_original_trigger_ids` and `repeat_of`. Use null for an original
and the preceding original case ID for a replay of that history. Bind
files by project-relative `ref` and `sha256` throughout.

For a separate rate study at known geometry, set `conditioned_prior`
to null. Use a `known_position` object with the original `position_id`,
`source_mm` and `credible_mass`. Use `designated_source` and
`co_located_sources` for families at that location. For either known or
unknown geometry, list any other nuclear families under `fixed_parents`
with their `family_id`, isotope `source_id` and world `source_mm`.
Each fixed coordinate must agree across positions and integrations.
Freeze the identical `joint_rate_prior` for every case. Positive grids
support activity error and set containment. Include explicit zero rates
for an on/off comparison. Use **Score held-out acquisitions**.
The configured positive parent activities supply truth. A repeated
history adds no independent case. An off-grid activity, wrong site,
missing estimate or reused forward seed remains unavailable.

The positive and negative truth rows retain false positives, false
negatives, undecided and unavailable outcomes. For each returned
probability the binary Brier score is the squared probability of the
wrong state. Log loss is the negative natural logarithm of the true
state probability. Both include undecided cases with finite probabilities.
Report both integrations on the same originals. Ambiguous assignments
among families of one isotope leave the joint activity containment
unavailable while retaining the isotope comparison. For repeated
isotopes, the source decision uses the number of active parents at
each location. Partial occupancy among indistinguishable parents is
unassigned. Variable sources with a unique full activity assignment
have separate bias, root mean square error and paired changes in Bq.
At known geometry any requested
sampling bounds cover the single joint activity set outcome. Supplied
positions never enter the spatial coverage table.

For a joint estimate with uncertain strength also freeze the identical
`joint_rate_prior` in the holdout roster. The central distance interval,
distance set and position set are scored separately. Compare containment
among scoreable outcomes with the mean probability actually returned in
each region. Discrete ties can push this probability above the requested
level. Missing intervals remain unavailable even if a distance set exists.

**Joint position and activity errors** uses only originals with a
uniquely matched nuclear vector. Compare the mean product of the two
signed errors with the mean posterior covariance on those same cases.
The product includes bias. Matching the second integration does not
add observations. The acquisition records parent activities, so
external photon rates have no truth score here.

**Distance interval misses and accuracy** compares the closed central
interval with the configured distance. Nearer and farther count truths
below and above its endpoints. The gap is the distance to the nearest
endpoint in mm. At requested probability m below one, the interval
score in mm is width + 2 × gap / (1 − m), with zero gap inside. Compare
it with the same central interval rule on the frozen position prior
after pooling equal radii. A positive improvement is the prior score
minus a smaller fitted score. A single radius or full support probability
has no score. The two integrations use matched cases for endpoint and
score changes. All originals remain in the coverage denominator.

**Distance choices and coverage at each radius** pools the reported
radial decisions over cases with the same true distance. The decision
uses all candidate probabilities at that distance. The best single
position may lie at a different radius. Unassigned or off-grid cases
stay in the overall counts. When simultaneous sampling bounds exist,
weight the position-specific lower and upper endpoints by each
position's share of originals at that distance. These bounds describe
the recorded mix of directions. They add no independent observations.

**Reported spread and actual errors** compares posterior variance
with squared error on the same returned cases. Position variance is
the trace of the spatial covariance in mm². Distance variance refers
to the radius about the crystal centre. The reported excess is the
mean squared error minus mean variance. A mismatch can reflect the
design of the held-out roster, model error or sample fluctuations.
The second integration uses only matched originals. Missing intervals
and missing locations retain their original counts.

The designated isotope's configured parent activity enters only after
estimation. The pooled and per-position summaries report the bias and root
mean square error of the posterior mean in Bq over scoreable originals.
Keep the original denominator and status counts. A fixed rate, an off-grid
truth, an ambiguous parent or an unresolved estimate contributes no error
value. The separate initial daughter inventory follows its parent's rate.
Individual parent activity and share containment are descriptive.
The full nuclear vector and joint spatial sets are handled separately.
For an isotope share the full active isotope and activity roster must
match a declared nuclear combination. Control displays errors in percentage
points. For each group of regions, compare membership under both numerical
integrations on the same cases. Count each original only once.

For held-out activity choices, compare the saved nuclear vector with the
unique truth assignment in the same family order. The result retains
competing vectors and missing choices. Error comparisons for activity
and isotope share use only matched originals, with their count shown
against the complete denominator. A known-coordinate rate study cannot
enter this position holdout.
When the position or distance is chosen together with the activity
vector, report whether just the coordinate, just the vector or both
were wrong. A competing combination stays undecided.

If identical isotope and position labels prevent assigning individual
families, a matched complete configuration still determines isotope
and total activity. Score those sums and their signed products with
location errors on the same originals. At known geometry use only
the activity scores. With a unique vector, compare the marginal and
conditional position errors on the same originals after sealing. The
conditional score uses known activities and cannot replace the blind
location estimate or contribute to its coverage.

When the spatial study includes zero-rate alternatives, the original
cases are also grouped by other configured active parent isotopes.
For repeated isotopes the grouping includes each optional fixed
family's state, including unassigned truth.
The position estimate still averages over the declared rate vectors.
This descriptive comparison uses no fitted background decisions or
external photon labels as truth. Each group keeps all missing outcomes
and reports errors on returned estimates only.

Optionally specify `coverage_confidence` strictly between zero and one
and `independent_acquisitions_given_frozen_protocol=true` only when
justified before scoring. Simultaneous Hoeffding bounds cover the mean
probability of returning a scoreable region that contains truth over the
fixed acquisition design. Count a missing outcome as no success for this
metric. With N originals, confidence C and K comparisons, the half-width
is `sqrt(log(2 K / (1 - C)) / (2 N))`. Multiply the number of targets
by one plus the declared position count to include the pooled results.
The three spatial targets are the position set, distance set and
central distance interval. For variable nuclear vectors add the joint
position and activity set, the joint distance and activity set when
radii differ, and the activity vector set when there are several
parents. The saved target list keeps this comparison family explicit.
Previous results without a list cover the three spatial targets.
No sampling bound is assigned to
an off-grid subgroup. A transport seed shared with any joint forward
library leaves that case unscored and withholds sampling bounds. A missing
library seed limits the roster to descriptive results. The
separate completion bounds describe the possible effect of missing
outcomes on the observed roster.

After reconstruction, bind this `roster` in a separate
`gegi_source_position_holdout_v1_declaration`. Attest
`estimates_sealed_before_truth=true` only if true. Include one entry
in `outcomes` per original or repeat, in roster order. Supply `case_id`,
`finite_source` and `unavailable_reason`. Bind the saved finite-source
result and use a null reason, or retain a null result with the failure
reason. An unavailable result that exists still needs its binding.
The roster and declarations document the protocol. Distinct archives,
ADC digests, transport and clock seeds cannot prove blinding on their own.

In Control open **Register a study or score held-out acquisitions**,
enter a new name and the project-relative declaration path under
`.local/`, then choose **Score held-out acquisitions**. This creates
`.local/gegi-source-studies/NAME/holdout.json` and registers the study.
**Register study** opens an existing manifest without scoring it.
The command-line equivalent is
`python -B tools/gegi_source_position_holdout.py --declaration DECLARATION --output NEW_JSON --study NEW_STUDY_JSON`.
The scorer takes truth
only from the source configuration of the bound acquisition. Multiple
active positions, out-of-support truths and missing reconstructions stay
unavailable. Context links never identify a unique parent. Positions and
distances use separate discrete sets. Report hits and missing-outcome
bounds over all independent cases and per true position. Bias uses estimate
minus truth, with a separate available-case denominator. Wrong-source
counts require a unique posterior mode separated from each competitor by
more than two numerical standard errors in both calculations. Ties and
unresolved alternatives remain undecided. The source confusion matrix
uses the true position as the row and the chosen position as the column.
Each named row includes undecided and unavailable cases. The original
denominator also retains every acquisition with no unique in-grid truth.
A wrong choice can have the correct radius. A replay cannot increase
the independent denominator. This is distinct from the six-cell interaction study.

For each world coordinate and the mean radius, Control gives both
estimates in mm and the second minus the primary mean. The error of
this difference combines independent numerical errors in quadrature
with the common libraries held fixed. The holdout comparison uses the
same original cases for each root mean square error and for the change
between estimates. It retains the matched and original denominators.

The six cross terms of the coordinate and mean-radius errors use
the same original draws as the four variances. Keep the signed
covariances in mm² separately for the two integrations and the optional
shared library calculation. A constant coordinate has no correlation
coefficient. For each scored acquisition, project the coordinate
covariance onto the unit vector from truth to the estimated mean to
obtain the first-order variance of the position error magnitude. The
coordinate–radius cross terms give its correlation with signed distance
error. A zero displacement has no first-order direction. Missing or
cancelled variance remains unavailable. The posterior spatial covariance
describes spread across the candidate sources and stays separate.

Control compares the primary position mode directly with every other
position. An unresolved alternative remains listed even when the same
two positions have different prior probabilities. The position and
radius comparisons show prior odds, the change due to the observation
and posterior odds on the natural log scale.

For distance, first sum probabilities at each exact radius. Within each
original draw, average the log score influences with the direction
probabilities conditional on that radius. Difference these averages
before taking a variance. Each integration uses its own probabilities
and original sample count. To choose a radius both runs must favour it
over every competitor by more than twice their respective numerical
standard errors. Each error must be at most one and the two log odds
must agree within twice their combined error. Keep ties undecided and a
single radius fixed. Older records with position contrasts alone use
the conservative triangle bound weighted by both direction probabilities.

Held-out log scores compare posterior with prior mass at the true position,
its radius and the position conditional on that radius. The latter two
changes add to the first. Combine their influences on each original draw
before squaring. For a varying activity vector at the true position the
reference is its probability after selection. Score the readout change
separately with position unknown and at the true position. Each score
requires agreement for the corresponding full vector grid before
looking up the true vector. Report means in nats over scoreable original acquisitions, with
fixed and unavailable counts separate. The two runs use the same cases.
Keep numerical and optional library errors per case.

For a joint population holdout, also freeze `designated_source` containing
the population `family_id` and the acquisition isotope contract `source_id`.
Use the joint-selection prior and bind each sealed joint position result
in `finite_source`. For a group, freeze the same `co_located_sources` list
on the roster. The configured active sources must match the declared
isotopes and counts at one common position. Keep the original multi-source
configuration, including all other sources. Missing
or ambiguous designated truth remains unavailable. This does not assign
any trigger to an isotope. The default common-source holdout still requires
one configured position across all active sources.

To compare the physical energies with a relaxed fit at the exact same
sites, run `python -B tools/gegi_incident_site_fit.py --declaration FIT_JSON --output NEW_JSON`.
Use kind `gegi_measured_incident_site_fit_v1_declaration` and bind
`phase_result` to phase COMPLETE.json. Reopen the result in Control as
`measured_incident_site_fit` with the same source points, IDs and archive.
The fit builds one signed volts-per-keV column from each independent
site. A shared nonnegative energy vector fits all 34 contacts. The
two homogeneous residual poles are projected out separately for each
contact. The scale combines the nominal electronic noise variance with
the squared ADC step divided by twelve. A saturated code has a
one-sided half-bin boundary with a nonnegative slack variable. Compare
the original discrete terminal nodes, the continuous final Compton
recoil alone and the three-energy relaxation. The last fit need not
conserve photon energy. The output reports root mean square residual
per original code, design rank and fit availability. No fit changes
the event census, point density, ADC scores or selection.

The per-emitted-photon spatial submeasure is against the product of d3r for
the passive vertex and all N active vertices, with units `mm^(-3*(N+1))`.
Material survival uses the
bound total inverse-mm rates along every material path; local Compton and final
photoabsorption factors remain separately specified. This is a distinct nominal
combination of initialized total coefficients and normalized unpolarized
free-electron Klein-Nishina (KN) angles with local point deposits. It does not
implement the Livermore atomic scattering function, charged-secondary
transport, complete passive scattering multiplicity or a complete cascade.
See the Geant4 references for [Compton scattering](https://geant4.web.cern.ch/documentation/pipelines/master/prm_html/PhysicsReferenceManual/electromagnetic/gamma_incident/compton/compton.html),
[Livermore Compton final states](https://geant4.web.cern.ch/documentation/pipelines/master/prm_html/PhysicsReferenceManual/electromagnetic/gamma_incident/compton/livermore_compton.html)
and [interaction lengths in heterogeneous material](https://geant4.web.cern.ch/documentation/pipelines/master/prm_html/PhysicsReferenceManual/generalities/particletransport/occurence.html).

Exact missing material/energy pairs remain unknown and are reported together
in `missing_material_energies`; preparation never starts an initializer. Reuse
old coefficient receipts and explicitly initialize only the missing energies
in the existing transport environment. The optional `--include-ge` mode below
writes `gegi_initialized_chain_material_rates_v1` for Ge/Al/air with zero
primaries. Without it, the old two-material/default-energy behavior remains.
`--energies-keV E1 E2 ...` and `--energies-file FILE` are mutually exclusive;
the file is UTF-8 whitespace-separated positive unique keV values.
For exact computed energies use the file form with round-trip decimal text.
An unquoted PowerShell number passed to an external program can lose digits.
Keep a mismatched receipt separate and bind only the exact requested key.

```text
python -B tools/gegi_passive_rates.py --geometry GDML --macro INITIALIZATION_MACRO --output NEW_RATE_ROOT --include-ge --energies-file MISSING_ENERGIES_FILE
```

`ExactMaterialRates(...,passive_receipts=[...],ge_table_bindings=[...])` and
the declaration's `passive_rates` list retain all supplied receipts and Ge CSVs.
Repeated material/energy rows must agree exactly; no interpolation, extrapolation
or invented Ge coefficient fills a gap. Newly required Ge energies still need
an explicitly initialized physical input. See PROGRESS.md for the distinct
absorption and directed-escape executions.

`gegi_photon_chain_embedding.exact_embedding(free_vector, vertex_count=N,
branch=..., source_mm=..., incident_keV=..., atom_identity=...,
electron_rest_keV=...)` returns the fixed-atom native coordinates, analytic
Jacobian and unit/clock metadata. Free coordinates are the ordered3N positions,
the terminal deposit for escape only, then first-interaction onset. Output
coordinates repeat `[x,y,z,deposit_keV,time_ns]` for every vertex. The first
empirical step retains its original kernel electron rest; later Compton steps
retain the existing canonical constant. Cumulative internal L/c enters the
native times once, with source flight recorded separately. This is a local
continuous map for forward fitting, without differentiating atom/bin weights,
adding a density Jacobian or selecting the chain count/order. The implementation
has not yet been used in a new fit or a timed acceleration measurement.

`gegi_photon_chain_forward.predict(...)` and `linearize(...)` compose that
embedding with the existing `site_response(position_mm, cell, onset_ns)` callback
in V/keV. Source, line, empirical atom, N, physical interaction order and original
cell slots are explicit. Both retain the complete34×T voltage/clock; linearize
centrally differences only native xyz/onset shapes and maps the raw5N columns
through the analytic energy/flight Jacobian. Each embedded time is passed once,
without a second L/c or source-flight shift. The caller owns native workers and
cache; `NativePointUnavailable` propagates, with no substitute zero waveform.
This API itself performs no fit, exact-bin score, selector or source weighting.

`gegi_photon_chain_initialization.measured_chain_hypotheses(...)` enumerates all
covering cell multisets for each explicitly declared N>=2, including repeated
cells. Canonical cell-slot order is not photon interaction order. The existing
center-template engine retains every start/outcome and usable alternative,
including unsuccessful optimizer stops and missing-template/unknown reasons;
strip residuals do not filter topologies or choose N. The energy seeds split
each face's measured strip energies by its cell degree, without claiming exact
per-strip physical conservation. This supplies numerical initial values, not a
fixed-atom chain solution, source choice or recovered original30.

`gegi_photon_chain_initialization_runner.py` binds the original
`candidate_acquisition`, `candidate_archive`, `center_calibration`, complete
ordered `selected_original_trigger_ids`, explicit `site_counts` and all seven
existing center-engine `config` fields. Prepare only binds observations. The
fit uses the exact original34-channel29-sample projection from -80 to480 ns;
the full archived ADC and absolute/relative clocks remain separately bound,
without template padding or extrapolation. Run checkpoints each original
ID/N/topology and preserves alternatives, `center_start_outcomes` and unique
failure records. Resume reopens completed hypotheses and computes only missing
ones; a recorded exception needs its actual cause resolved before retry. This
center mathematics starts no native worker, transport, target, exact ADC score
or noise draw. The declared N3 initialization of original26/30/31 has completed;
its saved outcomes are initial states, with original30's reconstruction status
unchanged. Other declared runs require their own inputs and output root.

```text
python -B tools/gegi_photon_chain_initialization_runner.py prepare --declaration NEW_INITIALIZATION_DECLARATION_JSON --output NEW_ROOT
python -B tools/gegi_photon_chain_initialization_runner.py run --output NEW_ROOT
python -B tools/gegi_photon_chain_initialization_runner.py stop --output NEW_ROOT
python -B tools/gegi_photon_chain_initialization_runner.py resume --output NEW_ROOT
```

Reopen its `COMPLETE.json` using existing Advanced study role
`photon_chain_initialization`, model
`fixed_order_empirical_first_kn_single_photon_chain` and `stages: []`, retaining
the complete original-ID list. The read-only result keeps every ID/N/topology,
center optimizer outcome, unknown reason and saved ADC projection. It imports
no fitting engine and reports no modeled/reconstructed coverage or source ratio.

For a single measured three-site profile use the same runner's `prepare`,
`run`, `stop` and `run --resume` commands with declaration kind
`gegi_measured_position_onset_fit_v1_declaration`. Bind `initialization`
to the saved center `COMPLETE.json`, then name a `saved_initialization`
with the original `hypothesis_result` binding and zero-based
`alternative_index`. Keep the integer `original_trigger_id` and its
`anchor` record with matching `original_trigger_id`, `anchor_admission`,
`full_context_prepared` and `onset_support_ns`. The `interaction_order`
lists the three original slot indices in flight order, including repeated
strip pairs. Provide the same `geometry`, `native_request`, solver `config`
and any explicit `saved_native_sources`. The rows of `free_bounds` give
the lower and upper limits for three ordered xyz positions in mm and
the first active arrival in ns relative to this trigger. Supply ten
positive `parameter_scales` in that order. Preparation reads the full
original window and creates one plan. It never starts a case or a batch.

The measured fit uses all 34 contacts and profiles two homogeneous poles
per contact and three shared nonnegative energies. The detector clock
includes each internal flight once. Coordinates of zero-energy sites are
held and remain in the flight path. Saturated windows are unsupported.
An unavailable profile has no fitted onset. The Control role
`measured_position_onset` binds the case `COMPLETE.json` with the same
roster and source-model metadata as `photon_chain_initialization`.
One manifest can contain several measured completions. Control shows
each original trigger, order, first arrival, stop, and the energy and
coordinates of each site. Held positions remain unmeasured. Opening
the profiles does not add likelihood factors.
It retains the optimization status, unknowns and full initialization
provenance. This voltage residual gives no exact ADC probability, source
likelihood, multiplicity or distance estimate.

For fixed measured coordinates use
`python -B tools/gegi_incident_energy_profile.py --declaration DECLARATION --output NEW_JSON`
in the existing scientific environment. Bind the position guide, original
IDs, guide indices, completions and any hypothetical centre slots.
Use separate declarations and fresh outputs for `--passive-vertices`
(energy profile and geometry) and `--passive-transfer` (vertices,
geometry, angular rule, points per material and exact material receipts).
A transfer `resume` binds the original result and reuses completed
terms. Keep the three artifacts together in Control with roles
`measured_incident_energy_profile`, `measured_incident_passive_witness`
and `measured_passive_transfer`. Each density is conditional per emitted
line, first Ge volume, two energies and outgoing solid angle. These
values omit downstream interactions and trigger selection.

For an integration over the two energies entering and leaving the first
Ge scatter, use `gegi_incident_energy_integral.py --prepare --declaration PREP --output INPUTS`
with the original period sum and its angular order. Initialize only
missing exact coefficients. Run the same program without `--prepare`
with the bound inputs, cumulative receipts and a fresh or incomplete
output directory. Control role `measured_energy_incidence` reads the
completion. An optional original acquisition report shows which configured
positions and radii were tested. It never supplies a trigger assignment.

For a mixed readout with no initial daughters, run
`gegi_population_empty_start.py --declaration MODEL --output DIRECTORY`.
Bind the original projected result, its complete parent model, all
original IDs and zero initial daughter count. The saved noise cells
retain their original full-union proposal and fixed anchor decisions.
Their target probabilities use the new-parent subtotal. Register the
completion as `population_empty_start` with model
`empty_start_parent_population_joint_adc` at the fixed library positions.
For matched position alternatives, `gegi_empty_start_positions.py`
uses the same command options and the sealed empty-start result. Bind
one full parent model per position with the same fixed families, rates,
mark counts and timing laws. Changing a position selects the corresponding
new library at each original ordinal. Register as `empty_start_positions`
under model `empty_start_paired_positions`. A library entirely outside
the time window supplies no empirical signal. Preserve it in the result.

For a new declared prompt Co60 angular bank, use the existing transport
environment and `tools/gegi_guided_cobalt.py` with `prepare`, `propagate`
and `export` on its local directory. Build the serial generator there
using `gegi_photon_steps.build_remage_extension` with
`transport/gegi_emission_generator.cc`, output directory `build`,
name `gegi-emissions` and kind `gegi_emission_generator_build_v1`.
Only decay-tree leaves enter the new transport. Each position keeps
the original parent denominator and the full angular density per sr.
Use `gegi_parent_history_native.py` to prepare and collect the paired
batch. Bind its completion as `guided_native` and each deposit manifest
as `guided_deposits` in the paired position declaration. The weighted
bank has its own reader in `gegi_guided_cobalt_positions.py`. Its
positive-deposit masses are w/N, including failures. Their complement
is the zero-voltage atom. The registered study shows both the raw
census and the weighted estimate of a deposit before selection.

For an off-axis pair, use `orientation=balanced_offaxis` in the
angular declaration with an even parent count. The grid supplies
`cases`. Each position references the grid ID in `bank` and has
its own ID prefixed with `guided-`. An optional `build` binding
reuses the serial generator from a previous operation. Its source
and executable must match the build receipt. Keep the same emission
donor and the original per-position transport seeds with MTwist.
The two photon guides alternate by parent ordinal. Evaluate both
densities on the same rotated decay, averaging before the inverse
weight. The isotropic component covers emission outside the projected
crystal. Use the original denominator for each position separately.

For conditional emission sampling, the paired positions declaration
includes `conditional_marks` with the previous paired result, Palm law,
observed union and physical mixture mass. At every Co arrival in a
declared anchor support the proposal uses the original measured window
and the earlier pulses. The physical floor retains the zero and unknown
atoms. Both lanes use the sequential mark corrections and the original
marginal Palm weight. A later `response_selection` declaration binds
that result and the original projected-noise result. It recovers the
saved voltage sum, translates each full-union Gaussian residual to its
new component centre and evaluates only changed anchor inputs. The
integer-cell denominator uses the entire mixture. The two computations
use separate output directories and share the original noise stream.

For three measured profiles with exactly two positive strip-pair totals
each, `gegi_clustered_source.py --declaration INPUT --output DIRECTORY`
reads the sealed measured fits and the original geometry domain and
shell rule. It preserves every line and order choice. Each nominal
intersection is checked on the unsquared cone sheets. Its radial
derivative pertains to the selected branch only. Bind the completion
as `clustered_source_geometry` alongside the original measured profiles.

For local noise propagation, `gegi_clustered_sensitivity.py --declaration INPUT --output DIRECTORY`
uses those exact profiles, geometry, observation and native request.
It computes missing spatial derivatives on the positive energy face
using saved fields. Onset differences reuse the original centre nodes.
Bind the resulting `clustered_source_sensitivity` with the geometry in
the same study. Control matches intersections in the original order
before displaying them by distance. Each radial scale conditions on
one branch of the stopped fits and excludes model and selection effects.

Use the existing transport environment for `gegi_clustered_response.py`.
The `prepare` action takes a declaration binding the sensitivity,
physical experiment, GDML, material receipts and azimuth order. Its
output file lists the exact missing energies. The `run` action takes
a declaration binding these inputs, the complete receipts and the
full intersection list policy. Both accept `--declaration` and `--output`.
The run directory stores source-independent secondary paths once.
`response_at` accepts arbitrary admissible detector-centred coordinates.
Bind the result as `clustered_escape_response` alongside the original
geometry and sensitivity. Retain the exact coefficient and the local
electronic-noise guide separately when interpreting the display.

`gegi_clustered_readout.py --declaration INPUT --output DIRECTORY`
uses the native environment and the bound escape response. It reuses
original single-positive sites, collects missing energy centroids
and stores the two ordered voltage columns per trigger. Bind the result
as `clustered_readout` alongside the response. For an allowed second
deposit E in keV the projected sum of squared residuals is
`minimum_unbounded_sse + curvature_per_keV2 * (E - centre_keV)**2`.
The limiting recoil may be on the boundary. A free-energy minimum bounds
only the residual at the fixed cell positions and first positive onset.

For shared-clock readout use `gegi_clustered_history.py` on a bound
two-cell readout, saved complete background sums and observation union.
Its joint matrices retain cross terms before digitization. The optional
`gegi_clustered_linear.py` reads the earlier measured three-slot
derivatives. Out-of-box or negative-energy changes remain unavailable
as physical fits. The independent `gegi_two_cell_union.py` reads the
original M1 native records and full ADC union, retaining incompatible
records as conditional guides. These three commands take
`--declaration INPUT --output DIRECTORY` in the native environment.

Use the transport analysis environment for `gegi_two_cell_adc.py` with
the same options. It evaluates each distinct fixed addition once per
background. `gegi_two_cell_transfer.py prepare` writes an input file
for the missing rate keys and `run` takes the complete receipts and
an output directory. Bind results in order as `clustered_history`,
`clustered_linear`, `two_cell_union`, `two_cell_adc`, `two_cell_transfer`.
Only electronic patterns are shared across positions. Keep per-photon
transfer and local coordinate derivatives separate from source inference.

For the same two fixed signals, run `gegi_quiet_clock.py` followed by
`gegi_quiet_trigger.py` in the native environment. Both accept
`--declaration INPUT --output DIRECTORY`. Bind the results as `quiet_clock`
and `quiet_trigger`. The former saves parent intervals and conditional
pole moments. The latter bounds joint selection for these specific
additions. Earlier voltages survive the absence of current.
`gegi_two_cell_predictions.py` takes the same options and the original
all-candidate study, comparison and two-cell union. Attach the result
as `two_cell_predictions`. Choose a location to compare its other
measured records with a parallel beam on the same central ray.
Missing two-site records stay visible. The projection is conditional
on fixed sites, without a product of trigger probabilities.
The optional `gegi_two_cell_recoil.py` uses the transport analysis
environment with the same options. Bind its result as `two_cell_recoil`.
The finite and parallel counts compare the best first-energy densities
at equal directions using either stationary or bound Ge electrons.
The second coefficient is unconstrained in this marginal.
Run `gegi_two_cell_terminal.py` with the same options in the transport
environment for the correlated two-energy response. The declaration
binds the recoil result, physical input profile and integration orders.
Attach the result as `two_cell_terminal`. The location view compares the
two branches including Ge path survival. Angular and incident factors
remain separate from this conditional response.

For an independent known-exposure study, use
`gegi_isolated_line_response.py --stage transport` in the transport
environment with `--declaration INPUT --output DIRECTORY`. Declare a
`gegi_isolated_line_holdout_v1_declaration` with a geometry binding, grid
of id/source_mm pairs and cases containing an id and matching complete
mono-photon selection. Give every block a distinct stream and an even
exposure. The `export` stage takes a `gegi_isolated_line_response_v1_declaration`
binding original, transport and native_reference, with confidence 0.95.
Send the resulting batch.json through the existing parent history native
prepare and collect commands. The `gegi_line_count_distance.py` command
takes `--native COMPLETE.json --declaration INPUT --output DIRECTORY`.
Its `gegi_line_count_distance_v1_declaration` binds batch and native_plan,
sets phase_ns to zero, noise_seed to null, trigger_profile to standard,
endpoint to at_least_one_coincident_trigger and records the scope.
The first half of each block provides calibration. Each test uses only
counts by line and exposure. Retain the full set of plausible coordinates
including possible completions of missing decisions. Unknown source
strength or background mixtures require a different observation model.

To extend the position grid, declare the additional independent blocks
with a `reference` binding to the original count study's COMPLETE.json.
Use the same transport, export and native sequence for new positions only.
In the readout declaration use kind `gegi_line_position_v1_declaration`,
the same reference, and mark `first_trigger_any_step_contact_1_through_8`.
Run the same count command in a new output directory. The old native
currents provide the missing contact lists. The replay must reproduce
every saved ADC hash and decision. The two analyses share the split.
`known_exposure` compares trigger fractions by incident line.
`conditional_on_trigger` compares the fractions of triggered photons
whose first accepted coincidence has a positive step on any X strip 1–8.
An unknown response can contribute no trigger, an unmarked trigger or
a marked trigger. The possible set includes any location retained in
at least one completion. The definite set requires every completion.
Each method inverts separate two-sided Fisher tests with Bonferroni
correction across lines. Report both sets separately. These methods
require isolated events and known line blocks. They cannot assign
sources in mixed acquisitions.

For whole Co60 decays, use `gegi_decay_position.py --declaration INPUT
--output DIRECTORY` in the transport environment. The declaration kind
is `gegi_decay_position_v1_declaration`. Bind the original native-bound
`reference_library`, its `reference_native` completion and `native_reference`
full context. Give each additional entry in `cases` a distinct `id`,
`source_mm` and `seed`. Use the same phase, noise, trigger profile,
endpoint, mark and confidence as the isolated study. Pass the resulting
batch.json to the parent history native prepare and collect stages.
Run `gegi_decay_position_readout.py --declaration INPUT --native COMPLETE.json
--output DIRECTORY` for the combined grid. The input unit is a complete
initial decay. Its prompt products share one signal. Multiple time groups
within one decay are unavailable in this isolated readout. Each parent
contributes at most once and no line label enters either comparison.

For the mixed count-stop study run `gegi_mixed_position_readout.py
--declaration INPUT --output DIRECTORY`. The
`gegi_mixed_position_readout_v1_declaration` binds the acquisition
report and matching trigger archive, the whole-decay cobalt comparison
and a native-bound cesium library. The calculation needs the complete
accepted card census, including summaries of triggers rejected by the
candidate filter. It uses the measured `x_collecting_strips` field.
The two counts distinguish accepted triggers with and without a strip
in 1–8. No parent links enter these observations.

The known activities set family probabilities. Conditional on the last
parent time, the earlier arrivals follow the ordered uniform law. Draw
whole parents with replacement, preserving zeros and group delays. Mix
their currents before digitization and apply noise on the common clock.
Each of 19 independent replicate indices shares times, family draws,
parent uniforms and noise across positions. Resume with the same command
and numerical environment. Each position and replicate has its own
checkpoint. The statistic uses squared distance to the pooled centroid
of all 20 count pairs, including the observation. Ties contribute to
the upper rank. Retain a position when its rank exceeds one. The 0.05
resolution is coarse. The rank interpretation requires exchangeability
under the finite empirical model. Bank error, physical mismatch and
choice of the grid are outside that model.

To evaluate independent physical cases, freeze the mixed comparison's
COMPLETE.json as `reference` in a `gegi_independent_mixed_cases_v1_declaration`.
Bind the same `native_reference` and producer inputs. Each entry of
`cases` needs a distinct `case_id`, a `configured_position` from that
grid and independent `clock_seed`, `cs_seed`, `co_seed` and `noise_seed`.
Keep one case per position. Run `gegi_independent_mixed_cases.py
--declaration INPUT --output DIRECTORY` in the existing transport
environment. Each arrival consumes the next freshly transported
parent of that isotope. The raw isotope blocks preserve emission
tracks, including parents that deposit no energy. The ordinal lists
identify each birth on the common clock.

Use the resulting batch.json in parent history native prepare and
collect. Groups starting at or beyond the end remain in the census.
Run `gegi_mixed_case_readout.py --declaration INPUT --native COMPLETE.json
--output DIRECTORY`. A missing in-window response makes that case
unavailable. Each available observation replaces the original count
pair in the pooled rank calculation, keeping all 19 simulated reference
pairs for each hypothesis. Score the returned set against the configured
position after inversion. The four cases share the reference libraries
and cannot establish nominal interval coverage.

Use `gegi_mixed_causal_counts.py --declaration INPUT --output DIRECTORY`
to recover information before an unavailable in-window current. The
`gegi_mixed_causal_counts_v1_declaration` binds the previous `independent`
completion and the rule `all_integer_extensions_of_committed_card_counts`.
The original noise stream and currents stop before the earliest unknown
onset. The saved checkpoint stays open so a pending gate is never
mistaken for a final trigger. Each committed count bounds the eventual
full count from below. Inverting the original 19-reference rank over all
integer extensions can exclude positions. A surviving integer pair is
only an algebraic witness. It need not be physically achievable.

For native groups with unresolved paths but all 34 stored currents,
use `python tools/gegi_unfinished_clock.py --declaration INPUT`.
Bind the complete native stores, one matching field request and the
declared numbers of groups and carriers. The existing Julia project
recovers timestamps only for unfinished carriers. A surface step
may be shorter than the requested step. Check every stored endpoint
and use the last strictly interior local knot before applying the
deposit delay. The summed grid is usable only while every carrier
has interpolation support. A group with no stored signals stays
unavailable. Never replace a failed terminal status with a contact.

Use `python tools/gegi_unfinished_readout.py --declaration INPUT` with
the completed clock record, each open view and its original stores.
Each extension starts at the next saved ADC sample. The earliest
of the supported knot, next input or live end bounds the extension.
The result retains new codes and committed cards alongside the original
checkpoint. Never finalize this prefix or add it as a separate exposure.
Run `python tools/gegi_observation_evidence.py --extensions COMPLETE.json`
on this readout extension to link it to Control. Open the three-view
panel for the full list. Reopening a saved observation shows only
the rows matching its linked continuous records. Raw codes remain local.

Use `gegi_mixed_position_activity.py --declaration INPUT --output DIRECTORY`
in the analysis environment to compare both assignments of the existing
activity magnitudes. The `gegi_mixed_position_activity_v1_declaration`
binds `reference` to the original mixed count result and `control` to
the independent physical cases. Set `source_rate_order` to
`["as_configured","exchange_activities"]` and `clock_confidence` to 0.95.
The last birth time excludes the readout tail. With a homogeneous
Poisson source and known count N, the product of total activity and
last birth time in seconds has the unit-rate Gamma(N) law.
Its equal-tailed interval applies only to the total activity.

Register the resulting completion as `mixed_position_activity` with
the original report, candidate archive, candidate IDs and full grid.
Control displays the paired ranks, allowed activity assignments,
distance set and independent records. Projection takes the union
across assignments. A missing readout remains unavailable.

For the archived Cs137 parent law use `gegi_prompt_cesium.py
--declaration INPUT --output DIRECTORY`. The
`gegi_prompt_cesium_v1_declaration` binds the saved activity comparison,
campaign completion, ordered complete block receipts, model inputs
and current native reference. Use the original `cs137-left` group.
Retain the sparse positive roster, zero mass and all group delays.
Prepare and collect batch.json with the existing parent native worker.
Only groups capable of entering the original recording need currents.

Run `gegi_prompt_mixed_position.py --declaration INPUT --native COMPLETE.json
--output DIRECTORY` in the original readout environment. The original
Cs bank has no early pulses. Unchanged in-window histories reuse the
previous count pairs. A missing pulse keeps its entire affected
reference unknown. A known reference pair at or below the observation
in both coordinates can certify retention if it ties or exceeds the
observed distance for the componentwise minimum possible centroid.
The distance difference then increases or stays fixed for every
completion. Other incomplete tests remain unresolved. Register the
result as `prompt_mixed_position` alongside the original
`mixed_position_activity` to see both comparisons in Control.

Run `gegi_strip_activity_profile.py --declaration INPUT --output DIRECTORY`
in the readout environment. The saved Co60 first-step IDs give the exact
union of the two strip lists and guards. Keep all accepted records, including
noncandidates. Only the missing isolated Cs137 card responses need calculation.
Register `strip_activity_profile` alongside `prompt_mixed_position`.

This approximation gives each parent at most one card. For each face use
the indicator of any contact in the first k strips for each k from 1 to 16.
Include both guard indicators and total trigger incidence. Project the
35 simultaneous Clopper–Pearson bounds onto the continuous Co60 fraction.
Use the first N−1 births conditional on the final time, allowing zero or
one hit from the final parent. Each unqualified or birth-dependent Cs137
mark can contribute zero or one. For a fixed bank apply the Bonferroni
correction over the measured marks. For independent finite parent samples
include all five calibration populations in the correction. The projection
is an outer set because the bounds do not force joint mark attainability.
The timing interval is separate. The isolated calculation omits absolute
phase effects, noise, pileup and multiple cards per parent.

For the separate matched-exposure study, run
`gegi_two_pose_distance.py study --declaration INPUT --output DIRECTORY`.
Register the result as `two_pose_distance` with the mixed study for context.
For new isolated Co60 counts use `gegi_two_pose_distance.py infer
--result COMPLETE.json --near-id ID --counts A B`. Select the near ID of
the known ray. Supply one count per pose of parents with at least one
trigger. An equal number of emitted parents in both poses is essential.
Equal live times alone do not ensure equal emission counts. Do not pass
free-running mixed-source trigger totals to this command.

Pose A is at the origin. Pose B is centred at the sum of the candidate
coordinates and turned 180 degrees about Y, exchanging the two local
positions. The first half of each original block supplies the response
order by Fisher's exact test. The second halves form one example per ray.
Condition on the total number of triggered parents. With equal unknown
exposure counts and equal probabilities, the symmetric hypergeometric
tails are bounded by those of a fair binomial with this total. Compare
each two-sided test to half the per-ray error budget. Keep both points
when either order is unresolved. These retrospective examples do not
measure coverage or infer a direction.

For a common three-pose design, use the same whole-parent transport
and native collector for the four missing local coordinates only.
Run `gegi_three_pose_location.py study --declaration INPUT --native
COMPLETE.json --output DIRECTORY` with the original four-position and
two-pose results bound in the declaration. Register `three_pose_location`
in the same study as `two_pose_distance`. For new matched Co60 exposures,
run `gegi_three_pose_location.py infer --result COMPLETE.json --counts
A B_MINUS B_PLUS`. Use counts of parents with at least one trigger
under the same isolated response and equal emission counts in all views.

The detector centres in global mm are (0,0,0), (−120,0,120) and
(120,0,120). Rotate each translated detector by 180 degrees around Y.
The command needs no direction or true case ID. It compares all three
pairs for each source point. Exclusion requires significantly opposed
calibration and observation orders, each at the two-sided threshold
0.05/3. A wrong order in either test costs at most 0.05/6 in the
corresponding tail. Summing these two bounds over the three pairs
controls false exclusion at a given true grid point under this model.
Shared evaluation blocks make the examples dependent. Keep every
retained position and distinguish the finite set from a distance interval.

For a steady Poisson source observed for the same duration at all three
poses, use `gegi_equal_time_location.py infer --calibration FIXED_RESULT
--counts A B_MINUS B_PLUS`. The calibration is the frozen three-pose
result. Each count is the number of isolated emitting parents giving at
least one trigger, allowing the full response to each emission. Under
independent thinning, the counts are Poisson with means proportional
to the pose efficiencies. Conditional on their sum, two views with
equal response give a fair binomial split. The common activity and
duration cancel. The order rule uses the original calibration signs and
thresholds. Free-running trigger counts can differ when pulses overlap.

To simulate independent observations, declare the fixed result, duration
in seconds, activity in Bq, and distinct clock and transport seeds per
view. Run `gegi_decay_position.py --schedule-only --declaration INPUT
--output RUN` once. This saves Poisson counts and sorted uniform birth
times in ns, including empty exposures. Use `gegi_decay_position.py
--declaration RUN/schedule.json --output RUN/inputs` for the new blocks.
Use the existing whole-parent native prepare and collect commands with
`RUN/inputs/batch.json` and the declared detector reference. Then run
`gegi_equal_time_location.py study --schedule RUN/schedule.json --native
RUN/native/COMPLETE.json --output RUN/execution`. Register its result
as `equal_time_location` with the original `three_pose_location`.
Keep zero parents and bound each unresolved parent by zero or one hit.
The four examples use independent physical inputs and share the original
calibration. One example per position cannot estimate interval coverage.

Use `gegi_continuous_pose_readout.py --declaration INPUT --reference
EQUAL_TIME_RESULT --output DIRECTORY` for the continuous readout of
those same emissions. The declaration binds the original schedule,
noise seeds, calibration and acquisition tail. All 34 channels share the
physical timeline for each view. Save accepted cards, including guard
hits and noncandidates. A missing in-window current leaves a checkpoint
before its onset. Its committed cards cannot supply a final count.
Only pairs of complete views enter the exploratory order comparison.
Register the result as `continuous_pose_readout` with `equal_time_location`.
Pulse overlap can change the distribution of the counts. This use of
the isolated decision rule has no calibrated error guarantee.

For mixed observations with an empty daughter inventory, bind the
continuous cobalt result, Cs137 forward library, world point, original
activity and distinct seeds for each view in a
`gegi_cesium_pose_exposure_v1_declaration`. Use the same
`gegi_decay_position.py --schedule-only` and transport commands as for
equal-time cobalt. The schedule applies the detector rotation after
subtracting each centre. Keep all Cs137 parents and descendant times.
The whole-parent collector only needs groups starting before the
original recording end, including the tail. An empty list of groups
is a valid result with no new drift.

Run `gegi_mixed_pose_readout.py --schedule RUN/schedule.json --native
RUN/native/COMPLETE.json --output RUN/execution`. Register the output
as `mixed_pose_readout` alongside `continuous_pose_readout`. The two
signal stores retain separate event IDs. The combined analog stream
uses one original noise realization. Reuse a closed observation when
no extra current enters it. Reuse an open prefix only when no new
current precedes its missing onset. The original position comparisons
remain exploratory and do not identify the isotope of a trigger.

For a source in secular equilibrium before opening, bind that result as
`empty` in a `gegi_initial_pose_inventory_v1_declaration`. Supply the same
`reference_library` and `native_reference`, a transport seed, a separate
inventory seed per view in `inventory_seeds`, the producer bindings in
`inputs` and the study scope. In the transport environment run
`gegi_pose_inventory.py --declaration RUN/declaration.json --output RUN/inputs`.
The saved schedule includes only deaths of already present Ba137m nuclei
in each physical exposure. The electronics tail adds no new source time.
The new Cs137 families and their actual delays remain in the original study.
Use the same parent-native prepare and collect commands on
`RUN/inputs/batch.json`, then run `gegi_inventory_pose_readout.py --schedule
RUN/inputs/schedule.json --native RUN/native/COMPLETE.json --output RUN/execution`.
Register the result as `inventory_pose_readout` alongside the original
mixed and continuous recordings. Each view retains its noise seed, zero
deposits and any unresolved prefix.

For the isolated two-rate comparison, bind `inventory` to that study
result, `isolated` to the independent Co60 exposures and `fixed` to their
three-view calibration. Use its confidence, producer inputs and scope in
`gegi_initial_inventory_location_v1_declaration`. Run
`gegi_initial_inventory_location.py readout --declaration RUN/declaration.json
--output RUN/execution` once, then `infer` with the same paths. Register
`inventory_location` alongside `inventory_pose_readout`. The first stage
reuses the whole-parent electronics for the initial daughters. The second
combines accepted parent counts by the original first-contact mark, using
only the other cases for Ba137m calibration. Each case has a common Co60
rate and a mean rate for deaths of pre-existing Ba137m during the exposure.
New Cs137 births here contributed no in-window current.

The reported maxima hold the calibration efficiencies fixed within each
completion. For a candidate point, divide the error probability among
six Poisson means and twelve binomial efficiencies, using two-sided exact
marginal intervals. Expand each endpoint over its unknown count. With
nonnegative rates, the predicted count range must overlap the observation
interval in every cell. Project these linear inequalities onto each rate.
This gives a conservative outer set per case under the isolated model.
Cases share calibration samples. The intervals do not describe continuous
triggers, experimental coverage or arbitrary off-grid source positions.

For continuous spectra, declare `gegi_continuous_spectra_v1_declaration`
with the mixed `inventory` result, `fixed` three-view calibration, original
`report` and `archive`, ordered-uniform clock `seeds` keyed by view, source
`inputs` and `scope`. Run `gegi_spectral_calibration.py --declaration
RUN/declaration.json --output RUN/calibration`, then
`gegi_continuous_spectra.py --calibration RUN/calibration/COMPLETE.json
--output RUN/execution`. Register `continuous_spectra` in the same study
as the inventory readout. The calibration half of each Co60 bank keeps
its original denominator. Use its 250 emission times with the original
background and noise for that exposure. The observed case never supplies
its own background calibration.

Compare each observation with each other case at the same detector pose.
Use the shortest settled prefix common to all hypotheses in the pair.
For an open stream, the buffer start precedes every pending context.
Keep the full native records and unresolved events. At each energy bin
compare cumulative counts at or above its lower boundary, including
underflow and overflow. Average the absolute differences, add the absolute
gap in triggers without an energy, and sum over poses. The closest mean
across backgrounds is a descriptive match. The original count-stop
spectrum remains separate and includes summaries of rejected candidates.

For the original count stop, bind the above `spectra`, the archived
`prompt` cesium results and `activity` assignments in a
`gegi_clock_spectra_v1_declaration`. Include the new `random_seed`,
`noise_seed`, producer `inputs` and `scope`. Run
`gegi_clock_spectra.py --declaration RUN/declaration.json --output RUN/execution`
and register as `clock_spectra` alongside `continuous_spectra`.
The paired signal templates condition on the last recorded parent time,
with common ordered uniform arrival times for the other parents and a
common isotope draw, library draw and noise realization across hypotheses.
The original schedules and the three-view calibration are retained.
The comparison reports the closest spectrum separately by activity
assignment. Unknown currents leave the affected comparison open.

For measured line-region inputs, use the existing finite-site initializer
with an explicit count for each candidate. Declare `spectra` from the
continuous comparison, `prior` from the original two-cell predictions,
`library` and `cesium` from the source libraries, and `initializations`
keyed by trigger ID in a `gegi_measured_line_topologies_v1_declaration`.
Run `gegi_measured_line_topologies.py --declaration RUN/declaration.json
--complete A/COMPLETE.json B/COMPLETE.json --output RUN/COMPLETE.json`.
Register `line_topologies` alongside `continuous_spectra`. The line windows
are descriptive, lower-inclusive and upper-exclusive. Every equal-face
minimum cover retains each signed strip energy difference. Neither the
minimum worst pair mismatch nor the number of starts assigns an order,
an isotope or a physical site count.

`gegi_ordered_line_geometry.py --declaration RUN/declaration.json
--output RUN/execution` takes the measured topologies, the saved source
positions and the original missing-cell response. The declared model uses
paired strip averages and all retained center states. Each cover records
the ordered energy ledger, intersite flight offsets, internal residuals
and first cone at finite and parallel incidence. Resume with the same
inputs and code. Register the completed `ordered_line_geometry` file
alongside `line_topologies`. The minimum over orders and maximum across
events summarize conditional geometry without assigning a probability.

`gegi_strip_footprint.py --declaration RUN/declaration.json --output
RUN/execution` uses the ordered geometry, measured strip assignments
and canonical crystal GDML. Enumerate contiguous partitions on each face
and all equal-size group bijections. The existing max(2 keV, 2%) rule
on group totals is reported separately. Every supported order has one
center-initialized search per view. Propagate the physical cone angles
from the first proposed point before checking strip and crystal clearance.
An optimizer miss leaves that case undecided. Register `strip_footprint`
beside `ordered_line_geometry`. Path counts are conditional constructions,
independent of any source activity or probability model.

`gegi_strip_ray_bands.py --declaration RUN/declaration.json --output
RUN/execution` reads the completed footprint and its canonical geometry.
At a first site with axial projection p and transverse offset h from the
source ray, the incident angle to the parallel limit is atan2(h,r−p).
Rotate all later points through its change t. Each strip or crystal
halfspace becomes a cos(t) + b sin(t) < c. Intersect the connected open
sectors containing each original witness, then union over those paths
and intersect across events. The stored families and `at_radius` recover
actual paths. Register `strip_ray_bands` with `strip_footprint`. Finite
support is restricted to the nearest input through the world screen.

For a declared `gegi_measured_strip_site_basis_v1_declaration`, use
`gegi_photon_chain_site_basis.py prepare --declaration INPUT --output BASIS`,
then `collect --output BASIS` with the current single-worker cached-field
request. Use `gegi_strip_pulses.py --declaration INPUT --native
BASIS/COMPLETE.json --output RUN/execution` for full and grouped pulse
comparisons. The signed response scales with deposit energy in this
independent-carrier model. Each effective location generates one pulse.
Only internal flight offsets follow the first onset. After projecting
the two baseline poles, sum adjacent electrodes on each face and divide
by the square root of the number summed. Keep the full residual at the
same onset. Register `strip_pulses` with `strip_ray_bands`.

`gegi_three_view_strip_patterns.py --declaration INPUT --output RUN`
retains the common prefix of each saved continuous comparison. It uses
the empirical energy distance of the 34 binary contact indicators with
Euclidean cost. Any empty empirical distribution leaves the required
comparison unavailable. Register `three_view_strip_patterns` alongside
`continuous_spectra`. Errors use the simulated position only after the
choice among response templates.

`gegi_single_parent_matrix.py --declaration INPUT --output RUN` reads
the original isolated calibration split, three poses, independent
cobalt observations and initial barium inventory. Each block recovers
only the missing first-trigger energy against its original ADC digest.
The sparse key combines a mutually exclusive energy or guard class
with the 34-contact bitmask. Divide by all parents. Quiet and unknown
counts stay distinct. A zero entry in this empirical matrix has no
physical zero certificate. The simultaneous intervals apply to the six
specified indicators in each of eleven calibration columns per case.
Register `single_parent_matrix` alongside `inventory_location`.

`gegi_parent_response_sets.py --declaration INPUT --output RUN` projects
the isolated response through simultaneous binomial calibration and
Poisson count bounds over the five classes and total in each pose.
Two common nonnegative parent means scale the component efficiencies.
A linear feasibility problem keeps each total equal to the sum of its
exclusive intensities. Rate projections use the original exposure.
The separate equal-response construction uses the earlier calibration
limits, including repeated local positions. Register
`parent_response_sets` alongside `single_parent_matrix`.

`gegi_parent_mark_likelihood.py --declaration INPUT --output RUN`
fits two Poisson intensities and multinomial calibration probabilities
using the known triggers only. Equal marks share one likelihood term.
At each expectation step split each count by its modeled component
intensities. For a component with n calibration parents, k known
triggers and z assigned counts, the efficiency is the smaller root of
μe² − (n+z+μ)e + k+z = 0. Solve μ sum(e) = sum(z) over poses. Keep
quiet and unknown calibration mass separate. The objective compares
each response and observation to its saturated likelihood. Register
`parent_mark_likelihood` alongside `parent_response_sets`. The highest
local iterate cannot replace the all-completion outer regions.

`gegi_archive_cobalt_response.py prepare --declaration INPUT --output
NATIVE` binds archived transport blocks to the current field and detector.
Use `collect --output NATIVE` once with the existing Windows native worker.
One resident worker processes blocks in order. Each original positive
group is a durable SQLite transaction. Completed blocks have their own
COMPLETE.json. To pause at a block boundary place a STOP file in NATIVE.
Resume only after the prior process exits and the stop request clears.
The same collect command reopens matching groups including failures.
Archive transport is the physical input. No primary generation occurs.

On the existing scientific environment use `gegi_archive_cobalt_marks.py
--declaration RUN/marks-declaration.json --output RUN/marks`. Each call
consumes only sealed blocks in their original order. Keep completed
measurements. The final summary requires the full native completion
and all block bindings. Register `archive_cobalt_marks` in the
`single_parent_matrix` study after completion.

`gegi_first_interaction_map.py --declaration INPUT --output RUN` computes
direct single-photon sensitivity. Bind the canonical geometry, original
material tables, separate 662 keV initialization, matrix and both full
monoenergetic archives. At each crystal volume node the density is
μGe exp(−μGe LGe − μAl LAl − μair Lair)/(4πr²) in mm⁻³. The lengths
follow the straight segment from the source to that node. Integrate
each nominal pitch region including the periphery. The direct photon
response ends at the first Ge interaction, before any charge or trigger.
`DirectResponse(cfg).response(source_mm)` accepts a continuous exterior
position in detector coordinates. Register `first_interaction_map` with
`single_parent_matrix` for the spatial display, per-line pose shares
and the independent positive-deposit totals. Equal-exposure shares
assume a constant photon emission rate across poses.

`gegi_photon_strip_contrast.py --declaration INPUT --output RUN` reads
the original monoenergetic scalar stores. Normalize each direct X
marginal per first interaction. For strips 1–16 use (R−L)/(R+L) from
the two near maps. Give the guard zero directional weight. Average
over distinct collecting X contacts in the saved accepted readout.
Each failed or flagged parent permits any score in [−1,1]. Completed
rejections and silent photons have zero contribution. Original batch
IDs and scores stay under RUN. Register `photon_strip_contrast` with
`first_interaction_map`. This comparison uses historical electronics.

`gegi_line_pose_projection.py --declaration INPUT --output RUN`
uses the original isolated above-window category (≥663 keV). For
each source point, the allowed three-pose probability vectors span
the triangle of the two Co lines and the fixed Ba position. Condition
on the total, optimize over the closed triangle and clip it with three
simultaneous binomial intervals. Keep the union over unknown-count
completions. A zero signal weight is allowed. Line weights are shares
of this measured category only. They cannot give activities. Register
`line_pose_projection` with `first_interaction_map`, `single_parent_matrix`
and `parent_response_sets`. The projection assumes a pose-independent
acceptance factor for each line and independent isolated observations.

`gegi_pose_leakage_bound.py --declaration INPUT --output RUN` uses
each case's disjoint Ba donors. Within each pose let q bound the Ba
above-window fraction from above, and r bound the corresponding mixed
fraction from below. If B and T are Ba and total above-window intensities,
then (1−q)rB ≤ q(1−r)T because the remaining Ba triggers are a subset
of all remaining triggers. Clip the same mixture simplex with these
constraints and simultaneous pose intervals, allocating the per-case
error over twelve tails. Register `pose_leakage_bound` alongside
`line_pose_projection`. The donor response must transfer within pose.

`gegi_cobalt_incidence.py --declaration INPUT --output RUN` reads the
original compressed LH5 track tables, including parents absent from the
positive-deposit stream. The historical photon inventory includes
secondaries. Filter track births by the actual RadioactiveDecay process.
Each block keeps local parent, track and row identities, time in ns,
birth position in mm, raw momentum in MeV with c=1 and energy in keV.
Line 1 and 2 use the original inclusive windows. Line 0 retains other
emissions. A positive chord records the straight path through Ge, with
entry distance from the birthplace and nominal X/Y bins 0–17.
Misses carry zero path and bins −1. Add the block offset only when
looking up a global parent. Register `cobalt_incidence` alongside
`first_interaction_map`. These are calibration inputs at one position.

`gegi_cobalt_contact_response.py --declaration INPUT --output RUN`
consumes newly completed measured blocks. It joins the original local
parent and its exact raw tracks to the global event ID and readout.
All positive Ge steps contribute once to the energy ledger by source
photon track. Other and unknown ancestry remain separate. A response
column is indexed by the full sorted list of line and straight X entry
bin pairs. Misses retain bin −1. Within each column the empirical lower
probability of a trigger or contact is its count divided by all parents.
The upper includes every unresolved response. Contacts can co-occur.
An unobserved geometric class has no response estimate. After full
completion register `cobalt_contact_response` with `cobalt_incidence`
and `archive_cobalt_marks` for contact-specific bounds in Control.

`gegi_cobalt_direct_parent.py --declaration INPUT --output RUN`
uses the source tracks, exact birth energies and original pose roster.
For each photon multiply the external survival by one minus the Ge
survival along the chord. Propagate the probabilities of zero, one and
two or more direct interactions by distinct source photons within a
decay. Each line's X profile integrates its first-collision density
between pitch boundaries and counts photons. The parent response
counts a decay only once. Save the covariance of the eight mean
probabilities because the emission sample is shared. The three-view
share covariance uses first-order propagation. Register
`cobalt_direct_parent` alongside `cobalt_incidence`.

`gegi_pooled_pose_response.py --declaration INPUT --output RUN`
uses one common scale per exclusive trigger category multiplied by
the direct geometric offset. Calibrate on the eight original first
halves and compare with the reserved second halves. Invert the sum
of independent unequal binomials for each common scale. The joint
region shares the products of Co rate and category scale across poses,
with separate Ba donor constraints. It conditions on fixed simulated
geometric offsets. The empirical maximum uses known marks only. A
missing calibration category can prevent that estimate while the
region remains available. Register `pooled_pose_response` alongside
`cobalt_direct_parent`, `single_parent_matrix` and `parent_response_sets`.

### Estimate a new isolated mixed exposure

Use `gegi_measured_pose_inference.py export --declaration INPUT --output RUN`
once for a new-data calibration. The export pools all twelve Ba donor
exposures by detector pose and retains only the original Co training
halves. Supply the resulting calibration with the same isolated
electronics, no added noise, fixed Ba position (−40,0,40) mm and an
independent equal-live-time recording at each of the three poses.

```text
python tools/gegi_measured_pose_inference.py infer --calibration RUN/COMPLETE.json
    --seconds T --a G M B L H U --b-minus G M B L H U --b-plus G M B L H U
    --output RESULT.json
```

Use one command line. T is the live time in seconds per pose. A is
at the origin. B− and B+ are at (−120,0,120) and (120,0,120) mm,
rotated 180 degrees about Y. Supply separate integer counts for each
pose. Count the first trigger per parent once. G includes guard events,
then M covers missing energy, B covers energy below 660 keV, L covers
[660,663) keV and H covers energy at or above 663 keV. U counts
unresolved parent responses. Known silent parents have no trigger.
The result preserves unavailable estimates and reports the retained
positions, distances in mm, Co activity in Bq and mean initial Ba
death rate per second. An unbounded upper endpoint is null.
Do not apply this calibration to its donors or to continuous streams.

Add `--range-response RANGE/COMPLETE.json` with the matching geometric
response to obtain `continuous_range`. Its known-only point fit can
be estimated, background-only or unavailable. A feasible zero lower
bound for the Co rate leaves both rays unconstrained, even when the
known-only fit has a unique maximum. Otherwise the segment projection
divides all intensities by the expected number of Co parents and uses
the normalized right endpoint amplitude as its distance coordinate.
Allowing separate Co calibration scales at the two ends gives a
conservative outer interval. Retain any undecided segment and its
solver status. The bounds apply only within the modeled rays.

### Single-view position and activity outcome

For the original mixed count-stop observation, use
`python tools/gegi_single_acquisition.py --declaration DECLARATION.json
--output FOLDER` with local paths. Register the resulting study.json
in Source studies. The declaration identifies the acquisition, archive,
single-view cards and seven existing analyses. The assembly preserves
all original trigger IDs and checks the parent clock separately from
the recorded live time. It reads saved results without running a fit.
Only the simulated last birth with known parent count supplies the
total-activity interval. Keep the conditional two-position signal
inputs distinct from the four-position count and spectrum models.

### Continuous isotope fraction on one readout

For the forward line calculation use
`python tools/gegi_common_line_support.py --declaration INPUT` with
the original acquisition, single outcome, mixed plan, Cs and Co libraries,
prompt response, activity assignments and confidence. Register COMPLETE.json
as `common_line_support` alongside `single_acquisition_outcome` in a study.
An emission must have the recorded radioactive-decay creator, original
line energy and a descendant with positive Ge deposition before the end.
This allows passive interactions and partial energy deposits. Use the first
such step per parent. For two lines of a single cascade use the later of
the two first steps. Keep source and electronic identification separate.

For delay d, live time L and last birth T, a uniform birth has exposure
weight max(0, min(1, (L−d)/T)). The final birth contributes only for
d < L−T. Combine the first N−1 exchangeable labels with that single
last parent. The joint no-hit probability uses the sum of disjoint
per-parent isotope probabilities. For a conservative finite-library
upper limit, take the one-sided exact binomial limit for all parents
that could contribute if born at zero, then allow all N births this
full window. This assumes independent transport parents at fixed
geometry. It does not bound detector systematics or identify a card.

For an independent initial stock at the same coordinates run
`python tools/gegi_common_inventory_support.py --declaration INPUT`.
Bind the line result, original initial-inventory batch and native
completion, pinned inventory source and confidence. Register the
generated study.json to compare the two nuclear initial conditions.
The exposure ends at the original parent stop, followed by the same
electronics tail. For each mark with first deposit delay d, integrate
the stock decay intensity through min(T, L−d) if positive. Divide by
all matched initial deaths including zeros. The additional daughter
deaths are independent of new parents and are outside the count stop.
The lower bound uses definite line deposits with d shorter than the
tail. Its confidence is separate from that of the empty-start bound.

For the independent matched Co archive use
`python tools/gegi_common_cascade_support.py --declaration INPUT`.
Bind the line prediction, measured archive, position key and confidence.
The emission tracks and per-track deposited energies identify two
distinct contributing line photons in a single decay. Only parents
whose last Ge step fits inside the tail contribute to the lower bound.
The original small response libraries remain fixed.

For the paired calibration use `python tools/gegi_paired_cascade_response.py
--declaration INPUT` with the aligned and cross calibrations, their
three transport results, the matched cascade result and the contact
archive. The compact deposits omit intermediate track parents. The
reader follows the original track tables to the transported primary
and the corresponding nuclear photon. It keeps the full group,
original mark, absolute proposal weight divided by the parent count
and all quiet and unavailable outcomes. The covariance is in position
order, then variable order, centering each alternating guide separately.
The independent archive covariance is stored separately.

For the conditional direct-pair input, run
`python tools/gegi_direct_pair_stratum.py --declaration INPUT`
with the paired calibration, incidence archive, geometry and
matched position templates. Then use `gegi_direct_pair_transport.py`
with `prepare`, `propagate` and `export` in that order, each with
the local declaration directory. Both unattenuated line rays must
cross the crystal. Translate whole emission trees, keeping momenta
and times. Each selected parent carries K/(N m) with K eligible
in N emitted and m selected. Keep all other paths in the original
proposal with their original weights and denominator. The native
batch uses the existing guided transport interface. A pair of
intersections does not imply two deposits or two triggers.

`python tools/gegi_direct_pair_support.py --declaration INPUT`
uses the exported transport and the original position-region
calibration. It joins the two emitted roots to the deposited energy
of their descendants and checks energy closure. Split the tail
budget over membership and conditional double deposits across
positions. These bounds apply to simulated direct contributions.
Keep this classification separate from all measured inputs.

`python tools/gegi_direct_pair_complement.py --declaration INPUT`
uses the support file and original calibration. Set contributions of
eligible guide parents to zero, keeping all 500 original ordinals.
Recompute simultaneous limits for that complement, the unchanged
reference pools and the direct membership probabilities. The two
pieces share one error budget with each other and the three views.
Conditional response intervals are still required before inference.

After the native worker closes its store, bind the completion, plan
and complement in a local declaration. Run
`python tools/gegi_direct_pair_response.py export --declaration INPUT`.
The exporter resumes one saved mark per physical parent and keeps
zero, rejected and incomplete parents distinct. For each measured
category, multiply conditional limits by the corresponding endpoints
of the membership interval and add the complementary limits. In a
trigger contrast, subtract the upper direct term of the second
position from the lower direct term of the first. This respects
shared archive emissions without treating positions as independent.

Use `python tools/gegi_direct_pair_response.py infer --calibration
CALIBRATION --observation MEASUREMENT --output OUTPUT` on an independent
isolated three-view observation in the measured mark format. The
calibration contains no line ancestry. It returns simultaneous
regions for position and rates conditional on the fixed two rays
and geometry. Keep the previous point estimator and its sealed
observations separate from this calibration.

After the full measured region is sealed, run
`python tools/gegi_common_line_validation.py --declaration INPUT
--region REGION --cascade CASCADE`. The optional cascade file is
displayed alongside the comparison. The scorer reads complete transport
streams bound to the original acquisition database. It checks the
entire group ledger including delayed groups. It never infers trigger
ancestry from nearby signals. Register the new study.json separately.
Keep truth in validation only, outside the measurement and estimator.

In the existing Linux analysis environment run
`python tools/gegi_common_readout_fraction.py --declaration INPUT --output FOLDER`.
The declaration binds the single-view result, prompt mixed response and
activity comparison, with domain [0,1] for the Cs fraction of total activity.
The stored clocks give one uniform per whole parent. At equality the
parent is still Co. Only arrivals inside the recording can change a signal.
The plan keeps the noise seed, onset, ordinal, bank index and missing
group identity. A suffix of Co groups and a prefix of Cs groups in
threshold order identify each distinct input for a fixed clock and position.
Once all Co groups have disappeared, all positions share that input.

Use `python tools/gegi_fraction_readout.py --execution EXECUTION` for the
outer set. The execution binds the plan, first missing threshold, counts
of needed, reused and deferred signals, and worker count. Each worker
inherits read-only currents. The parent alone commits responses to SQLite.
Resume with the same command after the process has exited, only if
readout.json is absent. The saved whole-parent counters refer to the
representative upper endpoint. Only the digitized response is shared
within each cell. Keep every earlier response file in place.
Above the first missing Cs threshold the original test cannot exclude
a point. Keep this suffix unresolved without computing the remaining
reference rows. The threshold is a property of the coupled simulation.

Run `python tools/gegi_fraction_region.py --execution EXECUTION` in
the same environment to collect complete position columns. It only
reads the response database. A column is saved once and matched to
its original counts on subsequent calls. After readout.json has been
sealed, collect the remaining columns and register study.json in
Source studies. The calculation sweeps shared thresholds in reverse,
uses the saved rank for each original complete assignment and keeps
the missing suffix distinct from both retention and exclusion.

The section Coupled activities on the original clock uses
`gegi_mixed_activity_sets.py`. For total T and Cs fraction f the
paired coordinates in Bq are (Tf, T(1−f)). Each retained cell
defines its own piece. Upper and lower endpoint ownership reverse
for Co. The unresolved suffix and zero-Co case are separate.
The timing interval has marginal coverage only. The two displayed
projections cannot be combined as independent activity intervals.

In the shared-readout fraction panel, expand “Why the reference
decision changes” to see which simulated reference inputs changed.
Each comparison uses the archived ranks at the boundary and in
the adjacent interval above it. The parent ordinal belongs to
the simulated clock. The measured cards remain fixed.

### New cesium families during the readout

Use `gegi_cs_delay_bank.py --declaration FILE` for independent
calibration at the two additional detector positions. The original
A archive is reused. A completed block retains its raw transport,
the relative delays of every positive parent and the original event
for each family that could arrive in time. Each block has its own
denominator. Do not exclude zero parents or count sibling groups
as independent births. For the two additional frames only,
`gegi_parent_history_native.py prepare` takes the finished bank as
its library. Use its original detector reference and collect once.
The A currents remain in their original store.

Use `gegi_cs_delay_response.py --bank COMPLETE.json --output RESPONSE`,
then `gegi_observation_control.py link-cs-delays --response RESPONSE`.
The mixed template shows the probability at the declared activity.
New observations with `cs_equilibrium_Bq` also show their own value.
A direct initial Ba input does not specify the Cs parent process.

For one family with earliest positive Ge deposit at delay `d`, a
uniform parent time has admission probability
`min(1, max(0, (live - d) / exposure))`. Average over all parents
before applying Poisson thinning. The one-sided Clopper–Pearson
upper bounds use every family with `d < live` as a possible arrival
and split the error probability over three poses. This bounds the
probability of at least one deposit over the full planned clock.
It does not estimate the chance of a changed trigger, include
detector-model uncertainty or rescore a partial recording.

Use `gegi_cs_family_clock.py --declaration FILE` with the linked
response, paired training library and both completed current
stores. Its `families.json` records parent arrival intervals and
one shared Cs sequence per training schedule. Each independent
Poisson sequence conditions on the absence of a missing current.
The excluded probability stays in the per-view law. The weighted
Co additions, noise seed and initial Ba signals remain unchanged.
Use all siblings in time order on the same electronic readout.

For the three-source response run `gegi_cs_family_readout.py`
with `--declaration FILE`. It saves distinct changed traces and
reuses shared zero-Co controls and unchanged schedules. Index
them with `gegi_cs_family_timeline.py --common COMPLETE.json
--timeline ORIGINAL --output INDEX`, then use
`gegi_observation_control.py link-cs-common --timeline INDEX`.
On new equilibrium-Cs inputs at 185 kBq and zero or 37 kBq Co,
Control reports the common-readout mean for each settled prefix.
The change is relative to the original conditional prediction
using identical weights. A view with no settled samples supplies
no comparison. The availability probability covers the entire
simulated record. Use the earlier reference thresholds only with
their own model. A measured pattern has no simulated parent tag.

For the independent software check, `gegi_interior_pose.py`
prepares the Co and initial Ba populations. Use the same registered
protocol with `gegi_cs_common_holdout.py --protocol FILE --output
CS_FOLDER` for the independent new Cs families. Prepare and collect
the three separate native batches. A zero in-window Cs population
is a valid input. Preserve all the late groups in the census.

Use `gegi_cs_common_holdout.py --capture FILE --output FOLDER` for
the two readouts with common background and noise. The capture
declaration links the three original clocks, plans, stores, noise
seeds and the frozen cohort protocol. Each numbered slot supplies
only `samples.json` to the measured position pipeline. Export
`reference.json` at the same two reference activities in both
slots. Save the Control receipt in each slot before joining truth.

Run `gegi_cs_common_comparison.py --capture COMPLETE.json --results
RESULT0 RESULT1 --output FILE` on the sealed predictions in slot
order. The discrepancy for one source hypothesis is the largest
absolute difference of observed and mean counts over the five
categories and the banks of all three views. Each observed view
uses its own settled duration. An empty settled interval in any
view leaves the three-view comparison unavailable. All tied
minima are retained. A smaller discrepancy describes these
measurements only. There is no calibrated classification threshold.

Use `gegi_cs_activity_transfer.py --declaration FILE` to build
activity support from the linked common timeline, original paired
training schedules and transfer. Install its result with
`gegi_observation_control.py link-cs-activity --transfer COMPLETE.json`.
For new mixed observations, supply `co_Bq` and `cs_equilibrium_Bq`.
Direct initial Ba inputs retain their own model.

At equilibrium the ratio of supplied to reference Cs activity
multiplies both the mean initial Ba arrivals and the mean arriving
new Cs families. A schedule with b initial Ba and f new families
has relative weight proportional to that ratio raised to b + f.
One family can contain multiple currents. Normalize over whole
schedules within the zero and positive Co strata and retain the
Poisson mass of each stratum. The original and changed traces
use identical weights in each signed comparison. Missing-current
probabilities refer to the full window even for a settled prefix.

Control shows the common Cs range for the zero-Co background and
the supported positive Co interval for each point at the supplied
Cs rate. The positive domain requires the conditional mean counts
to lie within each training bank's joint convex hull. The zero-Co
case uses only the background count range. A missing bank rules
out the three-view discrepancy for that hypothesis. These ranges
describe numerical support in the simulation library. They have
no confidence level. Unlinked installations retain the fixed-rate
calculation.

### Unknown activities on a common recording

In the continuous mixed source method, open **Unknown activities**
and copy the template. It includes `"fit_activities": true` and
omits all supplied rates. Fill the three measured views. To export
from anonymous positions use `gegi_spatial_mixed_response.py
--timeline ORIGINAL --positions POSITIONS --fit-activities
--output FILE`. Import and reopen in Control as usual. This
method requires the equilibrium Cs transfer. The fixed-rate
template remains available for prediction.

The **Readout** column shows the first missing input time for an
open view. **Settled time** ends at the last point usable for the
comparison. An open view can have zero pending triggers. For
example, in the Cs-only control 0bea074e, A has 13 committed
triggers and none pending, yet its input stops at 1.49 ms and
only 1.33 ms enter the fit.

Every candidate has one Cs activity across all views and one Co
activity at a fixed calibrated position. The zero-Co hypothesis
has no source position. Each fit uses one constrained sequential
least squares programming (SLSQP) solve from the reference rates.
It minimizes the maximum absolute discrepancy in the five settled
counts over the four training banks. Only the training arrival
support constrains the rates. Each open view uses the same cutoff
for data and predictions. A view without any settled interval
leaves the joint fit unavailable.

A boundary label includes numerical contact within 1e-6 in the
scaled activity or arrival constraints. Inspect the saved margin
and solver status for numerical details. A failed solve has no
reported activity estimate. The table compares local solutions.
It supplies no likelihood, activity confidence limits, detection
decision or measured range.

### Compare a saved activity fit to separate source data

Use `gegi_observation_holdout.py seal --roster ROSTER --output
SEALED` on saved unknown-activity fits. Each list item supplies
`id`, `exposures` (all actual clock identifiers) and `observation`
(the Control ID). For missing results supply a null observation
and a failure reason in `failure`. Keep these rosters separate
from position fits. Supplied-rate predictions have no fitted
activities to compare.

Only after sealing, use `gegi_observation_holdout.py score
--sealed SEALED --truth TRUTH --output SCORES`. The truth file
maps each case ID to `co_Bq`, `cs_equilibrium_Bq` and
`source_mm` for the Co position. Use null for the position when
Co activity is zero. Cs uses the calibrated position and
equilibrium assumption. Link an available observation with
`gegi_observation_evidence.py --sealed SEALED --scores SCORES
--case ID` and reopen it in Control. The displayed signed error
is the fitted activity minus the configured activity at the
matching hypothesis. All alternative solutions stay in the
record. Repeated and overlapping measurements stay separate
from the unshared summary. No fitted distance or detection
decision follows from this comparison.

### Independent mixed measurement at new activities

For a single blind exposure use a separate
`gegi_m5_activity_holdout_v1_protocol` with positive `cs_Bq`
and `co_Bq` and `recording_order` equal to `["mixed"]`.
Link this same protocol from the angular transport declaration
and the new Cs schedule. The Co rate sets the three Co clocks.
The equilibrium Cs activity sets both the initial Ba-137m
population law and the rates of new Cs-137 parents. Retain all
delayed families beyond the exposure in the transport census.

Keep the original duration, readout tail, poses and detector.
Use the `--protocol` and `--capture` modes of
`gegi_cs_common_holdout.py` for the new Cs clocks and shared
readout, respectively. Only the anonymous samples supply
measured positions. Export with `--fit-activities` and seal
all saved alternatives before using the configuration to score
them. The earlier paired control uses its original protocol
and reference activities.

For a single independent Cs-only control, use the same activity
protocol with `co_Bq` set to zero and `recording_order` set to
`["blank"]`. Omit a Co position and Co clock. The detector setup
references the original geometry and the new protocol. Use the
protocol as `activity_protocol` in the initial inventory declaration
and as the input to the new Cs family schedule. Keep the three
view IDs, Cs positions and measurement duration identical in both.

The readout declaration binds the protocol as `cohort`, its
`noise_seeds`, the `cs_schedule`, software `inputs` and just the
`ba` and `cs` entries in `plans` and `native`. Run the same
`--capture` command. The two populations share the electronics.
The anonymous samples contain the detector settings and measured
records. Fit all five alternatives before joining separate truth
with `source_mm` set to null.

### Install or build the three-view activity calibration

For a clean student installation place `three-view-activity-model.json`
in `.local/gegi-saved-inputs/` under the project root. Open a new
three-view measurement in Control and select **Continuous readout ·
Mixed source response**. The current model supports a
supplied pair of equilibrium Cs and Co rates or the separate
unknown-activities template. The original fit-only file still
works. A full linked installation takes precedence.

Build the separate file from the installed linked training model
with the scientific Python and
`tools/gegi_cs_activity_model.py --with-predictions --output .local/three-view-activity-model.json`.
Omit `--with-predictions` for the fit-only model.
Use the matching software version. The count step at tick k+1
includes a trigger at tick k under the exclusive stopping rule.
This representation keeps common curves shared across hypotheses.
It includes no raw readout, saved observations or truth file.

### Reuse measured cards in Control

Choose **Continuous readout · Mixed source response**. Under
**Activity analysis** choose the fit or prediction, then select
a saved observation or upload the existing measurement file.
`gegi_observation_control.import_patterns` uses the measured
`observation.json` and its receipt for saved records. For uploaded
files the original JSON text preserves the numeric representation
of times. The normal mixed-input reader checks the three views,
each pattern, clock resolution and all supplied intersections.
A saved result or a validation attachment cannot supply the input.

Legacy cone-pattern inputs rely on the matching prediction
calibration and the user's knowledge of the original sample
clock for omitted electronics fields. Explicit clock mismatches
are rejected. Use **Open saved result** for a read-only lookup.

Use **Export measured patterns** on a selected saved result to
download `three-view-patterns.json`. The local observation route
`/patterns?id=ID` reads the normalized measurement and its receipt.
It does not load the saved result, its validation attachment or
the original calibration. The output has the cone-pattern input
type with any recorded electronics fields and signed intersections.
Choose an activity analysis at import time. Neither mode treats a
second use of the same recording as an independent exposure.

For an existing measured position file, use
`tools/gegi_observation_export.py --positions POSITIONS --output .local/patterns.json`.
The default calibration is the separately installed
`.local/gegi-saved-inputs/three-view-activity-model.json`.
Use `--calibration FILE` for another copy of that model.
Keep the original relative paths to the position declaration and
its anonymous samples. The exporter checks a joint digest of the
calibrated template, segments, angular settings and center file
hash. It reads no simulated parents or development timeline.

For existing anonymous 34-contact data use
`tools/gegi_observation_export.py --samples .local/RUN/samples.json --output .local/RUN/patterns.json`
in the scientific environment. The default center is
`.local/gegi-corrected-center-calibration.npz`. Pass `--center FILE`
for the same response at another path. The supplied measurement
must use the calibrated detector poses, electronics and timing.
New sample exports copy `poses_mm` (three XYZ detector translations)
and `rotation_y_deg` from the acquisition's transport declaration
via its bound calibration, in A, B-minus, B-plus order. Both
fields must match the activity template before fitting or using
saved positions. They document nominal placement. For legacy files
with neither field, confirm the matching setup independently.
The converter leaves the original samples unchanged.

The command creates a declaration and `COMPLETE.json` in
`positions/` beside `samples.json`. For a different input
basename it uses `BASENAME-positions/`. The original sample
identity is required to reopen that result. Reusing positions
requires no new waveform fit. Preserve the samples, declaration
and position result together. The compact model supplies the
output geometry and time support.

### Three-view Cs activity and inventory

Open `initial-inventory-location-dec14` in saved studies. The
isolated table converts the mean initial Ba-137m rate to Cs-137
activity when secular equilibrium holds. With feeding fraction
`p`, exposure `T` and mean lifetime `tau`, the mean initial rate
per parent becquerel is `p * (1 - exp(-T/tau)) / (T/tau)`.
The rate at zero uses `p` alone. This conversion has no meaning
for an empty initial daughter population.

Expand the source clocks to see the separate new-family expectations.
They condition on Cs birth times and use the installed isomer branch.
Only descendants of already admitted Cs decays contribute new
isomer deaths in the readout tail. The source-clock expectation
remains visible even when the detector record is incomplete.

### Paired inventory measurements

In the saved three-view observations, open `80d1a17f` for the
mixture or `c2f19022` for its initial Ba control. At the reference
rates Control reports how many cobalt positions satisfy every
available bank and whether barium alone satisfies its own limit.
Only settled times contribute. The two records share the same
initial inventory and electronic noise.

`gegi_paired_inventory_readout.py` takes a continuous schedule,
both sealed native stores and an output directory. The declaration
includes the paired noise seeds, original transport protocol,
recording order, sample exporter and recorder. Each view retains
its own electronics checkpoint. Only each input's `samples.json`
enters the position reconstruction. For PowerShell exports quote
the initial decay rate as `'175193.88581432044'` so the reference
value arrives unchanged.

### Fixed windows in a simulated mixture

Open `mixed-window-contributions-dec15` in saved studies. The
simulation table follows the sealed measured result. It counts
native current overlaps and digital changes separately. A tail
can change a code after a pulse ends. The expanded table shows
the number and peak magnitude of changes at the same saved times
and noise for each omitted isotope. Unstored windows stay unknown.

`gegi_mixed_window_contributions.py --declaration` reads the
original archive and native store. It checks generator states,
baseline and digital equality before writing the comparison.
It never runs the trigger selector on the modified voltages.

### Independent interior observation

Use `gegi_interior_pose.py --declaration INPUT --output TRANSPORT`
in the transport environment. The declaration binds the measured
calibration, two-ray response, independent clock seeds, source location
and the original Co and inventory protocols. A new exposure must lie
between geometric knots. Reuse the exposure duration, initial Ba law
and local detector frames. Each isotope has a separate batch in
`TRANSPORT/co` or `TRANSPORT/ba`. Prepare each with the existing
`gegi_parent_history_native.py` and the common native reference.
Collect them serially after any active worker has finished.

Reduce the two native stores with `gegi_interior_measurement.py
--transport TRANSPORT/COMPLETE.json --co-native CO/COMPLETE.json
--ba-native BA/COMPLETE.json --output MEASURED`. Export the anonymous
first triggers with `gegi_observation_export.py --measurement
MEASURED/COMPLETE.json --output .local/observation.json` in the
transport environment. The export checks all three views against the
saved category counts and orders triggers by measured fields alone.
Keep the original stores and measured records for provenance.
Import only the exported JSON in Control. Use the preselected paired
method and seal the holdout roster before consulting source coordinates.
The continuous readout of these same signals is a dependent measurement.

If a complete continuous fit has status `open_observation`, use
`gegi_stream_prefix.py --declaration DECLARATION --output PREFIX`
for a separate conditional comparison. The declaration binds the
full result, calibration, recording and affected code. Its `horizons`
map uses the zero-based pose index, the first missing onset in ns and
the number of processed frames in the saved open checkpoint. Retain
the closed views verbatim. Each affected pose reuses its scheduled
pulses, importance masses and noise at the same right-open sample
boundary. Empty Co prefixes share one background trace per schedule.
Only the number of cards emitted before this boundary enters the
conditional fit. The saved full duration count remains unknown.

To view a scored observation with its validation, run
`gegi_observation_evidence.py --sealed SEALED.json --scores SCORES.json
--case CASE_ID` in the transport environment. If a continuous prefix is
available, supply `--measurement MEASURED/COMPLETE.json --prefix
PREFIX/COMPLETE.json` at the same time. The link checks result hashes,
the combined measurement and the common transport and current stores.
It writes only a local reference beside the unchanged receipt.
Reopening a saved analysis displays the comparison. An upload never
reads source labels or the validation link.

For measured continuous imports use a separate roster with the same
`gegi_observation_holdout.py seal` and `score` commands. Link its
scores with `--sealed`, `--scores` and `--case` alone. Both the
full and unshared reports count all outcomes. For sources on the
modeled rays a unique fit gives a signed range error. Extrapolations
have their own denominator. An open recording never contributes a
zero residual. The continuous model supplies no interval coverage.

For a scored interval-only case with a full-clock analysis, use
`--measurement MEASURED/COMPLETE.json --continuous RANGE/COMPLETE.json`.
The continuous comparison reports committed counts and unknown
totals for open views. A complete continuous fit uses its own
calibration. Both displays refer to one set of exposures.

For the paired left position, use `gegi_paired_interior.py --declaration
PAIR --output LEFT/transport`. The declaration binds the original right
transport and continuous clock, the reflected source coordinate and
three new Co transport seeds. Keep original view names and parent IDs
inside the left output directory. Prepare only `LEFT/transport/co/batch.json`
with the original native reference. Retain the right Ba plan for both views.

For a new paired evaluation with both stream schedules prepared, run
`gegi_paired_evaluation.py --schedule LEFT/stream/schedule.json --output RUN`
in the transport environment. The schedule links the original right
measurement, the weighted reference preparation and all four current
plans. The command reports missing stores and runs the available steps.
Resume with the same RUN after each native collection. Reuse this one
directory for the whole evaluation to avoid creating separate copies
with the individual commands below.

The guided current store unlocks `clock`, `references`, `rank` and
`calibration` under RUN. The right Co and Ba stores unlock `measurement`,
`counts`, `marked` and `stream`. The last Co store adds `left-marked`
and `left-stream` using the same Ba readout. The two stream fits in
`range` and `left-range` require the completed calibration.
`comparison/COMPLETE.json` holds the final paired result. An absent
comparison means the evaluation is pending. A completed comparison
can include missing positions.

Prepare the left continuous order with `gegi_paired_stream.py --transport
LEFT/transport/COMPLETE.json --co-plan LEFT/native-co/plan.json --output
LEFT/stream`. After right readout use `--schedule LEFT/stream/schedule.json
--co-native LEFT/native-co/COMPLETE.json --right-recording RIGHT_STREAM/COMPLETE.json
--output LEFT/stream`. It uses the original Ba current store, delays and
noise seeds. Use the same calibrated `gegi_stream_mark_range.py` on each
complete recording. An open recording retains its original prefix.

Use `gegi_paired_measurement.py --transport LEFT/transport/COMPLETE.json
--co-native LEFT/native-co/COMPLETE.json --right-marks RIGHT_MARKED/COMPLETE.json
--output LEFT/isolated` after the right isolated marked fit. The command
reads existing Ba records by reference and reduces the new Co currents.
`LEFT/isolated/counts` retains the original count estimator result and
`LEFT/isolated/COMPLETE.json` holds the energy and contact result.
The combined observation file excludes parent labels and true position.

After both continuous fits use `gegi_paired_range_comparison.py
--left-marks LEFT/isolated/COMPLETE.json --left-stream-fit LEFT_FIT/COMPLETE.json
--right-stream-fit RIGHT_FIT/COMPLETE.json --output PAIR`.
Register `paired_range_comparison` alongside the right-hand
`interior_measurement`, `measured_mark_range` and `stream_mark_range`.
The comparison only reads saved outcomes. Every method retains
unavailable and tied solutions. The table compares signed radial
and activity errors with the actual three-dimensional displacement.
An equal distance on opposite sides can still imply a large displacement.

Control reads each saved isolated count fit to display the retained
intervals and total retained width on each ray. Touching intervals
merge. Gaps stay separate. A solver failure leaves that segment
undecided and outside the reported retained width. If zero Co is
allowed, both full modeled rays remain possible. The limits apply
to the isolated count model only.

Use `gegi_paired_prefix.py --declaration INPUT --output RUN` for
the separate conditional comparison when both A recordings stop
at the same first missing input and both B views are complete.
INPUT binds the paired comparison, assembled calibration, producers
and the recorded open horizon in ns and frames. Only the original
A schedules enter the unfinalized readout. Keep the existing noise
and all B inputs. The fitted statistic uses the number of cards already
committed by that cutoff. The final A counts remain unknown.
Register `paired_prefix` with `paired_range_comparison` in Control.
The comparison holds the missing-input time fixed and cannot calibrate
coverage or extend either trace past that time.

For the two off-axis calibration banks, run
`gegi_weighted_contact_response.py --declaration INPUT --output RUN`.
Bind the attached weighted clock, original isolated template and
producers. The 34 contact entries use contact ID minus one. The
envelopes allocate unresolved weight to either outcome. They omit
sampling error and preserve the shared emission sample.

`gegi_position_mark_response.py --declaration INPUT --output RUN`
uses the original training halves, replacing the right near column
with the independent archive and the two empty columns with measured
guided responses. INPUT binds these three records and the two pairs
of local positions. Register `position_mark_response` with the
original `marked_pose_range` and `archive_cobalt_marks` records.

The saved Gram matrix is in the explicit position order and uses
absolute mass per parent. Compare columns after dividing by the
direct interaction probability or, separately, by known trigger mass.
The latter estimates the conditional mark distribution. Sampling RMS
uses the trace of the estimated covariance, with a ratio linearization
for conditional shape. The alternating photon guides remain separate
strata. Unresolved marks contribute a separate triangle-inequality
envelope. The two comparisons share off-axis emissions.

Use `gegi_matched_cross_response.py --declaration INPUT --output RUN`
to add the two complementary current banks to the two measured banks.
Control shows trigger counts and paired response differences. Each
position uses the full parent denominator. The covariance traces
pair all four positions by decay ordinal within each photon guide.

Use `gegi_interior_measurement.py --transport TRANSPORT/COMPLETE.json
--co-native CO/COMPLETE.json --ba-native BA/COMPLETE.json --output MARKS`
to save the measured rows, including unknowns. Then use
`--measurement MARKS/COMPLETE.json --output RESULT` with the same tool.
Only the combined measured counts and duration enter the calibrated
estimator. Register the result as `interior_measurement` with
`pose_range_response` and `pooled_pose_response`. Report the signed
range error separately from three-dimensional position error.

For a paired continuous acquisition, use `gegi_interior_stream.py
--declaration INPUT --output STREAM`. Bind the same transport and
both native plans, the original continuous protocol and one independent
noise seed per view. Run once after both current stores complete with
`--schedule STREAM/schedule.json --co-native CO/COMPLETE.json
--ba-native BA/COMPLETE.json --output STREAM`. Register `interior_stream`
beside `interior_measurement` in the same study. Only the closed prefix
is available if a current is missing. Preserve the continuous trigger
cards separately from the isolated counts used for the fit.

### Continuous exposure clocks

Use `gegi_marked_pose_range.py --declaration INPUT --output RUN` with
the isolated calibration and two-ray response. Register `marked_pose_range`
alongside `single_parent_matrix` and `pose_range_response`. The saved
`calibration.json` excludes the reserved Co records. It scales first
triggers per direct opportunity by the sign of detector-frame X. This
assumes a common measured spectrum and contact distribution on each
side. The constant kernel retains total counts. The joint term compares
the step contacts, guard and missing flags and integrated agreement
over measured energy thresholds. No energy bin or mask needs a floor.

In each segment the two nonnegative Co endpoint coefficients sum
to the fitted number of parents per view. Their ratio sets the range.
Local standard deviations propagate empirical parent fluctuations
through the interior fit, sharing each calibration record across poses.
The selected side, segment, boundaries and model errors lie outside
this linear calculation. Held-out combinations share some records.

For new isolated measurements use `gegi_measured_mark_range.py
--calibration RUN/calibration.json --observation INPUT.json --output RESULT.json`.
Set `kind` to `gegi_measured_mark_range_v1_observation` and `seconds` to
the equal exposure per pose. The `views` object has keys `a`, `b_minus`,
`b_plus` in the original geometry. Positions in mm are (0,0,0),
(−120,0,120), (120,0,120), with Y rotations 0°, 180°, 180°.
The initial Ba position is (−40,0,40) mm. Each view supplies an integer
`unknown` parent count and a `triggers` array, including every known
first trigger. Entries contain `first_step_contacts` (unique IDs 1–34),
`energy_keV` (number or null), `guard` (boolean) and `energy_flags`
(string array). Keep the original isolated standard readout at zero
phase without added noise. Continuous cards require a different model.

To use separate responses at all eight local positions, export
`gegi_position_mark_range.py --matched RUN/COMPLETE.json --output CAL.json`
from the four-position calibration. Run `gegi_position_mark_range.py
--calibration CAL.json --observation INPUT.json --output RESULT.json`
with the same observation format. Store all outputs under `.local/`.
Each node interpolates the two measured endpoint responses per direct
interaction and applies its own geometric factor. The local derivative
shares each physical response across poses and combines guided parent
influences before estimating within-guide variance. The missing-parent
envelope uses the ratio of missing to known mass for each active
column and pose. It does not include sampling or interpolation error.

Use `gegi_aligned_cobalt_response.py --declaration INPUT --output RUN`
for the three aligned training positions. The derived
`RUN/calibration.json` works directly with `gegi_position_mark_range.py`.
It preserves the independent archive and initial Ba pools. Pair all
seven guided responses by ordinal within each photon guide. Register
`aligned_cobalt_response` alongside `matched_cross_response` in Control.

Use `gegi_position_region.py export --source CAL.json --geometry GEOMETRY
--guide GUIDE --output BOUNDS.json` with the derived aligned calibration,
the measured-pose inference calibration and aligned angular declaration.
Run `gegi_position_region.py infer --calibration BOUNDS.json --observation
INPUT.json --output REGION.json` on the same isolated first triggers as
the position estimator. The point estimator uses energy and contacts.
The outer region uses the registered five exclusive outcome counts
and the total. Each segment reports projections for Co activity in Bq,
mean initial Ba deaths per second and distance in mm. A null upper
rate denotes an unbounded projection. Keep every undecided segment.

For angular calibration, each parent contributes its likelihood weight
times an indicator divided by the weight cap. To bound its population
mean p from below, integrate the product of (1−v)+v X/p over a
Beta(1/2,1/2) variable v. At the true p, independence across parents
and the arithmetic-geometric mean inequality bound the expected product
by one even when the two guides have different means. Use the complement
for the upper limit. Concentrating missing weight into the fewest
possible parents minimizes the complement product at each v. The
implementation expands this polynomial in the Bernstein basis. It needs
no random draws. Archive and Ba use exact binomial limits, observed
counts use Poisson limits, and all tails share the same error budget.
Each linear program shares a column across poses within an amplitude.
Normalizing the two endpoint amplitudes to sum to one gives the
distance projection when zero Co has been excluded.

For Control, place the matching three files under `.local/` and run
`python tools/gegi_observation_control.py link --calibration CAL.json
--limits BOUNDS.json --reference REFERENCE.json` from the project root.
This records the installed files and their digests in
`.local/gegi-saved-inputs/three-view.json`. Under Saved analyses →
Source studies → Analyze a three-view observation, import the isolated
JSON shown there. The existing transport environment runs both analyses
on the same measured fields. The local record in `.local/gegi-observations/`
uses the measurement and three calibration digests as its key. Changes
to file names and truth labels leave the result unchanged. Reopening
uses the original observation and result digests, even without the
calibration installed. Calibration and observations stay outside the
student software archive.

To enable paired trigger bounds, run the same `link` command using
the exported paired calibration in place of BOUNDS.json. Keep CAL.json
and REFERENCE.json unchanged. The paired calibration binds its original
limits by digest. Control installs a separate
`.local/gegi-saved-inputs/three-view-paired.json` and offers the paired
method first. Choose the method before importing an observation. The
saved result uses the digest of its own limits and retains the original
choice. A record created before this selector uses marginal bounds.

For the combined direct-pair calibration run
`python tools/gegi_observation_control.py link-cascade --limits CALIBRATION`
with the file exported by `gegi_direct_pair_response.py`. Choose
**Cobalt cascade intervals** for an independent isolated measurement.
The saved result uses the cleaned observation and one calibration
digest. This method gives distance and activity regions, including
any zero-Co solution. The other methods keep their own marked point
fit and separate background test. Each method reopens its own results.

For independent position validation, fix the case IDs and exposure
identities before fitting. Use the original clocks of all components,
including shared background. Fill in the analysis IDs after fitting.
The roster is a JSON array such as
`[{"id":"run1","exposures":["co1","ba1"],"observation":"<64 hex ID>"}]`.
For an unavailable result use `"observation":null` and a nonempty
`"failure"` reason. Before opening the truth file, run
`python tools/gegi_observation_holdout.py seal --roster ROSTER.json
--output .local/sealed.json`. Then run
`python tools/gegi_observation_holdout.py score --sealed .local/sealed.json
--truth TRUTH.json --output .local/scores.json`. Supply one truth
entry per ID, e.g. `{"run1":[60,0,60]}` in mm, or null for Ba alone.
The commands use saved results and never run the estimator.

For a whole roster run `python tools/gegi_observation_evidence.py
--sealed .local/sealed.json --scores .local/scores.json`. The report
includes cases without an observation. Exact repeats count as one
signal set and conflicting outcomes remain visible. Matched blanks
contribute to sharing but never create a second signal. The Control
comparison table displays the same distance classification for
linked results. Narrowed means that the true radius is retained
and the full domain is no longer possible. The true side may still
be missing. Compare methods separately.

Read `all_cases` first. `unshared_cases` omits every member of a
shared exposure or repeated result group. Unique point errors are
conditional on a returned point. Position containment needs the
correct ray, distance containment uses the union across both rays.
Unresolved segments and missing results enter the fraction bounds.
Full ranges have their own count. A retained radius need not indicate
a detection or a useful constraint on distance. The exposure IDs
cannot certify that observations are independent of training.

For **Cobalt cascade intervals** the scorer records `interval_only`
and `not_applied` for the point and separate background test.
Read position retention, distance retention and full-range counts.
Keep an unavailable measurement in the denominator as a separate
case. Seal each method and calibration version separately.

Run `python tools/gegi_category_identifiability.py --limits BOUNDS.json
--output .local/equality.json` to check near and far endpoints at
equal source activities. At each endpoint the normalized geometry
cancels. In each view tie together all response columns that must
match, then merge groups sharing a column. Within each group the
intersection of every category interval must be nonempty, and its
attainable sum must meet the common trigger interval at a positive
probability. The output stores exact rational witnesses or interval
conflicts. A witness gives identical Poisson count laws at both
distances. By the triangle inequality at least one of the two mean
absolute radial errors is at least half their separation. This
worst-case statement concerns the saved category bounds only.

For the direct-pair calibration with unknown source and background
intensities use `python tools/gegi_cascade_endpoint_rates.py
--declaration INPUT` in the transport environment. The declaration
links the frozen calibration and specifies `co_near`, `co_far` and
`ba_near` as strings `1`, `1/2` and `1`. Compare the two aligned
views that exchange the endpoints. The analytic exclusion permits
any positive cobalt ratio. Else seek one common calibration at the
declared ratio, verifying every probability, difference and rate by
exact arithmetic. Failure to construct a witness leaves the case
undecided. See [the derivation](M3_SOURCE_LOCALIZATION.md).

To add an independent initial barium measurement, use the transport
environment and run `python tools/gegi_matched_background.py
--declaration INPUT` in the project root. The local declaration
has kind `gegi_matched_background_v1_declaration`, references
(`ref`, `sha256`) for the direct-pair `calibration` and isolated
`background` observation, three distinct `blank_exposures` in
A, B-minus, B-plus order, and `transfer` set to
`equal_initial_barium_law_and_exposure`. If a native measurement
is supplied, also bind its clocks, inventory and measured records.
Then run `python tools/gegi_observation_control.py link-blank
--blank RUN/COMPLETE.json` and select the matched barium option.
Include the same `transfer` and a list of `signal_exposures` with
the new isolated observation. Keep the blank and signal independent,
with the same duration, poses, detector, calibration and initial
inventory distribution. A changing background needs a different
transfer model. Never use a component extracted from the signal itself.

The joint solver leaves the 272 calibration tails at 1/6160 and
shares the 36 observation tails between signal and blank, giving
72 tails at 1/12320. Each pose has one common vector of expected
Ba trigger counts in both measurements. Use the per-category and
total constraints jointly. The standalone Ba interval alone discards
information. The validation roster lists the signal clocks. The
scorer appends the three blank clocks to track shared observations.

For a separate paired projection use the existing scientific Python
environment. Run `gegi_paired_trigger_difference.py --source CAL.json
--limits BOUNDS.json --output DIFF.json`, then
`gegi_paired_trigger_region.py export --source CAL.json --limits
BOUNDS.json --differences DIFF.json --output PAIRED.json`. Supply
local paths. For new isolated data run `gegi_paired_trigger_region.py
infer --calibration PAIRED.json --observation INPUT.json --output
RESULT.json`. Retain the original Control profile alongside it.

For each pair let D be the normalized trigger-weight difference
multiplied by the parent denominator. For independent ordinals and
weight cap C, the expected product of C+D is bounded by the nth
power of C plus the average expected difference, by the arithmetic
and geometric mean inequality. Invert Markov's inequality using
the lower product after unresolved outcomes. A common tail of
1/4200 covers 42 ordered contrasts and 168 marginal tails together
at nominal 95%. A bound on p(X)−p(Y) becomes linear after multiplying
both sides by the same nonnegative endpoint amplitude. Only columns
active together in that amplitude are linked. The region remains
an outer projection for the two isolated rays.

For one combined measurement run `gegi_joint_position.py --calibration
CAL.json --limits BOUNDS.json --observation INPUT.json --output RESULT.json`.
Pass the derived aligned calibration, its matching simultaneous bounds
and the original three-view isolated observation format. Read
`decision` before interpreting `point`. If `zero_co_permitted` is true,
the marked minimum cannot establish a cobalt position. The complete
segment and activity projections are under `region`.

Use `gegi_background_test.py export --calibration CAL.json --limits
BOUNDS.json --output REFERENCE.json` to bind the initial Ba reference.
For a new isolated measurement run `gegi_background_test.py infer
--calibration CAL.json --reference REFERENCE.json --observation INPUT.json
--output TEST.json`. The two samples need equal exposure at all poses
within each sample. Their overall activities can differ. The observed
sample must be independent of the reference and Co ordering. The
two-sample Kolmogorov–Smirnov statistic uses the registered pose
order, then the mean similarity to the Co training distributions.
All known score cutoffs contribute. The algorithm bounds the tail
over the unknown outcomes and counts ordered label paths exactly.
The resulting decision concerns the specified background law alone.
A rejection does not establish a particular source or distance.

Use `gegi_background_controls.py --declaration INPUT --output RUN`
for the archived Co-only exposures. It joins the original trigger
records and reconstructed energies by parent and waveform digest.
Register `background_controls` alongside `aligned_cobalt_response`.
The original location estimates stay separate from this test.

For the symmetry comparison use `gegi_midpoint.py --inputs INPUTS
--output RUN`. The first case comes from the separately saved Ba
store. The other two add newly transported Co at symmetric detector
coordinates. They share all Ba records. The program binds each
measured fit before checking the configured activities and location
together. Register `midpoint` alongside `aligned_cobalt_response`.

For the paired interior study, `gegi_position_pair.py --inputs INPUTS
--output RUN` reads the two new Co batches and their current stores.
Keep each original view ID as a clock identifier. The position comes
from the declared world coordinates and the detector transform. The
original Ba rows are shared through their saved references. The fit
uses the combined observation before comparison with truth. Register
`position_pair` alongside `matched_cross_response` in Control.

For the interior comparison, replace `--observation` with `--count-fit
RESULT/COMPLETE.json` and specify an output directory. This exports the
combined observations without truth labels. Register `measured_mark_range`
with `marked_pose_range` and `interior_measurement`. The outer segments use
the unit norm per unknown mark and the kernel's common count coordinate
to bound the change in residual at any possible optimum. They express
missing-record uncertainty separately from sampling variability.

Use `gegi_stream_mark_calibration.py --declaration INPUT --output RUN`
for the independent full-duration continuous calibration. Its inputs
are the original paired references, weighted arrivals and range geometry.
Use `--prepared RUN/prepared.json --weighted WEIGHTED/COMPLETE.json
--output RUN` after weighted readout finishes. Only full windows share
the target duration. Open windows retain their original watermarks.
Each local model uses an intercept, a Ba input count and separate Co
input counts by detector-frame X sign. A reused empty trace keeps its
original paired replicate. Preserve collecting strips, guards and
missing energies, independently of candidate selection.

Apply `gegi_stream_mark_range.py --calibration RUN/COMPLETE.json
--recording STREAM/COMPLETE.json --output FIT` after assembly and
interior stream readout. Register `stream_mark_range` with the
`interior_stream`, `interior_measurement` and `pose_range_response`
results. The response scales the actual current means at both
endpoints by the interpolated direct geometry. Unknown current
means stay separate. The fit uses the same trigger spectrum kernel
with collecting contacts, acting on entire continuous recordings.
Sort energies once to integrate threshold agreement using prefix
sums. Each view has its own intercept and background slope. The
source rates are common to the three views. The paired score error
groups all hypotheses sharing a simulated background and noise.
The fit flags extrapolation outside each training count hull.
An open observation retains its committed prefix without a full-time fit.

For a measurement without truth labels, export the detector settings with
`gegi_observed_stream_range.py --prepared RUN/prepared.json --output
.local/three-view-template.json`. Use a copy for each independent input.
Each of `a`, `b_minus`, `b_plus` needs a status of `completed` or `open`.
Set `missing` to the missing current onset times in ns for an open view.
Use an empty list for a closed view. Supply every accepted trigger in
time order under `cards`, including noncandidates. Each card has `id`,
`trigger_time_ns`, `energy_keV` (number or null), `event_energy_flags`,
`guard_contact_ids`, `x_collecting_strips` and `y_collecting_strips`.
Keep the original 1–34 contact numbering. Use the same continuous
electronics, background location, pose transforms and recording duration.
Run `gegi_observed_stream_range.py --calibration RUN/COMPLETE.json
--observation INPUT --output .local/three-view-result.json`. No Co
truth coordinate, parent list or source activity goes into the fit.

For measured spatial inputs from the seven isolated direct-pair
columns, use `python tools/gegi_spatial_inputs.py --declaration INPUT`
in the transport environment. Bind the isolated response, matching
template, center calibration and software in a local
`gegi_spatial_inputs_v1_declaration`. The complementary parents belong
to three different native databases. Their weights in the emission
ledger are importance multipliers. Divide by the original sample
count to recover the stored mass of each parent. Direct-stratum
weights already include membership and sampling. Preserve the
excluded guided IDs and the original archive ordinals.

Each column retains the first-trigger strip readings and the 34 by 29
signed ADC window from −80 to +480 ns. The full ADC digest, first
trigger time, contacts and energy must reproduce the original entry
before a window is saved. Use `window_volts` to decode an entry. The
seven donor columns exclude the independent archive, mixed readouts
and background. No new drift, particle transport or acquisition runs.

Run `python tools/gegi_spatial_sites.py --declaration INPUT` for a
separate local `gegi_spatial_sites_v1_declaration` with the completed
measurement reference, corrected center calibration, incident energies
in keV and software hashes. The existing M1 strip-energy checks precede
the joint all-channel waveform fit. The two lateral coordinates use
the strip centers. Depth and common onset vary. Retain every pairing,
sampled alternative, boundary and residual. Both orders are conditional
on a single photon under either measured-sum absorption or two scatters
and escape. The same parent can supply many alternatives and its mass
must only enter the denominator once.

Use `python tools/gegi_spatial_archive.py --declaration INPUT` with
`gegi_spatial_archive_v1_declaration`, the measured sites, archived
marks and software hashes. Each original block gets one checkpoint.
Run `python tools/gegi_spatial_background.py --declaration INPUT`
with `gegi_spatial_background_v1_declaration`, the same sites, the
source calibration and software hashes. Keep all initial Ba donors on
their own exposure clocks. Both commands recover only absent eligible
two-cell windows and verify the full original ADC digest before fitting.
Keep each parent once even if it admits multiple orders or lines.
The background receives the same photon hypotheses as cobalt, without
using the known simulated isotope to decide which interaction occurred.

Run `python tools/gegi_spatial_parallax.py --declaration INPUT` with
`gegi_spatial_parallax_v1_declaration` linking sites, archive,
background, scope and software hashes. This compares both endpoints
for each registered world ray at each pose. The parallel limit follows
the world ray through the detector rotation. The first-trigger mark
is the sign of the difference between absolute angular residuals for
every conditional cone. Retain the interval of differences and the
parallel comparison. No RMS cut or selection of orders is applied.
Keep each input population in its original normalization. Pool initial
Ba donors by deaths at each pose. Compare centered and joint marks
with total variation among known isolated cobalt first triggers.
Run `python tools/gegi_observation_evidence.py --parallax COMPLETE.json`
to link the result once. Control reopens six summary rows without
sending the per-parent projections to the browser. For each center
class the gain is the smaller sum of positive or negative absolute
mass differences after splitting by vertex. Scale known contributions
by total possible triggers, subtract the opposite unknown fraction
from each sign sum and clip at zero to obtain the displayed lower
bound. This allows arbitrary missing currents at fixed calibration.

For finite calibration, run `python tools/gegi_spatial_calibration.py
--declaration INPUT` with a `gegi_spatial_calibration_v1_declaration`
binding the parallax result, original confidence and software hashes.
The bands use per-parent outcomes including unknown assignments, the
existing bounded-weight method for the guided complement and binomial
limits for direct conditional, archived and initial Ba samples.
A union bound covers all indicated spatial cells in this comparison.
Keep membership and centered rates fixed for the example. Test one
shared conditional distribution for each detector-local aligned
geometry and the observed identity at the offset view. If the offset
identity fails, retain its transitions. Run
`python tools/gegi_spatial_transfer.py --declaration INPUT` with
`gegi_spatial_transfer_v1_declaration` binding the calibration,
confidence, original tail and software. It uses exact fractions of the
stored numbers to intersect conditional distributions per center
class on the incomplete side. No change to any calibrated interval.
Use `--parallax STUDY --transfer RESULT` together in
`gegi_observation_evidence.py` to display both. The result concerns
separate rays and this statistic alone.

Run `python tools/gegi_spatial_cascade.py --declaration INPUT` with
a local `gegi_spatial_cascade_v1_declaration` binding the original
parallax result and software hashes. This joins comparable parent
IDs to original two-line deposits after all measurement choices have
been frozen. It uses each local response only once and preserves the
population weights. Keep the calibration-only origin labels outside
inference. A deposit from each line family does not identify the
photon that contributed to a given strip or the number of vertices.

Use `python tools/gegi_spatial_history.py --declaration INPUT` with
`gegi_spatial_history_v1_declaration`, the sealed cascade join and
the software references. This is a calibration step in the transport
environment. Each component and original archive block has its own
checkpoint. Keep the block-local parent, track IDs, Ge STEP row IDs,
time in ns and energy in keV. Convert original local meters to mm.
The old Co decay_photons inventory also contains secondary photons.
Only radioactive decay photons or their guided primary equivalents
start families. Save all original primary photon Ge steps. A direct
photon deposit belongs to its own row. For descendants use the first
child of the original photon and require a unique compatible Ge post
position within the existing 1e-6 mm tolerance, after the step starts.
Unlinked energy remains explicit. A family can include a secondary
photon that transports energy away from the origin. Per-step terminal
contacts record where charge is collected. Neither a photon chord nor
the number of charged-particle steps establishes a scatter count.

Run `python tools/gegi_spatial_response.py --declaration INPUT` with
`gegi_spatial_response_v1_declaration`, the histories, scope and
software hashes. Account for all measured comparable parents. For
the geometry diagnostic require two consecutive photon steps, known
secondary creation processes, complete attribution, separate unsplit
charge collection and a fitted matching cell pair. Compare opening
angles with the archived local source and its alternate. Use the
original waveform optimum once, retaining alternate modes. The order
and branch are simulation references. This comparison does not test
energy error, topology inference or an experimental range interval.
Append `--origins RESULT` to the `--parallax` link command in
`gegi_observation_evidence.py`. Control displays eight aggregate
calibration summaries and keeps individual histories local.

For the sparse lateral calibration use
`python tools/gegi_spatial_lateral_native.py prepare --declaration INPUT`
then the same command with `collect` in the existing native environment.
Bind the measured sites, spatial archive, previous native completion,
its plan and matching lateral calibration, missing group count and
software in `gegi_spatial_lateral_native_v1_declaration`. Both axes use
the original ±0.4 strip pitch, separately at −5, 0 and 5 mm, with
500 keV injected at each point. Reuse original training nodes.
The 34-contact collector reopens its original SQLite checkpoint.
Keep the corrected field cache, boundaries, native identity and all
unavailable endpoints. The six-cell bundle bound to a different
center calibration cannot supply these corrections.

Use `python tools/gegi_spatial_axes.py --declaration INPUT` with
`gegi_spatial_axes_v1_declaration`, native plan, native completion,
scope and software. For each original measurement mode, interpolate
the positive and negative axial corrections linearly in depth.
Superpose the voltage increments at the original energy and onset.
There is no mixed X–Y term. The four offsets have 16 sign combinations.
Each gives one bounded linear least-squares problem on all 34 channels.
Orthogonal projection preserves the minimizer. Store every result,
active bound, rank and original mode. Keep an unresolved outcome if
a branch fails. The measured stage never uses source or order labels.

Run `python tools/gegi_spatial_axis_result.py --declaration INPUT`
with `gegi_spatial_axis_result_v1_declaration`, axes result, original
reference, scope and software. Compare the original reference optimum
with its correction and keep other modes. Report medians with original
weights on common pairs and retain unavailable pairs in the counts.
Link the comparison with `--axes RESULT` alongside the matching
`--parallax`, `--origins` and optional `--transfer` in
`gegi_observation_evidence.py`. The Control panel reports both changes
in angle error and the number of fits reaching a displacement limit.

Run `gegi_spatial_inventory_axes.py --declaration INPUT` with
`gegi_spatial_inventory_axes_v1_declaration`, axes, background, scope
and software. It applies the signed displacement model to the initial
Ba first triggers pooled within each pose. Run
`gegi_spatial_angular.py --declaration INPUT` with
`gegi_spatial_angular_v1_declaration`, inventory_axes, scope and software.
The 11 columns retain pairings, onsets, energy branches and weights.
For each mode, `residuals(mark,point,model)` yields opening minus
nominal scatter in degrees using local mm. Use `parallel=True` with
a local vector toward the source for the far-field limit. A null
residual retains an unavailable alternative. Both position models
share triggers and must be analyzed separately.

Run `gegi_spatial_crossings.py --declaration INPUT` with
`gegi_spatial_crossings_v1_declaration`, angular, confidence, scope
and software. For each pose the same two world segments are used
for all possible Co and Ba columns. The signed cone equation along
the segment has at most one internal extremum of the cosine. Split
there, solve each monotone part and keep each radius in mm. Count the
union over alternatives once per first trigger. A complete set missing
both segments is distinct from unavailable geometry. Calibration
uses the original direct membership, conditional and complementary
probabilities and pooled Ba inventory. Both models share a simultaneous
allocation with three reserved future measured views.

Use `gegi_spatial_endpoint.py --declaration INPUT` with
`gegi_spatial_endpoint_v1_declaration`, calibration (crossings),
software, scope and either clock (model means) or observation.
An observation has kind `gegi_spatial_endpoint_v1_observation`,
calibration_sha256, seconds per view and views in A, B-minus, B-plus
order. Each view supplies an unknown count and a patterns array.
Append `patterns(cal,pose,mark)` once per known isolated first trigger
using the matching angular measurement, including other triggers.
Each entry carries center and transverse labels. Both analyses
share the same data. Keep their results separate.

The profile uses the fraction of expected known triggers due to Co.
Its concave log likelihood includes both rate boundaries. The scale
matches the total observed count. A cell with zero nominal support
is kept explicitly. Only the separate projection uses finite calibration,
unknown currents and, for observations, Poisson mean limits. A feasible
rate interval with upper Co bound zero admits only background. The
known-only optimum cannot override a background-compatible region.
Each point uses its measured efficiency. No interpolation is assumed.

To display response centers, add `--angular RESULT` to the matching
`gegi_observation_evidence.py --parallax STUDY` command. Control lists
positions with positive Co separately from the Ba-only explanation
and identifies zero-mean categories by pose.

Run `gegi_spatial_observation.py --declaration INPUT` with
`gegi_spatial_observation_v1_declaration`, measurement (isolated),
calibration (crossings), software and scope. This checks the original
electronics, first-trigger digests and anonymous census. It applies
the same energy and position code to eligible windows, retaining
other triggers and unresolved currents separately. Pass only the
saved `observation.json` as the observation in the endpoint declaration.
Local `COMPLETE.json` preserves the measurement link and alternatives.

The existing `gegi_interior_pose.py` transport accepts a separate
`gegi_spatial_endpoint_transport_v1_declaration` for an independent
endpoint measurement. Supply angular (the measured crossing response),
endpoint (its exact roster key) and protocol with the same calibration,
endpoint, views and Ba transport seed. Keep the original detector,
exposure and view transformations. The original interior mode continues
to require a source between knots.

After sealing the independent fits, run `gegi_spatial_score.py
--estimates FIT --export EXPORT --output SCORE` with both COMPLETE
files and a fresh local destination. Supply `--angular-score SCORE`
beside `--angular RESULT --parallax STUDY` in the observation
evidence linker. Control shows the common exposure once, reports
each nominal fit and distinguishes the positive-Co positions from
background-only compatibility. No truth enters the fit.

When a separate mixed readout uses these same native inputs, add
`--mixed-windows POSITIONS --mixed-response FORWARD` to the score
link command. Both are COMPLETE files. Control verifies the common
cohort, clocks, sample identity and recorded IDs. The continuous
panel separates incomplete counts, conditional crystal coordinates
and the response check based on simulated current histories.

For new continuous measurements use
`gegi_spatial_stream.Windows(channels, observe=existing_callback)`
as the streaming readout context callback. Call `snapshot(stats)`
after finalization. At a missing input use `snapshot(stats, checkpoint)`
and keep the unfinalized readout checkpoint. Resume with
`Windows.restore(channels, snapshot, checkpoint, observe=existing_callback)`.
Context spans are half-open ADC sample intervals. Shared digital samples
link the corresponding IDs. The short signed window may be unavailable
even when the trigger itself was accepted.

For a new three-view mixed readout include both
`gegi_spatial_recording.py` and `gegi_spatial_stream.py` in the
interior stream declaration inputs. Use the existing
`gegi_interior_stream.py --declaration INPUT --output PLAN`.
Run `gegi_spatial_recording.py --schedule PLAN/schedule.json
--co-native CO --ba-native BA --output OUT` with both native
completion files. The three view records carry the original cards
and the spatial windows from one digitizer per view. The view
summary distinguishes committed prefixes from complete counts.
Keep each open checkpoint together with its linked spatial snapshot.

Export `gegi_spatial_samples.py --recording COMPLETE --output FILE`
from a continuous capture. Only anonymous measured fields are included.
Each view stores signed little-endian frames in time-major order
along with the original sample indices, event spans and overlap links.
`unpack(view)` returns absolute times in ns and a contact-by-time
matrix. It verifies every window digest, including shared frames.

Use `gegi_spatial_window_response.py --declaration INPUT` with
`gegi_spatial_window_response_v1_declaration`, recording, samples,
scope and software for a separate history-assisted forward check.
`response(view,components,live_ns)` accepts prepared native pulses
with onset in ns and scale, including all prior tails. The log mass
uses the existing quantized Gaussian bins on the unique retained
sample times. The event-dependent window selection and unrecorded
parts of the stream are outside this score.

Run `gegi_spatial_stream_positions.py --declaration INPUT` on the
anonymous samples alone. Use `gegi_spatial_stream_positions_v1_declaration`
with samples, center, lines_keV, native_channels, native_response_identity,
software and scope. The fit profiles both homogeneous voltage decays
from the full residual at each trial depth and onset. It keeps the
measured slow energies and all qualified pairings. A shared digital
context, clipped window or missing center stays unresolved. No
assumption of independent triggers is needed for the local fit.
Additional active currents are outside the single-onset model.

For historical continuous calibration cards only,
`gegi_spatial_reference_windows.py --declaration INPUT` accepts
`gegi_spatial_reference_windows_v1_declaration` with split (the
original stream prediction declaration), software and scope.
It computes the missing local ADC support at stored two-cell trigger
times. Both poles include all prior qualified currents. The four
positions share the same original per-channel noise sequence.
All saved card fields must agree. Each completed schedule is
resumable and contains one window set per distinct recording.

Run `gegi_spatial_stream_angles.py --declaration INPUT` with
`gegi_spatial_stream_angles_v1_declaration`, windows, segments
(the spatial crossings file), center, lines_keV, software and scope.
Each saved schedule maps its unique recording hashes to measured
position fits, conditional crossings and five whole-record totals.
The first four patterns distinguish neither segment, left, right
and both. Other includes every accepted trigger without a complete
measured cone set. Keep the counts together on their original clock.

Run `gegi_spatial_stream_prediction.py --declaration INPUT` with
`gegi_spatial_stream_prediction_v1_declaration`, angles, prediction
(the original continuous prediction), software and scope. This fits
the five totals jointly to the original complete-record design and
uses the same schedule split, deletion rule and projection support.
For an observation supply `gegi_spatial_stream_prediction_v1_observation_declaration`,
positions, prediction (the new spatial calibration) and scope.
Link the resulting COMPLETE file with `--mixed-prediction FILE`
beside the two mixed readout arguments. Unfinished views display
their original confirmed counts but supply no full-view discrepancy.

For a new unlabeled continuous observation, link the fitted spatial
model with `gegi_observation_control.py link-spatial --prediction MODEL`.
Export `gegi_spatial_stream_control.py --prediction MODEL --positions
POSITIONS --output FILE` from a matching measured continuous site fit.
Choose Continuous readout · Cone patterns in Control and import FILE.
The template keeps the model identity, poses, clocks and initial
Ba position. Provide one ordered card per accepted trigger with id,
trigger_time_ns and pattern (neither, left, right, both or other).
An open view includes its first input watermark in missing. The
full count stays unknown. Keep the exposure identities together
when sealing a holdout for post-fit scoring.

Use `gegi_spatial_activity.py --declaration INPUT` with
`gegi_spatial_activity_v1_declaration`, prediction (angular), split
(the original continuous prediction declaration), software and scope.
For each species with qualified mean m, arrival count n and rate
ratio s, the weight is exp(m(1-s)) times s to the power n.
At zero rate only n=0 has positive weight. A null log weight
means zero mass. The second moment is exp(m(s-1)^2). Keep the
no-missing probability apart from the known-input likelihood.
The result uses training schedules only and keeps every paired row.

Use `gegi_spatial_paired_background.py --declaration INPUT` for
a paired zero-Co training response. The declaration kind is
`gegi_spatial_paired_background_v1_declaration` with activity,
original, base_clock, software, expected origin counts and scope.
The original schedules supply all Ba arrivals and the same digital
noise. Existing controls take priority, followed by the original
empty Co columns before weighted corrections. Only an absent
control receives a new readout. Keep its angular totals attached
to the original paired schedule.

Use `gegi_spatial_paired_response.py --declaration INPUT` with
`gegi_spatial_paired_response_v1_declaration`, activity, background,
software and scope. The 25 entries of a schedule are the five Ba
totals followed by four vectors of mixed minus Ba counts, in the
reported point order. Each covariance uses 19 full schedules.
The derivative vector is ordered by the blank log Ba response, the
four mixed log Co responses and the four mixed log Ba responses.
The Poisson score applies to arrivals. Independence makes the Ba-only
term drop from the Co derivative. No uniform activity transfer or
independent trigger process follows from this derivative.

Use `gegi_spatial_rate_transfer.py --declaration INPUT` with
`gegi_spatial_rate_transfer_v1_declaration`, paired, software and
scope. The positive-count Co law has conditional mean
m / (1 - exp(-m)). Check this and the Ba input mean against the
training hull. The zero-count branch uses every Ba control.
`estimate` returns each branch's schedule masses, effective
schedule counts, support and a separate unknown-input probability.
These are self-normalized finite-bank estimates at fixed positions.
Do not use the weights as independent observations or interpret an
interpolation domain as a measured activity interval.

Use `gegi_spatial_clock_patterns.py --declaration INPUT` with
`gegi_spatial_clock_patterns_v1_declaration`, transfer, software,
context_limit and scope. The timeline stores one accepted trigger
per row as ADC index, trigger ID and category index. An open
measurement must use standard zero phase and the same context
bound. The settled pivot cutoff leaves room for the current
context, one possible overlapping context and the quiet and fast
filters. All later entries remain pending for this comparison.
Completed views use the whole live time.

Install the training timeline with `gegi_observation_control.py
link-mixed --timeline TIMELINE`. Choose Continuous readout · Mixed
source response in Control. Use the displayed measured card template
or run `gegi_spatial_mixed_response.py --timeline TIMELINE --positions
POSITIONS --co-Bq RATE --ba-initial-per-s RATE --output FILE`.
For a source in secular equilibrium, replace the initial Ba option
with `--cs-equilibrium-Bq 185000` or set `cs_equilibrium_Bq` in
the measured input instead of `ba_initial_per_s`. Control preserves
the supplied parent value and computes the initial rate using the
linked feeding probability. Only initial Ba and Co enter the
calibrated detector prediction. The separate new-family entries
are expected nuclear decays, including delays into the readout tail.
Enter rates in decays/s, using initial Ba before decay. Keep the
matching geometry, 20 ns sampling at phase zero and 4096-frame
context bound. Include every accepted card in chronological order.
The first missing input limits the comparison. The input remains
open and later committed IDs are saved. The model reuses whole
training histories and a paired schedule jackknife. Inspect each
inventory separately. A requested response outside the empirical
input hull is labeled extrapolated. No source is chosen.

For a simultaneous check on all settled times, install the matching
reserved result with `gegi_observation_control.py link-prefix --prefix
RESULT`. Keep the exact rates from the input template. Changed rates
still give forward predictions but skip the fixed-rate comparison.
A comparison row describes a count difference in one inventory.
It cannot identify a location or give a calibrated range interval.

Add the matched zero-Co reference with `gegi_observation_control.py
link-ba-clock --clock RESULT` after linking the mixed comparison.
The background row holds the supplied initial Ba rate fixed and
sets Co to zero. Only the original Ba rate has this calibration.
The two comparisons reuse clocks. Never combine them as independent
tests or use a simulated control as an observed background.
The reference table shows all hypotheses by view. A partial view
uses only its settled interval. Open the cumulative count details
to see the two B-plus inventories when the table reports disagreement.
Each inventory shows the empirical mass of matching all five counts,
the number of contributing schedules, and the total mass of outcomes
seen on only one schedule. A paired schedule counts once per outcome.
The count law is conditional on the modeled currents. A training
zero cannot eliminate a source.

For continuous training data, `gegi_spatial_radial_records.py`
joins the saved cone intersections to the timeline by trigger ID.
Use the linked timeline for all accepted triggers, including other
and neither. The radial index contains only finite crossings. Its
bounds count whole triggers whose solutions are entirely or partly
within a closed interval in world mm before an exclusive ADC tick.
The mixed-source exporter automatically includes `intersections`
on each measured card. Control displays the accepted solutions by
trigger ID in Measured cone crossings by trigger. Each item retains
its mode, order, ray and one or two radii, or a coincident segment.
Older cards keep their label without inferred radii. Pending cards
retain their solutions in the input only.
`gegi_spatial_radial_response.py` supplies the expected cumulative
counts on each ray. Each threshold is a world radius in mm.
The two values count triggers with all finite solutions inside
the requested segment or at least one solution inside it.
They describe geometry, without estimating source uncertainty.
After installing the mixed timeline, use `gegi_observation_control.py
link-radial --response RESULT`. Each bank then provides the observed
and expected cumulative counts for each source and ray. An older
label contributes a range up to the last possible radius. Open
views use the same settled cutoff in both columns.

For a separate whole-record prediction calibration use
`python tools/gegi_stream_prediction.py --declaration INPUT` in
the transport environment. Bind the original continuous calibration,
geometry, clock, software, replicate count and confidence setting.
Reserve the last common complete cohort for the ranking step.
Each schedule supplies four dependent positions. Keep all four
together, including shared traces. Only training schedules determine
the fitted kernel slopes, intercept, hulls and scales.

Project the signal onto the fitted response directions to express
the measured marks in input-count coordinates. The observation
scale is the largest within-cell standard deviation of entire
recordings. The calibration scale is the largest jackknife standard
deviation of the fitted mean over the training hull. Each deletion
removes one schedule and refits the projection. Combine the scales
in quadrature to standardize the discrepancies. Rank one maximum
per replicate across all reserved poses, positions and coordinates,
centering at expected qualified inputs. This is a model-dependent
prediction rule. Differences between donor banks, activities and
interior geometry can violate exchangeability with new measurements.

For **Continuous readout · Whole-record prediction**, run
`python tools/gegi_observation_control.py link-prediction --prediction RUN/prediction.json`.
The matching continuous calibration and its inputs must remain installed.
Use the calibrated template shown in Control. For command-line use,
run `gegi_stream_prediction_region.py --prediction RUN/prediction.json
--observation INPUT --output .local/three-view-prediction.json` in the
transport environment. Each segment uses two nonnegative endpoint
coefficients whose sum gives the relative cobalt activity. The second
coefficient divided by that sum gives the fractional distance along
the segment. A third coefficient scales the initial barium rate.
All three views share these coefficients. Intersect the discrepancy
bands with each view's training hull before projecting distances and
rates. Keep a segment undecided if its only compatible rates are
outside that hull. An open view leaves the full prediction unavailable.
If at least one view is complete, a separate outer set drops the
discrepancy inequalities of every open view. For any fitted mean
an unrestricted missing projection can equal that mean. This
elimination therefore retains every compatible full record, subject
to the same input hulls. It ignores even the committed prefix in
the discrepancy calculation. A retained distance need not have a
physical continuation. The full prediction score stays unknown.
An upper bound on expected missing inputs accompanies each retained
segment. It does not reconstruct their signals. Use the usual holdout
seal and score commands with a separate roster for this method.

For the modeled centers only, run
`python tools/gegi_stream_prediction_support.py --declaration INPUT`
in the transport environment. The declaration binds the prediction
file, implementation hashes and scope. Output `support.json` gives
the span of each projected input at the nominal activities. A single
rate pair explaining every knot pair is sufficient for full ambiguity.
Its absence alone cannot establish resolution. Rates are free to
differ between competing hypotheses in the actual interval calculation.

Then run the same script with `--profile --declaration PROFILE`.
Bind `centers` to the previous support file and include the current
software hashes and scope. The two source rates are now independent
between candidate knots. At each knot the two cobalt columns coincide.
Use one cobalt amplitude, one initial barium amplitude and the fractional
coordinate of the true model center along its segment. The constraints
are linear. Project both ends of the feasible fraction and intersect
over all candidate knots on a ray. With positive cobalt at adjacent
knots, convex combinations of endpoint solutions sweep every intermediate
distance in amplitude coordinates. Zero cobalt permits the whole ray.
`profiled.json` reports ranges of **true center distances** that keep
every candidate on the specified ray. This is a property of the fixed
model bands. No experimental observations are used.

To use the original local fit in Control, run
`python tools/gegi_observation_control.py link-stream --calibration RUN/COMPLETE.json`.
In **Analyze a three-view observation**, select **Continuous readout ·
Local fit** and expand the calibrated template. Use a separate JSON
file per observation. An open view reports the committed count with
unknown total. Complete measurements use the same estimator as the
command above. The display preserves tied solutions, the zero-cobalt
case and any extrapolation beyond the calibration. No distance
interval is available for this local response model.

Open **Compare saved results against held-out source positions** to
read linked scores without running a fit. Equal sets of signal exposure
IDs occupy one group even when one method also uses a separate blank.
Overlap between groups includes background IDs. Missing links to
validation data are listed separately. The table covers linked records
only. Use the sealed roster and its score for the full denominator.

For a saved `gegi_interior_stream_v1` recording use
`python tools/gegi_observation_export.py --recording STREAM/COMPLETE.json
--calibration RUN/COMPLETE.json --output .local/observed-stream.json`.
This exports every accepted card and all missing onset times under
the original detector poses. It performs no inference. Keep a separate
record of the original exposure IDs for any prospective validation.

`gegi_pose_range_response.py --declaration INPUT --output RUN` uses
the registered first-interaction maps and whole-decay direct response.
For each local pose it reuses the endpoint probabilities. New detector
coordinates share a single two-line geometric map. The interpolated
endpoint ratio converts the nominal sum of line probabilities to an
approximate whole-decay offset. Within each segment interpolate the
three offsets before computing equal-exposure shares. Register
`pose_range_response` with `cobalt_direct_parent`, `first_interaction_map`
and `single_parent_matrix`. The range control is conditional on either
of the two known rays and describes direct interactions only.

`gegi_pose_range_information.py --declaration INPUT --output RUN`
uses the two-ray response, independent measurement calibration and
original declared rates to model one independent exposure per pose.
Register `pose_range_information` with `pose_range_response` and
`pooled_pose_response`. For the rate vector a p(r) + h b, p is the
direct Co offset vector, b contains Ba trigger probabilities and a,h
are free amplitudes. Project onto w = p × b to remove both rate
directions. The squared distance sensitivity is (a w·p′)². Divide
the two projected noise terms by this sensitivity. With n exposures
of T seconds, the counting variance in each measured rate is the
rate divided by nT. Independent background calibration contributes
h² b(1−b)/N, with its own fixed number N of calibration decays.
The local Cramér–Rao bound applies to unbiased estimation inside a
segment. The tool also solves for other positions and strengths with
identical modeled means. Singular segments remain unresolved. This
planning calculation excludes energy and contact information.

`gegi_pose_range_profile.py --declaration INPUT --output RUN` combines
the above `response` and the original `pooled` isolated measurements.
Each segment joins two nonnegative Co columns in the presence of a
separate Ba column. Profile the two intensities and solve for the
interior maximum or an endpoint. The confidence construction reuses
any stored feasible zero-Co solution. It certifies that the entire
modeled range remains possible. Without this certificate the region
is unresolved. Register `pose_range_profile` with `pose_range_response`
and `pooled_pose_response`.

`gegi_continuous_source_clock.py --declaration INPUT --output RUN`
retains the input watermark, settled prefix and original ADC state.
For an empirical mark with delay d, the last possible parent time
is the earlier of the exposure end and the watermark minus d. Use
zero support if that interval is empty. The expected number of such
marks is the integrated parent rate divided by the full library size.
Keep the unqualified process separate by Poisson thinning. The
independent inventory has exponentially decaying initial intensity.
Register `continuous_source_clock` with `inventory_pose_readout`,
`continuous_spectra` and `single_parent_matrix`. Empty empirical
failure support cannot justify predicting the observed failure time.

`gegi_weighted_source_clock.py --declaration INPUT --output RUN` binds
the empty local banks of the original `clock` to a guided `transport`
and its `native_plan`. Register RUN/prepared.json as `weighted_source_clock`
alongside the original clock. It retains every decay weight. The mean
in a measured window sums activity times the delay-limited birth time
in seconds times w/N over positive parents. The rows describe deposits
before electronics. Once the matching native store is sealed, use
`--prepared RUN/prepared.json --native STORE/COMPLETE.json --output RUN`
to split available and unavailable currents. The resulting COMPLETE.json
can serve as the continuous clock in a separate study with the same
weighted inputs. Keep the original comparison alongside that study.

`gegi_weighted_pose_reference.py --declaration INPUT --output RUN`
uses the original `reference` and `rank` with `weighted_inputs` from
the preceding preparation. Keep all original stream indices. Only
the empty Co streams generate new arrivals. Once currents are attached,
use `--arrivals RUN/arrivals.json --clock CLOCK/COMPLETE.json --output RUN`
and then `--reference RUN/COMPLETE.json --output RANK`. Missing currents
stay in the availability record. A replicate with no new qualified
current keeps its previous acquisition. Use the derived clock, weighted
inputs and updated rank in a separate study. Shared observations make
this a paired comparison of calibrations.

`gegi_continuous_pose_reference.py --declaration INPUT --output RUN`
generates the declared continuous references with the original
currents. Each view and replicate stores one arrival schedule.
Background arrivals and readout noise are shared across candidate
positions. A reference without any Co current reuses the same full
background acquisition. Leave the original open windows unfinalized.
Resume an interruption with the same inputs and RUN.

Once all views are complete, run `gegi_continuous_pose_rank.py
--reference RUN/COMPLETE.json --output RESULT`. A card contributes
one normalized vector of its constant term, energy category and
contact indicators. Multiply the dot product by a triangular kernel
in time with width equal to the view watermark plus one ADC period.
Sum over every pair of cards and over the three views. The upper
rank compares squared distances to the pooled mean of all twenty
records, counting ties. Register `continuous_pose_rank` alongside
`continuous_source_clock`. Interpret the comparison at the specified
activities and externally imposed horizons. Detector failures and
calibration error preclude a claim of physical interval coverage.

`gegi_continuous_rate_profile.py --declaration INPUT --output RUN`
uses the original controlled `comparison`, `reference` and `clock`.
Register `continuous_rate_profile` with the corresponding clock and
rank. At fixed relative timing and mark law the Poisson derivative
of a mean trace feature with respect to an input mean is its covariance
with the input count divided by that mean. Independent inputs give
the population linear-regression slopes. Fit the empirical regression
with an intercept separately at each view, then substitute expected
counts at the two common rates. The same trigger kernel gives a
quadratic distance. Compare nonnegative interior and boundary minima.
Only reference records supply input counts. Keep every observation
regardless of energy availability. A minimum outside any reference
count hull is extrapolation. The paired error uses the derivative
of each minimized score with respect to each simulation row weight,
with the same index across candidates. It is conditional on the saved
calibration and does not supply a position interval.

For isolated equal-time observations, `gegi_marked_pose_likelihood.py
infer --calibration FIXED_RESULT --seconds T --counts A MA BM MBM BP MBP`
uses a pair of counts for each of A, B− and B+. First give the number
of parents with any trigger, then the subset whose first trigger hits
any of X1–8. The exposure T is in seconds per view. For the saved
independent data use `study --declaration INPUT --output DIRECTORY`
and register `marked_pose_likelihood` with `equal_time_location`.

In each view let k of n calibration parents trigger and y be the new
trigger count. The expected emission count μ equals the common activity
in Bq times T. At fixed μ, profile efficiency p using the smaller root of
μp² − (n+y+μ)p + k+y = 0. Pool marked counts conditional on triggering.
Solve μ times the sum of efficiencies equal to the total observed count.
Unused calibration blocks stay at their individual maxima. Compare all
locations against the same saturated likelihood. Keep every completion
of unclear parents, including the possibility of no trigger.

Separately bound the total Poisson mean with a Garwood interval and each
of three calibration efficiencies with a Clopper–Pearson interval.
Divide the error budget equally over these four intervals. Divide the
mean bounds by the corresponding opposite bounds on T times the sum of
efficiencies. Take the outer envelope over all locations and completions.
This marginal interval does not require choosing a position first. The
position order sets remain separate. A relative likelihood of one means
that a point maximized the likelihood, without establishing correctness.

For the single-view count stop use `gegi_count_stop_mixture.py
--declaration INPUT --output DIRECTORY`. Register `count_stop_mixture`
with the original strip profile, early cesium and activity artifacts.
Only the two delayed eligible Cs137 responses need new isolated digital
marks. Removing whole silent sampling periods preserves the relative
phase at zero noise. The full delay still determines whether a group
can start before the recording ends. The isolated approximation counts
the complete pulse for every eligible onset.

At the Nth birth time T, the first N−1 unsorted birth times are uniform
on [0,T]. Let p give the corresponding three class probabilities and
q those at T, for marked, unmarked and quiet parents. The likelihood
of class counts x is their ordinary multinomial likelihood times
sum(x_i q_i / p_i) / N. Both probability vectors vary linearly with
the cobalt fraction. Compare all interior stationary points and both
endpoints. Each missing-current completion applies at every position.
The clock estimates total activity independently of this isotope split.
The resulting ranges reflect only missing responses at fixed calibration.
Keep the finite-calibration uncertainty and the continuous model separate.

`gegi_count_stop_holdout.py --declaration INPUT --output DIRECTORY`
applies the same isolated model to previously independent mixed-source
clocks. Bind the sealed `count_stop_mixture` result and independent
physical cases. Register the output as `count_stop_holdout`. Only
new isolated marks need digital processing. Enumerate the missing
observation counts jointly with the saved calibration alternatives.
The fitted maximum uses no source label. Report wrong side and wrong
distance separately. None of these computations closes an incomplete
continuous recording.

For a physical three-site fit initialized from a completed measured
profile, use the physical declaration below with `saved_position_onset`.
For absorption this object contains only `completion`, a binding to the
measured `COMPLETE.json`. For escape it also requires `last_deposit_keV`,
the independently chosen deposit in the last Ge interaction. Omit
`cells`, `start_free_vector` and `saved_initialization`. Declare the same
original trigger, full context, onset support, interaction order, detector
and native request. Declare the physical source, line, atom, kernel,
branch, bounds, scales and solver settings separately. The nine positions
are already in flight order. The original strip slots remain unchanged.
The relative first arrival stays last, after any escape deposit. The
physical embedding computes its own energies and internal flight times.

Preparation returns `unavailable_measured_start` and writes only
`UNAVAILABLE.json` for a held site, an ambiguous energy solution, known
rank loss, unavailable response or failed solve. It does not choose another
start. An eligible point retains its unresolved numerical stop, even when
its last derivative is pending. Binding the profile also binds its sealed
native nodes and explicitly recorded cache sources for exact read-only
reuse, including failures. Each physical case keeps its own writable store.
For the shared detector reference of 26/30/31, the saved admission supplies
each trigger's actual ADC window, pre frames and clock. Reopening through
`photon_chain_fit` retains the complete measured roster and that distinction.

`gegi_photon_chain_fit_runner.py` provides explicit `prepare`, `run`, `stop` and
`run --resume` for `gegi_photon_chain_fit.solve_case(...)`. Declaration kind
`gegi_declared_photon_chain_fit_v1_declaration` binds one original
`full_context_prepared`/`original_trigger_id`/`onset_support_ns`, kernel and exact
empirical atom, incident line, source, geometry/native request, N>=2, terminal
branch and physical `interaction_order`. Supply original-slot `cells` and
`start_free_vector`, or explicitly bind
`saved_initialization: {hypothesis_result: {ref, sha256}, alternative_index: I}`
instead of both fields. This selects one saved alternative without manually
copying positions, energies or onset. N/order/branch/source/line/atom,
strict `free_bounds` and positive `parameter_scales` remain caller declarations for
3N positions, optional terminal escape energy and final first-interaction onset.
This onset is relative to the original trigger, and a later absolute-time factor
adds only `trigger_time_ns` once; source flight is not added. Original pre support
defines the pre-frame partition, not a uniform onset prior. Config requires all
seven fields: nonnegative integer `max_steps` and positive finite
`scaled_gradient_inf_tol`, `relative_chi2_tol`, `scaled_step_tol`,
`position_step_mm`, `onset_step_ns`, `max_scaled_step_norm`. There is no step-count
ceiling. Preparation writes metadata/observation bindings and checks actual
native coordinates; it builds no ADC likelihood engine and starts no fit/worker.
For a saved start, prepare authenticates its original ADC/archive/native/clock
identity, retains the raw declaration, and writes resolved cells/free coordinates
plus `initialization_source` in the plan. `chain_start(...)` orders positions by
the declared physical permutation, adds the terminal energy only for escape,
and uses the saved common onset unchanged as a numerical first-interaction
guess. It adds no flight time or energy constraint; the actual fixed-atom
embedding can reject an unsupported start and must retain that failure. Neither
center chi-square nor truth selects source, line, atom, branch or order.

Optional `saved_native_sources: [{completion: {ref, sha256}}]` explicitly binds
real old bounded-native `RUN_COMPLETE.json` files. Prepare retains each sealed
store's original plan/request/ready/progress bindings, producer provenance and
successful/failed node counts. Actual detector/native identity, geometry, all34
channels, request bytes and the fixed500 keV injection convention must agree.
Only exact native input hashes can reuse the stored response; saved failures
remain unknown without retry. The old solver/producer versions stay historical
provenance rather than being required to equal the new chain solver. No old
accepted-point arrays, Jacobian, fit result or ADC score enters the new solve.
The new plan/result/native-reuse receipt and COMPLETE provenance retain these
declared sources; reading them opens no native store or worker. This cache
option changes neither solver steps nor the physical target, and it supplies
no completion, speedup or precision claim before actual execution.

```text
python -B tools/gegi_photon_chain_fit_runner.py prepare --declaration NEW_FIT_DECLARATION_JSON --output NEW_ROOT
python -B tools/gegi_photon_chain_fit_runner.py run --output NEW_ROOT
python -B tools/gegi_photon_chain_fit_runner.py stop --output NEW_ROOT
python -B tools/gegi_photon_chain_fit_runner.py run --output NEW_ROOT --resume
```

Use the existing compatible scientific/native runtime. Run lazily starts one
cached-field worker and retains every native node/failure in the existing store.
The objective is the complete34-channel voltage residual after existing two-pole
projection at its original nominal noise scale, not an exact-bin ADC likelihood.
Bounded directions require actual native residual decrease; coordinates/energies
are not clipped. Stop is cooperative at solver checkpoints, leaving current
arrays and node evidence without a completion seal. Resume retains exact inputs,
producers, config and current accepted arrays; an existing COMPLETE reopens rather
than refits. An available accepted response may have pending/unavailable
derivatives: those remain None with the original failure and array bindings,
without fabricated matrices/covariance. Small-step, box-stationary, no-decrease
and max-step stops remain unresolved; even local raw-gradient stationarity does
not establish scientific convergence or accuracy. Run performs no noise,
transport, exact ADC score, selector normalization or source posterior.

Reopen saved `COMPLETE.json` through the existing Advanced study artifact role
`photon_chain_fit`, model `fixed_order_empirical_first_kn_single_photon_chain`
and `stages: []`, with the matching acquisition and all original selected IDs.
The reader only authenticates the saved plan/result/checkpoint/array bindings
and retains the declared fitted observation plus every other study ID as
unresolved. It neither selects N/order/atom/source, recovers original30 nor forms
a source ratio or group likelihood. This is numerical proposal guidance for one
fixed chain; reading/registration runs no solver/native/score/selector. These
entries are implemented without a new fit case or release test gate.

`NativeFitSession(root, session_output, case_plan_bindings)` and
`run_cases(...)` share one lazy resident native worker across an explicitly
ordered list of already prepared cases. The session declaration kind is
`gegi_photon_chain_native_fit_session_v1_declaration`, with `case_plans` holding
the exact plan bindings in execution order. Actual request bytes, native
identity, channels and injection energy must match. Cases run serially with
independent native stores, observations, solver checkpoints and COMPLETE files;
this is neither simultaneous workers nor additional field solving. Only sealed
earlier case stores provide exact read-only cache nodes, including original
failed nodes. Each case retains its session inputs and source provenance;
the session preserves the complete case order and numerical stopping states.

```text
python -B tools/gegi_photon_chain_fit_runner.py run-cases --declaration NEW_SESSION_DECLARATION_JSON --output NEW_SESSION_ROOT
python -B tools/gegi_photon_chain_fit_runner.py stop-cases --output NEW_SESSION_ROOT
python -B tools/gegi_photon_chain_fit_runner.py run-cases --declaration NEW_SESSION_DECLARATION_JSON --output NEW_SESSION_ROOT --resume
```

The ordinary `run(..., native_session=None)` API remains usable independently.
Session stop/resume retains completed cases and each pending solver checkpoint;
an existing COMPLETE is reopened. A case requiring no new nodes does not claim
to have started native work. Sharing removes repeated worker startup where
applicable without changing physical inputs, solver steps or stopping rules.
This shared path has not yet run, and no acceleration factor is established.
Reopen its session `COMPLETE.json` using Advanced study role
`photon_chain_fit_session` and the same fixed-chain model, acquisition and full
original-ID list. The reader binds the declared case order and each independent
case COMPLETE, preserving its original observation, session-input/cache sources,
unknowns and stopping states. All study IDs remain scientifically unresolved;
the shared session forms no cross-case likelihood or source ratio.

`gegi_photon_chain_proposal.proposal_model(root, fit_complete_binding, df=...,
scale_multiplier=...)` reads the sealed fit's current accepted point and complete
projected Jacobian. It reuses the existing scaled-SVD inverse to form local
Gaussian inverse curvature C, and the normalized Student-t scale is
C×scale_multiplier². Declare positive finite df/scale explicitly; C and the
Student-t scale are numerical guidance, not source/posterior uncertainty. The
location is a Student-t mean only for df>1, and finite covariance exists only for
df>2. Pending/missing current J or a rank-deficient metric stays unavailable;
there is no older-point/native fallback, ridge or pseudoinverse. Sampling and
`logq(...)` retain full continuous support outside original fit bounds, without
box rejection, resampling, truncation factors or accepted-only normalization.

`gegi_photon_chain_saved_proposal.proposal_model(root, case_complete_binding,
df=..., scale_multiplier=...)` is the explicit alternative for a real sealed
bounded-native case. It uses that saved current ordered latent8 metric for
two-vertex escape guidance, retaining original ADC/native/kernel/atom identities,
optimization/unknown states and the declared physical-order coordinates/cells.
Its separate model kind and `metric_origin` record
`new_chain_jacobian=false` and `new_optimization=false`: the old composed-response
xyz/common-onset stencil is not the new chain derivative. A normalized full-support
q may honestly use this numerical metric because later weights use the true
target/q; no new J is required merely to construct such guidance. This does not
establish variance reduction or posterior precision. The module reuses the same
Student-t normalization/draw machinery and preserves its real `saved_case_complete`
provenance with `fit_complete=None`, never a synthetic chain-fit COMPLETE. Missing/
pending/rank-deficient saved metrics remain unavailable, without another source
or point fallback.

The explicit save API is `build(root, declaration_path, output)`, with declaration
kind `gegi_saved_bounded_native_photon_chain_student_t_proposal_v1_declaration`
binding `saved_case_complete`, positive finite `df` and `scale_multiplier`.
Optional `parameter_source` records where these two numerical choices came from;
it inherits no old mixture or discrete mass. This command constructs/saves only
`model.json`, including unavailable status and construction-declaration binding.
An existing model with the same declaration reopens without another SVD; a
different declaration is not overwritten. It does not sample or start native work.

```text
python -B tools/gegi_photon_chain_saved_proposal.py model --declaration NEW_SAVED_METRIC_DECLARATION_JSON --output NEW_ROOT
```

`gegi_photon_chain_proposal_mixture.proposal_model(root, target_model_binding,
components)` composes already saved numerical models without a new fit or SVD.
Each explicitly ordered component is `{model: {ref, sha256}, numerical_weight: W}`
with positive finite W. The independent `target_model_binding` supplies the real
target stratum, original ADC/native/clock identity and physical inputs; its
proposal shape need not be available. Components must retain available normalized
shapes and the same measured-coordinate contract. Their source/order/atom may
differ as numerical guidance and never become target priors. Any unavailable
positive component or unrepresentable positive mixture mass leaves the whole
mixture unavailable, retaining every declared component and reason without
subset normalization or fallback. The API returns the model; the preparation
entry below consumes an already saved exact mixture binding.

`logq(model, free_vector)` uses the complete log-sum of alpha times each
normalized Student-t density. `sample(model, draw_count, seed)` retains the
categorical component draw, normal/chi-square draws and random-state evidence,
but every importance weight uses this full mixture q. The independent physical
target rho is evaluated once, without component target integrals, new physical
priors or self-normalization. The model keeps separate `target_provenance`,
all component bindings/weights and unresolved fit/metric origins. This numerical
mixture does not establish variance reduction, source inference or accuracy.

`gegi_photon_chain_saved_donor.component_model(root, declaration_binding)` reads
one explicitly named `base_student_t_floor_v1` from a saved shaped-proposal
pack. Declaration kind `gegi_saved_photon_chain_student_t_donor_v1_declaration`
binds `model_pack` and names `stratum_id`, `mode_id`, `interaction_order` and
`subcomponent_pointer`. The supported source is the existing physical-ordered
two-vertex escape mean8/8×8 Student-t scale. It copies the stored df and
already-applied scale exactly, without covariance conversion, permutation,
refactorization, SVD or a new fit. It accepts no df/scale overrides. The original
pack/bundle/mode/ADC/native/clock and producer bindings remain, including old
fit status and mode/order/floor masses; those masses do not become new mixture
weights. Missing or inconsistent saved inputs produce an unavailable donor,
retaining the declared source and reason.

`build(root, declaration_path, model_path)` saves that donor in an explicit
model JSON file; the same declaration/output reopens without extracting again.
The distinct donor kind has `donor_only=true`, `target_model_eligible=false`,
no atom identity or physical target stratum, and no invented fit COMPLETE.
Its `logq(...)`/`sample(...)` APIs delegate only normalized continuous proposal
mathematics. Use the saved donor as an explicitly weighted mixture component,
with an independently declared real target model. The mixture keeps every
component's actual source and donor-only flags; a donor is never accepted as
`target_model`. Construction itself does not sample, evaluate a physical target
or start native/ADC/noise work.

```text
python -B tools/gegi_photon_chain_saved_donor.py build --declaration NEW_DONOR_DECLARATION_JSON --output NEW_DONOR_MODEL_JSON
```

`gegi_photon_chain_physical_proposal.component_model(root, target_model_binding,
box_binding)` supplies a separate normalized N2 numerical component, kind
`gegi_fixed_atom_box_ray_proposal_v1`. The real target supplies the fixed stratum
and ADC/native/clock contract. `box_binding` is
`{document: {ref, sha256}, json_pointer: POINTER}` selecting a saved
`geometry_proposal.box` that covers the target Ge geometry. Only that box and
its geometry identity are inherited; old Klein–Nishina energies, atoms, selector
results and history weights are not. The existing normalized box/ray proposal
uses the two ordered positions, uniform terminal energy for escape and onset
in [-40,20] ns. Fixed-atom q_atom=1 adds no physical atom prior; the actual
conditional atom mass remains in target rho. Its `coverage_contract` describes
this numerical domain, without restricting fitted cells or imposing its onset
interval as a target prior or preparation gate.

The physical component is `donor_only=true` and `target_model_eligible=false`.
Its `logq(model, free_vector)` returns minus infinity outside its own support;
that known component zero is distinct from numerical unavailability and from a
physical target zero. `draw(model, rng)` uses the caller's single PCG64 stream,
retaining raw open-uniform draws and random states; failed draws remain unknown
without retry, and points outside Ge are not rejected here. There is no separate
CLI, physical-target evaluation, native response or ADC score in this API.

The existing mixture constructor emits
`gegi_declared_photon_chain_physical_mixture_v1` when physical components are
included, with status `available_numerical_continuous_proposal` only when every
declared component is usable and at least one positive Student-t guide remains.
The old Student-t-only kind and its status retain their original meaning. The
new kind mixes all component families with one PCG64 stream and evaluates the
full sum(alpha*q) for every draw; physical-component minus-infinity terms are
saved explicitly, while numerical unknowns retain their original draw indices
and N. The Student-t guide supplies full continuous support beyond the bounded
base. `mixture_model` preparation accepts either kind without rebuilding it,
changing target rho or adding physical priors. The read-only artifact retains
each component family, target/box provenance and all original study IDs.
Individual model/draw/native execution receipts remain in the current project
handoff; numerical model availability does not establish precision improvement.

`gegi_photon_chain_atom_proposal.draw_atom(kernel, incident_keV, source_mm,
vertices_mm, uniform)` uses the complete current original empirical atom roster
for the declared geometry and line. It retains every original incident/bin/
residual-index/residual-value identity, including zero masses, and saves the full
roster, normalization, CDF and supplied uniform. For original physical masses
p_j and S=sum(p_j), the numerical atom probability is p_j/S; physical p_j is not
changed, and the identity-aware target remains the authority for rho_j. Lost
positive probability/CDF intervals or missing support leave the draw unknown,
without pruning atoms or retrying. `known_zero_cemetery(...)` needs an explicit
known-zero reason/evidence, uses numerical mass1 without a physical atom, and
does not convert unavailable support to zero. This API owns no seed, native
worker, target evaluation or score. Complete empirical atoms alone do not
complete source/N/line mixtures, nuclear decay/cascades or event independence.

`gegi_photon_chain_atom_guidance.model(root, source_binding)` reads an explicit
saved full9 `base_model` through
`{document: {ref, sha256}, json_pointer: POINTER}`. It retains the complete
mode, both stored order components, original fit state, full ADC/native/clock
contract and successful input bindings. The saved full9 order is
`[x1,y1,z1,E1,x2,y2,z2,E2,onset]` in mm/keV/ns. `variable_mapping` records how
the physical-ordered free vector and each stored site permutation enter those
Gaussian conditional coordinates; it selects no physical order or source.
The old numerical metric and saved scale are guidance, not a new fit,
covariance estimate or physical ADC likelihood.

`distribution(guidance_model, saved_roster, free_vector,
physical_mass_fraction=...)` reuses the existing conditional-energy
`build_distribution` on the same complete roster. Explicit finite
0<`physical_mass_fraction`<=1 is a numerical base fraction, not a physical prior.
The helper receives p_j/S as a temporary numerical table and the complete
guided q_G is normalized in log space. Returned evidence keeps original p_j
and identities separately from q_G, energy scores, Gaussian-coordinate mapping
and normalization diagnostics. Actual q_cont and physical rho remain unchanged.
Any lost positive support or unavailable guide leaves the conditional proposal
unknown without dropping atoms; the default unguided p/S path remains separate.

`gegi_photon_chain_target.py` maps the exact original incident/bin/residual-index/
residual-value identity into the current angular atom roster before using the
unchanged ordered-chain density. It does not reuse an ordinal from another
geometry or replace an atom by nearest energy. Known zero angular/atom mass is
physical zero; missing support remains unknown. The original atom mass is already
in rho: no additional discrete atom/N/order prior or1/N! is introduced. This
target remains one fixed source/line/N/branch/atom/order/cell stratum, without
native response, ADC factor, selector/noise reuse or a group likelihood.

`gegi_photon_chain_proposal_prepare.py prepare --declaration DECLARATION --output
NEW_ROOT` is the explicit sampling/physical-target preparation command; API
`prepare(root, declaration_path, output)`. Declaration kind
`gegi_fixed_stratum_photon_chain_proposal_preparation_v1_declaration` binds
exactly one of `fit_complete`, `saved_case_complete` or `mixture_model`, plus
`physical_context_experiment`, `native_request` and `geometry`, positive integer `draw_count`,
uint64 `seed`, explicit `source_id`/nonnegative `group_id`, positive finite
`horizon_ns` and positive integer `azimuth_samples`. Its `onset_prior` must be
`{kind: uniform_first_interaction_relative_to_original_trigger, support_ns: [lo,hi]}`
with finite lo<hi. This is a separately declared normalized time target; the
old pre-frame support is not used as an implicit prior. Source/line/N/branch/
original atom/order/cells remain those of the explicitly selected target.
The first two sources require positive finite `df`/`scale_multiplier`. A
`mixture_model` source forbids those overrides and copies the entire saved
mixture without rebuilding models or recomputing their metrics.
The old chain-fit path remains `proposal_source_kind=chain_fit_complete`. The
saved metric path is `saved_bounded_native_case`, keeps its real
`saved_case_complete` and `fit_complete=None`, and has no invented fit plan or
fit COMPLETE. The mixture source is
`proposal_source_kind=declared_continuous_model_mixture`; it retains its
`mixture_model`, separate `target_model`/`target_provenance` and ordered
`component_model_bindings`. Its fit/case fields describe only the target's real
origin, never component0 or a fabricated single fit. All three sources use the
same physical-target and per-draw weight path; an unavailable source never
silently selects another.
For the new physical/Student-t mixture its source kind is
`declared_continuous_physical_model_mixture`, with the same separate target and
complete component-binding contract.

```text
python -B tools/gegi_photon_chain_proposal_prepare.py prepare --declaration NEW_PROPOSAL_DECLARATION_JSON --output NEW_ROOT
```

This prepare draws the declared independent samples and evaluates only their
fixed physical target, without native/transport/noise/ADC execution. In the
declared time support it saves logtarget=logrho-log(hi-lo) and
logweight=logtarget-logq. Original atom mass is already in rho; no extra line/
atom/N/order/branch prior,1/N!, self-normalization or old selection denominator
is applied. Outside-time target zero, physical zero, missing support and numerical
unavailability remain distinct; unknown q leaves the weight unknown even when
the target is zero. A finite log density with raw0/underflow stays known positive.
Every original draw and `/draw_count` denominator remains. Native groups are
metadata only for positive known target/q with complete finite flight inside the
declared horizon; event_id=sample_index preserves gaps for zero/unknown draws.
Original trigger time is added once for absolute onset, never source flight.

The root retains plan/model/proposal-samples/physical-context, one immutable
record per draw and `result.json`. Repeating the same command/output reopens
saved model/draws/records without redrawing or recomputing those records; unavailable
current curvature prepares no fabricated samples. Reopen `result.json` with
Advanced study role `photon_chain_proposal_preparation`, the existing fixed-chain
model, matching acquisition/all original study IDs and `stages: []`. Its reader
only binds saved files and exposes the real target, mixture/component origins,
metric provenance, old stopping states and counts/record links, without rho/q/native/score
calls or event recovery. One fixed-stratum numerical target is not a conditional
ADC factor, source ratio, selected-event normalizer or group likelihood. This
entry is implemented without a new preparation case or release test gate.

`gegi_photon_chain_atom_prepare.py` is the distinct complete-atom preparation
entry; API `prepare(root, declaration_path, output, resume=False, stop=None)`
and `request_stop(root, output)`. Declaration kind
`gegi_complete_atom_photon_chain_proposal_preparation_v1_declaration` binds an
existing `mixture_model` and explicit `target_family` containing
`atom_measure: complete_current_original_empirical_roster`, `source_mm`,
`incident_keV`, `vertex_count`, `branch` and `interaction_order`. No fixed
`atom_identity` belongs to that family. Source/line/N/branch/order stay explicit
and match the continuous guide; the guide's old atom and fitted cells do not
restrict the physical family. Declare the physical context/native/geometry,
source/group/horizon/azimuth metadata and uniform onset prior as above, plus
`draw_count` and different uint64 `proposal_seed`/`atom_seed`. Optional exact
`saved_continuous_samples` reuses the complete original packet only when its
model, count and proposal seed match; it neither redraws nor inherits old
fixed-atom physical-zero, response, score or selection decisions.

Optional `atom_guidance: {model: {ref, sha256}, physical_mass_fraction: EPS}`
binds the saved full9 guidance model above. EPS is explicitly declared in
(0,1]; no old floor fraction is inherited and it is not a physical prior. With
no guidance binding, the original p_j/S path remains. Guided selection has
distinct kind `gegi_complete_original_empirical_guided_atom_proposal_v1`, keeps
`atom_policy=complete_atoms`, and records actual q_G/logq_G in the joint weight.
Proved all-atom zeros retain their original cemetery evidence; missing support
or an unusable guide remains unknown without falling back to another q.

Optional exact `saved_atom_preparation` binds an earlier complete same-family
preparation, with the same continuous model, N, proposal/atom seeds and physical
inputs. It is mutually exclusive with `saved_continuous_samples`. This reuses
the full original continuous coordinates, atom uniforms and every physical
roster, including zero entries and unknown evidence; it never reuses the old
selected atom, target value, native response, ADC score or selector result.
The new categorical choice and joint q are evaluated for the declared guide
using the same saved x/u. This is a coupled algorithm comparison, not an
independent replicate. `atom_uniform_source_plan` retains the real old generating
plan, `atom_uniforms_regenerated=false`, and each atom wrapper binds its exact
old roster source separately from the new result. Numerical q changes leave
the original physical p_j and rho_j unchanged.

```text
python -B tools/gegi_photon_chain_atom_prepare.py prepare --declaration NEW_ATOM_DECLARATION_JSON --output NEW_ROOT
python -B tools/gegi_photon_chain_atom_prepare.py stop --output NEW_ROOT
python -B tools/gegi_photon_chain_atom_prepare.py prepare --declaration NEW_ATOM_DECLARATION_JSON --output NEW_ROOT --resume
```

The separate result kind is
`gegi_complete_atom_photon_chain_proposal_preparation_v1`. It saves the original
continuous packet, all independently seeded atom uniforms, joint sample
identities, and a complete-roster evidence file per original index. Each draw
keeps its selected original atom or unknown/cemetery state, q_atom and
logq_joint=logq_cont+logq_atom. The original rho_j is evaluated once; raw weight
uses rho_j/(q_cont*q_atom), without another atom prior, S multiplier or
self-normalization. Records retain N and every zero/unknown rather than
normalizing an available subset. Stop/resume occurs at original-index
boundaries and reopens saved records without another target evaluation. No
native/ADC/noise execution occurs in this prepare. `reference_target_model`
and `guidance_reference` retain the old fixed-atom model as numerical provenance;
`fit_complete`/`saved_case_complete` are null for this new target family.

Reopen the new `result.json` with Advanced study role
`photon_chain_atom_preparation`, the existing fixed-chain model, matching
acquisition and the complete original study-ID list. The reader authenticates
the saved packets, atom evidence and records without generating a roster,
evaluating q/rho or running science. Unavailable guidance retains the declared
N with zero actual samples and no fabricated coverage. Complete current
empirical atoms do not supply a source/N/line/order mixture, complete nuclear
decay/cascade model, physical event independence or a source posterior.
For guided/reused records it also exposes the bound old full9 mode, base
fraction, Gaussian-coordinate mapping, guidance input bindings and real
roster/uniform source plan. A failed conditional guide remains an unknown
original draw; numerical model availability is not evidence of improved precision.

`gegi_photon_chain_integral.summarize(prepared_result, prepared_records,
evaluations, selection_design=...)` is the pure saved-row aggregator. For each
original history it accumulates numerator w×D_scaled×conditional-ADC probability
and selection w×the same D_scaled×K/M, then averages each over the original
declared history N before forming the fixed-stratum conditional ratio. It never
averages separately conditioned history ratios or self-normalizes w. The shared
outer history and its declared independent inner conditional-noise stream retain
their paired error; M is not an extra independent outer sample count. Unknown
target/native/pre-evidence/quadrature/selector results remain at original N/M,
with unavailable formal ratio/MCSE where required. K=0 is not a physical-zero
history, and finite-log underflow is not zero mass. Finite unknown completion
bounds use only known supported factors, never invent an upper for unknown target
or pre evidence. They are not confidence intervals. An authenticated preparation
saved as `unavailable_proposal_no_samples` keeps its original declared N with0
actual rows and None estimates rather than fabricated zeros. A missing/changed
main preparation binding is an input error, not another scientific result.
This API does no I/O, native/noise/score execution or physical-model inference.

`gegi_photon_chain_integral_runner.py` supplies `prepare(root, declaration_path,
output)`, `collect(root, output, resume=False, stop=None)`, `score(...)` and
`request_stop(root, output)`. Declaration kind
`gegi_photon_chain_integral_execution_v1_declaration` binds `preparation_result`
and `full_context_prepared`, the original `original_trigger_id`/`onset_support_ns`,
increasing `quadrature_orders`/positive `quadrature_log_tolerance`, positive
`noise_draws_per_history` and `noise_batch_size`, and one unique uint64
`noise_seeds` entry per original history, distinct from the proposal seed. N is
taken only from the authenticated preparation; it is not copied into the
declaration or inferred from available rows. Prepare writes original ADC/native/
selection bindings without starting native work, quadrature or noise sampling.

The shared `gegi_photon_chain_adc._observation` saving interface accepts the
`adc_codes` NumPy ndarray returned by `load_candidate`. It deep-copies the
context, checks the original int16 codes, clock and hash identities, then
converts the copied codes to equal-valued integer lists for the metadata digest
and NPZ JSON metadata. The original record and every ADC code remain unchanged.
The declared December7 N16 execution completed preparation, eight qualified
native responses and128 conditional-noise selections, retaining eight physical
zero rows in the original denominator. Its saved result remains numerically
unresolved; bindings and numerical limits are recorded in PROGRESS.md.

```text
python -B tools/gegi_photon_chain_integral_runner.py prepare --declaration NEW_INTEGRAL_DECLARATION_JSON --output NEW_ROOT
python -B tools/gegi_photon_chain_integral_runner.py collect --output NEW_ROOT
python -B tools/gegi_photon_chain_integral_runner.py score --output NEW_ROOT
python -B tools/gegi_photon_chain_integral_runner.py stop --output NEW_ROOT
python -B tools/gegi_photon_chain_integral_runner.py collect --output NEW_ROOT --resume
python -B tools/gegi_photon_chain_integral_runner.py score --output NEW_ROOT --resume
```

On Windows, prepare/score use the existing WSL scientific environment and collect
uses the existing native Python/Julia environment; macOS/Linux use their existing
compatible runtimes. Collect lazily loads one reuse-only cached-field worker and
keeps successful/failed groups in one shared sealed store, retaining zero/unknown
index gaps without zero waveforms. Score reads those real shared-store receipts,
applies the declared first onset once, evaluates original full-ADC/pre evidence,
then draws each positive known-weight history's declared independent conditional
noise and evaluates the original fixed-anchor selector. No old selection/noise
normalizer is reused. Stop is cooperative at saved group/scientific-step boundaries;
resume keeps original inputs, producers, raw weights, N/M, seeds, saved means,
conditional factors and decisions. Completed outputs reopen without repeating
scientific work. The native collector does not import the physical-density or
SciPy scoring path.

Reopen `COMPLETE.json`, kind `gegi_photon_chain_integral_execution_v1_completion`,
through existing Advanced study role `photon_chain_integral`, the fixed-chain
model, matching acquisition/all original IDs and `stages: []`. The reader binds
the saved preparation/execution/result/evidence only, without calling aggregation,
native, ADC or selector APIs. Execution plan and original preparation plan remain
separately labeled. A hash-valid `unavailable_proposal_no_samples` preparation
retains its original N,0 actual rows and None estimates with no observation
coverage; a missing/changed main preparation remains an input error. Saved
fixed-stratum ratio availability is labeled separately from source/group inference.
All study IDs stay unresolved: no N/order mixture, full source likelihood, recovery
of30, posterior or accuracy/coverage is supplied. These entries are implemented
without a new execution case or release test gate.

The same runner also consumes authenticated complete-atom preparations, with
the same explicit new conditional-noise design and no old selection reuse.
Its execution wrapper retains its existing kind and adds `preparation_kind`,
`target_family`, `atom_measure` and `atom_seed`; the integral itself has distinct
kind `gegi_complete_atom_photon_chain_joint_integral_v1`. Every row keeps the
actual joint q, selected original identity and complete-roster binding before
the unchanged paired N/S accumulation. A finite family diagnostic is labeled
`available_complete_atom_family_finite_estimate`, separately from the old
fixed-atom diagnostic and any source ratio. Formal unknowns, original N/M,
underflow and numerical error retain their saved meanings. Control reopens
this result through the existing `photon_chain_integral` role and leaves all
study IDs scientifically unresolved; no source/group inference follows from
integrating this one declared atom family.

`gegi_photon_chain_site_basis.py` declares and collects independent per-site
native responses for a bound complete-atom preparation. Declaration kind
`gegi_photon_chain_site_basis_v1_declaration` requires `preparation_result`, its
unchanged `native_request`, and positive finite `horizon_ns`. Prepare retains
every original continuous slot, site position/order, roster binding and proved
all-atom-zero evidence. Only exact identical positions and request identities
share a node, with every original index retained. Each requested native group
has one deposit at500 keV and t0=0 ns. An old total D waveform has no saved
per-deposit components and cannot be split into this basis.

```text
python -B tools/gegi_photon_chain_site_basis.py prepare --declaration NEW_BASIS_DECLARATION_JSON --output NEW_ROOT
python -B tools/gegi_photon_chain_site_basis.py collect --output NEW_ROOT
python -B tools/gegi_photon_chain_site_basis.py stop --output NEW_ROOT
python -B tools/gegi_photon_chain_site_basis.py collect --output NEW_ROOT --resume
```

API `prepare(root, declaration_path, output)`, `collect(root, output,
resume=False, stop=None)` and `request_stop(root, output)` use the existing
single cached-field native runtime. Stop/resume commits whole groups, preserving
qualified and failed responses without retrying completed nodes. COMPLETE keeps
the sealed store/request/readiness, full34-channel identity, every slot/site
mapping and explicit unknown qualification. Missing positive-energy responses
remain unknown, not zero waveforms. The `linearity_contract` records the native
independent-charge model with diffusion/self-repulsion off: later composition
scales a real signed site response by E/500keV and applies its actual atom
energy/flight/onset ledger. This is a model contract, not experimental proof of
energy linearity. Collection runs no target density, ADC score or noise draws.
Reopen real COMPLETE through Advanced study role `photon_chain_site_basis`, the
existing fixed-chain model and all original study IDs. The reader authenticates
saved metadata/files without opening a worker or generating means; this basis
alone covers no reconstructed IDs or source/atom integral.

`gegi_photon_chain_basis_response.BasisResponseReader(root, complete_binding,
native_response_identity, channels)` reads the actual sealed independent-site
store. `sample(sample_index, target_record_binding,
full_context_prepared_binding, context_metadata, history_binding=None)` returns
a new basis-composition receipt and mean, or None for an unavailable mean. The
caller supplies the real evaluated original-atom history. Each positive-energy
vertex uses its qualified500 keV site response scaled by its actual E/500,
with the history's internal flight and first absolute onset applied once.
A zero-energy vertex stays in the ledger without needing a drift response;
any missing positive-energy response makes the whole mean unavailable.
All original continuous-slot mappings remain, including slots whose old
selected atom had zero target weight.

Receipt kind `gegi_original_atom_photon_chain_site_basis_response_v1` records
the real basis completion/plan, source preparation/continuous record/roster,
new target record/history, full ADC context, original atom identity, native
channels and each site's exact node/input/energy/clock contribution. It is a
derived mean from declared independent site groups, never an old single-chain
native COMPLETE or a new drift calculation. `BasisChainHistoryContext(receipt,
mean, metadata, onset_support_ns=..., quadrature_orders=(12,24,48),
quadrature_log_tolerance=1e-6)` supplies `log_likelihood` and `draw` through the
existing exact full-ADC/pre-evidence and conditional-noise engine. Those are
scientific operations on the composed mean, separate from collection; no
target/score/noise factor is inherited from the old selected atom. The module
has no writer/CLI or separate registered artifact, and Control reading a basis
does not call it.

`gegi_photon_chain_atom_marginal.summarize(prepared_result, continuous_slots,
selection_design=...)` is a pure supplied-evidence aggregator with no I/O/CLI or
separate Control artifact. Every original slot supplies its continuous record/
binding, actual complete physical roster/binding and indexed per-atom records,
evaluations and declared noise seeds. For each atom it uses
logw_j=logrho_j-log(onset_width)-logq_cont, ignoring the old selected atom and
categorical q_j/importance weight. It sums w_j×D_j×ADC_j and
w_j×the same D_j×K_j/M inside the slot, then averages complete slot sums over
the original outer N and applies the existing stable paired moments. Original
physical masses stay in rho_j, with no self-normalization or extra atom prior.

Missing atom factors remain unknown slots in the complete ledger; zero entries,
finite unknown bounds and unavailable formal ratios retain their meanings.
`selection_design.atom_noise_policy` explicitly chooses `independent_per_atom`
or `common_random_numbers_within_continuous_slot`. Reuse within a slot is allowed
only under that declared policy; noise seeds cannot repeat across outer slots.
Atoms do not add independent outer samples or increase N, and their noise
covariance is retained in the paired complete-slot sums. Finite known estimates
are labeled `available_finite_atom_marginal_estimate`; numerical status remains
`numerically_unresolved_complete_atom_marginal_integral`. Summing this finite
counting coordinate does not solve the remaining continuous position/energy/
onset integral or establish a source/N/line/decay mixture or source accuracy.

`gegi_photon_chain_atom_marginal_runner.py` supplies the executable saved path:
metadata `prepare`, then `run` for each original atom's true target, independent
basis mean, conditional ADC/pre factor, fresh selector/noise evidence and slot
sum. Declaration kind `gegi_photon_chain_atom_marginal_execution_v1_declaration`
requires `preparation_result`, actual `site_basis_complete`, original
`full_context_prepared`/`original_trigger_id`/`onset_support_ns`, increasing
`quadrature_orders`, positive `quadrature_log_tolerance`, `noise_seed_base`,
`noise_draws_per_atom`, `noise_batch_size` and
`atom_noise_policy: independent_per_atom`. This runner supports that explicit
noise policy; the pure aggregator's within-slot CRN policy is a separate API.
Every original roster entry, including zero mass, reserves its seed as the
base plus lexicographic (continuous-slot, atom-index) ordinal. Outer N is taken
from the saved preparation and never replaced by atom count.

```text
python -B tools/gegi_photon_chain_atom_marginal_runner.py prepare --declaration NEW_MARGINAL_DECLARATION_JSON --output NEW_ROOT
python -B tools/gegi_photon_chain_atom_marginal_runner.py run --output NEW_ROOT
python -B tools/gegi_photon_chain_atom_marginal_runner.py stop --output NEW_ROOT
python -B tools/gegi_photon_chain_atom_marginal_runner.py run --output NEW_ROOT --resume
```

Use the existing scientific Python runtime with the already collected basis;
this runner starts no native worker or transport. Per-atom records have honest
kind `gegi_photon_chain_atom_marginal_execution_v1_atom_record`, original atom
identity/rho/history and the original continuous measure, rather than a
relabeled categorical sample. The new record, response/mean, conditional factor,
noise/decisions and selection/evaluation are checkpointed per atom. Stop/resume
reopens committed steps without recomputing them; existing COMPLETE reopens.
Unknown support or response remains in its original slot and denominator, with
no substitute waveform, old selected-atom zero or old selection factor.

`progress.json` is rebuildable metadata: its writer flushes a unique pending
file without fsync, then atomically replaces the progress file. Only actual WSL
permission error 13 and Windows errors 5/32/33 receive finite short retries. An
exhausted retry or another error is raised with the pending file retained;
progress can be rebuilt from committed scientific checkpoints. Record, mean,
conditional, noise, decision, evaluation and final-result writers are unchanged.

`COMPLETE.json` kind
`gegi_photon_chain_atom_marginal_execution_v1_completion` binds the plan, real
preparation/basis and pure-core result. Reopen through Advanced study role
`photon_chain_atom_marginal`, the existing fixed-chain model, original acquisition
and all study IDs. The reader authenticates the saved summary, input chain and
per-slot atom bindings without regenerating all atom science. The full atom
ledger remains linked separately from the compact outer-slot summary. Execution
metrics are `execution_counts_this_activation`, `completed_scientific_steps`
and `saved_phase_elapsed_seconds`; the pure aggregator's zero new-noise/score
counters describe arithmetic only and are not the whole job's execution counts.
Only original continuous slots enter paired error estimates. Finite atom sums
do not establish a solved continuous integral, source posterior or event product,
and all original study IDs remain scientifically unresolved.

The completed 21,734-atom execution retains all 16 continuous samples: 11,450
positive atom factors, 10,284 physical zeros and no unknowns, with no new native
or transport. Its completed scientific outputs are permanent reusable evidence
and must not be recomputed. The result remains numerically unresolved; a finite
paired Monte Carlo error estimate is not source precision or coverage.

The native-energy joint proposal has a separate executable path. It retains
the saved physical-order position/first-onset points and integrates the old
terminal-energy coordinate out of the saved numerical model exactly through
`gegi_photon_chain_position_time_proposal`. Student-t components retain their
df and principal scale submatrix; the recognized box/ray component loses only
its normalized energy conditional, and every mixture weight is retained. Old
terminal energies, selected atoms and eight-dimensional density values remain
provenance, not factors in the new proposal. No old model or Jacobian is rebuilt.

`gegi_photon_chain_native_energy_input.NativeEnergyInputs(...).for_slot(index)`
reads genuine independent site bases at the original two positions/onset and
complete internal L/c clock. It supplies all34 measured rows as
`y=P2(original_codes*LSB)/sigma` and two true per-keV columns
`A[:,j]=P2(site_volts_per_keV)/sigma`, using the existing two-pole projection
and nominal Gaussian sigma. This numerical metric does not subtract the
selector's baseline from ADC codes, change gain, crop the observation, or
replace the exact ADC target. Native failures remain unknown, not zero columns.

`gegi_photon_chain_native_energy_guide.build_model(y,A,roster,df=...,
physical_mass_fraction=...,identity=...)` fits only a full-rank two-energy
numerical shape, without ridge, pseudoinverse or jitter. Its joint atom/energy
guide mixes an explicitly declared positive baseline
`(p_j/sum_all_p)*Uniform(0,incident_keV)` with the normalized Student-t
first-energy score and truncated conditional terminal-energy law. An atom with
an empty guided interval remains in that common baseline; it is not declared a
zero physical target. An undefined complete guide is unavailable, never a
retuned baseline-only fallback. All original physical masses are unchanged.
The joint density is atom counting times inverse keV, not a categorical atom
probability. `draw(model,rng,sample_index=...,seed=...)` consumes exactly three
open-unit uniforms from the caller's PCG64 stream: atom, conditional numerical
branch, then energy. Raw integers/uniforms and RNG states remain with every
index, including unknowns, without redraws.

Use the existing configured NumPy/SciPy-capable Python environment for this
path. Preparation declaration kind
`gegi_native_energy_joint_photon_chain_preparation_v1_declaration` binds the
saved complete-atom source, actual eight-coordinate model, independent site
basis completion, original full ADC/context and uniform onset model. It also
declares df, numerical baseline fraction, joint-energy seed and the real prior
marginal plan used to authenticate occupied streams. `prepare` saves metadata;
`run` is the new scientific stage that constructs q7, forms native numerical
inputs/guides, draws one atom/energy pair per retained original point and
evaluates its true original-identity physical target. It performs no new
position draw, drift, ADC likelihood or conditional-noise evaluation.

```text
python -B tools/gegi_photon_chain_native_energy_prepare.py prepare --declaration NEW_JOINT_DECLARATION_JSON --output NEW_PREPARATION_ROOT
python -B tools/gegi_photon_chain_native_energy_prepare.py run --output NEW_PREPARATION_ROOT
python -B tools/gegi_photon_chain_native_energy_prepare.py stop --output NEW_PREPARATION_ROOT
python -B tools/gegi_photon_chain_native_energy_prepare.py run --output NEW_PREPARATION_ROOT --resume
```

The new `result.json`, kind
`gegi_native_energy_joint_photon_chain_preparation_v1`, reopens through role
`photon_chain_native_energy_preparation`. Per-slot guides, raw joint draws,
target records and RNG progress are separately saved and reused on resume.
Unknown inputs retain their index and original N. The actual joint proposal is
`q7(position,time)*q(original_atom,Esecond|position,time)`; the weight is original
`rho_j/onset_width/q_joint`, with physical p_j in rho_j once. No old q8, q_atom
cancellation, selection denominator or additional atom/line/N/order prior is used.

The separately declared preparation under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/photon-chain-native-energy-dec07/preparation/`
has completed once. Its `result.json` SHA256 is
`18dded1db8e7e51c4ff9ac82c851ff692afa357196a51f6969be64910c2f3798`.
It retained all16 original position/time slots and produced16 known-positive
joint targets with no unknown or physical-zero slots. Saved cumulative work is
one q7 model and16 inputs/energy-guide fits/joint draws/target evaluations, with
zero new native, ADC, noise or spatial draws. Reuse those saved stages; this
completed preparation alone establishes no ADC/selection integral, source
accuracy or scientific validity of the model.

`gegi_photon_chain_native_energy_runner.py` consumes that real new preparation.
Its declaration kind `gegi_native_energy_joint_photon_chain_execution_v1_declaration`
binds the preparation, actual site-basis completion, original full ADC/anchor,
pre-frame partition, quadrature rule and one explicit independent noise seed
per original slot. Noise streams must avoid the new joint seed and original
position/time seed. Its metadata `prepare` is separate from `run`, which saves
the same-chain pre evidence, exact conditional ADC factor and original-anchor
noise decisions without recomputing targets, guides or draws.

```text
python -B tools/gegi_photon_chain_native_energy_runner.py prepare --declaration NEW_EXECUTION_DECLARATION_JSON --output NEW_EXECUTION_ROOT
python -B tools/gegi_photon_chain_native_energy_runner.py run --output NEW_EXECUTION_ROOT
python -B tools/gegi_photon_chain_native_energy_runner.py stop --output NEW_EXECUTION_ROOT
python -B tools/gegi_photon_chain_native_energy_runner.py run --output NEW_EXECUTION_ROOT --resume
```

Reopen its real `COMPLETE.json` through role `photon_chain_native_energy`.
Existing phase helpers retain their actual producer kinds; the new execution
plan/evaluations/completion identify this joint measure without pretending to
be old fixed-atom or categorical-atom samples. The pure integral has kind
`gegi_native_energy_joint_photon_chain_integral_v1`: both lanes include the
same raw weight and D_scaled, then respectively conditional ADC or K/M, before
separate original-N means and paired error. A finite ratio remains numerically
unresolved. Summaries show actual saved scientific-stage counts/times rather
than the pure arithmetic core's zero new-work counters. Every study original
ID remains visible; an unmodeled 30 or 31 is not recovered by this one-family
diagnostic. This numerical guide supplies no complete source/decay mixture,
source posterior, continuous-integral convergence or calibrated accuracy.

The separately declared scoring execution under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/photon-chain-native-energy-dec07/execution/`
has completed once. It retained all16 original slots with16 known composed
responses and16 conditional ADC evaluations. Its256 noise draws gave80 selected,
176 rejected and0 unknown decisions, with0 new native or transport work.
The saved bindings are `plan.json` SHA256
`084aaaf746b696f5dd5c73e82745ec37bc2255395c52503ec3cfa25c0c2b0376`,
`integral-result.json` SHA256
`462f013d4b6404a921f62754d893ea1977ad8a9d5c7d33fa361f551ef2173d7a`,
and `COMPLETE.json` SHA256
`7114dd859f86f890b087e9bf6e792d0abd472e1e97aa1109c297a52c8270450c`.
Saved log numerator/selection/ratio are respectively
`-5947.796582328142`, `-2023.7921311219159` and `-3924.004451206226`.
Numerator/selection effective sample sizes (ESS) are
`1.0000000000000062` and `1.221913557195846`; first-order empirical paired
Monte Carlo standard error (MCSE) of the log ratio is `1.3927003975025607`.
The result remains numerically unresolved. Zero unknowns and a finite empirical
error do not establish scientific accuracy, calibrated precision or source
inference. Reuse this completed execution without repeating its science.

The advanced response API is `gegi_parent_history_response.ParentResponseReader`
and its `sample(parent_record, times_from_trigger_ns, trigger_time_ns=...,
parent_onset_absolute_ns=...)`. It reads only explicitly bound sealed native
groups with matching fields, physics, all34 channels and original deposit
inputs. Every delayed group of a parent is summed on one absolute clock before
noise/ADC. A missing or incompatible group makes the complete parent response
unknown. `ParentHistoryContext` provides likelihood and draws under that same
whole-parent offset, including its contribution on conditioning frames;
`evaluate_selection` uses the original fixed trigger anchor. True zero-input
parents retain positive prior and are evaluated, rather than dropped. No worker
starts merely by importing or reading this interface. Full acquisition rates,
cross-parent arrivals, experimental cascade accuracy and uncertainty coverage
remain outside this fixed-source, explicitly placed finite-history model.

`gegi_parent_history_native.py` provides the explicit native-association route
when a parent library lacks compatible responses. `prepare(output,
library_binding, reference_full_binding)` writes metadata using the matching
full-context native identity and existing reuse-only field cache; it starts no
worker. `collect(output)` explicitly starts the existing single resident native
worker and commits each original complete drift group with its input hash and
progress. Original zero-deposit parents cause no native request. Run these
commands with the existing native-host environment used by the matching saved
GeGI response:

```text
python -B tools/gegi_parent_history_native.py prepare --output .local/my-parent-native --library .local/my-parent-model/library/library.json --reference-full FULL_PREPARED_JSON
python -B tools/gegi_parent_history_native.py collect --output .local/my-parent-native
python -B tools/gegi_parent_history_native.py export --output .local/my-parent-native --library-output .local/my-parent-model/library-with-native/library.json
```

The final export writes a new library/record binding with explicit native
associations; it preserves the original transport library, all parent priors,
failed groups and original IDs. Never attach old responses merely because their
event IDs match: the request, fields, channels, original deposit inputs and
native physics must match. This is a generic complete-group adapter, not a
two-site injection shortcut. Metadata preparation for the original500-parent
library retained all41 groups and1072 positive Ge rows; collection is a separate
explicit native calculation, with no new transport or field solve implied.

`gegi_parent_history_evaluation.py` is the advanced paired consumer of that
finite measure. Its original full-context `prepared.json` supplies only the
matching native identity, channels and conditioning definition. The explicit
original trigger ID selects its own ADC codes, absolute clock and trigger anchor
from the bound candidate archive; another ID's ADC or source law is never borrowed.
Old single-photon scores and selection/noise results are not reused.
The preparation API is `prepare(output, full_context_prepared_binding,
archive_binding, library_binding, selected_original_trigger_ids=...,
parent_onset_from_trigger_ns=..., draws_per_atom=..., noise_seed_base=...,
batch_size=32, original_trigger_id=...)`. It binds one explicit parent onset relative to the trigger and
retains the full selected original-ID group, including uncovered candidates.
The command-line stages are:

```text
python -B tools/gegi_parent_history_evaluation.py prepare .local/my-parent-evaluation --full-context-ref FULL_PREPARED_REF --full-context-sha256 FULL_PREPARED_SHA256 --archive-ref CANDIDATE_ARCHIVE_REF --archive-sha256 CANDIDATE_ARCHIVE_SHA256 --library-ref .local/my-parent-model/library/library.json --library-sha256 LIBRARY_SHA256 --original-trigger-id ORIGINAL_ID_1 --ids ORIGINAL_ID_1 ORIGINAL_ID_2 --parent-onset-from-trigger-ns FIXED_ONSET_NS --draws-per-atom DRAW_COUNT --noise-seed-base NEW_SEED --batch-size 32
python -B tools/gegi_parent_history_evaluation.py run .local/my-parent-evaluation
```

`numerator`, `selection` and `combine` may also run separately. Run is an
explicit new likelihood/noise operation, not part of export or reopening.
Use a separate output for each actual original trigger ID. Omitting
`original_trigger_id` retains the reference input's original ID; supplying it
reads that selected ID's complete archive window, even without an old M1 or
single-photon fit. Separate `parent_history_diagnostic` artifacts retain the
full selected group and each ID's coverage/unknown status; they are not
automatically multiplied into an independent-event likelihood.
Per-atom checkpoints retain response, quadrature and new draw evidence. Each
complete parent, including the positive-prior zero aggregate, contributes to
the same target `sum(pi D I) / sum(pi D S)`. Unknown native groups or pre evidence
remain unknown mass; no successful-parent renormalization or average of
conditioned ratios is permitted. The saved result is
`gegi_finite_parent_history_evaluation_v1_result`. Noise Monte Carlo error is
separate from deterministic quadrature and finite-library model uncertainty.
The input export and measure loading above actually ran; response/evaluation
availability and any new run must be reported separately. These advanced tools
share Windows/macOS source and existing environments; raw parent libraries,
native fields and saved science are excluded from the student software package.

`gegi_parent_source_mixture.py` combines only saved complete-parent source
results, separately for every original observed ID. The declared source weights
are positive relative initial-parent priors before pre-code evidence, not
emitted-photon weights or activities. Each component already includes its
complete1/N parent measure and pre evidenceD. The arithmetic is
`sum(w_j saved_parent_numerator_j) / sum(w_j saved_parent_selection_j)`;
conditional ratios are not averaged. Actual ADC bytes/clock, conditioning
coordinates, detector geometry, native/ADC operators and selector must agree.
Missing, unsupported and unknown components remain, with no complete ratio
when a required factor is unavailable. Shared saved noise estimators retain
their covariance; numerical error does not include finite-library or physical
uncertainty. There is no product across observed events.

The declaration kind is
`gegi_saved_complete_parent_source_mixture_v1_declaration`, with
`weight_measure: explicit_relative_initial_parent_prior_weights_before_pre_codes`,
the full `selected_original_trigger_ids`, and at least two named `components`.
Each component has `id`, `initial_parent_weight` and `results` mapping original
ID strings to exact completed parent-result bindings. The advanced CLI is
`python -B tools/gegi_parent_source_mixture.py --declaration FILE --output NEW_RESULT`.
It performs saved arithmetic only; it starts no transport, native response,
quadrature, noise or scoring stage.

Control's `GET /api/workflow/gegi-studies/parent-source-options?name=BASE`
lists registered parent-study components from the same full selected group
and acquisition. It exposes their source position, fixed onset, original
library, parentN/seed and per-ID saved bindings, without scanning raw/native
stores. The user explicitly selects components and positive priors in
Mix saved complete-parent source components. `POST
/api/workflow/gegi-studies/parent-source-mixture` accepts `name`, `source_study`
and `components` of `{component_id, initial_parent_weight}`. It saves a separate
declaration/result/study with `stages:[]` and artifact role
`parent_source_mixture`; originals are not changed. Source positions come only
from the selected declared libraries. Inventory and submit both distinguish
physical libraries by their original bound raw hash: copying or re-registering
one library cannot supply another source. The original delivered component
inventory contained one Co-60 library. The additional Cs-137 transport/measure
library alone is not a completed compatible per-ID source component: the live
inventory derives availability from registered saved results. The general
multi-source entry is implemented, but no measured multi-source result follows
from adding raw source-family support.

`gegi_parent_arrival_evaluation.py` adds a separate complete-parent target with
one explicitly declared finite uniform arrival-time prior relative to the
original trigger. The interval is not the pre-frame boundary: original observed
ADC codes, sample clock, pre-code indices and flat residual two-pole coordinates
remain fixed. The whole parent, including its correlated internal emissions,
enters both pre and full means at each arrival. Each original parent retains its
original1/N mass; the true-zero aggregate retains all its positive mass. This is
one-parent conditioning on a finite interval, not an activity, Poisson arrival,
multi-parent overlap or whole-acquisition model.

```text
python -B tools/gegi_parent_arrival_evaluation.py prepare NEW_OUTPUT --fixed-plan-ref FIXED_PLAN_REF --fixed-plan-sha256 FIXED_PLAN_SHA256 --onset-prior-bounds-ns LOWER_NS UPPER_NS --onset-samples-per-parent ONSET_COUNT --onset-seed NEW_ONSET_SEED --draws-per-arrival NOISE_DRAW_COUNT --noise-seed-base NEW_NOISE_SEED --zero-reuse-result-ref FIXED_RESULT_REF --zero-reuse-result-sha256 FIXED_RESULT_SHA256 --batch-size 32
python -B tools/gegi_parent_arrival_evaluation.py fit-proposals NEW_OUTPUT
python -B tools/gegi_parent_arrival_evaluation.py evaluate NEW_OUTPUT
```

`prepare` writes a fresh target declaration only. It binds that original ID's
fixed-plan observation/native/library definitions and the complete selected-ID
group without changing the fixed result. The zero-reuse flags bind the exact
saved same-target zero response and its original noise estimator; completed
zero factors must not be silently recomputed. Nonzero fixed-onset factors are
not reused for a different arrival. Use distinct new onset and conditional-noise
streams and one output per original ID. The advanced API is
`prepare(output, fixed_plan_binding, *, onset_prior_bounds_ns,
onset_samples_per_parent, onset_seed, draws_per_arrival, noise_seed_base,
zero_reuse_result=None, batch_size=32, proposal_config=None)`.

`gegi_parent_onset_proposal.py` provides the normalized full-support numerical
guidance used by `fit-proposals`. It fits a projected response residual, saves
each parent model before drawing the fixed declared number of times, and keeps
the exact physical-prior/proposal density ratio for every draw. Explicit uniform
guidance retains an unknown native response as unknown. The observed-data-guided
proposal is not a physical arrival prior or a likelihood. `evaluate` checkpoints
paired numerator and selector factors, then writes `result.json`; `combine
NEW_OUTPUT` repeats saved arithmetic only. Existing response/native groups are
read without starting transport or native work, while evaluation can perform
new quadrature, ADC scores and conditional-noise draws.

The result kind is `gegi_finite_parent_arrival_evaluation_v1_result` and its
measurement identity is
`gegi_all_pre_codes_uniform_parent_arrival_adc_target_v1`. It reports the finite
arrival prior, proposal/row counts, numerator/selection unknown contributions,
authenticated zero reuse, and paired first-order log-ratio Monte Carlo standard
error (MCSE). Onset sampling, conditional selection-noise error, deterministic
quadrature and finite-library physics uncertainty are distinct. A known-part
ratio with unknown contributions is incomplete; no independent-event product
or uncertainty coverage follows from these per-ID diagnostics.

An already prepared arrival target uses the existing Control manifest/register
and single job. Declare `parent_arrival_fit` with output `NEW_OUTPUT/draw-plan.json`,
then `parent_arrival_diagnostic` with output `NEW_OUTPUT/result.json`; both stages
have `inputs: {plan: {ref: NEW_OUTPUT/plan.json, sha256: PLAN_SHA256}}`.
The stages call `fit_proposals` and `evaluate`, respectively. Completed stages
and per-parent/per-row checkpoints are reused on Resume; Stop remains a stage
boundary. No prepare or computation starts merely by registering. The reader's
`parent_arrival_diagnostics` keeps every available original-ID result separate
and preserves missing/unknown members of the full group. The fixed-onset
`parent_source_mixture` inventory deliberately excludes this different target;
its covariance formula must not silently accept arrival-prior results.

`gegi_anchor_ownership.py` exports metadata-only certificates from completed
arrival selector decisions. Its narrow proof concerns an activity group whose
left boundary is closed and whose start is strictly after the original anchor:
extending that right-open group cannot give it an earlier trigger start. Other
unexplained unknown decisions remain unknown. The exact original selector,
integer sample clock/anchor, decision rows, noise seeds and draw denominators
stay bound. The exporter reads saved records only; it does not reevaluate ADC,
noise, response or selection.

`gegi_parent_arrival_anchor_refinement.summarize(root, declaration)` consumes
`{kind: 'gegi_parent_arrival_anchor_refinement_v1_declaration',
source_result: {ref, sha256}, anchor_ownership: {ref, sha256}}`. The source is one
completed `gegi_finite_parent_arrival_evaluation_v1_result`; the ownership binding
is its exact `gegi_saved_arrival_anchor_ownership_certificates_v1` artifact. It
returns a new `gegi_parent_arrival_anchor_refinement_v1` result without replacing
either original. Every original arrival row and selector binding remains,
with an added `anchor_refinement` containing original/proved/remaining unknown
counts. Only the certified selection-unknown upper terms and importance-mass
estimates are tightened. The original numerator, known selection sum, known
conditional log ratio, paired Monte Carlo standard error (MCSE), physical target
and source-producer identities remain exactly unchanged; the new derivation has
its own producer identity.

```text
python -B tools/gegi_anchor_ownership.py OLD_ARRIVAL_OUTPUT/result.json NEW_CERTIFICATE.json
python -B tools/gegi_parent_arrival_anchor_refinement.py --result OLD_ARRIVAL_OUTPUT/result.json --certificate NEW_CERTIFICATE.json --output NEW_REFINED_RESULT.json
```

Use new project-local paths and retain an already completed certificate instead
of exporting it again. The refinement also accepts `--root`. Both commands use
saved data only. Its new science counters are zero;
`original_computation_counts` preserves the source run's actual work, and
`reused_saved_noise_draws` records the retained decision denominator.

Save the new result and reference it as a source-study artifact with role
`parent_arrival_anchor_refinement`, kind
`gegi_parent_arrival_anchor_refinement_v1`, and its exact project-relative
`ref`/`sha256`. Copy the original study's acquisition/full selected IDs and
declared source points, use a new named manifest with `stages: []`, and register
it through the existing Advanced: register a study manifest entry. Opening and
reopening use the normal saved-study/results routes; no science stage is added
or started. Multiple per-ID derived artifacts may share that manifest. The
reader returns `parent_arrival_anchor_refinements` separately from original
arrival results, with `selection_remaining_unknown`, original/proved/remaining
noise-decision counts, unchanged known ratio/paired error and explicit
`source_inference_status: accuracy_and_coverage_unresolved`. Missing original
IDs remain in the full group. This is a proved selection-bound correction, not
an M1 interaction-reconstruction recovery of original ID30, source accuracy or
coverage evidence, or a physical-event likelihood product. Fixed-onset source
mixtures do not consume this different arrival target.

The completed fixed native-proposal integral retained256 histories:
143 exact old responses were reused and98 changed inputs were computed,
giving241 qualified responses and15 physical zeros, with0 new unknowns.
All A/B differences were within2 numerical MCSE; contrast MCSE1.0269942 still
exceeded the declared1 threshold, so quantitative inference remains unresolved.
Original26 and KN/selection/noise evidence were reused; do not repeat this run.

Source-study archiving is registration metadata in the existing study registry.
`archived` is separate from execution and scientific status; old entries default
to active. Archive/restore leaves all manifests, outputs and shared references in
place. Archived studies remain readable, and must be restored before Run/Resume.
An active worker cannot be archived. This uses the same controller lock and saved
registry; it is not a file recycle-bin or cleanup operation.

The Control study form lists completed candidate acquisitions and matching
prepared inputs from registered studies or immediate JSON manifests in
`.local/gegi-saved-inputs/source-studies/`. Saving a configuration writes a new
study manifest under `.local/gegi-source-studies/NAME/` and registers it through
the same adapter. It preserves the prepared original-ID group (including unknown
cases), source points, model and stage bindings. It references existing output
files in place; it neither copies scientific data nor starts a calculation.

`gegi_study_preparation.py` creates source-study metadata from an explicit physical
model profile, the selected acquisition and center calibration, sealed M1 inputs,
original trigger IDs, multiple explicitly labeled source points and declared numerical settings. Profiles
in `.local/gegi-saved-inputs/source-models/` contain shared physical inputs, line
masses and proposal settings; they supply no old source position, candidate or
fit-dependent numerical shape. The adapter uses existing latent preparation,
Klein-Nishina selection proposals, native collection and full-context operations.
Unknown candidates remain in the manifest. Native and full-context preparation
use the existing host environment on Windows; SciPy stages use the existing
transport environment. Stage-boundary stop and persisted outputs provide resume.

New guided source preparations accept `native_refinement_steps` (default3,
nonnegative integer) and put the source-constrained native correction before
physical-history preparation in the same study job. The existing controller
dispatches `source_native_prepare`, `source_native_fit` and
`source_native_shapes`; their outputs are `plan.json`, `RUN_COMPLETE.json` and
`shapes.json`. `gegi_source_native_proposal.py` owns preparation and the resident
worker run; `gegi_source_constrained_fit.py` owns residual-checked local fitting,
`gegi_source_native_response.py` owns exact-node response reuse, and
`gegi_source_native_shapes.py` builds the sampling shapes. Preparation and shape
construction use the existing transport NumPy/SciPy environment; native fitting
uses the existing host environment and saved fields. Saved studies retain their
declared stages and numerical settings.

The correction uses every original sample in the complete34-by-N ADC window,
both photon orders, the exact source/geometry-dependent empirical-atom energy
constraint and the second interaction's distance/c flight delay. It keeps the
original physical fit, ADC codes, atom identities/masses, support floor, source
hypotheses and native model identity. The step setting limits accepted-point
refinement; zero still evaluates the current point and its local shape. Shapes
are numerical proposal guidance, including local numerical covariance, not
source-position accuracy, calibrated probabilities or interval coverage.
Unavailable responses and orders remain explicit; an unavailable required order
does not silently become a usable shape or a zero waveform.

The source-native stage reuses sealed original response stores read-only and
persists new exact cell/position nodes in its own `native.sqlite` and
`forward-progress.json`, including failed nodes. Completed nodes are recovered
without depending on optimizer query order or repeating native work. Accepted
parameters are checkpointed before the next linearization, so an interrupted
native stage resumes from its saved accepted point with the same bound inputs.
The user's Stop action still takes effect at a study-stage boundary; it does
not interrupt an active native fit. Resume reuses completed stages, response
nodes and accepted-point checkpoints through the existing single job.

`gegi_source_model_bundle.py` owns the separate physical-model bundle and its
Control import. It exports only declared model inputs, retains numerical values
and records original/portable bindings. The compact coefficient context contains
the normalizer recipe consumed by source preparation, excluding old source-grid
results and observations. Portable hashes are propagated into the profile and
coefficient recipe. Installation writes an immutable bundle directory beneath
`.local/gegi-source-model-inputs/` and a discoverable profile beneath
`.local/gegi-saved-inputs/source-models/`. Existing different files are retained.
The public data asset is released separately from software and interaction
calibration. No physical calculation runs during export or import.
`gegi_cs137_model_inputs.py` is a maintenance assembler for the completed exact
661.657keV archive. It reuses the archived kernel, initialized Ge/Al/air rates and
coefficient recipe, writing a new owned physical profile without sampling. The Cs
bundle retains the archived recovery status, original failure hash, counts, seeds
and version provenance. This maintenance producer is separate from student runtime
imports; the original Co bundle and historical662keV inputs remain unchanged.

The fresh mixed-source candidate route is owned by `gegi_candidate_control.py`;
`gegi_streaming_acquisition.py` coordinates `transport/gegi_streaming_source.py`,
the existing native worker and `gegi_streaming_readout.py`. Duration and new-parent
count modes have no former five-second/500-parent development ceiling; defaults
remain five seconds and 100 startup parents. Configuration retains its original
identity, finite-window support and measured resource metadata. `transport/gegi_source_inventory.py`
binds the initial Ba137m inventory to pinned Geant4 decay data; electronics start
quiet in both modes. `gegi_candidate_storage.py` commits candidate rows and the
matching source/readout checkpoint atomically. Control retains the shared lease
and original parameters through cooperative Stop/Resume. Missing-history
exclusions belong in `gegi_missing_history.py`; resource measurements belong in
`gegi_resource_monitor.py`. `gegi_candidate_run.py` owns the saved candidate
and report contract. `gegi_native_continuation.py` and
`gegi_stream_id_continuation.py` preserve explicit producer/repair phases; never
silently rebaseline an existing store or use nominal new-parent count as a bound
on transport IDs that include initial daughters.

New mixed/streaming acquisitions accept `--drift-cap-ns` and
`--corrected-native`; Control exposes the same settings under More settings.
The default remains the original method with 1,000 ns support so the existing
calibration stays usable. The explicit corrected method enables the accepted
analytic semiconductor boundary and Float64 carrier arithmetic. A promoted
Float32 cache remains a Float32 field solution: the saved samples and grid are
reused exactly, without a fresh Float64 field solve. New requests bind the
boundary implementation hashes. Resume keeps the saved settings and rejects an
explicit mismatch. Count-mode readout extends its existing tail by additional
configured drift support; a duration-mode recording still ends at its specified
physical time. Unknown-history bounds use the configured native signal support.

`gegi_calibration_admission.py` binds new center templates to model/cache,
serialized field precision, drift arithmetic, native time step/support, boundary
method, producer/environment hashes and readout profile. The portable bank also
binds all 34 electrode channels and digital settings. A legacy 32-bit bank cannot
be relabeled for corrected response or different support. Missing calibrated
cells and unavailable native responses remain explicit.

`gegi_candidate_reconstruction.py` connects one completed candidate acquisition
and its original trigger ID to the accepted all-34 ADC blind fit, native local
refinement and position interface. `gegi_candidate_control.py` owns registration,
the existing shared job lease, stage stop/resume and reopening completed results;
the normal candidate map and range routes remain separate. A registered acquisition
is read in place from its project-relative `.local/` folder. New derivatives live
under `.local/gegi-candidate-reconstruction/`, without changing acquisition data.
Preparation/finalization use the existing locked SciPy environment; the native
stage uses the existing platform Python/NumPy and Julia worker. No additional
installation, transport or field solve is required by this analysis path.

When no legal measured single/two-site matching is covered by the direct lateral
lattice, `gegi_center_native_seed.py` uses the compatible center bank to generate
starts for the same exact-native route. It retains every matching and distinct
center-fit basin, with missing templates explicit; center residuals do not select
a winning matching or establish positions. Center X/Y and the fitted Z/energy/onset
provide initial XYZ/energy/onset only, with no compatibility or covariance claim;
the native solve subsequently frees XYZ and evaluates the exact response.
The center route uses a feasible bounded Gauss-Newton step through
`gegi_bounded_gauss_newton.py`; physical bounds and native residual backtracking
remain unchanged. Raw and projected gradients are recorded separately; a linear
subproblem's KKT result is not native convergence. Explicitly bound completed
native prefixes can supply identical point responses through
`prepare_candidate(..., reuse_prefix_sources=[...])`, preserving the old stores,
fits and failure records.
Unconverged evaluated native modes remain `unknown_numerically_unresolved` with
their full diagnostics, rather than being sealed as fitted. Matching sealed
results, including original26/30/31 and retained unknowns, are reused without
refitting. The initialization route is implemented; fresh execution evidence is
recorded separately. The student package is sourced from
`student_runtime_manifest.json`; `build_student_runtime.py` has no second explicit
module list to extend.

Control also keeps a persistent reconstruction group for selected original IDs.
`Reconstruct selected interactions` runs the existing single-candidate job and
stages one ID at a time, reusing matching sealed results unchanged. The progress
table separates each original ID's task and scientific status, including unknown
and unsupported outcomes; `Open saved result` opens its single-event result.
`Stop after current stage` preserves current work.
`Resume selected reconstruction` continues unfinished entries for the same
acquisition, calibration and group. Reopening the acquisition restores this group
state. `Use group for directional analysis` and `Use group for source study`
fill the existing forms
with that acquisition, matching center calibration and complete ID group. They
do not start analysis or choose a source model or hypothesis. A completed group
is an operational state, not a claim that every interaction was resolved.

Center/direct calibration pairs are matched by exact center archive identity.
Control discovers direct banks in
`.local/gegi-saved-inputs/direct-calibrations/`; the optional local
`reconstruction-sources.json` index can register direct-bank references and sealed
fit sources for reuse. It never authorizes mixing another ADC, original trigger
or calibration generation. All original alternatives, unavailable measurements
and optimizer stopping states remain separate. `gegi_position_measure.py` contains
the unchanged pure joint-position measure; the research
`gegi_joint_position_measure.py` re-exports it and retains the source-branch
adapter. The source-study runtime also includes the physical model adapters used
by its declared preparation stages.

Selected directional maps use Control's existing `/gegi-candidates/analyze`
route with `selected_original_trigger_ids`. With both `source_analysis_id` and
`source_analysis_sha256` absent, every selected ID must have a sealed interaction
result from that acquisition and center calibration. This path needs no prior
map or new waveform fit; it reads the original archive census and binds each
selected result and ADC identity. To reuse older waveform fits, provide both
source fields for an original acquisition map. Selected-map outputs can be
reopened but are not new source maps.
`gegi_candidate_records.selected_map` reuses the sealed source fits and replaces
an event's older contribution with its completed, same-acquisition/calibration
interaction result when available. Each original ID contributes once, retaining
all supported orders, position alternatives and unresolved mass. The
`explicit_selected_candidates` result keeps per-event contributions and selected
counts alongside the unchanged full source census. Control reuses its existing
plane and peak-contributor views; full-map range analysis remains unavailable
for this subset. Plane compatibility weights and local position sensitivity are
uncalibrated, not source probabilities or validated source-position intervals.

For groups with at least two sealed interaction results and no legacy fits,
the same range job also supports `gegi_common_source_range.py`. It binds the
selected map, original acquisition and archive hashes, position nodes, ADC
identities and the canonical external-source domain. Explicitly choose
`measured_sum_absorption` or `declared_line_escape` with one or more allowed
incident energies. Each event can satisfy the constraint with any of its
positive nodes, orders and allowed lines. Weights remain provenance. A
measured node with no kinematically admissible escape branch cannot be
silently dropped. Missing geometry leaves the full group unavailable.

For radius r, unit direction u and first vertex v, the sightline is parallel
to u − v/r. Six normalized cube faces cover the sphere. Normalization on
each face has derivative norm at most one. Thus the face half-diagonal plus
|v| times the inverse-radius half-width bounds displacement from the central
ray vector. The angle bound is asin(displacement / central length) when the
ball misses the origin, otherwise π. Keep an interval only as compatible
when a single direction and a branch per represented event satisfy the
allowance throughout. Exclude only after eliminating every patch. Unresolved
patches at the numerical limits stay undecided. The far-field limit uses
1/r = 0 independently of the finite world. This floating-point geometric
constraint does not estimate an ADC likelihood or a confidence interval.

The separate `gegi-corrected-direct-calibration-v1` release supplies
`gegi-direct-lattice.npz` for corrected 1,000-ns response at contact pairs
15/29 and 15/30. It binds the unchanged corrected center asset
`fbf12f58c45f7937735e9abd88a75863b33f0daeb6e015b46f12788fd7c065f0`.
The direct asset is 70,284,169 bytes with SHA-256
`70e4b93195e9a52224b65f108678003e91bacd838a71c0a8dc985b392d472a55`.
Keep both calibration downloads outside the software ZIP. Their manifests retain
relative numerical provenance; native SQLite records and source acquisitions
remain local.

The separate `gegi-corrected-direct-m3-six-cells-v1` release packages
`gegi-direct-m3-six-cells.npz` for cells 2/25, 3/25, 7/21, 10/21, 14/23 and
15/23. The asset is 211,098,153 bytes with SHA-256
`43f8fe51490007b704af16fd597a46dc8267be4a3e3143874cca5d239f18e70f`.
It uses the same corrected 1,000-ns response and unchanged center asset above.
All 1,584 new native nodes qualified; 66 center nodes were reused byte for byte,
giving 1,650 nodes. Collection took 161.14 s without a field solve.

Place this distinctly named asset in
`.local/gegi-saved-inputs/direct-calibrations/`, refresh Control and select
`gegi-direct-m3-six-cells.npz`. Retain the old two-cell bank and use only banks
with matching center and native response identities. This calibration stays
outside the shared Windows/macOS software ZIP. These
simulated response templates cover the six listed cells without establishing
experimental calibration, full-detector coverage or calibrated statistical
intervals.

`gegi_native_center_calibration.py` prepares fixed independent 500-keV center
injections and runs them through the normal resident native worker. Its three
stages share one owned output directory:

```sh
python -B tools/gegi_native_center_calibration.py prepare --output .local/native-center-calibration --cell 3:29 --cell 4:29 --cell 10:23 --cell 10:25 --holdout-depth-mm -2.5 --holdout-depth-mm 2.5 --drift-cap-ns 1000 --scales-from .local/gegi-center-calibration.npz
python -B tools/gegi_native_center_calibration.py collect --output .local/native-center-calibration
python -B tools/gegi_native_center_calibration.py export --output .local/native-center-calibration
```

On Windows, run `prepare` and `export` from the existing WSL project directory
using `./transport/workflow.sh python` in place of `python`; that locked analysis
environment supplies SciPy. Run `collect` with the existing Windows Python/NumPy
and pinned Julia used by Control; it does not import SciPy. On macOS, use the same
script with the existing locked Python environment and pinned native Julia. These
commands do not install another environment. `--scales-from` copies only existing
fit residual scales with their provenance; it never reuses old waveform templates.

The example declares 44 training injections at eleven integer depths from −5 to
+5 mm and eight independent controls at −2.5/+2.5 mm, with distinct IDs 0–51.
One worker loads the exact fields once for both sets. Only training records enter
the portable bank. Export fits each control's depth from all 34 analog waveforms,
holding its declared cell, 500-keV energy and onset fixed; the true depth scores
the completed fit. This tests center interpolation before noise/ADC, not full
event reconstruction, off-center accuracy or experimental agreement. It reports
individual errors, RMS/maximum error and unknown counts without a fitted pass
threshold.

Keep `plan.json`, `native-request.json`, `native.sqlite`, `native-ready.json`,
`native-complete.json`, the exported `gegi-center-calibration.npz` and
`COMPLETE.json` together. The SQLite store retains available all-34 signed signals
and carrier endpoints for training and controls; unavailable responses stay null.
Completed collection/export verifies
these bindings without repeating native work. The owner's current acceptance
preparations and compact software evidence are in
`.local/gegi-reconstruction-v1/normal-entry-integration/`: the original 44-point
`corrected-center-bank` plan is retained unexecuted; the separate
`corrected-center-with-holdouts` plan declares all 52 points. Its local measurement
driver records load/group timing, process memory and any original failure; the
plan itself is not evidence that collection or interpolation validation ran.

`gegi_merge_center_calibration.py --input BANK_A --input BANK_B --output NEW_BANK`
combines disjoint requested-cell sets only when their complete native, electrode,
digital and residual-scale identities agree. It verifies that every exported
template retains its original Float64 bytes. Use `--validation VALIDATION_JSON`
to retain an exact source bank's independent-control qualification; it applies
only to that source bank's named cells. The current extension targets the old
bank's 216 **calibrated** cells, reuses the four completed cells and requests
2,332 injections for the remaining 212. The old manifest requested 256 cells;
its other 40 missing cells remain outside this target. The merged bank belongs
in the separate calibration download, while original native records stay local.

`gegi_candidate_imaging.py` connects completed candidate archives to the existing
calibration, two-strip fit and conditional-map functions. The same five-second
acquisition is complete: 1,109,875 new parents (924,676 Cs-137 / 185,199 Co-60),
867,305 initial daughters, 14,909 exact-replayed candidates and all 3,822 eligible
two-strip candidates processed. Other retained candidates and unknown/unassigned
weight remain explicit. The canonical derivative is `candidate-imaging.json.gz`;
Control opens saved imaging and writes separately identified new recipes. Keep
original acquisition data and calibration/model/cache/digital identities intact.

`gegi_candidate_records.py` is the common saved-fit/ADC identity adapter for
peak contributors and three-dimensional scoring. `gegi_candidate_diagnostic.py`
owns attribution and stability studies; `gegi_candidate_range.py` uses the
shared `gegi_source_range.py` angular kernel for finite-distance profiles and the
exact far-field limit. Optional all-contact diagnostics and position-tested
lateral overlays use the existing `gegi_joint_two_site.py` fit and
`gegi_joint_calibration.py` bundle identities. Keep the center calibration and
lateral overlay as separate downloads, outside the software ZIP.

`gegi_candidate_cone_spread.py` compares joint alternative positions retained in
center/lateral maps and an optional all-34 refit receipt. The portable geometry
kernel is `gegi_cone_spread_geometry.py`; research injection studies stay outside
the student package. The report preserves original candidate/order weights and
missing models. Stable alternative cones alone do not establish two-site topology.

`gegi_native_readout_compare.py` is a research acceptance entry for an original
electronic checkpoint, retained native responses and a fixed repair recipe.
It first reproduces original trigger records and candidate ADC hashes, then
substitutes one or several repaired responses through the same shared readout.
Whole-block recipes retain delayed groups and each unknown response's actual
configured support. Branch-local trigger IDs, unchanged records, new crossings
and clipped history intervals stay separate; native completion alone is not
restored continuous-readout exposure. Mutable recovery stores are bound by the
exact selected records and ledger prefix, without claiming a whole-store hash.

`gegi_interaction_hypothesis_controls.py` joins fixed measured absorption/escape
branches to verified photon histories only after constructing the branches.
It preserves chronological and peak-control cohorts, original pairing/order
weights and missing fits. Same-cell depth splits expose an algebraic ambiguity
of the linear center templates; they do not establish physical indistinguishability.

`gegi_incident_range_controls.py` profiles the same prespecified measured-window
cohorts under absorption and each explicit incident-line escape hypothesis. It
uses the shared finite-vertex scorer in unsplit mode, retaining unsupported
precheck order mass and scoring truth only after fitting. The diagnostic order
weights are distinct from official acquisition weights; angular scores alone
cannot rank physical absorption/escape models. Both control tools are research
entries, outside the student package.

`gegi_control_energy_errors.py` extracts measured per-cell energy residuals from
sealed independent ADC controls. It preserves exact terminal-cell matches,
unmatched pairings, noise seeds and repeated physical layouts. Paired-seed RMS
differences describe simulated repeatability, not a calibrated detector response.

`gegi_photon_continuation.py` evaluates conditional bulk-Ge path and outgoing-energy
densities using explicit material rates and the saved GDML geometry. The separate
`transport/gegi_photon_rates.cc` exports initialized Geant4 process coefficients
with zero events, using the original remage macro's physics and cuts. Its energy
input is `energies-keV.txt`; `/GeSignal/PhotonRates/Save` names the CSV output after
initialization. Exact build/macro/material provenance accompanies local coefficient
tables. This research component keeps free-electron angular density distinct from
Livermore bound-electron transport and does not supply acquisition efficiency.
`gegi_photon_observed_energy.py` convolves the endpoint and escape continuum onto
one observed second-site energy axis with an explicit Gaussian test width and
positive-weight energy quadrature. It retains separate integrated path masses,
coefficient-grid sensitivity and missing measurements. This conditional research
component does not change imaging weights or calibrate detector resolution.
`gegi_candidate_observed_energy.py` plans and evaluates those factors using saved
measured pairing/order identities, fitted vertices and explicit incident lines.
Missing strip pairings and inadmissible fixed first scatters remain separate;
observations outside physical deposited-energy support retain measurement tails.
It initializes only missing coefficient queries and hashes the completed measured
response before optional truth scoring. It is a research consumer, not a new
production selection or source likelihood.
`gegi_point_source_response.py` predicts first-scatter energy from an explicit
trial point and the two vertices, then combines both measured-energy terms with
the first Klein-Nishina density and the path-to-volume factor. Its consumer
`gegi_candidate_trial_response.py` retains the saved pair/order ledger and a
declared radial/directional grid. These conditional components omit the first
incidence and selected-acquisition normalization; trial response is not a fitted
source location. Their frozen six-point acceptance exposes floating-point tails.
`gegi_photon_log_response.py` supports optional natural-log densities and analytic
endpoint subdivisions. Raw fields remain unchanged; zero physical rates remain
distinct from numerical underflow, with no density floor or renormalization.
`gegi_escape_response_curve.py` reuses the second-site integral as a function of
intermediate energy for fixed vertices, observed energy and width. A Gaussian
tail envelope is removed for interpolation and restored on evaluation. Direct
quadrature at non-knot energies measures error; refinement preserves prior
samples and tests new midpoints. Construction and query costs stay separate.
`gegi_candidate_trial_curve_bank.py` retains each direct sample and sealed curve
for exact resume. `gegi_trial_curve_quadrature_repair.py` extends only failed
numerical references in a bound overlay. `gegi_candidate_grid_response.py` uses
these curves on the saved trial grid, with unavailable geometry and finite log
responses recorded separately. No numerical coverage state selects events.
`gegi_compton_energy_kernel.py` derives an empirical conditional outgoing-energy
measure from the exact archived native Livermore samples. It retains the fixed
development/holdout split, angular interpolation approximation, exact incident
energies and all uncovered continuation mass. Consumers must send the same
outgoing-energy atom through both measured-energy factors and continuation;
the kernel does not supply an angular prior or detector-resolution calibration.
`gegi_empirical_first_scatter_response.py` applies that shared outgoing-energy
measure to both measured sites and continuation. Partial support keeps its
original atom weights; it does not renormalize or silently add an angular prior.
`gegi_empirical_rate_support.py` binds additional initialized material rates to
the same empirical acceptance while keeping existing curve domains fixed.
`gegi_first_compton_arrival.py` supplies the incident path, isotropic spreading
and competing first-Compton density per emitted photon. Source activity,
passive attenuation and selected-acquisition normalization stay separate.
`gegi_empirical_escape_tails.py` extends only required energy intervals in a
separate resumable bank, preserving parent-domain evaluations. Its new
contributions are added to the original response in log space.
`gegi_empirical_compton_joint.py` normalizes the angular-hat/energy-atom mixture
and retains unchanged holdouts and baseline conditional results.
`gegi_empirical_energy_support.py` maps each atom over its angular-hat support
to exact energy-support closures, preserving disjoint intervals and the archived
samples setting each endpoint. Coefficient gaps remain explicit.
`gegi_empirical_atom_sampling.py` samples the same joint conditional energy
measure with one uniform coordinate and retains its angular density.
`gegi_empirical_topology_normalization.py` integrates that same measure over
the ideal two-interaction topology. `gegi_cached_empirical_normalization.py`
reuses source-independent factors and resumes exact source-grid point records.
`gegi_trial_joint_photon_response.py` adds first arrival to the saved trial grid.
`gegi_ideal_two_interaction_mass.py` integrates the matching ideal free-electron
two-interaction model with scrambled Sobol rays. It is a photon-topology mass,
not the actual readout/candidate-selection normalizer.
`gegi_shared_topology_normalization.py` reuses exact source-independent spectral
factors while retaining common Sobol streams and per-point numerical variation.
`gegi_normalized_source_diagnostic.py` scores trigger-level hypothesis mixtures,
retains undefined events, and hashes the blind grid result before truth scoring.
`gegi_ideal_forward_sample.py` provides independent pseudorandom ideal-model
observations with randomized labels and separate truth/accounting. It is not
an ADC simulator or detector-performance validation.
`gegi_gaussian_escape_quadrature.py` integrates the same escape kernel in the
Gaussian probability variable; its benchmark preserves frozen reference values.
`gegi_ideal_forward_reconstruction.py` builds declared observation curves;
`gegi_ideal_forward_fast_bank.py` reuses verified references and the faster rule.
`gegi_ideal_forward_curve_overlay.py` retains targeted failed-rule refinements
without overwriting their parent bank. `gegi_ideal_forward_score.py` seals the
source-blind grid fit before its separate truth-scoring command.
`gegi_ideal_forward_continuous.py` uses that unchanged observation model for
continuous exterior-source fits and fixed-radius direction profiles. It retains
direct checks outside frozen curve domains and independent numerical scrambles;
truth scoring is a separate command after the blind result is sealed.
`gegi_ideal_forward_curve_extensions.py` uses saved direct endpoint references
to add only needed outer curve segments. `gegi_ideal_forward_extended_profile.py`
replays the same observations, retaining original curves and exact fit/score
comparisons before applying the numerical change to independent statistics.
`gegi_empirical_measured_grid.py` applies the empirical angular-energy response
and matching topology normalization to saved candidate identities. Its extension
builder and `gegi_empirical_measured_extension_overlay.py` retain failed numerical
attempts separately. `gegi_batched_escape_quadrature.py` batches the existing
positive-energy rule where rare-tail escape survival defeats the faster rule.
The blind result is sealed before separate truth scoring; this remains a
conditional photon model, not an ADC-selection calibration.
`gegi_boundary_failure_recovery.py` resumes the identified boundary-failure
class over the sealed duration-extension baseline. Exact accepted responses
are inherited; per-group producer, timing and support layers remain explicit.

`gegi_candidate_topology.py` reopens saved ADC for optional two-by-two energy
allocations or shared-strip fits; `gegi_adc_topology.py` and
`gegi_candidate_shared_topology.py` supply the numerical models.
`gegi_candidate_shared_imaging.py` projects those shared-strip fits into a separate
same-grid view. `gegi_candidate_imaging.py --include-shared-strip` and the matching
Control checkbox attach it to the usual saved analysis; `--shared-trigger-id`
selects an explicit diagnostic subset. Original trigger identities, omitted counts
and unresolved weights stay visible. The existing two-by-two range consumer is
unchanged; the shared view currently provides a conditional plane map.
`gegi_shared_strip_evidence.py` reads a completed shared-strip topology receipt
and compares saved relative CFD times and opposite-face energies without refits,
timing cuts or weight changes. Missing crossings remain unavailable and adjacent
strip patterns remain ambiguous. This is a research diagnostic, not a new
charge-loss calibration or event-selection rule.
The empirical source tools below are explicit research CLI entries; they do not
replace Control's default candidate imaging or its optional shared-strip map.
Run saved-data entries from the project root with the existing SciPy environment:
`./transport/workflow.sh python -B tools/TOOL.py` in WSL on Windows, or the
existing locked Python environment on macOS. Each entry provides `--help`.

`gegi_candidate_empirical_prepare.py` owns saved 2x2/1x2/2x1 input preparation.
Supply `--imaging`, `--archive`, `--selection`, `--geometry`, `--kernel`,
`--normalization`, `--grid`, `--output` and each matching `--rate-table`.
Selection JSON may name explicit IDs, for example
`{"chosen":{"selected_original_trigger_ids":[11,13]}}`, or a measured energy
window or `all_saved_candidates`. Optional repeated `--escape-bank` inputs reuse
verified curves; missing domains go into a resumable sibling bank, or the named
`--build-escape-bank`. Outputs retain identities, original weights, unknown
geometry/covariance, a branch index and numerator arrays.

`gegi_candidate_empirical_score.py` consumes `--numerator` and `--index` with the
same `--imaging`, `--archive`, `--normalization` and a fresh `--output`.
`gegi_candidate_empirical_continuous.py` adds `--score`, `--kernel`, `--geometry`,
`--grid`, repeated `--rate-table`/`--escape-bank`, and optional `--cohort`,
`--line` and `--profile-shell`. It evaluates physical responses and matching
normalizers at fresh exterior coordinates; the grid supplies starting points.
It retains the best evaluated radial solution and any refinement stop status.

`gegi_candidate_cobalt_joint.py` uses the same file inputs and `--cohort`, with
`--emission-weights 0.5 0.5` for the declared 1173.228/1332.492-keV photon mixture.
It mixes each event's unnormalized line responses and divides by the same
weighted topology masses, deduplicating overlapping cohorts. It preserves the
separate-line diagnostic. These configured weights are not measured branching
fractions; the single-photon candidate model does not resolve full cobalt
cascades, coincidences or overlapping photons. All these source entries retain
their original ideal response by default; the explicit model extensions below
are separate recorded choices. Their range profiles are not confidence intervals.

For the canonical cryostat's incident unscattered component, pass
`--source-response canonical-unscattered --passive-rates PASSIVE_RECEIPT` to the
continuous single-line or cobalt entry. `gegi_passive_rates.py` initializes the
existing Geant4 physics and exports exact-energy G4_Al/G4_AIR coefficients with
zero primaries through `transport/gegi_passive_rates.cc`. Its CLI takes
`--geometry GDML --macro INITIALIZATION_MACRO --output NEW_DIRECTORY` in the
existing transport environment. `gegi_passive_source.py` uses the same six enclosure solids,
air world and external-source screen as transport. The candidate density and
topology normalizer receive the same transmission. Original grid points remain
in the result, including those outside the declared source domain; a radial
interior solution can still approach a world or enclosure boundary. Passive
scattering and source capsules are not represented by the unscattered component.

`--energy-selection RECIPE.json` applies a measured per-site minimum and/or
total-energy window to that same likelihood. The JSON kind is
`gegi_measured_two_site_energy_selection_v1`; `minimum_site_keV` is a finite
number or null, `sum_window_keV` is `[lower, upper]` or null, and
`quadrature_order` defaults to 64. Use the selection actually declared for the
observations. `gegi_measured_energy_selection.py` integrates the existing two
Gaussian energy observations over that domain for both absorption and escape
normalizer branches. This accounts for the declared energy selection, not the
detector's trigger, strip-topology or ADC-quality efficiency.

Preparation's `--position-quadrature` carries two-vertex position covariance
and discrete alternatives into the source numerator. The default
`gegi_joint_position_measure.py` rule extracts the position marginal of a full
joint position/energy/onset covariance, keeping measured energies fixed so the
existing energy-response width is not counted twice. Full joint input remains
available; explicit `full_joint_sensitivity` is an additional model assumption.
Unknown covariance or positive unknown alternative mass remains unavailable;
it is never replaced by zero covariance or normalized away. The positive
cubature rule matches local first and second moments and retains inter-vertex
correlations, but does not establish calibrated confidence intervals.

### Native ADC-to-position development controls

`gegi_blind_native.py prepare --output ROOT --center MATCHING_CENTER_BANK`
declares the training lattice and separate off-grid controls; `collect --output
ROOT` reuses the existing native worker and matching cached fields. Run native
collection on the platform that owns those fields. `gegi_blind_position.py`
provides `export`, `acquire`, `fit` and `score` stages with the same `--output`.
The analysis stages use the existing NumPy/SciPy environment. All 34 electrode
ADCs enter the fit; measured collectors select supported topology hypotheses,
and positions, energies and common onset are fitted parameters. Acquisition
writes truth separately, and only the scoring stage reads it.

`gegi_blind_refine_native.py prepare --parent ROOT --output CHILD` adds missing
depth nodes; `--fine-lateral` adds the denser transverse grid, and repeated
`--prior` paths reuse completed refinements. It preserves earlier training,
controls and failed fits. Export with `gegi_blind_position.py export-refinement
--output ROOT --refinement CHILD`; fit with its `--direct-grid` and a distinct
`--fit-name`. These are development controls with independently injected
positions, not a photon-source localization data set. Repeated noise phases and
combinations of the same native positions remain conditional controls.

After freezing the bank and fitter, `gegi_blind_validation.py` provides
`prepare`, `collect`, `acquire`, `fit` and `score` for a predeclared new set of
off-grid controls. It binds the exact frozen algorithm and calibration, keeps
truth separate, and includes unresolved observations in the reported census.
For a fresh sample, `prepare --output NEW_ROOT --parent CALIBRATION_ROOT
--positions-json POSITIONS_JSON --noise-seed-base SEED` reads eight declared
positions, two per supported control cell, and binds their file, estimator and
training-bank hashes. Keep `NEW_ROOT` under `.local/`; the calibration remains
read-only in its existing directory. The declaration uses x/y pitch fractions
and z in millimetres. Run `fit --output NEW_ROOT --calibration-root
CALIBRATION_ROOT` to fit only the sealed ADC metadata and bank bindings without
opening the injection plan. Numeric fitting and native refinement are unchanged.

For a portable direct bank used by student candidates, replace `--parent` with
`--center-calibration CENTER_BANK --direct-grid DIRECT_BANK`. The position
declaration explicitly supplies `cells`, off-grid `points`, `physical_cases`,
`ADC_noise_seed_base`, `ADC_phases_ns` and `ADC_onset_ns`, plus frozen source and
bank hashes. Declare the cases and seeds before collection; repeated phases
are conditional controls. The blinded fit reads the center/direct bindings from
the ADC metadata using `--calibration-root CENTER_BANK_DIRECTORY`. This reuses
the same template loader and fitting core as the candidate route; it does not
turn injected controls into a transport acquisition. `prepare-saved` native
refinement accepts the exact portable center binding and retains missing
topology hypotheses as unknown, matching candidate reconstruction.

For an actual saved candidate, `gegi_direct_position_calibration.py prepare
--output ROOT --center CENTER_BANK --cell X:Y` accepts repeated measured strip
pairs. `collect` and `export` reuse the corresponding native worker and exact
center samples, producing a direct 5x5x11 lattice bound to that native identity.
`gegi_candidate_blind_fit.py --run RUN --trigger-id ID --center-calibration
CENTER_BANK --direct-grid DIRECT_BANK --output RESULT` extracts the original
signed ADC window, validates its history/native identity and runs the frozen
blind fitter. Missing support, multiple modes and waveform incompatibility
remain explicit in its result.

`gegi_native_forward_refinement.py` measures a local correction of a completed
development control using `prepare` and `run-prefix`. The saved-acquisition
adapter `gegi_candidate_native_forward.py` prepares the same calculation from
an original candidate and its blind-fit receipt. It binds the original ADC,
time grid, acquisition and calibration before evaluating direct native response
near the ADC-derived position. The common correction uses spatial differences,
linear energy scaling and a free common onset, accepting a step only after an
actual decrease in the same ADC residual. Its single-step result reports native
calls and measured cost; it does not establish optimizer convergence or replace
the original fit's covariance with a calibrated uncertainty.

`gegi_native_local_fit.py prepare --output ROOT --control-prefix CONTROL_PREFIX
--candidate-prefix CANDIDATE_PREFIX --max-steps N`, followed by `run` and
`finalize` with the same output root, continues the two retained acceptance
cases. It reuses old native stores read-only and keeps new query identities
separate. `run` uses one existing Windows native worker; `finalize` uses the
locked SciPy environment. The result distinguishes original fit status, current
waveform consistency and numerical stopping. Its alternatives contain the final
direct Jacobian's conditional covariance for the existing position-response
interface. The recorded 0.02/0.01 mm derivative comparison is a sensitivity
measurement, not an independent interval-coverage validation.

For the retained off-grid validation observations, use the same entry's
`prepare-saved --output ROOT --source SAVED_VALIDATION --center-calibration
CENTER_BANK --max-steps N`, then `run` and `finalize`. The original measured
ADCs and every initial mode drive local queries; original injected positions
are not fit inputs. Finalization saves every mode plus `direct-native-fits.json.gz`
and its completion receipt beside the original saved observations, without
replacing them. Known unavailable native points retain their query IDs and
leave the observation's missing mode support explicit.

Only after finalization, `gegi_native_validation_score.py --source
SAVED_VALIDATION` checks the completed observation/mode identities and reuses
the existing score-only functions. It compares statuses, position errors and
conditional covariance containment on the same saved inputs. Repeated ADC
phases and reuse of a previously diagnosed validation set do not constitute
new independent physical positions or a newly held-out accuracy measurement.
For a newly declared sample, first check the completed seal, then create the
baseline acceptance and covariance scores using the existing `score` stage and
`gegi_blind_uncertainty_score.py --output SAVED_VALIDATION`. Invoke the native
comparison with `--dataset-origin predeclared_holdout` to verify and record its
declaration, seeds and frozen estimators/banks. The default `reused_inputs`
retains the older comparison's meaning. Fresh physical positions still share
noise phases and site combinations; report the physical-position count separately
from ADC/site counts. Nominal covariance containment remains a conditional
diagnostic until its calibration is established.

`gegi_same_event_closure.py --same-event RECEIPT --output RESULT
--incident-kev ENERGY` scores a completed, identity-bound candidate using the
existing fixed-line escape kinematics. It keeps both photon orders and four
position/energy substitutions; source truth scores the fixed reconstruction
without selecting a source point. Photon vertices and finite deposit centroids
are different targets. The energy remaining after deposition is a conditional
balance unless outgoing gamma kinetic energy was actually recorded.

`gegi_saved_candidate_profile.py --output-root ROOT` connects the sealed
trigger-4 native point modes, ADC observation and position interface to the
existing continuous source-response/profile implementation. Its default spatial
grid is the declared plan's radial indices 0, 8, 16 and 24, with all 96 directions
per radius; direction is reoptimized at each retained radius. The fixed
1173.228/1332.492 keV equal-weight photon mixture is a conditional Co-60 model,
not isotope identification in the joint Cs/Co acquisition. Both photon orders,
absorption/escape branches and raw represented/unknown mode mass remain explicit.
Canonical Al/air transmission and the declared Gaussian energy selection apply
to both response and normalization. The joint covariance stays bound but is
not propagated by this default `--position-mode point` baseline.
`--position-mode conditional-marginal` reuses the existing positive joint-position
nodes from the fitted 6x6 marginal covariance, holding energy and onset fixed.
This is local response sensitivity, not calibrated source uncertainty or a
correction from charge centroids to photon vertices. `--reuse-escape-bank BANK`
reads matching prior curves through their existing calibration contract and
stores only new required curves under the new output root.
`--truth-for-score RECEIPT` reads
truth only after the profile and input bindings have been sealed; it cannot
supply search starts or select a source. A single-candidate profile and its
numerical sensitivity do not establish source distance or confidence coverage.

`gegi_adc_selection_response.py --input HISTORY.json --trials TRIALS.json
--output RESULT.json` measures conditional candidate retention from declared
saved native pulse components. The history binds the exact native store, channel
metadata and completion receipt, component IDs/onsets/linear scales, quiet initial
state and finite recording length. Trials declare unique IDs, noise seeds and
ADC phases. The implementation calls normal `StreamingReadout`, trigger-card,
`MissingHistory` and candidate-decision functions. All trigger outcomes and
declared trials remain in the ledger; retained ambiguous candidates are known
retention outcomes, distinct from unavailable calculations. Fixed-phase Wilson
intervals describe only independent noise sampling. Missing/failed calculations
produce explicit unknowns and a nonzero CLI exit after evidence is saved.
The default recording-edge policy still applies to a quiet start. This helper
does not replace source normalization or imply detector efficiency, independent
physical samples, or localization qualification.

`gegi_adc_measurement_kernel.py --plan PLAN.json --history-id HISTORY_ID
--trial-id TRIAL_ID --output NEW_DIRECTORY` recovers one declared original
trial's full ADC record through the same selector and checks its saved identity.
The plan declares one fixed ADC phase, hash-bound history/trial/selection files,
and nonnegative preselection history weights summing to one. All histories share
the recording length and readout contract. Full signed ADC codes include every
channel and the noisy preamble; they are separate from the old sparse-context
hashes. The observed record is scored against each history's unquantized analog
mean using independent Gaussian probabilities integrated over its exact ADC bins.
Clipped rail codes include infinite tails. Quantization is already integrated,
so no extra quantization-noise variance is added.

For accepted record Y, the finite-history numerator is `sum(w[h]*P(Y|h))`;
rejected records have zero selected numerator. The matching selected mass is
estimated as `sum(w[h]*retention[h])` from the original same-phase trials.
Do not multiply the numerator by retention again. Component noise intervals and
unknown-trial bounds remain separate; zero observed retention is not exact zero
probability. The conditional likelihood uses this finite-sample normalizer.
These weights define a saved-history measurement control, not photon/source
populations. Physical history integration is required before replacing the
source-position scorer or its normalizer.
Use the existing locked Python/SciPy analysis environment for the complete or
scoring command. On Windows this is `./transport/workflow.sh python` from the
project's WSL directory. The optional `--stage capture` can run in the existing
Windows NumPy runtime; `--stage score --capture NEW_DIRECTORY/observation.json`
then reads the preserved record without drawing noise again. The completed
six-record acceptance reproduces the original Windows records exactly in WSL,
so it did not require this split route or another environment.

`gegi_physical_history_measure.py` exports the existing empirical photon's
weighted Sobol histories with source, row, line and branch identities. Use
`--source-trial-index` or `--source-mm`, plus `--incident-kev`, `--seed`, `--power`
and a fresh `--output`. `--experiment` binds a declared acceptance and its exact
geometry/rate/kernel inputs. Positions use the canonical transport-world frame;
each branch retains its own second flight, deposited energy and relative photon
time. Raw weight divided by the original proposal count is already the
per-emitted-photon contribution. Missed/zero/unknown rows remain in the census.

`gegi_physical_history_native.py prepare --measure HISTORIES.json --output
NATIVE_ROOT`, followed by `collect` and `export` with that root, connects
two-positive-deposit histories to the existing corrected resident worker.
Preparation verifies composed GDML placement against the native coordinate
contract. First interaction time is zero and the second is separation/c; the
combined waveform receives the first-interaction ADC onset once. Collection
reuses fields and original history/ordinal mappings; unavailable native responses
retain their physical weights. Export writes `adc-response/plan.json` and small
history/trial references to the one native store, without copying waveforms.

`gegi_physical_adc_response.py --index NATIVE_ROOT/adc-response/plan.json
--output NEW_DIRECTORY` runs normal selection and the full-record kernel with
raw physical weights. Its two capture IDs are fixed before native availability
or trigger outcomes. The numerator uses `sum(w[h]*P(Y|h))` with the observed
selection indicator; its matched selected mass uses the same histories and
their measured retention. Positive unknown mass leaves the conditional point
score unavailable, with known contributions and bounds preserved. Sampling
intervals are separate from those identification bounds. Optional `--stage
select` on Windows followed by WSL `--stage score --index
NEW_DIRECTORY/response-index.json --output NEW_DIRECTORY` reuses captured ADCs.
The sampler and scoring use the existing locked SciPy environment; native
collection uses the existing Windows runtime. This coarse point-deposit
two-interaction integration does not establish source-fit convergence,
instrument efficiency or a nuclear-cascade response.

`gegi_photon_vertex_density.evaluate` exposes that same physical model at
ordered latent vertices, preserving the empirical first-scatter angular density
and discrete outgoing-energy atom. Absorption uses the six-dimensional vertex
measure; escape additionally uses second deposited energy and the existing
Klein-Nishina energy Jacobian and azimuth-averaged survival. Missing coefficient
support stays unknown, with an unattenuated exit bound where applicable.
`conditional_atoms` retains original atom indices and duplicate energies.

`gegi_latent_history_proposal` reads the sealed measured fit and its exact ADC
identity. Its two-order Student-t mixture uses the full correlated numerical
metric; the mixture density includes both orders without an extra factor two.
`sample_stratum` retains every fixed-seed row and the original branch/line
denominator. `select_physical_atom` draws from the unchanged conditional masses.
The declared onset prior is uniform on [-40,20] ns; proposal tails outside that
prior remain zero-target rows. These components have 14 passing targeted tests.

`gegi_candidate_adc_window` loads the original all34 measured window, binding
its signed codes, times, flags and producers. It integrates both homogeneous
analog pole amplitudes conditional on exactly two nonrail pre-signal codes.
The exact Gaussian ADC-bin target includes rail tails; no quantization variance
is added. Independent quadrature-order agreement is a numerical diagnostic,
with unresolved cases returned as unknown. This isolated-history response
excludes ongoing unmodeled prior current and supplies no selection normalizer.

`gegi_candidate_latent_integral.py prepare --experiment EXPERIMENT.json
--output ROOT`, then `collect --output ROOT` and `score --output ROOT`, connects
the measured-fit proposal, physical density, cached-field native worker and
conditional ADC window. Prepare and score use the existing locked SciPy
environment; collect uses the existing Windows runtime without SciPy. Native
groups and score rows resume from their exact input/producer bindings. Every
draw, physical zero and unknown retains its original stratum denominator;
line weights and the onset prior enter target/q once, with no branch prior or
extra order factor. The output is a conditional window numerator at one fixed
source, not a selected-source likelihood or localization result. The declared
32-row acceptance completes all 25 requested native groups with seven zeros
and no unknown contributions. Its near-one effective sample sizes identify
proposal improvement as the next step; they do not establish convergence.

For a student's own completed native candidate, set the positive original
`original_trigger_id` and declare `measured_fit` in that same experiment:
`{"complete":{"ref":".local/my-native-fit/COMPLETE.json","sha256":"<actual SHA-256>"},"case_id":"trigger-19-mode-0"}`.
Use the actual completion path/hash and the case ID of its unique retained
two-site representative. The reader preserves all initial mode outcomes and
clusters, including merged or excluded modes. Ambiguous, incomplete and unknown
fits remain unsupported by this quantitative subset; selecting a case ID cannot
bypass their status. The historical trigger4 declaration retains its default.
M1 observation metadata is normalized into a new `observation-plan.json` beside
the latent plan; original signed ADC files and candidate observation files are
referenced in place. This uses the existing window reader and full-context route,
without changing their ADC probability model. Real acceptance now also reads
the sealed corrected5000 original26/31 fits and retains original30 as
`unknown_model_incompatible`. Both34-channel81-sample contexts reproduce the
original29-point fit windows exactly and pass their actual fixed-anchor selector.
This establishes input compatibility, not multi-event source accuracy.

For the supported single-mode M1 candidates, `gegi_full_context_proposal.py --fit-root
NATIVE_ROOT --case-id CASE --archive ORIGINAL_CANDIDATE_SQLITE --output
NEW_SHAPE_JSON` builds the full-context numerical proposal from saved native
nodes. It needs no previous source score or trigger4 comparison. The original
`--full-context`/`--run-complete` route remains available for its sealed historical
inputs. Both routes share the same spatial stencil and nuisance projection.
Missing saved nodes stay unavailable; the command never launches a native worker.
Declare the new shape through `proposal.numerical_shape` as below. The original
fit and all initial modes stay bound; an unknown case cannot be admitted by
choosing a different case ID. The earlier 26/31 shapes each reused 14 nodes with
exact original prediction/Jacobian/residual parity. New candidate preparations
build a full9 mean and metric separately for each interaction order, including
the second site's photon flight time `L/c`. Here `L` is the inter-site distance,
`c` is the speed of light, and onset is the first interaction's time relative
to the trigger. The physical histories already included this flight; the old
full-context proposal assumed simultaneous sites. Original fits, ADC and saved
outputs remain unchanged. These Gaussian shapes guide sampling only; they
neither replace the exact ADC target nor calibrate position uncertainty.

For saved26/source0 A54→B50, the dimensionless ADC log difference
`log(B50)-log(A54)` is -0.9994986196420541. The old simultaneous-site local
prediction was -11.644442983839781; including flight gives
-0.7414278855628709, with flight about 0.0196146 ns. This identifies and corrects
the observed local timing mismatch. There is no independent new precision
result: source comparisons remain `numerically_unresolved`, and no MCSE or
source accuracy improvement is established.

`gegi_measured_conditional_atom_proposal` provides an optional proposal for the
same complete empirical atom table. Declare
`proposal.atom_proposal_config = {"kind":"measured_conditional_atom_mixture_v1",
"physical_mass_fraction":0.1}` in a new experiment to enable it. The sealed
full nine-parameter guidance supplies conditional Gaussian energy scores; new
candidate preparations use the matching order-specific mean and metric for
both energy scores and continuous Student-t responsibilities. These scores
guide sampling only. With original masses `p[j]` and
scores `L[j]`, the proposal is `q[j] = 0.1*p[j] + 0.9*p[j]*L[j]/sum(p*L)`.
Every original atom index, including repeated energies, is retained. The
physical target still contains `p[j]`, while the importance weight divides by
`q[j]`; these factors no longer cancel. Omit the configuration to retain the
original physical-mass draw and its numerical behavior. Reuse original outputs;
a changed declaration or producer belongs in a new prepared prefix.

For escape histories, an explicit
`proposal.continuous_proposal_config = {"kind":"atom_aware_cartesian8_mixture_v1",
"base_mass_fraction":0.1}` builds a separate continuous proposal for each incident
line and source point. Each photon order retains an original Student-t component
with positive mass, plus local affine shapes for the original empirical residual
atoms at its anchor angle. A residual's identity is its line, angular parent bin
and index within that bin; a conditional atom index is not reused across angles.
Each order's full9 numerical metric gives the Cartesian8 precision `D.T @ inv(C9) @ D`.
Normalized slice integrals set proposal mixture masses; neither a Gaussian
factor nor a surface Jacobian enters the physical target. All actual atoms and
physical densities are reevaluated at each draw with the unchanged kernel.
For this single-mode route's new preparations, sampling, complete continuous-mixture q and
conditional-atom guidance all use the corresponding order-specific full9
shape. Older prepared outputs retain their bound guidance. Absorption keeps its
existing proposal family with the same order-specific shapes. Plans key these models by
line/branch stratum. This is a numerical proposal option, not evidence of improved
integration precision or source accuracy. Each declared stream retains its own
precision result and original sampling identity.

The same configuration accepts one optional `saved_direction_component` binding
`{"ref":".../component.json","sha256":"..."}`. Its
`gegi_saved_direction_student_t_component_v1` declaration binds the original
candidate, source, line/escape stratum, order, latent coordinates, df and complete
base-proposal hash, plus nonempty saved-input bindings. Supply the new mean,
positive-definite Student-t scale and `0 < rho < 1`. Within that one order, the
original children retain `1-rho` of their mass and one new normalized child gets
rho. Outer order masses/counts and the original atomic guidance remain unchanged;
all draws divide by the complete mixture q. The preparer binds the matching
model before drawing. Old samples retain their original q and cannot be divided
by this new q to claim a new integral or improved precision; preserve old outputs.

An optional `proposal.component_counts` (for example `[4,4]`) allocates a fixed
positive number of draws to each continuous Student-t component; its sum is the
original stratum count N. Omit it to preserve the original IID draw path. The
complete mixture density q and component masses alpha remain unchanged. A draw
from component j receives `N*alpha[j]/n[j]` once in both its known and unknown
importance terms. Scoring still divides their sum by N; components are proposal
distributions with overlapping support, not extra physical branches.

For this fixed allocation, `gegi_candidate_latent_integral` computes variance
as `sum(n[j]*sample_variance(z[j]))/N^2`, where z already includes the allocation
factor. Each sample variance uses its original `n[j]-1` denominator and retains
zero/unknown rows in the known-part estimate. A singleton component leaves
variance unavailable; raw floating-point underflow retains its finite log value.
ESS and largest weight remain concentration diagnostics and are not substituted
for the stratified standard error. Independent numerical repeats at one saved
ADC/source test integration stability, not independent-event coverage.

`gegi_latent_integral_stability.py --batch ROOT_A --batch ROOT_B
--output .local/.../stability.json` reads sealed fixed-component batches in the
same locked Python environment used for scoring. It verifies their common
physical/ADC/proposal target, artifact bindings and distinct RNG/seed streams.
For each original row it removes `N_batch*alpha/n_batch` and applies
`N_total*alpha/n_total`, then recomputes the pooled component sample variance.
Unequal batch sizes and allocations are supported; zeros and unknown upper
terms keep their original denominators. Only compact batch/pool summaries and
original bindings are written, with no native or ADC probability recomputation.
The summary comparison is exact: another numerical environment can differ in
the final ESS bits, so use the original locked environment rather than editing
the saved summary. This remains a conditional numerical-precision diagnostic.

`gegi_conditional_adc_predictive` generates the same conditional distribution
used by `gegi_candidate_adc_window`, without changing the frozen likelihood.
Call `draw_window(prepared, signal_mean_V, count=N, seed=SEED)` with an existing
`ConditionalWindow`; it returns all 34 integer codes, analog voltages and the
two noiseless pre-sample means. For each conditioned bin, draw its latent analog
value U uniformly inside the bin and its original Gaussian noise E, then use
Z=U-E as the noiseless pre-sample mean. Future samples use the two-pole basis
times Z, the signal, and fresh original Gaussian noise. Pre samples keep U and
are quantized by the same digitizer, with no replacement of generated codes.
`conditional_moments` gives analog means, the shared within-contact covariance
and latent pre-mean moments in V and V^2. Contacts are independent; times share
pole uncertainty. Quantizer-bin variance describes the conditional posterior,
not an extra noise term added to the original ADC likelihood.

This generator is a window response. The original trigger 4 record also retains
its wider 34x81 fast/slow context (-620 to 980 ns) and acquisition baseline. The
34x29 window (-80 to 480 ns) alone does not supply that normal-selector context;
retain the original time/history boundary when extending the response.

`gegi_conditional_adc_context.ConditionalContext(codes, times_ns, onset_support_ns)`
conditions on every strictly pre-signal code, with the earliest two pre means
as two-pole coordinates. `log_likelihood(signal_mean_V)` divides the full exact-bin
integral by the all-pre integral; their common coordinate scale cancels.
`draw(signal_mean_V, count=N, seed=SEED, batch_size=256)` samples the continuous
posterior and returns original-digitizer codes, analog volts, the two coordinate
means and sampling-cost diagnostics. Batch size controls memory, not total draws.
All pre codes must be nonrail and all signal means there exactly zero.

For bin width w and original noise sigma, the second derivative of log bin mass
is `(Var[V|bin]-sigma^2)/sigma^4`. Since that variance is at most `w^2/4`, the
pre-log-density Hessian is bounded above by `-P`, with
`P=(1-w^2/(4*sigma^2))*A.T@A/sigma^2`. Its tangent quadratic gives the Gaussian
rejection envelope at the least-squares anchor. Accepted states feed truncated
Gaussian pre-bin draws and fresh Gaussian post noise. Quadrature is used for
likelihoods, not to replace the continuous posterior by a discrete grid. The
original full context adds observed pre codes, so it defines a new measurement
contract and does not reuse the short-window source numerator as its own.
The finite-context adapter below re-detects normal trigger groups. Source-level
selector normalization remains downstream work.

`gegi_conditional_adc_selector.ConditionalSelector(context_metadata, channels)`
re-detects activity from new integer codes using the original acquisition
baseline, sample clock and normal fast-branch increment/grouping routines.
`evaluate(codes)` returns all local coincident triggers, normal fast/slow readout,
candidate cards and retention decisions. `evaluate_draws(codes)` retains every
draw index and candidate/rejected/unknown denominator. Observed groups, pivot
and following-activity metadata do not select the new trigger groups.
Required support outside the supplied samples and unclosed boundary activity
remain unknown; samples are neither padded nor extrapolated. Normal context
origins are retained so the saved observed readout can be reproduced exactly.
This adapter applies the finite ADC DSP/card policy. External native-history
qualification requires an explicitly supplied `missing_history` object; a saved
received-prefix watermark is not a final physical acquisition boundary.
Retention bounds concern this declared local search, not whole-acquisition
efficiency, photon association or a source normalizer.

`gegi_full_context_integral.py prepare --output NEW --prefix EXISTING --archive
ORIGINAL --trigger-id ID` reads a completed latent prefix and its original
candidate context. Run preparation in the original native sampling environment
so every old mean crop remains byte-identical. It verifies the original archive
ADC/record hashes and input groups, resamples saved signed native pulses on the
full clock, and writes only the new observed context, full means and bindings.
There is no native-worker or proposal-generation stage. `score --output NEW`
runs in the existing SciPy environment and resumes bound per-row progress.
It uses `ConditionalContext` and the original latent integral's row and
fixed-component estimators, retaining weights, zero/unknown rows and every
original denominator. The all-pre-code target has a distinct measurement kind;
its numerator must remain separate from the old two-pre-code target and any
selection normalizer. Existing completed scores are checked against their rows.

`gegi_full_context_selection_mass.py --output NEW_SELECTION --full-output
COMPLETED_FULL_PREFIX --archive ORIGINAL --draws-per-history 16 --seed-base
2026120500 --batch-size 32` runs in the same locked SciPy scoring environment.
It reuses the completed full-context preparation and numerator without scoring
the numerator again, drawing new physical histories or invoking a native worker.
The archive must match the full preparation's binding. Its original codes must
pass the selected event: a freshly detected trigger starts at the original fixed
ADC anchor and the normal candidate policy retains it. Other trigger times stay
in the ledger; waveforms are not shifted or recentered to make them match.

Each eligible history uses `seed_base + original_ordinal`. The all-pre posterior
normalization, per-history noise denominator M and original physical proposal
denominator N are distinct; noise trials never replace physical N. For known
weight w, finite physical-unknown upper weight b, K selected and U unknown trials,
the known lower term is `w*K/M` and the unknown upper term is
`w*U/M + b*(K+U)/M`. Unbounded physical unknowns stay unbounded. Positive weights
without native support retain selection support `[0,1]`; physical-zero rows
stay in N without fabricated waveforms. A zero selected frequency is not a known
zero probability. The summary explicitly aliases the total lower/upper MC
selection mass; these are finite-sample estimates, not global confidence bounds.

Keep `selection-plan.json`, `draws/history-ORDINAL.npz`,
`histories/history-ORDINAL.json`, `selection-progress.json` and
`selection-mass.json` together. Draw files save ADC codes and sampler diagnostics,
without duplicate analog arrays. Receipts retain every trial's detected groups,
trigger decisions and readout/card hashes. Resume can finish selection from
already saved codes without redrawing; completed rows and summaries are checked
against their bound receipts. Missing finite support remains unknown. External
native-history qualification is not evaluated, and a received-prefix watermark
does not become a final acquisition boundary. This aligned finite-context mass
must remain separate from quiet-start or whole-acquisition selection estimates.

`gegi_geometry_history_proposal.py --output NEW_PREFIX --experiment EXPERIMENT
--reference-prefix SEALED_PREFIX` prepares a new latent plan in the existing
SciPy environment. The experiment retains the sealed physical target and source,
declares `proposal.kind=gegi_geometry_box_history_proposal_v1`, one component
with count N, and independent seeds for each original line/branch stratum.
It uses the original convex GDML halfspaces, deriving a covering box from six
linear extrema. The first vertex is uniform in this box; the second uses an
isotropic direction and a uniform distance to the box exit. Against
`d3r1 d3r2`, the spatial density is `1/(Vbox*4*pi*Lexit*r^2)`; onset contributes
`1/60 ns`, and the escape branch adds `1/incident_keV`. The spherical Jacobian
matches the target's radial factor. Full conditional physical atom masses supply
the atom proposal. Fitted positions do not determine these draws. Outside-Ge
and kinematic zeros stay in N, as do unknown rows. Ordered vertices need no
factor two or hidden branch prior. Collect the new prefix with the existing
latent native collector, then prepare/score the full context and run selection
as above. Different proposal batches are not directly pooled.

`gegi_kn_history_proposal.py --output NEW_PREFIX --experiment EXPERIMENT
--reference-prefix SEALED_PREFIX` keeps the box-ray positions, onset and original
empirical atom probabilities, then samples escape E2 conditional on the selected
atom's intermediate energy Ej. The proposal is the existing normalized
Klein-Nishina outgoing-energy density at Ej-E2; the recoil-energy Jacobian has
magnitude one. Its full support is 0 to Ej-Ej/(1+2Ej/me), where me is the electron
rest energy in keV. The independent `proposal.energy_seeds` specify each stratum's
energy stream; absorption does not consume that stream. Internal rejection
samples the normalized energy law and does not reject a physical history.
Rows without a selectable atom keep explicit unavailable energy-q metadata and
their original zero/unknown accounting. Original physical N remains unchanged.
The method follows the unpolarized free-electron energy law in the
[Geant4 Compton sampling reference](https://geant4.web.cern.ch/documentation/dev/prm_html/PhysicsReferenceManual/electromagnetic/gamma_incident/compton/compton.html).
This is a separate proposal family; do not pool its results with uniform-E2 or
Student-t proposals. Use the existing native/full-context/selection entries and
proven saved-window controls; this research CLI does not change the student UI.

`gegi_native_finite_context.evaluate_finite_context(saved_event, signals,
channels, request, relative_times_ns)` returns a mean and a separate finite-window
receipt. Callers must authenticate the original store and its bindings first.
Times are relative to the already combined native pulse, after subtracting
onset once. Completed events reuse the original response exactly. The supported
partial case is one unfinished carrier with pinned exporter semantics: its
trajectory must uniquely explain the saved output grid after excluding all
completed competitors. Sample count gives only an upper drift-time bound.
The proof accounts for both exporter grids, deposition delay, interpolation
right knots and floating-point margins; the requested window must lie inside
that proven prefix. Uncertifiable support remains unavailable. The helper never
changes global terminal qualification or the original failed record, and never
uses the declared readout horizon as solved drift support. Original aggregate
tools retain their terminal-qualified contract.

`gegi_saved_finite_window_native.py --full-context-prepared ORIGINAL_PREPARED_JSON
--ordinal ORIGINAL_ORDINAL --output NEW_LOCAL_DIRECTORY` derives separate saved
means/proofs for one or more original unknown ordinals (repeat `--ordinal`).
The API is `derive(output, full_context_prepared, ordinals)`; it binds the sealed
plan/request/ready/store, original histories and full ADC clock, then uses only
the existing causal proof. `finite-window-input.json` retains each original
unknown/terminal flag, required latest time, per-carrier proven lower bound or
unknown timestamp status, and original target/q/N. Only qualified rows have an
array in the new `signal-means.npz`; insufficient support stays unavailable.
`load_input(artifact_binding, ordinal)` returns that bound mean or None and its
original row/target contract for a separately declared downstream calculation.
It does not change the existing full-context score path, run noise or replace
old scores/selection results. The adapter is implemented; no new derivation is
implied by its availability.

To consume an already derived mean, add `--saved-input FINITE_WINDOW_INPUT_JSON`
to the existing `gegi_finite_context_control.py prepare` command; it imports
unchanged mean bytes and proof without deriving the native response again.
`prepare-saved --output NEW_CONTROLS --base-selection ORIGINAL_SELECTION
--saved-input FINITE_WINDOW_INPUT_JSON --noise-seed-base NEW_ROOT_SEED
--draws-per-history M --batch-size B` prepares ordinary controls for all qualified
rows whose original numerator and selection are still uncomputed native unknowns.
It saves `saved-controls-plan.json`; each control is under `controls/ordinal-ID`
with the new seed `NEW_ROOT_SEED + original ordinal`. M must equal the original
selection's declared per-history count. Prepare draws no noise and performs no
score. Run each listed control with the existing `run --output CONTROL`, then
pass those same controls to `gegi_finite_context_selection.py --control CONTROL`
and `gegi_finite_context_integral.py --control CONTROL` (repeat for each control).
The former also takes `--base-selection ORIGINAL_SELECTION --output NEW_SELECTION`;
the latter takes `--full-output ORIGINAL_FULL_CONTEXT --output NEW_NUMERATOR`.
Only those previously unavailable rows receive new selection draws and observed
ADC scores; all other rows, target/q weights, physical N and unknown envelopes
remain on their original paths. These separate results do not replace the base
or automatically repeat normalization, and global native qualification stays false.

`gegi_finite_context_control.py prepare --output NEW_CONTROL --base-selection
COMPLETED_SELECTION --ordinal ORIGINAL_ORDINAL --noise-seed SEED` authenticates
one original saved native response, proves its requested time window and saves
the mean, proof and noise declaration. `run --output NEW_CONTROL` evaluates the
declared M draws once; completed runs authenticate and reuse saved results.
Insufficient native support retains an unavailable proof without drawing noise.
The optional `prepare --extended-native COMPLETED_NATIVE_CONTROL` accepts a
separately retained single-history extension with only a larger drift cap, the
same input and fields, and byte-identical signals across the original proven
prefix on all 34 channels. It does not launch that native control. Measured load
times remain in the receipts and are separate from field identity. Global native
qualification remains false for both step-limit responses; the finite response
has its own qualification. Original and regenerated means retain their own
exact hashes and runtime versions; support-proof fields must match independently
of platform-dependent mean bytes. These are research CLI tools, outside the
student runtime.

`gegi_finite_context_selection.py --output NEW_AGGREGATE --base-selection
COMPLETED_SELECTION --control SAVED_FINITE_CONTROL` combines a completed base
with one or more independently saved finite-window controls (repeat `--control`
for additional original ordinals). Each control directory retains its
`control-plan.json`, `conditional-adc-draws.npz` and `COMPLETE.json`. The adapter
authenticates the saved proof/mean, native inputs, original history, all-pre-code
target, fixed anchor, noise counts and trial ledger. It keeps every untouched
base row exactly and replaces only previously undrawn native-unqualified rows.
Raw global qualification remains false; finite-window qualification is separate.
Original target/q, component allocations and physical N remain unchanged.
`aggregate-plan.json` and `finite-selection-mass.json` are new outputs; repeated
assembly verifies them and returns without rewriting or drawing again. This is
a replacement for the same physical prefix, not another independent batch to
pool with the base. The retained observed-code numerator remains unchanged.
Nonanchor triggers' DSP unknowns remain in their ledgers even when their known
start makes the fixed-anchor event false. Zero selected frequency is not proof
of zero probability.

`gegi_finite_context_integral.py --output NEW_NUMERATOR --full-output
COMPLETED_FULL_CONTEXT --control COMPLETED_FINITE_CONTROL` reuses completed
controls' authentic means and proofs to update only the matching observed-code
likelihood terms; repeat `--control` for additional ordinals. Selection frequency
K/M does not multiply this numerator. Original N, IDs, weights, conditioning and
global failure flags remain intact; untouched rows and the base output remain
unchanged. The new `finite-integral-plan.json`, `score-progress.json` and
`finite-score.json` retain the replacement and its bindings. Completed reuse
validates saved results without recomputing likelihoods. Do not pool this
replacement with its own base.

`gegi_conditional_normalization.py --numerator COMPLETED_FULL_CONTEXT --selection
COMPLETED_SELECTION --output NEW_DIAGNOSTIC.json` reads original full-context
numerator outputs and original or finite selection outputs; repeat `--numerator`
and `--selection` for independent batches. Each lane pools only the same proposal;
different proposals across lanes require the exact common physical and measured
target. The log ratio estimates conditional observed-code mass at one fixed source.
Its MCSE uses the independent-lane first-order delta approximation. Saved data
remain read-only, unknown contributions remain explicit, and the diagnostic
provides neither a confidence interval nor a two-source likelihood ratio.
For a new numerator proposal under the unchanged physical/ADC target, use
`--selection-diagnostic ORIGINAL_DIAGNOSTIC.json` instead of `--selection`.
This reuses the completed selection lane, including its error, unknowns and
denominators, from directly bound saved records. New and reused numerical
streams must remain distinct. The original selection, noise and scores are not
executed again, and old draws are never reweighted with the new proposal.
Candidate observation adapters generated in separate batch directories compare
by their verified content hash. Each batch retains its original adapter path and
hash; changed adapter content, observed codes, original IDs or measurement clocks
still define different targets.

`gegi_source_distance.py declare --reference-prefix ORIGINAL_GUIDED --output
SOURCE_DECLARATION.json` derives S1=r1_fit+2*(S0-r1_fit) from the sealed measured
fit and checks its canonical source domain. The reference vertex is saved fit
slot 1, not an assumed first scatter; both photon orders remain. Its `prepare`
command takes `--proposal guided|kn --output NEW_PREFIX --experiment EXPERIMENT
--reference-prefix REFERENCE --source-declaration SOURCE_DECLARATION.json`.
The new experiment binds `source_declaration` and `source_distance_producer`
as `{ref,sha256}` records and uses the exact declared `source_mm`. Guided
preparation references the original guided prefix; KN preparation references the
new guided prefix. Existing preparers recompute all source-dependent target and
proposal terms. Preserve the onset prior and inter-site flight offsets; this
control introduces no source-emission clock or waveform shift. Declaration and
preparation do not run native responses or noise, and are not a completed source
comparison. Keep different source targets separate when estimating results.

`gegi_candidate_truth.store_event` keeps track-birth times parent-relative under
the candidate acquisition's initial-decay-time reset contract. The scheduled
primary retains its raw transport vertex clock separately; its canonical birth
is relative zero and its absolute birth receives the parent offset once.
Descendant times retain their physical delays. Existing original truth archives
and their producer identities remain unchanged by this correction.

`gegi_exact_cs_kernel.py` owns exact 661.657-keV `capture`, `assemble` and
`support`; all modes take `--archive` and `--output`, and `support` also takes
`--probe`. `capture` uses the native runtime pinned by its archive; `assemble` and `support`
consume retained samples. `recover` applies only to the preserved complete-output
final-count assertion failure. Historical 662-keV data remain a separate line.
`gegi_exact_cs_normalization.py --probe PROBE --kernel KERNEL --support SUPPORT
--grid-output GRID --output NORMALIZER` creates the matching six previously
declared trial points. Pass that exact kernel, grid and normalizer to the common
preparation/scoring entries; continuous fitting evaluates the same measure at
new points without replacing the six-point record.

`gegi_candidate_kinematics.py` uses only saved measured pairing energies and
`gegi_incident_hypotheses.py` for explicit incident-line diagnostics, without
refitting ADC. Both paths retain original counts, weights and unknown cases.
Truth histories score completed results; they never choose the hypotheses.
`gegi_incident_geometry.py` adds conditional finite-vertex escape cones at the
saved waveform positions, preserving original outcomes without assigning image
weights. Its CLI has no source-position input.

New acquisitions use `gegi_candidate_truth.py` to retain candidate-linked photon
ancestry, scored Ge steps and native outcomes before scratch retirement. This
diagnostic artifact is separate from reconstruction inputs; a readout-context
join is not a causal photon identification. A surviving scalar ledger alone
cannot recover retired photon histories. Targeted same-input transport replays
require the saved primary/random states, exact producers and comparison against
the original canonical stream and native-input hashes; preserve differing raw
container hashes rather than claiming byte-identical LH5 recovery.

`gegi_storage_estimate.py` reads the sanitized measured five-second
`gegi_storage_reference.json` without physics. It preserves separate new-parent
and initial-daughter denominators, scales measured event tables/indexes and
external event records, and counts fixed preservation and shared caches once.
Acquisition retention is 819,359,442 bytes; its sampled run-file peak is
1,019,254,940 bytes and sampled Python/native RSS peak is 2,609,360,896 bytes.
The 1,901,334-byte imaging derivative and optional 303,891,603-byte shared
calibration are separate from the acquisition and its 857,068,900-byte shared
field cache. The conditional 20-million-new-parent full-pipeline budget is about
16–19.3 GB and 123–125 active hours; future temporary space and peak RAM remain
unbounded. Do not add nested transport time twice or treat a measured peak as a
production bound. The student manifest includes runtime dependencies and this
small metrics reference, not saved runs or caches. The November 21 owner update
resumes reconstruction development in the half-hour `gegi` heartbeat. Follow
PROGRESS.md and its active worker ownership, continuing the next executable
milestone; the earlier readiness stop is historical. The 90.09-second /
20-million-parent production case remains unlaunched.

The existing saved-GeGI reprocessing panel also accepts completed standalone
GeGI runs owned by Control. `gegi_saved_control.py` delegates those inputs to
`gegi_standalone_reconstruction.postprocess`, writes a separate derivative, and
opens it in the existing GeGI event viewer. Original signal/download links stay
bound to the original run. Standalone processing has no stop/resume checkpoint;
campaign processing retains its chunk-boundary stop/resume behavior. No original
run is adopted or changed by this adapter, and no new physics is launched.

GeGI browsing uses `gegi_result_reader.py` to index the sealed aggregate in bounded
memory. The summary provides counts and the full event index; event requests read
one exact event, and the existing imaging panel loads its saved image separately.
The in-memory byte ranges are bound to the original result hash and small seals.
Both original runs and saved reconstruction derivatives use this reader; native
event checkpoints alone do not include the aggregate's later reconstruction.
Keep raw downloads and all scientific bytes unchanged. The existing bulk result
route is retained for compatibility but is not used by the current viewer.

The Windows/macOS beginner instructions have one authority: `tools/site_guide.html`,
published as `guide.html` with its `#platform-choice` entry. Keep README short and link to that guide rather than adding
another complete installation recipe.

Display ownership is registered in `site_routes.py`: Results, Detectors,
Assemblies, Learn and Run locally. Results is a study directory, with distinct
study, case and view identities. `gegi_digital_display.py` writes the shared-readout
study and six historical topics; it never replaces the Results directory.
Its section map preserves old Results fragment links. The archived-library
25 × 250 ms replay and the four independent GeGI acquisitions remain separate.

`build_site.py` uses one saved-presentation pass for ordinary and targeted updates.
`site_canonical_views.py` relocates the ten reader views only after their original
generators have finished, and frames retained evidence through `site_chrome.py`.
The generated `canonical-views.json` preserves compressed exact source HTML,
source/output hashes and redirect identities. The next build restores those
exact source views in staging before regenerating them.
Do not edit either the redirects or the canonical HTML by hand. Original data
assets remain at their recorded paths; queries and fragments survive one-hop
compatibility redirects. Discovery metadata is finalized before the site seal.

Public delivery keeps browser-needed data separate from complete local science.
`geometry_web_delivery.py` preserves every byte of the old AK02/SAP22 event
bundle through gzip; its original manifest and unmodified scenes bind all20,000
events. `result_web_delivery.py` omits only the two ring response ZIP downloads;
the builder temporarily restores their exact local originals for generation,
then retains plots, scalar ledgers and independent waveform display files online.
`site_video_curation.py` keeps single-site and simultaneous two-site MP4s for each
of17models. `site_study_retirement.py` maintains three small compatibility entries
for the approved retired teaching studies. The builder applies these policies
on later publications; do not restore old payloads or edit `docs/` by hand.
The compact local cleanup receipt is `.local/publication-cleanup/receipt.json`.

Student downloads use the latest GitHub Release asset `END2END-Ge-Student.zip`,
built from the explicit `tools/student_runtime_manifest.json` by
`tools/build_student_runtime.py`. The release tag identifies its source commit;
`PACKAGE.json` binds each shipped file to its source and packaged bytes. Only the
guide has a recorded student/offline rendering: remove website navigation and
historical developer routes, and point saved-website links online. Runtime source,
models and lockfiles keep exact Git bytes. No developer tests, publication tools,
saved results or standalone demonstration entry points belong in this package.

Runtime delivery changes use an immutable `student-runtime-<commit>` release
created with the existing GitHub CLI. The builder writes the ZIP in one pass from the source list. The ZIP and delivery
receipt stay under `.local/student-runtime-p1/`. Creating or opening the package
does not install dependencies, start science or require private autonomy state.
A full developer clone retains website/source/history; its GitHub source ZIP
excludes `docs` through export-ignore. Never change OAuth scopes or credentials
automatically.

Build the runtime from its committed source with the existing Python environment:

```sh
python -B tools/build_student_runtime.py build .local/student-runtime-p1/END2END-Ge-Student.zip --ref COMMIT --receipt .local/student-runtime-p1/receipt.json
```

Replace `COMMIT` with the source commit and publish the ZIP as
`END2END-Ge-Student.zip` on `student-runtime-COMMIT_PREFIX`. Never publish a
`--worktree` candidate. Retain the current ZIP and compact delivery record.
Compatible calibration assets stay immutable and use their own versioned
release, outside the student ZIP.

New student result storage uses `nonzero_events.py` and the matching native
`nonzero_deposit_v1` descriptor. Normalized batch chunks and response truth/scalars
contain only nonzero-deposit primaries, keeping all original nonzero failures and
readout rejections; raw LH5 stays complete. `initial_summary` carries full photon
and zero counts, so sparse row counts never replace the original denominator.
Old unmarked inputs retain strict dense validation. `batch_execution.event_page`
paginates nonzero records for both formats without changing old data; the UI
checks original sparse IDs, global offsets and the full initial census.

Exact-count campaigns use `tools/batch_execution.py`, `transport/batch_source.py`
and the additive `simulation/batch_native_contract.jl`, `batch_native_response.jl`
and `batch_decay_stream.jl` bridge. The existing workflow CLI and Control delegate
to this shared versioned parent; geometry, native fields and independent calibration
are prepared once, with raw/response artifacts sealed per batch. Count and
recovery contracts remain in `BATCH_PREVIEW.md`. Legacy producers and saved
validators retain their original contracts; generated run-local state stays
under `.local/runs/`.

Student analysis guidance belongs to the existing `local_workflow.html/js`
panel: explain saved file purposes and selected batch/local/global/group joins,
while retaining every original artifact link. Raw LH5 column units and coordinate
transforms are recorded in the stream manifest; they differ from normalized
detector-local fields. Viewing is read-only and download requires an explicit
user action. Do not add a second exporter or mutate scientific records for labels.

Control's protected `result-options` read reports saved spectrum paths and the
presence of canonical feature/acquisition completion files for an owned run.
Presence is only a display hint; opening an advanced export still verifies its
existing inputs and identities. The desktop spectrum reads the verified saved
histogram through the existing artifact route, retaining raw bin counts and the
full initial census. A selected sealed batch is labelled separately from a full
run. No analysis export or simulation starts when results are opened.

Monoenergetic gamma options use the same portable source and scenario response
path for AK02/SAP22. `gamma_source_configuration` binds the effective energy and
existing named anchor separately from the frozen 662keV preset. New marked streams
and responses use the shared nonzero census descriptor; raw LH5 stays complete.
Unmarked historical inputs keep their fixed662keV/+5mm interpretation. A Python
option upgrade may admit only the exact recorded earlier build producer/source
map while independently checking unchanged compile inputs, recipe, runtime and
exporter binary. Do not rewrite the original exporter receipt or silently rebuild.

Control launch-failure evidence belongs to `tools/workflow_launch.py` and
`local_ui_workflow_jobs.py`, under `.local/local-control-v1/workflow-launches/`.
Recovery requires a sealed pre-Popen failure; old opaque failures remain blocked.
Keep the shared CLI reservation checks aligned with Control. Preserve original
intent, failure and recovery records when a later independently verified receipt
supersedes the restored stopped boundary. These are control records, not science
completion or calibration evidence.

Polled desktop run/recovery controls belong to `local_workflow.js`. Retain
controls by run/configuration and logical action;
keep the one Verify operation stable across its mutually exclusive labels.
Current visible input, surviving keyboard focus and pending requests must stay
consistent through status changes. Browser fixtures are UI evidence, not science.

Saved waveform features belong to `tools/psd_features.py` and its versioned
`psd_feature_profile.json`. After source writers
have stopped, the advanced saved-data command
`python tools/psd_features.py --run .local/runs/<saved-name>` exports one immutable
schema-2 nonzero-only JSON/CSV bundle to `.local/psd-features/<configurationSHA>/bundle`.
The shared `nonzero_events.py` descriptor preserves full initial/zero/nonzero totals
and denominator, while records retain original sparse IDs. Historical unmarked
schema-1 bundles keep their original strict dense interpretation.
An existing output is refused; retain failed derivatives and choose an explicit
fresh `--output` for a separately recorded analysis. Control's selected-event
Saved waveform features panel reads that checked bundle lazily; opening it
checks saved-data integrity and starts no simulation or export. Full-resolution
signed native charge is the feature input; bounded display traces are not. Canonical unavailable features
stay null with selection reasons, while provisional observations, all original
identities/deposits/endpoints, calibration and hashes remain visible. Spatial
clusters are threshold-dependent step-position proxies, not SS/MS truth.
The CSV keeps a full `record_json` field; Python readers must explicitly set
`csv.field_size_limit` to a bounded size sufficient for that saved file. Use the
JSON for full nested records and retain all values. Strict extractor-source
binding requires an explicit preserved new derivative after a source change;
never overwrite or silently rebaseline an older bundle.

Waveform acquisition is a separate additive stage in
`simulation/waveform_acquisition.jl` and `tools/waveform_acquisition.py`, using the
existing Readout state transition and `waveform_acquisition_profile.json`.
`python tools/waveform_acquisition.py --run .local/runs/<saved-name>` requires an
already checked PSD1 bundle and defaults to
`.local/waveform-acquisition/<configurationSHA>/bundle`; it refuses overwrite.
It preserves the old peak ADC, Erec, preamp display, full signed inputs and source
ineligibility. The existing Control acquisition panel verifies a saved bundle
and starts no Julia, calibration, simulation or export on GET. The separate
independent injection, bipolar waveform ADC, external trigger/reset prehistory,
finite record, causal bandwidth and noise assumptions are explicit engineering
settings, with no measured hardware or physical-resolution claim.

## Source ownership

| Area | Edit these sources |
|---|---|
| Configurable GeGI native response and matched center calibration | `tools/gegi_mixed_acquisition.py`, `gegi_streaming_acquisition.py`, `gegi_calibration_admission.py`, `gegi_native_center_calibration.py`, `gegi_merge_center_calibration.py`, `gegi_joint_calibration.py`; `simulation/gegi_response.jl`, `gegi_campaign_response.jl`, `gegi_pixel_calibration.jl`. Keep cache precision separate from drift arithmetic, preserve legacy requests and retain independent controls outside the template fit. |
| Separate synthetic waveform acquisition | `simulation/waveform_acquisition.jl`, `test_waveform_acquisition.jl`; `tools/waveform_acquisition.py`, profile and tests; existing Control read-only viewer sources. Original Readout and PSD1 inputs stay immutable. |
| Saved full-resolution waveform features | `tools/psd_features.py`, `psd_feature_profile.json`, `test_psd_features.py`; protected read-only Control integration in `local_ui.py`, `local_ui_workflow_jobs.py`, `local_workflow.html/js`. Canonical bundles stay under `.local/psd-features/`; no waveform ADC or classifier claim. |
| Home, hubs and navigation | `tools/site_restructure.py`, `site_routes.py`, `site_previews.py`; Results / Detectors / Run locally / Methods share fixed ownership, breadcrumbs and context-aware dataset views. Saved-result anchors `#teaching`, `#gamma`, `#tenk`, `#million` keep different studies distinct. |
| Search descriptions, canonical landing URLs and sitemap | `tools/site_discovery.py` selects indexable formal routes from `site_routes.py`; generated only by `build_site.py` |
| Detector overview/gallery/technical levels | `tools/site_detector_pages.py` |
| Readable GeGI saved-plot derivatives | `tools/saved_plot_repairs.py`; exact original channel/position CSVs produce two SVGs and their checked manifest. `build_site.py` integrates them; original images, coordinates, signed values and uncalibrated position rule remain unchanged. |
| Readable earlier native Li report | `tools/saved_archive_display.py`; one pinned original report keeps all56 SVGs, tables, scripts and settings verbatim. Its display-only lithium wrapper also preserves the strict producer summary and complete scientific body. Only layout, navigation and relative data links change; narrow screens scroll each full-width chart. `site_restructure.py` creates this Methods entry during the saved-site build. |
| Geometry export and validation | `tools/export_ssd_geometry.py`, `geometry_catalog.py`, `ssd_geometry_publication.py` |
| Browser geometry controls | `tools/ssd_geometry_viewer.html` |
| Saved energy-spectrum views | `tools/spectrum_display.py`, `spectrum_plot.py`, `spectrum_controls.js`; see [display semantics](SPECTRUM_DISPLAY.md) |
| Unified GeSignal event reader and old entry aliases | `tools/viewer_navigation.py`, `viewer_navigation.js`, `unified_event_viewer.html`, `unified_event_viewer.js`; see [reader ownership](VIEWER_NAVIGATION.md). Original signed viewers remain frozen. |
| Four-detector 10K hub, report context and saved ring results | `tools/ring_site.py` owns the four directly readable maintained charge/readout reports; frozen original reports stay unchanged. `ring_publication.py`, `ring_scene.cc`; `build_site.py --ring-results` copies completed, checked saved data. The shared spectrum and event readers remain the maintained display route. |
| Ring calculation and signed electronics | `transport/ring_cs137.py`, `simulation/ring_stream.jl`, `ring_response.jl`, `ring_polarity.jl`, `tools/ring_run.py`, `ring_production.py`, `km_ring_run.py`, `ring_model_contract.py`. Preserve the original source/configuration identities and retained campaign states. |
| SAP18 Control scenario | Additive tools/sap18_workflow.py, transport/sap18_source.py, simulation/sap18_stream.jl, sap18_polarity.jl and workflow_sap18_response.jl reuse the maintained transport/native/electronics functions and fresh ring run loop. Exact Cs137 nominal20/500 capability is registered after one sealed preselected500 acceptance. Original scenario model, signed −380 V contacts, 0.8 mm readout width and unresolved identity are retained; no historical producer or field cache is replaced. |
| Completed ring campaign verification | `tools/ring_saved_basis.py` has two closed read-only operations for the registered terminal campaigns. It retains original producer hashes and receipts across the exact portable-runtime line change; it cannot start, resume or rewrite science. Its fixed private basis stays local. |
| Windows/macOS setup and run guide | `tools/site_guide.html`; enter through `#platform-choice` |
| Contributions, software citation and rights scope | Root `CONTRIBUTING.md`, `CITATION.cff`, `THIRD_PARTY_NOTICES.md`; `.github/PULL_REQUEST_TEMPLATE.md` |
| Catalog inspection in Control | Existing scenario_workflow.catalog() projects models/catalog.json, site_detector_pages.TYPE_LABELS and the capability registry into all seventeen selectable models. local_workflow.js separates viewing from execution; local_ui.saved_model_preview() serves only a known catalog PNG after catalog equality, manifest byte/hash and safe-path checks. Source presets are projected from the single source registry; no general docs file server. Saved rotatable geometry opens the existing public viewer. |
| Shared source presets and anchors | `scenarios/source-presets.json` and `scenarios/placement-anchors.json` define the source and placement contracts. Control and the command line use the same adapters in `scenarios/detector-capabilities.json`. Keep the original source, threshold and geometry records with saved runs. |
| Angular source geometry and execution | `transport/source_pose.py`, `source_angle.py`, `cryostat_angle_export.cc`, `angle_exporter_setup.py` and `angle_exporter/CMakeLists.txt` add a versioned capsule-only transform. Zero retains the original route. `Run.cmd setup -BuildAngleSourceExporter` explicitly builds in the existing locked runtime. `source_angle.py` owns precise angular GPS formatting; `transport/test_gps_precision.cc` and its minimal `test_gps_precision/CMakeLists.txt` test actual Geant4 commands without events, building under `.local/m2a/`. Shared backend readiness feeds Control capability text and independent admission. One new +30°/500 SAP22/Cs137 full-chain example passed; the earlier raw-position failure stays immutable locally. This is not physical validation of every supported combination. |
| Loopback simulation application | `Control.cmd`, `tools/local_ui.ps1`, `local_ui.py`, `local_workflow.html`, `local_workflow.js`, `local_ui_workflow_jobs.py`, `scenario_workflow.py`, `workflow_settings.ps1`, `workflow_inspection.py`, `workflow_recovery.py`, `saved_waveforms.py`, `simulation/scenario_response.jl`, `transport/workflow.sh`; shared checked GUI/CLI configuration, original transport/SSD/readout backends. Retained `local_ui_jobs.py` and `local_ui_gamma_jobs.py` own saved legacy jobs. No public execution service. |
| Exact count, serial batch preview and execution | `tools/workflow_batches.py` owns the retained v2 preview; `tools/batch_execution.py`, `transport/batch_source.py` and additive `simulation/batch_*.jl` own v3 execution/global native seeding. Shared `scenario_workflow.py` CLI and protected `local_ui_workflow_jobs.py`/`local_ui.py` Control routes use the same count, sealed-stage recovery and lazy event-page contract; see [batch contract](BATCH_PREVIEW.md). Old v1 saved validators and fixed20 gamma remain unchanged. Historical WIP/restore receipts are retained, not current blockers. |
| Shared catalog-model calculations | `tools/catalog_workflow.py`, `transport/catalog_geometry.py`, `catalog_source.py`, `catalog_exporter_setup.py`, additive `cryostat_catalog_export.cc` and `catalog_exporter/CMakeLists.txt`; `simulation/catalog_native_model.jl`, `catalog_decay_stream.jl`, `catalog_native_response.jl`. One complete canonical descriptor and shared stage/lease/native/readout route serve the five additional models that fit the unchanged LBNL assembly. New plans have explicit `local_catalog_workflow_v1` authority and protected Check; the original five plans, sources, producers and saved validators retain their legacy contract. Six larger models expose their actual cryostat-size blockers; exact GeGI_3D uses its dedicated assembly. `Run.cmd setup -BuildCatalogSourceExporter` explicitly builds the additive source-bound target in the existing locked environment. |
| Scenario eligibility labels | `scenarios/detector-capabilities.json` remains science-bound and unchanged. `scenarios/catalog-presentation.json` is one reviewed LBNL display snapshot from actual common-route eligibility, binding the exact registry, nominal assembly and canonical model hashes. `site_detector_pages.py` validates that snapshot and the dedicated GeGI binding: current presentation separates ten LBNL choices, exact GeGI_3D in its own assembly and six larger-model blockers. No backend reads the presentation snapshot to admit computation. |
| Cryostat source-input inventory | `transport/cryostat-input-ledger.json`, `tools/check_cryostat_inputs.py`, `test_cryostat_inputs.py`; see [input verification contract](CRYOSTAT_INPUTS.md). Curated metadata and opt-in original-byte checks only; no new adapter or native/experimental acceptance. |
| Bounded monolithic native audit | `tools/native_cryostat_audit/`, `cryostat_native_audit.py`, `test_cryostat_native_audit.py`; see [native audit contract](NATIVE_CRYOSTAT_AUDIT.md). Independent structure/source-position diagnostics, no particle transport or adapter promotion. |
| Opt-in source-instance geometry preparation | `transport/scenario_prepare.py`, `scenarios/assets/`, `scenarios/m11a-*.json`, `transport/Prepare.cmd`, `prepare.sh`; see [preparation contract](SCENARIO_PREPARATION.md). This entry prepares geometry and macros only. |
| Finite synthetic gamma transport and raw event stream | `transport/scenario_transport.py`, `test_scenario_transport.py`, `Gamma.cmd`, `gamma.sh`; see [transport contract](SCENARIO_TRANSPORT.md). Separate from the strict Cs137 reader and later charge/readout coupling. |
| Electronics settings and configuration preflight | `tools/electronics_settings.ps1`, `electronics_execution.ps1`, `scenario_cli.ps1`; see [ELECTRONICS_SETTINGS.md](ELECTRONICS_SETTINGS.md) |
| Source-aware bounded gamma charge/calibration/readout | `tools/gamma_native_example.py`, `simulation/gamma_native_example.jl`; see [gamma example contract](GAMMA_NATIVE_EXAMPLE.md). Uses completed gamma truth, existing fields and independently injected calibration. |
| Saved gamma public examples | `tools/gamma_showcase.py` and `gamma_showcase.html` retain the original six responses. `gamma_complete_example.py` and `simulation/gamma_complete_example.jl` own the full40 saved-input completion; `gamma_complete_showcase.py` and `.html` publish its checked bundle. `gamma_publication.py` dispatches the two versions. Do not edit their frozen science/export sources during a presentation-only update. |
| Selected teaching signals | `tools/teaching_examples.py` and `teaching_examples.html` own `spectra/pipeline.html` and its compact JSON. Six exact positive groups from the completed four-case Cs137 10K publications; all original ledgers, source settings and old bare-gamma archives remain intact. Reuse `focused_plots.js`; no physics or analog replay. |
| Focused saved waveform presentation | `tools/focused_plots.js`, `saved_focus_waveforms.py`, `saved_focus_pages.py`, `pipeline_focus.html`; complete saved charge supplies exact original-bin current while sparse analog samples remain sparse. `saved_focus_pages.py` owns receipt-bound display upgrades of the two accepted readers, preserving numerical downloads and original producer/export pins. `simulation/saved_collection_edge.jl` and `saved_control_edge.jl` own explicitly labelled electronics-only display derivatives. Keep full original signed samples, peaks and calibration distinct. |
| Publication tooling | `Publish.cmd` builds from the saved snapshot and commits only website files under `docs/`. |
| Saved-run validation and inspection | `tools/native_run_validation.ps1`, `inspect_native_run.ps1`; see [INSPECT_RUNS.md](INSPECT_RUNS.md) |
| Bounded NEW native-charge group commits | `tools/native_group_checkpoints.py`, `simulation/native_groups.jl`; see [charge-only scope](NATIVE_GROUP_CHECKPOINTS.md). Host acceptance is separate. |
| Local file/result index | `tools/build_local_dashboard.py`, `local_paths.py`, `open_workspace.ps1` |

Shared-source admission uses one source registry and independent detector contracts.
Am241, Ba133 and Co60 are admitted through bounded positive source acceptance.
Co60 uses the original completed 500-primary trial after a read-only audit of
event475's near-zero signed charge and below-threshold readout. The event remains
rejected, ADC0/Erec null, with original deposits, endpoints and hashes preserved.
Every accepted `source_adapters` entry binds the source contract, SAP22/500/seed
26092631 acceptance, positive accepted-group count, zero native failures and
saturation, resolved configuration hash, COMPLETE hash and run reference.
Explicitly checked below-threshold rejections may pass source admission; all
other rejections, inconsistent census or provenance still fail. Keep thresholds,
calibration and original receipts unchanged. All three case geometries are
byte-identical; five-model compatibility is
software factorization, not fifteen actual science acceptances.


The added catalog route provides ten LBNL configurations; exact GeGI_3D uses its
dedicated cryostat, and six complete original models require a larger cryostat. Its five fixed
Cs137/500 public CLI Check/Run/Inspect cases retained all 2,500 original primaries:
2,485 zero-deposit primaries, nine accepted groups, three KL01 native failures
with null unknown charge/readout and three below-threshold readout rejections.
These fixed cases plus the already accepted source contracts are factorized
software support, not forty actual model/source science acceptances. The current
handoff records exact receipts, actual grids/whole-process RSS, focused review
corrections and publication state. Never rerun physics for this presentation update.

`tools/decay_validation.py` owns the active generic response validation;
`scenario_workflow.py` dispatches to its `response`. The unused
`decay_workflow.response` is retained because its old producer bytes are bound to
accepted evidence; defer cleanup to a future unbound maintenance change. The
Am241 acceptance retained its original native success and failed outer CLI record;
the explicit saved-data completion added no science and preserved FAILED-run.json
and the failure basis. This acceptance repair is not a general GUI finalization
route. Source/world/placement contracts, counts, runtime/producer/model hashes,
raw LH5/ledger IDs, signed native quantities, independent calibration and failure
records remain authoritative. Curated downloads use the existing verified owned-
run artifact route with exact original bytes; HTML viewing retains its derived
navigation. I-001's original INITIAL and closed targeted correction remain retained.
The promoted-source browser selections are historical completed evidence;
current delivery status is recorded in PROGRESS.md. Own-PC reproduction uses documented runtimes and
pinned upstream inputs; fresh-machine acceptance remains deferred.

Generic-isotope histogram semantics belong to `tools/histogram_normalization.py`
and the shared `simulation/native_response.jl` exporter. New Am241/Ba133/Co60
JSON uses histogram schema2 and normalization descriptor1; CSV uses
`per_emitted_diagnostic_window_photon`. The descriptor pins the selected source,
closed diagnostic windows and their summed photon count. This is a diagnostic
denominator, not branching intensity, activity or efficiency. Active single-run,
catalog and batch validation check JSON/CSV semantics and named counts against
original source-event truth. Preserve the legacy Cs137/gamma export shape.
Unversioned generic aliases require the exact known historical producer identity;
inspection interprets them without rewriting saved bytes. Unknown versions fail
closed.

The registry's `dataset_lifetime_evidence` annotations describe half-lives. For
example, Np237's 59.54 keV level in the Am241 record has half-life 67.2 ns,
corresponding to mean lifetime about 96.94911 ns. The runtime daughter cap uses the
installed ground-secondary PDG mean lifetime and does not consume this static
annotation. Preserve the already bound registry bytes; clarify this terminology
only in a future versioned metadata change. A 20-primary run is a smoke check that
may produce only zeros; 500 primaries are a bounded example, not convergence or
physical validation.

Never hand-edit generated `docs/` files. Do not alter frozen model files,
scientific results, input identities or calibration to alter a displayed outcome.
The content-addressed geometry assets preserve old published versions.

## Normal publication

Use `Publish.cmd` on main with the existing project origin. Use `Publish.cmd --build-only` for a local build. For a navigation update,
the underlying command is `python tools/build_site.py --restructure`: it starts
from the saved `docs/` snapshot rather than rerunning simulations. New saved
geometry exports use the explicit `--ssd-geometry` publication mode. Normal
publication does not silently rebuild private scientific workspaces.

For an interrupted completed generation, `python tools/build_site.py
--finish-staged` uses the existing `.local/site-build` stage and normal atomic
replacement without regenerating pages or repeating scientific work. Retain
the original failed stage, source pins and log.

The complete four-detector snapshot must fit GitHub Pages' 1 GB site limit;
the previous 800 MiB project budget preceded the two ring campaigns. Keep the
95 MiB per-file margin. Ring event chunks use deterministic lossless gzip;
complete response archives retain every original ledger member and exact value.
Local full bundles and raw scientific outputs remain permanent and are not
constrained by this website budget. Use the installed project Python/ParaView
Python for generation. Publication state records what actually completed;
Git push alone does not establish deployment.

## Search discovery

The display name is **GeSignal — HPGe Radiation-to-Readout Simulation**. The
repository slug and Pages address remain `END2END_Ge_Simulation`. GitHub Topics:
`hpge`, `germanium-detector`, `geant4`, `detector-simulation`,
`radiation-detectors`, `nuclear-physics`, `particle-detector`,
`solid-state-detectors`, `ssd-jl`, `remage`.

Normal saved-only publication generates descriptions and self-canonical URLs
for maintained landing pages, plus
[sitemap.xml](https://kunming-cn.github.io/END2END_Ge_Simulation/sitemap.xml).
The map selects current entry pages; archived reports and hash-bound scientific
bundles stay byte-exact and remain reachable through their existing links.
No generated dates or search-ranking claims are added.

For Google Search Console, add a **URL-prefix** property with the exact
`https://kunming-cn.github.io/END2END_Ge_Simulation/` address. Use the owner's
Google account and an offered HTML-tag or HTML-file ownership method. Keep the
actual verification value in a maintained publication source, never hand-edit
`docs/`; retain it after verification. Then submit `sitemap.xml`, inspect the
homepage URL and request indexing. Record the actual result rather than treating
publication as submission. A project-subdirectory `robots.txt` cannot control
the host's crawling policy; this project does not manage the account-root site.
[Google's ownership instructions](https://support.google.com/webmasters/answer/9008080?hl=en)
and [crawl-request guidance](https://developers.google.com/search/docs/crawling-indexing/ask-google-to-recrawl)
explain verification and submission; a request does not guarantee indexing.

## Contributions and default-branch policy

External contributors use [fork, branch and PR](../CONTRIBUTING.md); no
collaborator permission is needed. Keep the small PR
template in `.github/`. [CITATION.cff](../CITATION.cff) identifies this software,
not ownership or experimental validation of its upstream tools and inputs.
[THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md) records the rights boundary.
The owner selected MIT on 2026-10-03. The root `LICENSE` covers original project
software and maintained-source documentation; model/data/upstream rights remain
separate. The publisher copies its exact bytes to the site root, admits only that
extensionless path.

The owner has authorized automatic merging of completed project changes,
including the administrator merge exception. Do not change branch-protection
settings, force-push or delete `main`. GitHub service settings remain separate
from the local clone.
The private automation state and lock apply only to automated owner rounds;
a normal clone, CLI example or manual contribution needs neither.
[GitHub's branch-protection documentation](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)
explains the administrator exception.

## Retention and changes

Use [LOCAL_WORKSPACE.md](LOCAL_WORKSPACE.md) and [DATA_RETENTION.md](DATA_RETENTION.md).
Keep original source workspaces, production archives, checkpoints, unique failures
and exact configurations at stable paths. Collapse historical evidence in the
index; do not move it merely to produce cleaner folder names. The local index
itself is regenerable. A same-disk copy is not an independent backup.

Make one scoped change, update `PROGRESS.md` and commit without force-pushing.
Record known limitations instead of either hiding
them or turning unrelated physics research into a gate for interface improvements.
