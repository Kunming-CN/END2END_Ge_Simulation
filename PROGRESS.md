# GeSignal handoff

## December 1 blind-position and matched-source milestone

Development continues on `codex/gegi-native-validation-dec01` from published main
`e62d104` (PR #7, source `c73eaaf`), using GPT-6.1 Sol Ultra implementation
agents. The saved-candidate and first native-prefix source is `44a2303`.
The current owner is
`gegi-blind-source-dec01-root`; its exclusive record reuses the verified empty
residual lock directory. The owner's `gegi` heartbeat is active every 20 minutes
in this chat and must reuse current workers. Original five-second data and the
preceding published milestone remain intact; no production acquisition restarted.

Six directly supported cells now have a 5x5x11 native waveform lattice: 1,584
new training injections plus 66 reused centers, with eight separate development
positions. All 34 electrode ADCs enter a blind fit of position, energy and onset.
The original 3x3x3 interpolation failed the nominal-noise waveform check on all
28 controls. Same-data diagnostics verified the ADC timing/noise contract and
identified interpolation error. The retained successive grids and final tensor
cubic model yield 16 fitted and 12 model-incompatible controls; no input or
failure was discarded. The final direct bank SHA256 is
`fa81d5226f0a14592bdc85733a64c97fa42322dd946fa6da4481237683b86ff9`.

After freezing the algorithm and bank, eight new off-grid positions produced all
28 requested ADC observations: 10 fitted, three ambiguous and 15 incompatible.
All 40 site observations, including incompatible best fits, have 3D RMS error
0.299382834 mm; single/ordinary/shared-X/shared-Y classes are respectively
0.078842888/0.076944097/0.472458498/0.454511363 mm. These repeated phase/noise
controls represent eight independent physical positions. Critically, the
nominal local 95% covariance regions contain 0/10 joint-position errors and
0/13 site errors. Noise-compatible waveforms therefore do not establish
calibrated position uncertainty: interpolation bias remains. The eight-position
native check took 48.898 s, peak native RSS 3,448,193,024 B; its frozen fit took
59.468 s, peak RSS 1,557,282,816 B. One unnecessary manual interruption before
any completed group was preserved and the same plan resumed; no OOM occurred.
All evidence is bound by `blind-position-dec01/COMPLETE.json` beneath the current
reconstruction evidence root. The long uninstrumented export interval is not
reported as measured computation time.

Canonical-source mode now uses the transport enclosure/world domain and the
same incident Al/air unscattered transmission in numerator and normalizer.
Initialized Geant4 11.3.2 coefficients used zero primaries. Twelve retained ideal
points reproduce exactly. Same-ID Cs fitting approaches the air-world boundary
within 0.005261 mm; cobalt's legal optimum remains at the 20 mm tested lower
radius. Neither identifies source distance. A separately declared per-site
5 keV measured-energy selection integrates the existing Gaussian observations
in the same normalizer and retains the cobalt IDs. Old grids, out-of-domain
points, independent integration checks and original results remain available
under `passive-source-dec01/`.

Optional position propagation preserves the two vertices' 6x6 marginal,
discrete modes and unknown mass, while retaining the full 9x9 input and keeping
measured energies fixed. The delta-rule limit reproduces 72 saved response
values exactly; missing covariance stays unknown. Actual compatible development
observation 16 passes 12 correlated position nodes and 26 verified escape curves
through three predeclared legal source points in 241.631 s. This demonstrates
conditional response sensitivity, not calibrated intervals or same-photon source
recovery. Evidence is `position-uncertainty-dec01/actual-obs16.json`.

Root's integrated 43 targeted software checks pass. These research CLI changes
do not change the explicit student runtime, guide or generated Pages files.
The frozen fitter now accepts original trigger 4 of the retained corrected
100-parent normal acquisition. Its two measured cells reuse 22 centers and add
528 qualified native samples (95.024 s); no transport was rerun. Its initial
interpolated fit remains incompatible at 1.36149 nominal-noise RMS. The original
signed ADCs, calibration identities, unavailable histories and fit remain bound
under `saved-blind-fit-dec01/COMPLETE.json`.

A direct-native local correction now runs on both development observation 16
and the actual trigger 4. Each prefix uses 16 qualified native queries and one
residual-checked step. Observation 16 improves from 1.22399 to 0.955488 noise
RMS; subsequent truth-only scoring gives 0.03403 to 0.01504 mm site RMS.
Trigger 4 improves from 1.910014 to 0.987529 noise RMS (chi-square 3597.078 to
961.561). Their measured totals are 46.872/46.997 s and peak native RSS
3,551,801,344/3,456,720,896 B. Evidence is in
`blind-position-dec01/native-forward-obs16/` and
`saved-blind-fit-dec01/native-forward-trigger4/`. These are actual waveform
improvements, not optimizer convergence or calibrated interval coverage.

Repeated direct-native correction of both saved ADCs is now complete. One worker
used 88 qualified new queries and exactly reused four of the 32 bound old nodes
in 54.361 s, peak native RSS 3,451,908,096 B. Observation 16 reaches 0.955478
noise RMS (p=0.8380), then stops with no further decrease. Actual trigger 4
reaches 0.987499 RMS (p=0.33047), meeting the predeclared cost/step tolerances;
its scaled gradient 0.2380 does not meet the gradient tolerance. Original status,
current response compatibility and optimization status remain separate.
The final trigger-4 Jacobian changes 1.0571% between 0.02/0.01 mm differences;
conditional standard deviations change at most 1.0365%, while the scaled
gradient changes to 3.2265. This is not derivative stationarity or calibrated
uncertainty. The covariance is from the final direct Jacobian, not the old
interpolated fit. Evidence is `native-local-fit-dec01/COMPLETE.json` and
`native-local-fit-dec01/native-local-fits.json.gz`; all native processes exited.
The actual downstream geometry interface retains trigger 4's original identity,
observation 16's control identity, both photon orders, 12 position nodes per
order, total mass one and zero unknown mass. Reconstructed covariance differs
by less than 2.15e-17 mm2; original/current/optimizer states and ADC hashes are
preserved. This remains unqualified position uncertainty. Root's 14 saved-input
checks and 20 local-fit/geometry-interface checks pass; the student runtime and
Pages remain unchanged.

The same method now completes all 28 retained validation ADCs and all 33 initial
modes (16 single-site and 17 two-site). All 1,323 native queries qualify, with
IDs 0..1322 intact, in 158.092 s; peak native/Python RSS is
3,446,005,760/318,705,664 B. The native worker has exited. Aggregated status is
26 fitted and two ambiguous (IDs 18 and 26), including all 15 originally
incompatible observations. Of the 33 individual modes, 17 meet numerical
stopping tolerances, nine stop without a decrease and seven reach the declared
three-step setting; one incompatible mode remains recorded. No initial mode,
ADC or stopped-optimizer state was discarded. The canonical fit SHA256 is
`43078c8dbd07974b1a089ad0ae00b0b735b8f3ba1d2de208fcf27fc69e3411db`.

Only after sealing every fit did the unchanged scoring functions read truth.
The same 40 site observations improve from 0.299383 to 0.180683 mm 3D RMS;
single/ordinary/shared-X/shared-Y classes are 0.013043/0.012591/0.340748/
0.215928 mm. Nominal joint-position containment is 22/26, versus the retained
0/10 baseline; site containment is 28/36 versus 0/13. Eligibility denominators
differ. These reuse the same eight physical positions after diagnosing their
interpolation error, not a fresh independent holdout or calibrated 95% coverage.
Evidence is `native-validation-dec01/` and
`blind-position-dec01/frozen-validation/direct-native-fits-score.json`.
Root's 14 targeted solver/mode/score checks pass. The student runtime and Pages
remain unchanged.

Next, `saved_blind_fit` prepares the actual trigger-4 same-event photon/site
handoff from the completed normal acquisition and sealed native fit, using truth
only for subsequent scoring. Reuse the existing same-event control method to
separate interaction-position and energy contributions before a source profile.
Shared-strip uncertainty remains a measured limitation; universal event recovery
is not a prerequisite to this usable path. No new acquisition or training grid
has been launched. The 90.09-second / 20-million-parent production case remains
after the owner's launch decision.

## December 1 integrated GeGI reconstruction milestone

Manual continuation is on `codex/gegi-reconstruction-dec01`, based on main
`a9f9606`. The prior supervisor was not loaded, both project automations were
paused, and no Windows/WSL science worker was running before ownership was
recorded in the existing reconstruction lock. Three implementation agents use
the owner's requested GPT-6 Astra Ultra. The completed five-second acquisition
and its original producer/data remain the baseline; no production acquisition
has restarted.

Exact 661.657 keV Cs support reuses all 11,000 native samples retained from the
November 21 failed final count assertion: 8,000/2,000 Livermore fit/holdout and
800/200 free-Klein–Nishina controls. Kernel SHA256 is
`69d6e3a84f8d5edc0c5795a18f80a6bc93893ca793c57413ab1335f691d79ea5`.
Nine saved-data checks pass; 68/90/95% holdout coverage is 67.05/90.45/95.45%
(worst angular-bin 68% coverage 55.13%). Original failure and sample identities
are preserved. Six declared source trials now have matching exact-line
normalization; all 48 seed/power masses agree with the continuous interface.
Of six retained Cs IDs, two are scoreable and four remain unknown. Actual
acceptance exposed a better radial-profile point being ignored by final
selection; the solver now retains/refines the best evaluated point. Reusing
the original profiles improves the Cs score by 5.46754, while preserving the
stopped-optimizer status and unidentified-distance interpretation.

Generic empirical preparation now accepts ordinary and shared-strip identities,
retains unavailable position covariance, and builds missing ordered escape
responses. Original sealed-21 response arrays and score values are unchanged;
35 reported nearest-grid angles differ by about 5.3e-14 degree across the
recorded environments. New shared IDs 11/13 pass prepare/score in 57.111 s,
202,973,184 B peak RSS, with four verified response curves and no uncovered
escape states. Their continuous physical-response fit passes exact grid-score
parity and evaluates 1,338 fresh points in 36.595 s. The best radius is the
20 mm lower search boundary; this is not an identified source distance.

Shared fits now have a per-candidate SQLite checkpoint. Actual selected-ID
roundtrip preserves complete rows and serialized bytes. All 4,410 candidates
are processed: 3,832 scored, one unconverged, 102 missing templates, 473
unqualified energies and two masked histories. The full phase took 392.056 s
and 599,703,552 B peak RSS. Evidence is under
`.local/gegi-reconstruction-v1/shared-coverage-dec01/`.
The old `candidate-imaging-shared-acceptance.json.gz` contains only two shared
fits and omits 4,408, despite its completed ordinary 2x2 baseline. Control map
labels now distinguish these coverage counts. The new saved
`candidate-imaging-all-topologies-dec01.json.gz` attaches all shared fits while
preserving the original 3,822-candidate baseline maps, fits, weights and IDs
exactly. Its 8,232 distinct IDs retain 6,625.5 projected and 1,606.5 unresolved
nominal weight; unavailable mass is not dropped.

The cobalt common-position prototype mixes the two raw per-event line responses
with explicitly configured equal emitted-photon weights and divides by the
same mixture of topology normalizers. Actual shared IDs 11/13 pass exact grid
parity and a 55.351 s continuous/profile fit. The best radius remains the 20 mm
lower boundary. This is a single-photon candidate model, not a full cobalt
cascade/overlap or ADC-selection model; passive attenuation and position
uncertainty remain next work. Independent single-line results are retained.

Normal acquisition/Control now exposes drift support and corrected boundary /
64-bit drift, with matching native-calibration identity and saved resume settings.
Original drift remains the default while the new matching bank is established.
The actual four-cell bank uses 44 training and eight independent depth-control
injections, all 52 qualified, under
`.local/gegi-reconstruction-v1/normal-entry-integration/corrected-center-with-holdouts`.
Known cell/energy/onset, noiseless all-channel depth RMS is 0.00410188903 mm,
maximum 0.00582327100 mm; this interpolation check is not experimental resolution.
Native collection took 72.59505 s with 3,883,048,960 B peak RSS. The owner freed
memory and explicitly directed execution. No environment was installed or altered.
A normal 100-parent startup run (seed 20261201, corrected native, 1,000 ns support)
also completed: 92 zero and eight nonzero parents; eight native groups partition
into four complete, one unavailable and three after the acquisition. Four readout
rises retain one candidate, with exact signed-ADC verification. Its original
unavailable group remains recorded. The remaining 212 supported cells completed
2,332/2,332 qualified injections in 316.7293 s, native peak 3,534,807,040 B.
Their exact merge with the four-cell bank has 216 centers and 2,376 training
injections; the older bank's other 40 requested-but-missing cells remain outside
this extension. `.local/gegi-corrected-center-calibration.npz` is 303,778,905 B,
SHA256 `fbf12f58c45f7937735e9abd88a75863b33f0daeb6e015b46f12788fd7c065f0`.
Template bytes are preserved and its manifest contains no absolute private path.
The normal 100-parent run's sole retained candidate, original trigger 4, then
passes shared-strip reconstruction with this bank in 8.026 s: cells (15,29)
and (15,30), one allowed order, projected weight one and unresolved weight zero.
Its ordinary 2x2 population is correctly empty. Compact exact-input receipts are
in `.local/gegi-reconstruction-v1/normal-entry-integration/`.
Targeted request,
streaming, identity, storage and calibration software tests pass; root's 12
imaging, 16 Control and frontend DOM checks pass. Real desktop Chrome opens the
new controls, reports all 11 required prerequisites ready and displays the
original five-second candidate waveforms. The complete shared map opens on the
actual desktop with 4,410/4,410 analyzed, 3,734 projected and 676 unresolved.
Two saved-merge regressions preserve every original 2x2 value and reject changed
input identity or overlapping IDs. All seven student package checks pass in the
locked WSL environment, with the extracted Windows HTTP check also passing;
default Windows network restriction and absent optional host SciPy were reported
separately. The guide is generated with 42 publication tests and build
`a15025d497daeff5e7ea76f7402ba2806c6dc8ac3fa8702b14fb133c8e1fbe2f`.
Distribution uses the software-only student release and the separate
`gegi-corrected-center-calibration-v1` asset; exact public-asset and live-site
receipts belong under `.local/gegi-reconstruction-v1/` and the maintained
`.local/student-runtime-p1/delivery.json`.

The owner's additional one-time GPT-6 Astra Ultra planning analysis is reflected
in `tools/NEXT_DEVELOPMENT_PLAN.md`. Next: independent off-grid ADC-to-position
closure in a directly supported region, joint uncertainty propagation, matching
cryostat/selection response and source-range identifiability. The corrected bank
does not replace the original five-second calibration. No recurring review or
large production acquisition was introduced.

## November 24 complete student prerequisites and installation route

The maintained setup guide now exposes both platform routes and a complete
language/tool/package inventory before installation. It distinguishes Windows
Control Python/NumPy from locked WSL or Mac transport Python; lists Julia,
C++/CMake/Ninja, shells, browser requirements, exact main package versions and
Geant4 datasets; and links the complete manifest/lock dependency lists. README
and the student ZIP include an offline `START_HERE.html` entry. Missing Windows
Python now points to that entry. No environment was installed or changed here.

New simulation automatically checks installed versions, imports, Julia package
and artifact metadata, locked transport records, model inputs and exporter
receipts. Recheck is explicit; ordinary polling does not rerun probes. Required
and optional dependencies remain distinct, and ready details collapse. A fixed
local guide route works independently of catalog/NumPy availability.

Forty targeted backend/protocol tests, the full frontend DOM suite, the guide
regression and 42 publication-tool tests pass. The real owner setup probe took
9.77 seconds and found all 11 required items ready; host SciPy/PyYAML are optional
and absent. Actual desktop Chrome showed the automatic result, expandable exact
versions, the setup link and preserved classroom run. No new simulation was run.
Default-sandbox hard-link test failures and the successful approved rerun remain
under `.local/student-ui-v1/`, together with HTTP and browser acceptance evidence.
All seven extracted-package checks pass. Actual browser acceptance also exposed
a transient Start-button block: the Windows process snapshot grew between its
size query and read, producing 3 unknown identities in 200 native probes. The
reader now allocates growth headroom and resizes once for that exact status;
real failures remain unknown. Eleven identity/regression tests pass, and 200
post-fix samples had zero unknown identities or false busy states. The final
Control server was reopened in desktop Chrome with all required prerequisites
ready and Start enabled. All 37 HTTP protocol tests pass. The generated site
and standalone checker pass for build
`1c16a2b12c9e4de1ab104cc6e1bbc962013ab27fd4676f8a1848b6096bd6976b`.
Runtime `6691bd7e142ce57c6376f76118afeaf402e9e28e` is published as the
[latest student release](https://github.com/Kunming-CN/END2END_Ge_Simulation/releases/tag/student-runtime-6691bd7e142c).
The actual public ZIP has 1,445,460 bytes and SHA256
`adcb8877b25741364201c8598ac890e2172fb5e3042cdb7868e2438368cb3289`;
its packaged commit, root onboarding entries and complete language/package
guide match the verified build. The maintained public setup entry remains
<https://kunming-cn.github.io/END2END_Ge_Simulation/guide.html>.
Publication follows the existing owner-maintenance exception documented in
tools/MAINTENANCE.md; branch protection and account permissions are unchanged.

## November 24 My runs recycle bin

Ordinary detector runs and GeGI acquisitions now have Delete run, Restore and
Empty recycle bin. Deletion moves the selected run and its dispatch records into
`.local/run-trash/`; restoration preserves original file bytes and refuses name
collisions. Active/unknown workers and recorded dependent analyses are identified
before moving data. Explicit selected trash IDs and confirmation govern permanent
removal. Windows read-only directory handling is confined to the selected trash
tree; partial purges retain their metadata, disable restoration and allow retry.

Thirteen targeted trash/HTTP tests and 30 existing workflow-controller tests pass.
An isolated real Control server verified ordinary/candidate move and exact-byte
restore, rejected a wrong empty confirmation, and emptied a disposable candidate
after the Windows directory fix. Original scientific runs were not used as test
deletion targets. The classroom 100-decay SAP22 run remains completed with all
3 accepted signals. Evidence and the initial read-only-directory failure are in
`.local/student-ui-v1/`. Desktop Chrome loaded the test page, but Computer Use
then stopped because it could not reliably identify the current Windows browser
URL; a complete browser interaction acceptance is not claimed for this change.
The full frontend DOM suite and all seven final package tests pass. The initial
package check ran during the last frontend edit and detected changed package
identity; its log is retained and the stable-source rerun passes. The owner's
idle Control was refreshed on port 5435; its real API exposes the new capabilities,
retains the completed classroom run, and has an empty recycle bin. Runtime
`c6c5d4b242ac92215498684d4574259cc6cba634` is pushed to PR #4 and published as
the [latest student release](https://github.com/Kunming-CN/END2END_Ge_Simulation/releases/tag/student-runtime-c6c5d4b242ac).
Public bytes, packaged source commit and the included trash module were verified:
1,432,273 bytes, SHA256
`abc033ca08cd5c36190d0dcab1a01c74f29336d03f8b4184f229bd709dbaa16d`.
Main still awaits its required external review. No Pages sources changed here.

## November 24 Start simulation repair and classroom acceptance

Start simulation was disabled because an October completed job's saved Windows
PID had been reused by a protected system service. Opening that process failed,
leaving its identity unknown and incorrectly blocking new work. The Windows
identity reader now obtains the exact creation time from the native process
snapshot when a process handle is unavailable. Actual creation-time comparison
clears this stale identity; genuinely unknown identities remain blocking.
Nine targeted tests pass, including actual Windows process identity and the
shared GUI/CLI exclusion behavior. Existing job/scientific records are retained.

Fresh student packages show compatible setup-pending detectors and a Check setup
entry instead of an empty selector and unexplained disabled Start. Seven package
tests pass in the existing WSL/Pixi environment, including a real extracted ZIP
and local HTTP check/start protocol. This is not a new-machine installation test.

Root started `class-sap22-100-20261124` through the actual desktop Chrome UI:
SAP22, Cs-137, 100 initial decays, +30 degrees, seed 26092631, one Julia thread.
It completed from 11:47:25 to 11:50:49 local time: 97 zero-deposit primaries,
3 nonzero primaries, 3 accepted pulse groups, no native/readout failures or
saturation. Saved original IDs are 24, 52 and 54. Read-only batch inspection
verifies completion; Overview, event navigation, all four waveform stages and
Data files were opened in the actual UI. Results remain under
`.local/runs/class-sap22-100-20261124/`; compact evidence is in
`.local/student-ui-v1/`. The launch-status banner now follows its own run through
completion without overwriting other errors; the full DOM contract suite passes.
Final desktop reload shows an enabled Start, and reopening the saved run displays
its real waveforms. Repeated Control.cmd -NoBrowser reuses PID 31156 with no busy
job. Runtime `d9ea403c95122bd584759f28bb9c21a720bcb4ec` is pushed to PR #4 and
published as the [latest student release](https://github.com/Kunming-CN/END2END_Ge_Simulation/releases/tag/student-runtime-d9ea403c9512).
The public latest-download ZIP and packaged source commit match the build:
1,425,496 bytes, SHA256
`538055daf4e1d03fa8ede034a4e4cf58e2b8d9f6b38680db288425cbdce32c37`.
Main still requires external approval; no new Pages deployment is claimed.
The classroom waveform page remains open. No additional simulation or
reconstruction work is required for this student-startup milestone.

## November 24 Control reopening repair

The owner's second Control.cmd launch was blocked by the still-running hidden
desktop-acceptance server (PID 10884, loopback port 2744). Root verified its
original command and start time, then stopped that owned UI server only.
The previous launcher reported an occupied server lease without reopening its
page. The repaired shared Python entry reuses a responding local Control session
on repeated launches while retaining the single-server lease. Seven targeted
tests pass. Actual Windows Control.cmd startup opened the page; the second
Control.cmd invocation and -NoBrowser invocation both exited successfully and
reused the same PID 8212/port 4153, with one listener. The initial fixture run's
WinError 10013 is retained; the same tests passed through normal elevated tool
approval. Evidence is in `.local/student-ui-v1/`; scientific workers and locks
are unchanged. Runtime `20f4fee81998f05b9aed121e0ef456f2c0daaa85` is pushed to
PR #4 and published as the [preceding Control release](https://github.com/Kunming-CN/END2END_Ge_Simulation/releases/tag/student-runtime-20f4fee81998).
Public bytes and package commit were verified: 1,424,281 bytes, SHA256
`cdd064fd4d85af9303780e83755f7c189dab00d86237cd58105b2b3c777c160c`.
The local Control page is open; repeated launch reuses its session. Main remains
awaiting its required external approval.

## November 24 student interface simplification

Control now has New simulation, My runs and Help. Ordinary detector setup and
GeGI two-source acquisition have separate entry panels. The ordinary form
filters compatible detectors, suggests an editable unused name, groups advanced
settings and checks the selected configuration when Start simulation is clicked.
Saved runs have compact history rows, separate detail views and Copy as new run
with the complete recorded source/seed/electronics configuration.
Ordinary results have Overview, Events & waveforms and Data files, with retained
run counts/spectra, global original-ID search across batches, event navigation,
signal-stage selection and grouped original artifacts. Saved GeGI acquisition,
reconstruction and historical research tools retain their dedicated views.

Root opened the actual local Control server in the owner's desktop Chrome and
used existing AK01 and GeGI saved data. This is a UI acceptance, with no new
simulation or scientific-data migration. Relevant DOM contracts, six package
tests, 42 site tests and generated-site integrity checks passed. The 33 protocol
tests initially exposed two outdated catalog assertions; those assertions were
corrected for the existing GeGI connector and both targeted cases passed.
Evidence and preserved initial failures are in `.local/student-ui-v1/`.
The maintained guide and generated Pages guide follow the revised workflow.
Runtime commit `60bd997d1328f79ab28c96d4732da85f5254ba15` is pushed to PR #4.
The [new student release](https://github.com/Kunming-CN/END2END_Ge_Simulation/releases/tag/student-runtime-60bd997d1328)
was published and is included in the newer Control repair above. Its public ZIP
and packaged commit were verified:
1,423,583 bytes, SHA256
`15e3723cdaa32d7157161563d43ceb65f40970ffe01986ef33171c46395375bf`.
The protected main branch still requires an external approval; Pages deployment
awaits that merge. No live Pages update is claimed. The local desktop Control
tab remains open. Reconstruction ownership below is unchanged.

## November 24 macOS student repair

Sunil Chhetri reported a successful SAP22 run after locally repairing two
geometry handoff failures. The repair-script attachments were unavailable.
The current source confirmed both omissions in the nominal Cs-137 path.
Shared batch preparation now includes the saved `geometry_checks` report that
the Julia batch reader requires. Portable preparation records its actual
`native_geometry_wall_s`; legacy missing-field metadata uses its paired
completion receipt. Known preceding exporter builds retain exact compiled
source/runtime/evidence checks while the updated Python execution is pinned.

Targeted portable-source regression passes all 52 tests under the existing
WSL/Pixi environment. Student package acceptance passes six tests, and the
existing Julia 1.13 batch contracts pass all 84 assertions on Windows.
The eight existing batch-source tests pass; all three added shared-preparation
tests pass after correcting tuple/list serialization in the test assertions.
The original ParaView Python test attempt lacked PyYAML and POSIX/hard-link
support; the environment limitation is recorded and the fixture failure retained.
No new Mac full-chain run was performed. Use the repaired release for a new run;
this delivery does not migrate earlier failed scientific directories.
Publication and validation records are in `.local/macos-geometry-handoff/`
and `.local/macos-port/sunil-bugfix-*.log`. The repaired
[student release](https://github.com/Kunming-CN/END2END_Ge_Simulation/releases/tag/student-runtime-4bf93e41ee43)
was published with exact public bytes and packaged commit verified; the student
interface release above supersedes it and includes the same repair.
Its 1,415,954-byte ZIP has SHA256
`4654abb9c638a775f71789efab93659a76128f31e42ecae4ae0c8bdbd0d53da5`.
[PR #4](https://github.com/Kunming-CN/END2END_Ge_Simulation/pull/4) awaits the
protected main branch's required approval; automatic merging is disabled.
This student support task leaves
the reconstruction ownership and next development steps below in place.

## Current state and continuation

Continue the owner's signal -> interaction -> source-position objective in
[the six-stage plan](tools/NEXT_DEVELOPMENT_PLAN.md). The current-thread `gegi`
heartbeat remains active every 30 minutes. No resets, model substitution, extra
review agents, new frontend or automatic 90.09 s / 20-million-parent acquisition.
Reuse the completed five-second acquisition and retained independent controls.

The November 21 roadmap is now reconciled in the existing development plan:
finish normal-entry native/calibration integration, shared-candidate coverage and
generic empirical preparation; pursue measured lossless performance work in
parallel, then full-3D position uncertainty and matched Cs/Co source inference.
This documentation update adds no runtime acceptance or production launch and
does not transfer ownership of the active reconstruction workers.

The owner has refined the immediate priority: finish usable reconstruction paths,
repair actual numerical/algorithm defects and recover missed usable candidates.
A minority of noisy or incompatible events may remain unresolved; explaining
every difficult event is not a delivery prerequisite. Reuse accepted evidence;
do not repeat broad validation or expand statistical sweeps before integration.
All three original development agents resumed successfully without a reset or
model substitution. Earlier quota errors are historical, not a current blocker.
The conditioned-crossing repair is complete. Candidate work connects existing
shared-strip fits to CLI/Control; position work connects the sealed empirical
response to measured inputs. Current calculations and all originals are retained.

Thread `01a1fd1a-3e72-7eb2-b7bf-c8c2d59236fd` owns this development. Check actual
processes, `.local/autonomy/state.json` and any lock before starting work. The
original Python 32616 / Julia 28244, continuous-fit Python 14884 and stopped-probe
Julia 456 have finished. Their old session IDs are history, not launch authority.
The interface cannot verify or switch the leader to GPT-6 Astra Ultra; no switch
was claimed. Implementation assignments remain GPT-6.2 Sol Ultra for candidate
and position work, GPT-6.1 Sol Ultra for native response.

| Stage | Delivered | Still required for final acceptance |
|---|---|---|
| 1. Cobalt edge attribution | Original three-window maps, trigger/pair/order contributions, removal/time/extent sensitivity and exact dominant photon histories. | Diagnostic delivery complete; preserve it as the baseline. |
| 2. Native response | Cause-specific repairs, full 1,971-group reconciliation, same-history readout controls and repaired conditioned crossing. | Deliver the runtime correction; retain remaining limited/stationary groups as unknown, without making universal recovery a prerequisite. |
| 3. Internal positions | All-34-channel residuals, alternate fits, lateral controls and shared-strip fits integrated into CLI/Control. | Reliable substrip/depth errors, distinction between charge sharing and close interactions, and propagated uncertainty. |
| 4. Fixed-plane closure | Same-event substitutions, 18 chronological histories plus three separate peak controls; wrong two-site interpretations identified. | Connect improved physical hypotheses/selection to saved candidates and establish stable source results. |
| 5. Candidate 3D | Portable range diagnostics, consistent photon factors/normalizers, blind continuous ideal controls. | Apply the matching measured response, validate range identifiability and selection effects; ideal controls are not detector validation. |
| 6. Statistics | Independent ideal inputs retained at two off-grid sources; first ten per cohort tested. | Freeze the algorithm, then held-out sample-size, distance, direction, strength and unequal-depth studies with failure/unknown rates. |

Next concrete implementation: deliver the accepted crossing correction and the
existing shared-strip reconstruction through the normal saved-candidate workflow.
Keep true constrained stationarity separate from sub-ulp motion. Source fitting
must use its matched empirical numerator and normalizer; preserve current
independent tests without launching the remaining statistical expansion now.
Do not choose hypotheses or positions because they approach source truth.

## Native completion and remaining causes

The V4 serial cohort `native-boundary-cause-recovery-v4` is sealed: 580 groups,
13,345 rows, one inherited exact response and 579 new calculations. Request
`3c8d8c62...`, producer archive `89c910fe...` stayed frozen. Its results are
51 complete, 416 step-limited and 113 stopped without contact. With unchanged
prior layers, the original 1,971 denominator is now **1,046 complete, 801 limited,
124 stopped**, with no remaining `native_failed` group. Native availability is
53.07% of the originally unavailable groups; this is not acquisition efficiency.

Root independently recomputed original input identities, selected/inherited
records, actual 1,001/5,001 ns supports and the full mask union. All 580 timing
records and the SQLite seal match; the database hash stayed unchanged.
Conditional unknown history is **465,069,020 ns**, versus the original
965,632,420 ns and prior 489,370,980 ns. The longer-support layers add
1,227,880 ns outside the original mask. No original ADC or trigger was relabeled.
Cohort wall time 5,382.414 s; native peak 3,375,845,376 bytes.

* `recovery.json`: `a49725d8715266d3f9e000e5c690ed61a508524bb1352b5be4ff61b7f8d9a1ff`
* `recovery-status.jsonl`: `5c02cf4f5c23b2bd81de1d4ba5a8e51048fbd613e5ef67ac8d564f6c7b93af5f`
* `recovery-status-summary.json`: `b17e50f50fe8d9c7f739a3cb85685baf0da0efb648222512b3ed8d4bda202756`
* `native.sqlite`: `6f356c7dfbcf04acd34ce9d2cfa65507524ee844bd02e7cf8343c2426de849a0`

The prepared three-deposit diagnostic ran after cohort closure in one cache load:
51.184 s, native peak 3,156,426,752 bytes. Original endpoints and 1,001/5,001-step
paths are exact. Installed model: static cached fields, ADL2016 drift at 92.3 K,
NoChargeTrapping, diffusion/self-repulsion off; no fields or models changed.

| Witness | Observed cause |
|---|---|
| 13635 / raw 3822 | Corner projection is exactly zero; 256-bit normal-cone certificate has nonnegative multipliers and zero residual. Stationary under this declared boundary model. |
| 69417 / raw 12416 | Nonzero tangent step 2.424e-18 m is below coordinate resolution; not the same as exact zero admissible motion. |
| 119171 / raw 11425 | Near-tangent intersection amplifies surface-normal rounding into a rear hit. The corrected crossing now completes the whole group. |

All 34 channels per witness agree with Ramo endpoint bookkeeping within
8.89e-16 keV; conditional interpolation preserves the original prefix and flat
tail through 10 us. Flat interpolation alone does not establish completion.
No whole-group status or mask was promoted. Evidence in
`native-stopped-state-diagnosis/`: results SHA
`d441b8579fc0cb718b3d8b5ed2f97dc5c5317c31c453e6bfb6a4c11eed597325`, validation SHA
`f83bf95b576d8779fc00391edff73bc2d35884406e9a06f27af71ca598f1fb19`.
Pinned SSD ChargeDrift.jl SHA `0358c255...`, lines 239-242, confirms the third branch.

The focused conditioned-crossing correction uses the existing CSG surface-distance
tolerance for an outward start on the boundary instead of its ill-conditioned
rear line distance. It changes no fields, contact priority or drift duration.
Group 119171 now completes all 23 deposits / 46 carrier contacts and all 34 signed
signals. Twenty original success controls and 214613 remain byte/endpoint exact.
All 22 groups / 631 deposits complete; 94 geometry and 45 native assertions pass.
The census of all 124 stopped groups finds only this one matching cause, so no
larger native rerun is indicated. Acceptance took 105.341 s, peak native RSS
3,176,071,168 bytes. The sealed 1,971-group baseline and old readout masks remain
unchanged; this separately retained completion is not a restored trigger claim.
Receipt `native-conditioned-crossing-acceptance/validation.json`, SHA
`79c56b890a759158b1ea25f3c7522fc3923c19e5b8938f8589a9c3e67db8408b`.

Prior V4 acceptance retained all 20 successful-control waveform bytes/endpoints
and repaired 214613; its receipt remains
`native-stable-halfspace-acceptance/validation.json`, SHA `f488c8ac...`.
The earlier failed V2/V3 witnesses and cap phase remain preserved, not rerun.
Actual continuous-readout controls are also complete: 41 original triggers / 14
ADCs reproduced before replacing 2459; the b000002 safe-frontier replay reproduced
264 triggers / 69 ADCs before nine repaired responses produced 273 rises /
98 candidates / 175 rejections. Twenty-three old excluded triggers and six new
crossings become candidates. Six groups remain unknown in that 25.119757 ms
interval; it does not establish full-five-second trigger recovery. Whole-block
comparison SHA `006f8c9206e9e30079a3adf41ff7b82d8d034a97c0174efe966f316983521707`.

## Photon response and continuous-source acceptance

All photon receipts below are under `photon-continuation-v1/`. Source-independent
factors retain the same first outgoing energy through both measured energies and
continuation. Stable logs preserve numerical tails. All 28 parent escape curves
and 25 required lower tails pass; all 336 saved cobalt states are covered.
Original failures, coefficients, curve domains and inherited evaluations remain.

The empirical angular-energy kernel uses the archived 33,000 native samples at
exact 662 / 1173.228 / 1332.492 keV. Untouched holdout nominal-68% coverage remains
65.30 / 66.45 / 66.05%, worst angular bin 52.17%; no accuracy gain or calibrated
probability is claimed. **661.657 keV is unrepresented**, not replaced by 662.
The 44.98947062660872 keV zero-event coefficient query closes global support:
225 anchors, 2.499 s, peak 139,300,864 bytes. Native first-scatter electron mass
510.99891 keV and canonical second-scatter 510.99895069 keV remain explicit.

Matching empirical normalization now has 4,800 entries for both cobalt lines at
2,400 source points. Four original 8D Sobol streams retain a ninth conditional
atom coordinate, nested 512/4,096 samples. All 32 paired pilot rows match exactly;
zero sampled unresolved mass. Wall 87.850 s including 6.416 s cache preparation.
Relative replicate SD median 2.137%, maximum 14.257%; maximum coarse/fine change
24.040% remains recorded. Two focused tests and root source/receipt/database
checks pass. Full receipt SHA
`02285073460fb8b3731b30e8a162a22e1a786f8fe0e708eebf82f6aa13fe2969`.
Ideal free-electron normalization separately retains 7,200 entries, SHA
`09667b6a5c75e2187037279af192cc51999cff384924484c3978ac00148a7cff`.
These are ideal photon-topology masses, not ADC-selection normalizers.

The matching measured-cobalt path is now sealed on the original 21 identities:
14 scoreable and seven original geometry-unknown records remain fixed. All 56
required outer intervals are covered: 34 retain checked existing Gaussian rules,
22 use the batched positive-energy rule after actual rare-tail failures. The
original failed bank is preserved. All 134,400 cells per branch are finite, with
no uncovered atoms; grid evaluation took 28.55 s. The unchanged six-point control
agrees within 2.91e-11 and two focused numerical checks pass. Different cobalt
line hypotheses still prefer different positions; this small noisy cohort is not
an identified source distance. Source/array hashes and the blind digest were
checked before recording the separate truth result. Continue with the measured
input adapter rather than tuning these peaks toward truth.

Independent ideal observations retain 100 events at each off-grid source with
separate truth and randomized site labels; PCG64 seeds 2607112101/02 and independent
2 keV noise. The first ten per cohort use all 40 ordered response curves. The
Gaussian-probability quadrature passes frozen-reference and tail checks; no
curve extrapolation or unsupported order mass renormalization is used.
Observations SHA `c86a4af7cae4fea71923e6412783f52e0b2b1cdaadd6d12be9eba3a51640bba6`.

The coarse 2,400-point grid had position errors 10.449 / 336.743 mm. Continuous
exterior-source fitting of the **same 20 events** now converges all 110 local
optimizations, with direction reoptimized at 25 radii per cohort. Original grid
score parity is within 3.64e-12. Source/observation/curve hashes and the blind
digest pass before a separate truth-scoring command. Four independent numerical
scrambles check the frozen fits/profiles. Post-score results:

| Cohort | Position error | Direction error | Center-distance error |
|---|---:|---:|---:|
| 1 | 0.2843 mm | 0.1408 degrees | +0.2372 mm |
| 2 | 3.1510 mm | 0.1702 degrees | -3.1341 mm |

Both radial optima are interior. This establishes a material coarse-angular-grid
bias in these ideal controls, not GeGI resolution or confidence coverage. Exact
point-vertex densities are singular at internal observed vertices, so the finite
continuous result explicitly uses the exterior geometric view. Source truth and
activity are never optimization inputs. Two independent analytic optimization
checks and nine earlier Gaussian/atom/forward tests pass.

The original run took 378.474 s and retains 5,133 direct endpoint samples with no
unresolved quadratures; about 240.3 s was direct-integral work. Four separately
bound outer segments now reuse these values, leaving all original curve domains
unchanged. Their 2,566 withheld references and 12 fresh checks pass maximum log
errors 3.20e-6 / 1.84e-5. Construction took 1.845 s. The same complete profiles
take 117.021 s, with both fitted source coordinates bit-identical, 54 paired score
locations and all 50 radial shells agreeing within 2.654e-6. All 198,737 old
in-domain interpolations are unchanged; 5,143 outer lookups need no new direct
integrals. Root inspected sources and verified receipt/data hashes and blind
digest. Extension SHA `d7b7f18f2f0a7bb79f238d9b70569f7c71d246a3bc7988dc3ebadf5ae13cd1ed`,
replay SHA `b125b87c759d51c8ad65dd6dbfff96e5f7921345fbbdf53c9b7162145a8d2ebf`.
The remaining 180 observations now supply predeclared chronological blocks of
ten and cumulative 50/100-event controls. Only the first new block per source
was run before the owner's scope refinement: 40 curves in 170.959 s and two
converged blind fits of 20 total observations in 45.699 s, all original IDs
retained. Frozen positive-rule comparisons differ by at most 1.81e-5 in log
response. The remaining expansion was not launched. Preserve old block zero,
all IDs and `independent-first-block-blind.json` SHA `3f549b34...`.
In `ideal-forward-validation/`:

* `continuous-first10-blind.json`: `c8f0d90ff3c9e5513c86386ad08ff4d5a335116117050dd12131ae948ea84a67`
* `continuous-first10-truth-score.json`: `bbb41f9104adec2d987c22bb127fe6dc1b3fbd848f97189009ed88bc92c7a3d9`

The saved real-candidate diagnostic still has only 2/5/4 computed chronological
Cs/Co1173/Co1332 triggers out of six each; seven uncomputed records and three
separate peak controls remain. Nominal Co1173 reaches the 10 m grid boundary.
It is not a full-five-second image or a range identification. Passive material,
secondary containment, position/Doppler response, merged topology and acquisition
selection remain open before physical model weights or statistical conclusions.

The normal imaging command and Control now offer an optional shared-strip
companion map. The archive contains 4,410 such candidates: 3,833 captured ADCs
with matching templates, 102 missing calibration, 473 unqualified energy and
two masked. These are input-coverage counts, not successful imaging counts.
The actual CLI refit IDs 11 (1x2), 13 (2x1) and baseline 12841 in 31.657 s.
Both shared fits yield one/two allowed cones and exactly match the prior saved
fit projection, totaling two nominal units. All omitted original IDs/weights
remain explicit. The selected baseline retains its weights/order; its depth
differs from the historical fit by 9.13e-7 mm under different recorded SciPy/
NumPy versions. Same-current-code opt-in/absent comparisons are exact.
Four focused Python checks, the Control JavaScript contract and two package
checks pass. Desktop Control opens the saved five-second analysis and switches
between original and shared maps; the selected two-event view clearly reports
4,408 omitted shared candidates. No full refit or acquisition was repeated.
CLI receipt SHA `f42b87fe...`; saved desktop map SHA `3c11875e...`.

Hayward-informed timing/face-energy evidence now reads the same saved shared
fits without a refit or a timing veto. Triggers 11/13 retain exact original
identities, ADC hashes and weights. Their same-face measured/model CFD contrasts
are 9.558/12.783 ns and 13.697/6.259 ns; adjacent trigger 13 remains ambiguous.
The focused missing-crossing test passes. Receipt `shared-strip-timing-evidence.json`
SHA `f8a32392...`; this diagnostic does not promote a charge-loss correction.

The prepared empirical scorer separately verifies all 21 original archive/ADC/
fit identities and reproduces the sealed blind result exactly in 5.08 s. It
currently consumes a previously prepared matched grid; arbitrary-candidate grid
preparation is the next integration task. Exact 661.657-keV native sampling is
prepared but has not compiled/run. The black-screen interruption left no active
physics workers; execution and file access recovered on November 21 at 21:39 UTC
with about 4.7 GiB available physical memory. The unconfirmed documentation patch
and commit had not applied; they are resubmitted after actual-state inspection.

## Baseline, publication and retained history

Original data: `.local/gegi-candidate-runs/steady-five-seconds` is unchanged.
924,676 Cs + 185,199 Co new parents, 867,305 initial daughters; 102,516 groups =
56,713 complete + 1,971 unavailable + 43,832 after five seconds. There are 52,371
rises, 42,275 qualified triggers, 32,502 energies and 14,909 retained candidates.
The two-strip fit covers 3,822; 11,087 remain outside it. Projected 2,891.5 and
unresolved 930.5 are weights, not event counts or efficiency. Original unknown
history 0.965632420 s (19.31%) is not hardware deadtime. Cost 6.83 active hours,
819,359,442 retained bytes before imaging. The 90.09 s / 20M storage/runtime
projection is not launch authorization.

Cobalt attribution remains: three escaping 1332 photons supply 47.00% of the
1173-window corner; two merged full1173 histories add 14.36%. Five dominant
1332-window histories contain 2-5 Compton scatters plus absorption in two cells;
reverse orders supply 46.50% of that corner. In independent position controls,
10/12 known multi-point mixtures pass a stable two-site fit; residual alone is
not an acceptance rule. Some lateral grids improve while four worsen axis error.
Keep these failed interpretations and denominators.

Research source is synchronized with GitHub; the latest research results above
remain local evidence and this handoff, pending the next maintained exhibit
update. The student runtime now includes shared-strip imaging and the accepted
conditioned-crossing correction:
[student-runtime-fc960f96b782](https://github.com/Kunming-CN/END2END_Ge_Simulation/releases/tag/student-runtime-fc960f96b782).
The release completed despite the interrupted chat; exact public bytes and the
latest-release target were subsequently verified. 1,415,668 bytes / 258 members,
SHA `611f4c69db5f37c5d18dd5f026c85d1f334b6c720f6399c30fecbf1d68323015`.
Calibration stays separate and unchanged. Research data are not bundled.
Existing Pages source 0bc3ab2 / run 44924594035 passed 1,018 exact live-file checks
and desktop homepage -> result -> evidence/methods acceptance. Its build is
`f2fc9e918535f7d44f25ec5ccd930490a8d31952392f3d58dbb75eaa9bcb4778`.
No unchanged site build or physics calculation was repeated. Publication receipts are
`.local/student-runtime-p1/delivery.json` and
`.local/gegi-reconstruction-v1/publication-assets.json`.

All current local evidence stays under `.local/gegi-reconstruction-v1/`.
The [immutable preceding handoff](https://github.com/Kunming-CN/END2END_Ge_Simulation/blob/a69f770/PROGRESS.md)
retains exact intermediate receipts, failures and earlier-history links. Follow
[the maintained guide](tools/site_guide.html) and [source ownership](tools/MAINTENANCE.md).
