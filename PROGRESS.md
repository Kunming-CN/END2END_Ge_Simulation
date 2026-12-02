# GeSignal current handoff

## Active work and ownership

Continue `tools/NEXT_DEVELOPMENT_PLAN.md` on `codex/gegi-same-event-dec01`,
based on published main `0344f4b` (PR #8, source `be9c51f`). Implementation
agents are GPT-6.1 Sol Ultra. The owner is `gegi-blind-source-dec01-root` in
`.local/autonomy/gegi-reconstruction.lock/owner.json`. The `gegi` heartbeat is
ACTIVE every 20 minutes in this chat; reuse its owner and workers. No native
worker remains running. Inspect actual processes, Git and local state before
resuming. No reset or new environment has been used.

Current deliverable: finish publication of the saved actual candidate's
same-event angular closure and the primary truth-clock correction, including a
new student package for the changed runtime. `uncertainty_bridge` owns the
closure tool; `saved_blind_fit` owns the clock correction. Both implementations
and saved-input checks are complete. Root owns integration and publication.
Root's 30 integrated clock/closure/streaming/package checks pass, plus five
Windows clock checks. The actual desktop Control opens with all 11 required
prerequisites ready; ordinary and GeGI Start controls are enabled. The retained
five-second acquisition displays its original candidate ADC, fast and slow
waveforms. No new simulation or browser download was started for this check.
Next advance the same-identity candidate/source-response workflow, retaining
measured shared-strip limitations. Universal event recovery is not a prerequisite.
The 90.09-second / 20-million-parent production acquisition is not launched.

## Completed position reconstruction

PR #6 / source `2ff3e45` introduced blind all-34-ADC position, energy and onset
fitting, directly evaluated lattices, matched passive-source response and the
position-uncertainty interface. Six control cells use a 5x5x11 native lattice;
216 corrected centers remain available separately. The initial independent
control set exposed interpolation bias: 10 fitted, three ambiguous and 15
incompatible observations, with nominal local joint-position containment 0/10.
Keep that original failure and its frozen inputs.

PR #7 / source `c73eaaf` connects the actual corrected normal-run trigger 4.
Its two cells add 528 qualified direct samples and reuse 22 centers. Direct
native refinement reduces its residual from 1.910014 to 0.987499 nominal-noise
RMS (p=0.33047). It meets cost/step tolerances, not the gradient tolerance.
Development observation 16 reaches 0.955478 RMS and retains stopped_no_decrease.
The trigger-4 0.02/0.01 mm Jacobian comparison changes conditional standard
deviations by at most 1.0365%; gradient stationarity and uncertainty calibration
are not established. Original status, current response and optimizer stopping
remain distinct. The downstream geometry interface preserves both photon orders,
all mass, ADC identities and the final direct Jacobian's covariance.

PR #8 / source `be9c51f` processes all 28 retained validation ADCs and all 33
initial modes: 26 fitted and two ambiguous (IDs 18 and 26), with all original
IDs and modes retained. Individual modes record 17 numerical stops by tolerance,
nine without further decrease and seven at the configured three-step count;
one incompatible mode remains. All 1,323 native queries qualify, in 158.092 s;
peak native/Python RSS is 3,446,005,760/318,705,664 B. All workers exited normally.
Only after sealing did the unchanged scorers read truth. Same-40-site RMS changes
0.299383 to 0.180683 mm; single/ordinary/shared-X/shared-Y errors are
0.013043/0.012591/0.340748/0.215928 mm. Conditional nominal 95% joint containment
is 22/26, site containment 28/36, versus preserved 0/10 and 0/13 baselines.
Eligibility denominators differ. This reuses eight previously diagnosed physical
positions; it is not a fresh holdout or calibrated confidence coverage.
Root's 14 targeted checks pass. These research CLI changes did not change the
student package or Pages.

## Actual same-event closure and clock repair

The completed corrected 100-parent normal acquisition has 92 zero and eight
nonzero parents. Preserve its unavailable event 88 and every original input.
Trigger 4's context links ordinals [2,5,6,7]; only ordinal 7 introduces new charge
inside this ADC window. It maps to driver/parent 79, block 1/local event 29,
group 0. Its 27 positive Ge steps descend from one 1173.226669 keV Co-60 gamma,
track 13: 12 steps/98.409421 keV in cell 15:29 and 15 steps/542.429099 keV in
cell 15:30. The other 1332.498093 keV gamma has no Ge deposit. This is a
same-photon two-Compton/escape case, not full absorption. Deposited-energy
remainder is not a directly recorded exiting-photon kinetic energy.

With the declared 1173.228 keV line and source truth used only for post-fit
scoring, the forward-order geometry-minus-energy angular residual is 1.014387
degrees for photon vertices/true partition energies and 1.521801 degrees for
fitted positions/energies. Position and energy substitution increments are
0.497238 and 0.010176 degrees. The reverse order is retained, with residual
112.913491 degrees for fitted/fitted inputs; truth does not select a fitted
source or reorder the result. The second fitted point is 0.009277 mm from its
deposit centroid but 0.149077 mm from the photon interaction vertex. Keep those
physical targets distinct. Original preamplifier-tail contributions and unrecorded
gamma step kinematics are not resolved by this closure.

A real truth-export defect was found: the primary's raw scheduled vertex time
was added to the parent offset twice. `gegi_candidate_truth.store_event` now
normalizes that primary birth to relative zero, retains its raw clock, and
exports the correct absolute time. The actual 100-primary/100-vertex HDF5
comparison identifies this contract; secondary clocks remain parent-relative.
Five new clock tests plus 16 streaming checks pass. Saved-input comparison changes
only eight primary truth rows; 85 secondary births, 153 deposits, eight native
input groups, existing native signals, ADCs and fitted results stay unchanged.
Old faulty truth rows and their evidence remain immutable. This runtime change
requires building/verifying/publishing the student ZIP from its committed source.

## Source-response limits and retained baseline

Canonical-source mode includes the declared cryostat/world domain and matching
unscattered Al/air transmission in response and normalization. Geant4 11.3.2
coefficient export used zero primaries; 12 ideal-reference points reproduce
exactly. Retained Cs profiles approach the world boundary within 0.005261 mm;
Co's optimum remains at the tested 20 mm lower radius. Neither identifies range.
The optional per-site 5 keV Gaussian measurement selection is explicitly declared,
not the historical full ADC selection. Conditional position integration preserves
joint covariance, discrete alternatives and unknown mass. Full ADC selection,
passive scattering/cascade effects and calibrated source uncertainty remain open.

The original five-second joint acquisition stays untouched: 1,109,875 new
parents, 867,305 initial daughters, 14,909 saved candidates, 1,971 native-unavailable
groups and 4.03436758 s qualified history of five seconds. Its original
native/calibration pair must not be mixed with the corrected normal-run bank.
All 4,410 shared-strip candidates were processed; the combined saved map retains
8,232 original IDs and unresolved weight. No production acquisition was restarted.

## Evidence and publication

All paths below are beneath `.local/gegi-reconstruction-v1/`:

- `blind-position-dec01/COMPLETE.json`, `passive-source-dec01/`,
  `position-uncertainty-dec01/actual-obs16.json`: PR #6 evidence.
- `saved-blind-fit-dec01/COMPLETE.json`, `native-local-fit-dec01/COMPLETE.json`,
  `native-local-fit-dec01/position-interface.json`, `saved-native-dec01-delivery.json`:
  PR #7 evidence and 34 root-observed targeted tests.
- `native-validation-dec01/COMPLETE.json`,
  `blind-position-dec01/frozen-validation/direct-native-fits-score.json`,
  `native-validation-dec01-delivery.json`: PR #8 evidence and publication.
- `saved-blind-fit-dec01/same-event-trigger4.json`,
  `saved-blind-fit-dec01/same-event-closure.json`, `primary-birth-clock-dec01.json`:
  current actual event, closure and original clock-failure evidence.

The separate corrected calibration release remains
`gegi-corrected-center-calibration-v1`. Current student packaging and public asset
verification are recorded in `.local/student-runtime-p1/`. Source-only research
changes do not require rebuilding Pages; use the maintained generator and normal
site checks when presentation changes. Preserve originals and unique failures.

[Immutable prior handoff and earlier-history links](https://github.com/Kunming-CN/END2END_Ge_Simulation/blob/be9c51f2d81f746a8bf11c2c97534e3eb7ed93d2/PROGRESS.md)
retain the complete preceding log, classroom/onboarding fixes, detailed historical
counts and publication receipts. Consult them only for a concrete dependency.
