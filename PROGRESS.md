# GeSignal current handoff

## Continuous acquisition — 2026-12-15

**Incomplete readout in Control.** The two activity modes now
display the same readout status, first missing input, settled
time, committed triggers and pending counts. The Cs-only
recording has no pending cards even though A and B-minus end
at 1.492119 and 3.518686 ms. Their usable intervals end earlier.
Reopening 0bea074e, f7488fac, 6120b092 and e6f3d9a0 reproduced
the stored state and counts in all 12 rows. No fits or clocks
were recomputed. PR 228 merged at 8bcec31 and published
student-runtime-0f3a24a7b6db.

**M5 independent Cs-only control with unknown activities.**
Protocol 234a47465cd0551d51b2a68f3c5c3a9f9355a312253e84a9668d1432f4dee49a
in `m5-cs-only-dec15` set equilibrium Cs-137 to 200 kBq and
Co-60 to zero. No Co position, clock or signal was generated.
All 94 groups from 4,095 new Cs parents arrived after readout.
The 3,756 initial Ba deaths produced 72 signal groups. Of these,
66 had usable currents. A ordinals 257, 310, 383, 592 and 850
and B-minus ordinal 649 reached the step limit.

Capture 6a02e908 produced anonymous samples bf26ba97 with the
declared detector geometry. The three views retained 13/5/5
triggers with no pending cards. A and B-minus were open with
1.32818 and 3.35476 ms settled. B-plus was complete. Of the
23 windows, 17 gave conditional positions, five had unqualified
energy and one had no qualified allocation. The portable
converter produced 62411fca and Control retained all five
unknown-activity fits in 0bea074e. Seal 0ad35c28 preceded
the separate comparison a0d4fc88. The linked result reopened
and rendered with the original cards and signed errors.

Under zero Co the interior estimate was 214.306 kBq Cs, an
error of +14.306 kBq. Its maximum absolute count residual
was 2.5153. All positive-Co alternatives reached boundaries.
The right-near model at (40, 0, 40) mm fitted 165.969 kBq Cs
and 29.393 kBq Co with a smaller residual of 1.7805. The
earlier positive-Co case f7488fac favored zero Co by the
same criterion. The smallest residual would misidentify Co
presence in both examples. Two incomplete observations give
no calibrated error rate. Preserve the original five solutions
for each. PR 227 merged at 6aaf11f and published
student-runtime-de2cb29b87a7.

**Detector geometry on anonymous samples.** Both the standalone
and paired writers retain the configured detector translations
and Y rotations in A, B-minus, B-plus order. They obtain only
these settings from the acquisition calibration. The portable
exporter checks the declared poses before fitting. The shared
reader checks them when converting saved positions.

In `transfer/portable/poses`, software example 93279b55 preserved
the same nonstandard geometry and ordered views on both paths.
The converter refused it before creating a position directory.
The 1 mm translation and 1 degree rotation changes, incomplete
fields, invalid axes and a Boolean angle were all rejected.
The matching and legacy examples reproduced f03852ba with
1/0/1 cards and the open B-minus view. No earlier measurements,
fits or scientific inputs changed. PR 226 merged at e6d6201.
The previous diagnostic change left the PR 225 package intact.

**Blind Ba edge inputs and diagnostic correction.** The two
missing currents in m5-blind-activity-dec15 are still unknown.
All 16 A ordinal 1036 electron endpoints were at x = -45 mm,
z = 5.5 mm. All 17 B-minus ordinal 253 electron endpoints
(native ID 1511) were at y = 45 mm, z = 5.5 mm. Neither
group reached a contact. The guard outer half-width along the
axes is 41.999845 mm in model 4b6c71c1.

The stored f75280e7 field is nonzero at these points. The old
one-plane diagnostic projected outside a second face. The actual
analytic drift already uses the active faces together. At the A
edge the two-face step retains 0.00115226–0.00115284 mm along
the edge at 1 ns. At the B-minus corner the three-face step
vanishes. This is consistent with 1001 samples at A and stopping
without contact after 836–850 samples at B-minus. It does not
determine charge collection at a real surface.

Retain endpoints/input.json (78c0a2fc), fields.json (0491d03f),
projection.json (1c691d13) and corrected.json (2d31cf34).
The diagnostic now uses the configured analytic crossing and
surface projection. All 33 projected vectors matched the
installed correction within 1e-14 mm. The original fields and
unconstrained steps were unchanged. No carrier was advanced and
no recording was refit. This research tool is outside the
student package. PR 225 merged at 3ea9cbc and the current
student package is student-runtime-0c6c52d288d1.

**Anonymous samples to measured patterns.** The portable
`--samples` route prepares the existing position solver from
the corrected center and the calibrated electronic clock.
The fixture in `transfer/portable/samples` used artificial
contact pulses, the existing noise seed 23 and a missing
B-minus onset at 50,000 ns. A and B-plus each retained a
29-frame window on all 34 contacts. Both fits were conditional.

The original post-write comparison treated a tuple as different
from its serialized list. The existing position file 33936e39 was
complete and reused. The exporter now uses the position solver's
writer. An all-open software example exercised that writer with
no additional fit. Repeating the command left all three output
timestamps and file contents unchanged. The signed pattern file
f03852ba retained counts 1/0/1. Fit 3a3c293d correctly lacked
settled B-minus time and prediction 045b7536 kept the three
available banks. Both re-exported the identical measurement.
No scientific observations were refit. PR 224 merged at
068459a and student-runtime-5b2b82df74ac shipped.

**Portable position output.** The observation exporter now
accepts saved continuous position results with the original
anonymous event clock. The center and angular settings are
bound to the existing calibration via the joint input digest
aafddf9bc778d7813acf56afde3b1996242ae80863e17cb1cf20c7848026438f.
The original timeline and private calibration tree are unnecessary.

The existing software position fixture produced 77c29c44.
It exactly matched the earlier measurement export after removing
the activity request. A retained both signed sides at 84.852814 mm.
B-minus stayed open at 50,000 ns. Both B-view patterns were
other. Both activity inputs kept these cards. There was no
new fit. PR 223 merged at aa450e1 and runtime 70d797a5aca8
shipped.

**Measured-only exchange.** Control exports the normalized
three-view patterns by saved ID without reading a fit, calibration
or truth file. The supplied-rate and fit software examples yielded
the same 1272 bytes (SHA-256
d620211242eebbaedf7c1335ee9a83a60862974409a94b6a6e06ca140bfcbb66).
The local HTTP round trip from the exported file and from a saved
ID reopened c08a2fff and 7e996b48 unchanged. A legacy label-only
fixture retained its absent clock extensions and radii. No physical
data or downloads were initiated. PR 222 merged at fc5286c and
student-runtime-6abc9071aaa7 shipped.

**Three-view measurements in Control.** New activity analyses
accept an existing mixed or cone-pattern file, or the measured
input of a saved analysis. A new fit omits earlier rates. A
prediction takes both rates from the form. The six combinations
of source and analysis reproduced the manual inputs byte for
byte. The full profile IDs are ac13b830 and 1cdcfa2e. The compact
software examples reopened 7e996b48 and c08a2fff with 2/0/1
cards, the original missing time, signed alternatives and one
label-only crossing. A mismatched phase and pose were rejected.
Older cone files require the matching electronics where their
metadata omits the clock. No science observation was analyzed.

PR 221 merged at 5b38a9e. Student runtime 79a98a66bb2e and the
combined model 6ac93e8714e1 were published separately. The guide
and its inventory were regenerated with the student import route.

**M5 portable common predictions.** The combined calibration
`three-view-activity-model.json` is 100,991 bytes with SHA-256
6ac93e8714e14f04341d8f4ad319069607eb86d07220cb6159877f11eeeb06e2.
It adds only 44 original count curves for paired differences,
their summary, nuclear parameters and software identities to
the earlier fit model. Both use the same 76 paired clocks.

The first software run lacked the point list in the support
lookup. Restoring the existing positions exposed a bank order
difference. Sorting by pose restored the original A, B-minus
and B-plus order with both B-plus banks intact. The common
predictions, support, signed changes and spreads agree exactly
at reference rates (9aeb145a), non-reference rates (c08a2fff)
and the zero-rate example (200e46f4). The unknown-activity
example 7e996b48 agreed with the previous compact fit. All four
rendered. The full linked calibration and previous compact model
remain usable. PR 220 merged at e3260ae. Its student release
570fd61ea260 and fit-only model c336a1c72ca6 were published.

**M5 standalone activity calibration.** The 86,364-byte
`three-view-activity-model.json` has SHA-256
c336a1c72ca65e1d719a0e2a4244fbac667f1d523ca42e14724aa60d4d87e9ad.
It stores the first exclusive stop at which each of five counts
increases, with the paired rates and support. All 380 references
on 76 training clocks reproduce the 361 distinct count curves,
including the common-readout changes. No private measurements,
signal arrays, local file references or trigger IDs are included.

With the normal calibration paths hidden from the software
fixture, the five fitted solutions (de8d04a0) and the unavailable
case (57526c9c) matched the saved examples. Both displayed in
Control. The compact profile alone offered the fit template.
The full profile still took precedence and the supplied-rate
fixture retained its predictions, observed counts and prefix
comparisons. The original linked blind result reopened unchanged.
No new science run or blind fit. PR 219 merged at 0d0cedc and
student-runtime-b862a6d5ea81 shipped.

**M5 first independent activity fit.** In `m5-blind-activity-dec15`,
protocol 5e88158b991c16ef5398dd58b935fb26989e9f90bc0965e88e57e5a09e730fdd
specified 200 kBq Cs-137 and 32 kBq Co-60 with 6.756757 ms per
pose plus a 10 microsecond readout tail. The corresponding initial
Ba-137m rate was 189398.7955 per second. The 617 Co parents and
3801 initial Ba deaths supplied 27 and 78 signal groups. All 91
positive groups from 4138 new Cs parents arrived after readout.
Keep A Ba ordinal 1036 (step limit) and B-minus Ba ordinal 253
(stopped without contact) unknown.

The anonymous recording f7488fac has 41/12/6 triggers. The
first two views are open, with 5.32944 and 1.21792 ms settled.
Three B-minus triggers remain pending. Of 59 measured windows,
40 had conditional positions, 11 had unqualified energy and 8
were outside the two-cell model. All five fits were saved before
the separate truth was joined. Seal c5344320 and scores 937312c0
cover one unshared exposure. The Control result reopened with
its linked errors and the summary and display agreed.

At the configured (-80, 0, 80) mm point the inputs are inside
training support. The boundary fit gave 159.696 kBq Cs and
48.355 kBq Co, errors of -40.304 and +16.355 kBq. All four
positive-Co fits reached boundaries. The largest absolute count
residual at zero Co was 7.429, smaller than 8.694 at the true
position. This case does not distinguish Co presence or establish
precision. Keep all alternatives. PR 218 merged at b4e09d6 and
student-runtime-a6df02545615 shipped.

**M5 separate activity comparison.** Saved anonymous activity
fits can now be sealed by the existing observation holdout tool
and compared to a separate Cs and Co truth file. Control reopens
the errors at the configured hypothesis. Saved alternatives,
boundary outcomes, missing results and shared clocks are retained.
The private `transfer/fit/holdout` software example used one
boundary fit, a missing settled interval and a missing record.
The reported counts were 3 total, 1 with errors, and 1 unshared
missing record. Both linked results retained the shared clock.
Out-of-support strengths and unmodeled positions were flagged.
No previous scientific observation entered these software checks.
PR 217 merged at fd0a7e3 and student-runtime-0ffdd80f8e2b shipped.

**M5 unknown-activity software.** Protocol
2028e58280c0e9ae022aa853bedd8ee01e4a3ff496f5b3d119f95a8b75108380
in `m5-cs-activity-dec15/transfer/fit` fixed a single constrained
solve per hypothesis using only measured counts. Control accepts
an activity-free template and preserves all five local outcomes.
At model means for Cs 200 kBq and Co 32 kBq (or zero) all five
numerical examples recovered the generating activities to within
0.001 Bq. This is algebraic consistency only.

The synthetic integer-count input ac13b830 gave five training
boundary solutions. The smallest numerical support margin was
about -4e-9 in the scaled constraints. The partial fixture 5d060e46
has no settled time at B-minus and no fit. The original export
matched the same position fixture after removing supplied rates.
A different modified interface example was initially used as the
export reference and then separated. Saving, reopening and display
passed. No prior observation was refit. Only supplied activities
have independent paired evidence. PR 216 merged at 7e48426 and
student-runtime-c72839071b5e shipped.

**M5 variable equilibrium activity.** The 76 schedules and the
44 changed traces in the common readout enter one joint transfer.
Declaration e111479ee7b5fc69e4b223d00fdf40a5365798d7716043c1cbdc39f566d59f67
in `m5-cs-activity-dec15/transfer` gave
14f9067e265956f11d01371113cb943f2486525b8a5101003d2b7a9555823b0a.
At zero Co the common Cs training support is 159.696 to 221.950
kBq. At 185 kBq Cs the positive Co intervals are 18.540 to
55.269, 21.106 to 53.754, 21.577 to 47.453 and 22.953 to
46.641 kBq in left far, left near, right far, right near order.
These are calibration limits only.

Software input 1cdcfa2e at 32 kBq Co and 200 kBq Cs gave 20
supported predictions. Direct per-schedule sums matched means
and signed changes within 5.33e-15 counts. At both rates zero
only one bank has support (432794cb). The reference fixture
f711d268 preserved all 15 settled means, standard deviations
and the two old comparisons. Control import, reopening and
display passed. No acquisitions, changes to held observations
or new decision thresholds. PR 215 merged at 5f67a3c and
student-runtime-507e6b817e26 shipped.

**M5 independent common readout.** In `m5-independent-common-dec15`
protocol e1a3848f98ae77cc2bcdf221faa4354b8e8b9d1ed525c8097a67cb8bdaf775a2
fixed one three-view pair. Simulated 761 Co and 3748 new Cs
parents and 3544 initial Ba deaths. All 89 new Cs groups were
late. No new-family current was tested by this observation.
Of 33 Co groups one reached the step limit at B-minus parent 177.
All 72 Ba groups completed. Capture f66a25e73d2f368e3747e9ac58b8ac0eea69c15ce9fcb6a6482f3ee185c32ab9
retains all six recordings and the open B-minus input at
4744068.726203 ns. Its settled support ends at 4580140 ns.

Anonymous samples yielded 57/81 and 46/66 conditional positions.
Sealed 6120b092 and e6f3d9a0 under identical reference inputs
before comparison 44a92f5e04b9f685e7057ab9b49bc2bfc665feaac6689a69902fd6f98be85d5f.
The configured left-far Co at (-80,0,80) mm gives the smallest
maximum absolute count residual (3.3799 versus 9.1579 for zero Co)
on the 59/19/3 measurement. The zero-Co control (49/16/1) gives
10.5263 versus 13.3799 for the closest nonzero alternative.
Every original conditional prefix limit still accepts both
measurements. This is one paired example with unequal durations,
no classification threshold, accuracy estimate or range evidence.
Both Control records reopened. Rendering matched all ten scores
and the missing-view fixture. The test driver needs the saved
method receipt for dispatch. PR 214 merged at 57e2272 and
student-runtime-6bf7cddb6f43 shipped.

**M5 joint continuous response.** In `m5-cs-activity-dec15/common`,
protocol 9e93c8207312849bf5a9829af34cde378e1aa8520bdc1510a89d463547e494aa
gave b21b1f39033e4433fff770ae9ec733fd09ad857b40ae29d9152883aedfa9e7e7.
Kept original Co contributions including weighted additions,
initial Ba and common noise. Nine paired training schedules
changed, 67 were reused. Of 44 distinct electronic readouts
34 added one other trigger and eight added one neither-ray
trigger. Two exchanged an other for a neither-ray count at
unchanged total. The 44 records share nine new Cs families.
No inference of individual trigger identities.

Timeline 424391c3d654f454636999222f619b443b87c08177737a5952acce0167319feb
preserves all 2025 accepted triggers of the new traces. At the
reference strengths the changes in weighted full-record mean
counts ranged from 0.018444 to 0.263158. Verified 20 predictions,
zero Co and off-reference handling. Reopened software fixture
e138f3e5 and verified 15 settled predictions. The first fixture
expectation of 20 missed that B-minus has no settled time.
The original count and prefix results are unchanged. No decision
threshold or independent evidence from the new training results.
PR 213 merged at 2922446 and student-runtime-c2cf0a8ecd57 shipped.

**M5 Cs-137 timing calibration.** In `m5-cs-activity-dec15/delays`,
declaration 1113f56014ba49b260d6013a0466a68a17d232a00af09779720db452c1ff4a77
fixed ten blocks of 10000 whole new families for each B view.
Used all 300000 original A parents. Of these, 96, 10 and 5
families respectively can deposit in Ge before readout ends
in A, B-minus and B-plus. Integrating birth times at 185 kBq
gives probabilities 0.327378, 0.117503 and 0.060587 per view.
The chance of one or more such deposits across the three
independent full windows is 0.442377 with simultaneous one-sided
95% upper bound 0.589355. This covers finite library statistics
under the transport model. Deposits can include prompt products.
This is neither a trigger probability nor a source identification.
Bank 8a0afa958d27d62ef9b31e9a868519e5825800175da8e4e4f802c35661d2692c
and response cbec2da4157431de49b93b6fdf6c7e602f2b73d0e64b1707049af6c2ccb4e750
are local.

Collected only the 15 new B currents. Fourteen completed and
cs-delay-minus-00 parent 7960 reached the step limit. Preserved
all five A unknowns. New-family schedule 4d5a53a258cfd13c84ebfc54f969435e8e5888fce68795851d8d2c360aa8b204
has 5/1/3 arrivals on nine of 76 training clocks, conditional on
no unavailable current. The probabilities of that condition in
the three new-family libraries are 0.979382, 0.987578 and 1.
Keep all prior recordings. Control software fixture b9285c0e
reopened, rendered and preserved both prior count comparisons.
Resolved platform rounding in expm1 during linking. PR 212
merged at 0433770 and student-runtime-94ee4a828d7e shipped.

**M5 continuous parent input.** Control and the observation exporter
accept exactly one of `cs_equilibrium_Bq` and `ba_initial_per_s`.
A 185000 Bq parent input reproduces the original initial rate
175193.88581432044/s. The software example e22c59d5 in
`m5-cs-activity-dec15/control` preserved all clocks, training banks
and both comparisons against its direct Ba counterpart. Export,
import, persistence, reopening and rendering passed. The initial
fixture caught the wrong exception type before submission.
Neither example is a measurement. No previous signal was refit.
The calibrated count model omits currents from new Cs families.
PR 211 merged at 8754744 and student-runtime-666ca8a0ea2c shipped.

**M5 linked Cs activity.** Under `m5-cs-activity-dec15`
declaration 2d3e43eb755dc8521ddc0508593c7c50a084e93919a65610ed69eb327ecbce26
gave 6dcf98315da368b51729aaf7bac8387febb875a14c52f3c85ba9e1a0cd877208.
Reused 14867 Cs births and 14328 initial Ba deaths on twelve
clocks. At 185 kBq in equilibrium, the initial Ba rate at zero
is 175193.88581432/s and its exposure average is 175191.20654558/s.
Mean initial deaths per exposure are 1183.72437. The new isomer
families add 0.01810317 expected deaths through the birth stop
and 0.0000535851 in the 10 microsecond readout tail. Initial Ba
input stops before that tail. Conditional on the actual Cs birth
times, the chance of any new isomer decay through readout ranges
from 1.679% to 1.866%. This does not predict a deposit or trigger.
All 294 archived Cs signal groups still start after readout.

Both saved studies reopened and rendered. The equilibrium rate
conversion preserves all 16 isolated activity projections. Fifteen
still allow zero Cs. The projection assumes no in-window current
from new families and does not describe continuous readout. No
new exposure, analog replay or fit. PR 210 merged at ce29ee8 and
student-runtime-5ce363835ffc shipped.

**M5 paired inventory control.** In `m5-paired-inventory-dec15`,
protocol 8c9ecd821002b0ecfea3dde90ebf419d21e211a98ccf70e39a9678d30e9c27aa
fixed the two references, noise and one independent three-pose
exposure pair. The transport and native stores are complete.
769 Co births at 37 kBq and 3653 initial Ba deaths supplied 25
and 90 positive groups. Shared Ba and noise, no new field solve.
Keep Co B+ parent 134 and Ba A 1023 and B+ 389 as step limits.
Capture a611619ad590b9febf74af6d6552791806e52764338b1795c7c9f3c2e793870a
keeps all six readouts. B-minus is complete. A and B-plus stop
at 5705262.269390 and 2285021.082140 ns on both. Anonymous window
reconstruction returned 42/75 and 38/66 conditional positions.
A rounded PowerShell argument was caught before import. Kept
the first export and passed the declared 175193.88581432044/s
as a quoted argument with identical measured views.

Both Control estimates were sealed before comparison
0587b480a23ef7e04d2bf63fa0b2a8b10abaef6debbe81b65adbf9cfa88a994a.
The right-far (80,0,80) mm signal 80d1a17f has 72 settled
triggers and three pending. Blank c2f19022 has 64 and two.
Adding cobalt changed settled totals by 0, 1 and 7 across the
three views. Both readouts met the Ba-only limit (maxima 8.632
and 7.421 against 28.105) and all four mixed-position limits
(largest 20 against 30.842). This comparison cannot distinguish
the two inputs. The saved API and renderer passed for both.
One pair with partial time support gives no coverage or accuracy.
PR 209 merged at b96634b and student-runtime-62810fe964bd shipped.

**M5 common-readout decision.** In `common-readout-fraction-dec15/activity`
declaration 5c130edcad0188bf925b8ebc2617a6c9483fc0e19b0a7d2364a36c7916dc6c2e
gave d4054931065eeaeaa2c80a18d0c3efeb894b2efd4fbbd6307ac075ba13dbe4fb.
The single decision change across all four columns occurred just
above Cs share 0.14665590263746897 at right far. Reference 18
lost Co ordinal 1829 group 0 and gained no in-window Cs group.
Its marked and other counts changed from 33/68 to 33/67. The
saved upper rank changed from 1 to 2 of 20. Observations stayed
24/46. The lower edge is sensitive to one simulated trigger.
Control reopened the exact boundary, both counts and all joint
activity pieces. No score was reevaluated. Close this observation
including the unresolved suffix. PR 208 merged at 824ba50 and
student-runtime-363154677c46 shipped.

**M5 saved waveform contributions.** Under
`common-readout-fraction-dec15/activity/windows` the plain JSON
checkpoint failed the initial compressed reader before computation.
Declaration d9f324d4d9a6793a68afab6ebb402b994804c1a20b3cd313f8f38fa05a3457d4
gave aa7aada06389b0dad94650beac7b3919191d177e99b1e34d83aaca2077f43a1a.
NumPy 2.5.3 reproduced the original 1.26.4 preamble baselines,
34 terminal generator states and all 2025 by 34 saved digital codes.
Maximum analog superposition discrepancy was 2.78e-17 V. With the
same noise, removing Cs changed window 1 (peak 709 codes) and
windows 3, 21 and 22 by earlier tails alone (3, 4 and 2 codes).
Removing Co changed 24 windows including those three. Control
reopened all 25 and showed the 45 absent waveforms separately.
The simulation comparison follows estimation and assigns no triggers.
No acquisition replay or changes to 26/30/31. The measured source
position remains unavailable. PR 207 merged at 9292842 and
student-runtime-75939ef4ecab shipped.

**M5 coupled activities.** Under `common-readout-fraction-dec15/activity`
declaration 896dcb3dc7ff123245f3019d3de0ccac4d6db4f7e31e10b92edfd933dc120d80
gave e646f105589f1c05836d8bd29473db767f8ed060aade7230ec1fd3a46de4b188.
The 5000-parent clock constrains only the sum to 215.701 through
227.997 kBq at 95 percent marginal confidence. In the complete
fraction domain only the right-far column retains a piece, at
Cs fraction (0.14665590263746897, 0.2509671958447153]. Its Cs
projection is (31.634, 57.220] kBq and Co [161.567, 194.560)
kBq, rounded. The common sum and fraction still constrain each
pair. Higher fractions stay unresolved at every Co position,
with no Co position at pure Cs. Control reopened the 70 original
cards and matched the full projection. The renderer, endpoint
ownership and coupled sums passed. No joint coverage claim.
PR 206 merged at cec785c and student-runtime-5dc05bedf321 shipped.

**M4 report by exposure.** The saved score reader now separates
a full distance domain from retained narrower sets, misses,
unavailable or unresolved regions, and point-only results.
The original paired, cascade and matched intervals retain the full
distance range. The continuous estimate supplies only a point,
and the open prediction has no complete interval. Control still
groups those five analyses into four signals. No estimate or
score was regenerated. The local API and renderer passed on all
links. In `m4-outcomes-dec15` the separate software fixture
contains seven rows on six sets including conflicting repeats,
a missing result and a correct radius on the wrong side.
PR 205 was merged at ee217e5. The matching student package
student-runtime-5984434379c0 was published and verified.

**M4 independent evidence.** Reopened the saved comparison and
matched its five linked rows to four distinct signal exposure
sets. There are no unavailable links or shared clocks across
these four sets. The matched and continuous estimates use the
same signal. The paired point error is +12.37013394 mm and the
continuous local error is -10.76215468 mm on a different case.
Paired, cascade and matched intervals retain the whole range
and admit background alone. The prediction observation is open.
The two angular estimates share one separate signal and retain
all four endpoints and zero Co. These are different methods.
No pooled error or coverage was calculated. The exact score
links are retained in the current local holdout comparison.

**M3 implementation handoff to M4.** The radial comparison is
available on new continuous inputs. The first software check
caught the calibration view shadowing the measured view. The
corrected Control example bf8a1a41 under
`spatial-reference-windows-dec15/clock-patterns/radial/response/control`
retains the initial error log. Its two-sided trigger enters each
ray once at sqrt(7200) mm. The other A trigger is pending. The
old B-plus label admits zero to one trigger before the endpoint
and exactly one there. All 30 ray endpoints across the three
available banks and five hypotheses recover the expected class
counts. The stored result reopened and rendered. This concludes
the current software round. Unknown-strength distance remains
unresolved. Further tuning on the same data has low priority.
Advance independent M4 evidence and retain unavailable
results and original shared exposures.

**Paired radial count response.** In
`spatial-reference-windows-dec15/clock-patterns/radial/response`
declaration fd6a7a3e2c4ea0afa2ba94e745152a681ac9a7bac07b2369aa84c68f08d74ddf
gave b52db5cd36ace657dac8bb5134ab5096a50ad48fefd631ec8c7a6e31439c3644.
The four banks, five hypotheses and two rays give 40 profiles at
the nominal strengths and zero Co. A trigger intersects once at
its first solution on each ray. Only a single-sided trigger can
be fully contained, at its last radius. Both counts recover the
original five-category means at the ends of all segments.
Directly counting every alternative at each of the 1341 changes
gave a maximum absolute discrepancy of 1.34e-15 counts or less.
These curves describe measured cone geometry on training records.
They do not establish the true distance of any trigger or source.

**Measured cone export and Control.** The synthetic two-site
fixture in `spatial-reference-windows-dec15/clock-patterns/radial/control`
uses a 662 keV sum, sites (0,5,0) and (0,12,0) mm, and a scatter
cosine 5/85. Both signed crossings returned 84.85281374238572 mm,
matching sqrt(7200). The standard pattern export is unchanged.
The mixed export retained both solutions. Local Control example
7111515f kept the first trigger and its two solutions, left the
second trigger pending, and preserved the B-plus label without
inventing a radius. Additional source coordinates did not enter
the stored measurement. The local API, renderer and reopening
passed. This is a deterministic software check only.

**Continuous radial geometry.** In
`spatial-reference-windows-dec15/clock-patterns/radial` declaration
1dfb7cfdb542142e07bf39b7f42b0cd51d261850f00b7740198a87ec0cb113f2
produced 0730475b31eea88e93d5d4c63c04d619f781a6dbccc0c9b4a8327cb56e5258c6.
The 361 distinct training histories have 8292 other and 809 neither
triggers. Of 547 with finite crossings, 186 reach only the left
ray, 224 only the right and 137 both. The 2140 cone and ray pairs
give 2185 solutions including 45 double roots. The 76 paired
background controls contain 64 of the 547 crossing triggers.
Full-ray exclusive and inclusive counts agreed for every recording.
For each trigger with a crossing, the span across all stored radii
has median 0.000192738 mm and maximum 50.4035 mm. Of the 547, 527
have more than one numerically distinct radius. This includes
near-identical fitted alternatives. Neither the span nor the number
of roots measures distance uncertainty. No held sample was read.

**Finite whole-record response.** In
`spatial-reference-windows-dec15/clock-patterns/record-law` declaration
b0bd9ecc60ab4b12f2eecc2281349810aae37e302d9a2c4d5a92d131df2373a0
produced 0629f8eae7976a13ac2c66ee08cdec2f35cdde7c4c8451238281077dc67cd54c.
At A the background has 19 distinct five-count outcomes. The
left far, left near, right far and right near laws have 36, 38,
38 and 38 respectively. Every one of those outcomes occurs on
only one paired schedule within that law. These are conditional
empirical masses, not physical likelihoods. The first synthetic
check exposed a comparison of partial data to a full-clock mean.
The correction uses the mean on the same settled interval while
keeping the original arrival weights. Fixture e37168a7 verified
all 15 masses and schedule counts by direct summation, including
absent, single and repeated outcomes. Retain its first error log.
No held record or former measurement was rescored.

**Control reference table.** The new view groups the original
paired evidence across A, B-minus and B-plus. The stored synthetic
case c2a651d3 rendered with A partial, B-minus unavailable and B-plus
complete. In-memory renderer checks covered missing calibrations,
changed strengths, conflicting B-plus banks and older receipts.
No additional inference, signal simulation or scoring was performed.

**Background clock at zero Co.** Declaration
deda864dfee2c39731c1f8491a66887464b6fd88a47fc9371239f096ceab0c4d
and session 63384 in `spatial-reference-windows-dec15/clock-patterns/background`
produced 9e4477428047d2cb220cab83c35134db5dedb1da93934adc83d400b18bf65684.
The 57 reserved controls reused eight existing and 30 original
recordings. The missing 19 A records used the original background
and noise with no Co input. They accounted for 985 of 1304 accepted
triggers. There were no rejected rises. All 19 group maxima were in
the A other class. The maximum of 28.105263157895187 triggers
occurred in replicate 16, tick 326927, equal-2-0. Direct raw summation
gave 23 versus 51.105263157895. The mixed and blank maxima share
a schedule and noise, so they cannot be counted independently.
Control fixture c2a651d3 gave 12 mixed and three blank rows for
the same settled support. The empty view supplied neither. Saving,
reopening and rendering with the two distinct references passed.

**Simultaneous trigger count comparison.** Under
`spatial-reference-windows-dec15/clock-patterns/reserved`, declaration
783d1b0f232f0ed689ae5b054c1213128ca3ee3c9651149d9cc15fd8c13f84dd
and session 33904 produced
b0a48c3c12ce41a6389f9e1c962ef8c1d2eb3d36f64769c542c7a76033c33ec2.
The 19 paired groups all reached their greatest discrepancy in
the other class. Rank 19 was 30.842101061026383 triggers at tick
326927 in replicate 16, A, left near. Direct summation gave
34 versus 64.842101061026 in equal-2-0. This uses the original
37 kBq and initial Ba rate only. Different inventories prevent a
coverage claim. The Control example 88f86991 matched the original
template and produced twelve rows on two views. Example ef166438
supplied a rounded rate and correctly skipped this comparison.
The first test incorrectly expected that rounded value to match.
The test renderer needed an explicit UTF-8 read on Windows.
Both saved examples reopened and the renderer passed. No original
observations were rescored.

**Measured mixed response in Control.** Profile
46d9ac284167bad634b4b889baf669eaeb8af9c909038c3ed1680e7a0dbdae88
uses the sealed paired training timelines. In
`spatial-reference-windows-dec15/clock-patterns/control`, synthetic
case 2fc67e05 supplied one complete view, one with two committed
triggers but only one settled and one with no settled support.
The local API, stored measurements, separate inventory results,
renderer and reopening passed. Complete-view means agreed with
the sealed model to within 1e-12 counts. The recorded spreads
and paired calibration standard errors remain separate. The
fixture is outside measured observations. Forward predictions
at given rates have no inferred source position to score.

**Continuous training timelines.** In
`spatial-reference-windows-dec15/clock-patterns` declaration
85f049dd8a9b8263b87332268942764cc205203b52e42d64e390de3e5db41760
and session 21768 produced
a7c7dcd887b78328524ad2d70f8b5c94fa25849091dca4f55d8a9e48907e3159.
The 361 distinct complete recordings have 9648 accepted triggers,
none rejected. Every five-category total reassembled by sample
time and ID. The largest recorded context was 100 frames. The
open-clock rule uses the declared 4096-frame capacity, independent
of this observed maximum. In the deterministic overlap fixture
the open 220000 ns checkpoint contained four committed contexts.
The three before exclusive pivot 2803 retained their original
hashes and overlap flags after the six-context final readout.
No old signal was replayed or rescored.

**Continuous activity transfer.** In `spatial-reference-windows-dec15/transfer`,
declaration 26e90adaee960964b1ba97827ad9291fc1d1fbda2c364b55e8b9d501b9c5c9c1
produced a7a38f050b902db628816632c076aab8de27821d12b0d12c767f7b8d0407d208.
The empty-Co stratum uses every paired Ba control. Conditional
positive-Co records preserve all five measured categories together.
The nominal and zero-Co mixture identities passed in all 16 cells.
At initial Ba 175193.8858/s the common interpolation sections in
kBq are 20.413–55.454 left far, 20.951–53.851 left near,
22.037–46.392 right far and 22.765–47.136 right near.
These are training input domains. They give no inferred activity.
The probability that no unqualified parent arrives on all three
independent equal-2 clocks is 0.18136 left near and 0.19401 at the
other positions at reference rates. These are conditional simulation
bank calculations. They do not measure physical efficiency.

**Joint response with a shared initial inventory.** In
`spatial-reference-windows-dec15/paired` declaration
ca5e95c2645faeecff25597220b390508a0b9a29f953879989d9f9f00e351e94
gave 628d6ddc27fa2b6c5860551a6a432cc425840e734a59ed970bfdb0e6e57129cc.
The 76 schedules provide one Ba vector and four signed changes
each. Adding the common vector back reproduced every mixed record
and all cross-position covariances. In equal-2-0, replicates 0
(left near) and 13 (left far), one trigger at an unchanged time
went from neither segment to other. Total counts went from 71 to
85 and 61 to 64. No schedule lost total counts. All 19 zero-Co
rows retained zero change. Trigger times do not label a true photon.
At 37 kBq Co and initial Ba 175193.8858/s the local derivatives
use covariance with qualified arrival counts. Each jackknife deletion
removes the entire schedule. The training banks are separate and
these derivatives do not provide interval coverage.

**Pure initial Ba on the same clock.** In `spatial-reference-windows-dec15/background`
declaration 3ba3704fae21f2dc74c7b15959e55d9400a920815a9956ad480f673badccffc2
and session 12127 produced
5cc95e9ee4c1840368196dca8497406d3e815f11ca8b192672e5f6da73fc6e82.
Of 76 paired training controls, 19 reused their measured windows
and 40 recovered missing windows from the pre-update pure Ba records.
Only the 17 missing equal-2-0 controls needed their first readout.
All used existing currents, original timing and identical noise.
Across 1534 accepted triggers there were 217 conditional cone sets.
Joint counts (neither, left, right, both, other) were
(153,35,16,13,1317). All 19 zero-Co reference rows matched exactly.
Of 304 paired rows, 31 had unchanged totals in every category.
Neither four positions nor identical background histories count
as independent replicates. For equal-2-0 and equal-2-1, the parent
model gives no-unknown-current probabilities of 0.5152 and 0.3766
at the initial Ba reference rate. These controls condition on
qualified currents. They are not independent background measurements.

**Activity transfer.** In `spatial-reference-windows-dec15/activity`,
declaration df2af59584332c88be2e4c0d8ea8e89cee14d8ba4ff7ce8c9b815993f5c7d007
and session 49246 gave
054573ab1a71d402cd00f72c19f0f7273e7c3bd21fa92cf3fb104f79285568c2.
The qualified parent likelihood ratio is one at nominal rates.
At zero Co only 19/304 rows retain nonzero weights, on 19 of 76
training schedules. At zero initial Ba only 8 rows on two schedules
retain mass. Zero observed inputs do not imply zero physical rates.
The no-missing probability remains separate from the conditional
weights. Pre-update records add 40 reusable pure Ba traces. Only
17 schedules lack the pure Ba control. The 228 reserved rows stay
outside these training calculations.

**Anonymous continuous angular input.** Control profile
68aab2aac338c258bc3073c90301bc51206ec978db3effe09fb7e44bb3cda654
links the sealed whole-record spatial model. In
`spatial-reference-windows-dec15/control`, the measured export
preserved the input watermark and rejected no accepted triggers
on the software fixture. The first fixture script referenced an
incorrect helper for the post-check after saving the closed result.
The corrected alias reused the saved result. HTTP, retrieval,
rendering and scoring checks passed for closed 4a2a64f1 and open
5b4889a2. Truth labels were stripped before inference. Duplicate
inputs returned existing results unchanged and shared clocks
did not enter the independent count. Both test cases were archived
outside the measured observation folder. No new physical result.

**Continuous spatial projection.** In `spatial-reference-windows-dec15/prediction`
declaration e02b347f73b988df697cca4e6cc0c4083e0dc6fd9f777b01470b2137566aa52b
produced fed094929373e19c92b787401a96a5a0f395005fae75da6935867f4903248c8a.
The original design and schedule deletion used five pattern totals
per complete recording. Reserved rank 19/19 gave 3.081980727871.
A left-far reference mean remains outside training support.
The 19 groups were previously used. They provide no new evidence
of coverage for different activities, real hardware or missing inputs.

In `spatial-mixed-clock-dec15/response` declaration
8ee700a1b8958f4ffee96d69c35aa6d2e41750a7a82be26ce5da3da631389625
produced eaa99eb061db41675d1bfdb1f67119b62a015874dcdf486e36f11adef072518f.
The confirmed vectors (neither, left, right, both, other) are
(5,0,0,0,38), (0,0,1,0,0) and (4,1,1,0,17). Only B-plus is
complete. Eliminating both unknown full-view responses while
retaining all training domains leaves 56.5685 to 113.1371 mm on
both sides. Ba alone remains possible. No estimate, coverage or
physical completion is implied. The Control API and rendering
reopened all counts and all 20 full segments under the saved
link f2c584860bf46428e7fec1ec4fb807bc5c870cb9b3892214147e7fab6d63888c.

**Continuous calibration geometry.** In `spatial-reference-windows-dec15/angles`,
declaration d69ea1fd242c81ce53e85678a77c825ee6f2f7afe8677082407a029f473aaab2
and session 61163 produced
b98047207c00e5afb939596d5a34e26268fdad9f722ebb8164cb0e522e925621.
The two-pole measured fit returned 2290 conditional cone sets,
210 failed allocations, 17 incomplete alternatives and 38 overlapping
contexts. Of the 2290, 1333 have no intersection with either finite
source segment, 301 intersect only left, 436 only right and 220
both. The remaining 13112 of 15402 triggers belong to other, including
the 265 unresolved candidate windows. Every distinct recording is
kept whole. No photon identity or unique source follows from a hit.

**Sparse continuous calibration.** In `spatial-reference-windows-dec15`
the synthetic check recovered all five original context hashes,
measured values, overlaps and clipped final window. Declaration
df454215542d5497976648a79f12c26bff12760f030fdf602ff9086ce5386e30
and session 65901 produced
e96e48364334e946134a8ef5dd05ade9255ef81bfb29fff2429186234c630ec3.
All 2555 two-cell contexts matched the original stored trigger
fields exactly. The original calibration did not save their raw
bytes. Recovery used 892172 local support frames with the original
preamble, paired ADC noise stream and both pole histories, without
repeating transport, drift or the complete readouts. Across the
531 distinct closed recordings 15402 triggers were accepted and
none rejected. Keep the 38 shared contexts, the shared empty Co
recording, 304 training rows and all 228 reserved rows. No new
independent comparison follows.

**Control mixed readout.** Saved link
97938f1dfa9a87e46dadd35af3604083a55b20018c27ca276626c6a99243b943
matches the same original Co and initial Ba native responses and
angular cohort. Local HTTP and renderer checks under
`spatial-mixed-clock-dec15` reopened 43/1/23 committed triggers,
two unknown full counts, 38/12 measured single/double fits,
15 boundary solutions and 17 unavailable windows. The history
comparison has its own columns. No additional independent trial.

**Measured continuous positions.** In `spatial-mixed-clock-dec15/positions`,
declaration e0aa47c12a80e76af40d7aa594c1f39fe40335cc90219f248bd21adce1721b01
and session 73178 produced
1e9f7426b3fff5479ab47870743f391fdc4ac2d2da431b1aa10156057c31ef77.
The measured samples alone gave 31/1/18 conditional strip-center
fits in A/B-minus/B-plus. Each contact has 29 samples and two free
signed pole states (50000 and 20 ns). Orthogonal projection agreed
with explicit subtraction for every saved mode. This removes tails
of finished currents only. The 38 singles and 12 doubles had median
projected RMS over the original samples of 111.35 and 208.98
microvolts. Nominal noise is 15 microvolts. Fifteen best fits hit
depth limits. Keep all 100 alternate starts and six incompatible
branches including both for A 15. There are 14 unqualified energies,
one larger topology, one failed allocation and one missing center
(A 40, cell 2/31). The fitted positions are conditional crystal
coordinates. They give no calibrated source error or photon labels.

**Continuous sample response.** In `spatial-mixed-clock-dec15`,
anonymous samples 42d28653a5f0b06540e134b055ef4877c32eed11c55b3f40732be2ec673ad0c6
give 1247/29/667 distinct ADC frames with 34 contacts per frame.
All 67 windows reproduced their original signed bytes. In `forward`,
declaration 895edfabdd4ec45f3dd03f083a94d59ccc722e6e674d64dc26784c249d9d5a49
and session 27856 gave
49201b354493a9dfa0df13201aae3d40c92ef376ce68e88e79f55261d4dc4818.
The sealed histories use 46/1/23 groups before each view's horizon.
On the retained frames both pole calculations agree within
2.78e-17 V. Of 66062 codes, 10759 receive a contribution greater
in magnitude than one LSB from currents already ended at the first
sample of the connected span. Carried RMS is 4.512/0/3.412 mV.
The full predicted voltage differs from the measured codes by
15.172/14.797/15.132 microvolts RMS. No rail codes. The known
history is used solely to check the forward model. No selection
normalizer, source probability or location estimate follows.

**Continuous mixed capture.** In `spatial-mixed-clock-dec15` declaration
a3f7a08d5a07f500c56d7e8bb7d01a1ca574e51be5033da259f3fefd1264b500,
schedule 98d0aadc59809aa7a6a32af2eae83318ffd4ead396e00b32050e86758896af1e,
readout 5757c77539259bc12947136fec49568e9120ff27ca7491ee934a74ed80382ad3.
The new recorder matched the original cards, ADC digests and full
checkpoints on complete and interrupted synthetic inputs. The first
continuous readout of the angular cohort reuses 23 Co and 76 initial
Ba native groups. It is the same exposure as the isolated result.
No transport, drift or past continuous recording was repeated.

A has 43 committed triggers before the 6153118.754794 ns watermark.
B-minus has one before 389716.264857 ns and another missing current
at 2056271.379121 ns. B-plus completed with 23 triggers in
6766756.756757 ns. All 67 signed windows were captured. The measured
contexts do not overlap here. Two analog pole states still connect
separated windows. Both open views have unknown full counts.

**Mixed waveform input.** The streaming observer in
`gegi_spatial_stream.py` uses the measured context callback.
The software fixture in `spatial-input-dec15/stream/check.py`
saved four committed triggers at the open 40000 ns watermark and
resumed at 7 ns phase. The first three contexts overlap. At 70000 ns
five triggers were present. Four complete 34-channel windows matched
the saved-window reader exactly. The fifth extended past live time.
This was a deterministic software check only. No existing exposure
was replayed. Integration with future mixed readouts remains open.

**M4 angular result.** Under `angular-holdout-dec15` native sessions
70870 and 19745 gave 23/23 Co and 73/76 initial Ba responses.
The original Ba groups at events 1101, 1296 and 1571 stopped at
the drift limit. Measurement 53518 gave 52/17/23 known triggers
and 1/2/0 unknown currents. Export 70731 produced anonymous input
6cb96b61cd5a13e506d74155b339b259f406ee249f5fe851bfcae62a4a62b8d1.
Of 17 eligible windows, 16 had complete angles. Both estimates
were sealed in `fit/COMPLETE.json` at
0599761d49dac4d53cdde6c1e354ed1c348639a1bdbcdceb2824f3a9b2e1c9d1
before joining truth in `scores.json`
701430a569e31a1afc06193133b4cbc8edf7b74fd4c56d83656ffeeaf1a5d264.

Both nominal fits picked right far at [80,0,80] mm (113.1371 mm),
the configured point. Co estimates were 41.778 and 43.150 kBq
against 37 kBq. Both near points have zero nominal support for
the transverse observations. Both outer projections retain every
point at positive Co and allow background alone. Conditional on
right far, both Co projections cover 0 to 94.808 kBq. This is one
discrete endpoint case with shared data. It provides no estimate
of resolution or coverage. Local HTTP and scripted Control checks
reopened both fits and all counts. No further endpoint draws.

**M4 angular simulation.** One prospective isolated measurement
in `angular-holdout-dec15`. Fixed the software and endpoint selection
with protocol 29f34d72f3e8030c0bcec366e2eb755f4dc7017e716ab9e817c18bfb251276c1
and declaration 17c2107cdb3d29cdaaa9317a103b927f8724ab2e1590e12456963a0b715ff444.
Session 61618 produced transport
0707df30a99e4d50fde7f5524c06e5b6311b20bdddb1c53653c9b28e5d4130a8.
A, B-minus and B-plus have 249/231/230 Co parents and 1224/1211/1193
initial Ba deaths. 23 and 76 groups have positive deposits. Both
native plans are prepared. Preserve the 687 and 3552 physical zeros.
The endpoint declaration uses the original acquisition law and the
new signed angular calibration. Earlier off-grid declarations retain
their own source identity and separate non-knot condition.

**Angular export.** `gegi_spatial_observation.py` recovers anonymous
two-cell windows from isolated measurements. Session 47589 tested
the fitted and encoded stages with a synthetic 34-contact window
from cells (3,23) and (4,29) in the existing six-cell bundle.
Three fitted modes gave one paired neither mark. The fixture kept
another trigger without geometry, an unknown and an empty view.
This does not exercise the independent native-store reader.

**Angular Control display.** The saved local link
`spatial-angular-endpoints.json` matches the original parallax inputs.
Local HTTP retrieval and scripted rendering verified all eight sets
of positive-Co positions, both empty cells and separate background
decisions. Control receives aggregate model results only.

**Angular likelihood.** `spatial-input-dec15/angular/endpoints`,
declaration f14d4153c3134877c2d351817dd11a3c3176ecdf400b89cb8f8df778dc2bbbb0,
result ea2c57d87f95bf39822c2d6c12be20f44533c8388b5c435b4d31aeff302c3efe.
Use 37 kBq and the integrated mean Ba rate 175191.206546/s over
6.756756757 ms per view. These are exact model means. The nominal
two-rate profiles recover their inputs. Including calibration bounds
with both rates free, left far retains left far, left near and right
near for centers and both left endpoints for transverse. Right far
retains right far and left near in both. Either near center admits
Ba alone for both models. With positive Co, the transverse near means
keep only the generating point under the exact empirical zero cells.
The zeros are B-plus right-only for left near and B-minus left-only
for right near. No observed exclusion follows. All 25 feasible
witnesses were checked against all rate bounds and exact means
(maximum cell discrepancy 1.12e-16). Paired and empty software
fixtures, the unknown count and repeated alternatives were verified.
No old measurement was scored.

**Joint angular response.** Under `spatial-input-dec15/angular/response`,
declaration 715592eb28f9ecff0baf4a7f0ec3beeef3140b82dc777ec628953ece6f93e7cc
and session 63683 gave
d5c04be9bc2b15d9307280062f99aafca1bac1ed0bf6d6aca5b8c83b94c0a05b.
All 15 pose columns are sealed. A signed cone meets neither finite
segment, one side or both, with other triggers kept separately.
The 20015 roots across both models and all views include 167 cases
of two roots for a single cone and segment. Maximum angle mismatch
was 2.36e-11 degrees on reopening. Tangency and false opposite-cone
checks also passed. At pose A the centered right-near archive has
232 left-only, 804 right-only, 140 both and 2599 neither among 3775
usable records. Another 18637 lack complete angles. The 397 unresolved
currents remain in the bounds. Nominal masses vanish in 15 of 150
cells. Keep all upper limits. The 95% simultaneous allocation uses
686 tails at 1/13720, including one future three-view measurement.
No inference from treating crossings or repeated poses as independent.

**Measured cone inputs.** Under `spatial-input-dec15/angular/initial`,
declaration 593bc32f09625fad2d337b04d61aa053bf30f5ce11c676a575373832fa92a422
and session 45471 gave
e5f63251ec81548d4400b51f600e06beed84e98181bd3ad7c0a6edcdc83fba7c.
The existing axial responses covered 136 modes in 48 initial Ba parents.
In `angular` declaration
97e1c49ffb87826d1f5fd85fa12e71db747fe7a99aba64073df038f2432ca71d
and session 90656 gave
c4d425635a2cc136a35e82b20a1e9b517f2a2d6372a9fdc8b29c42da809f098a.
All 23800 known isolated triggers are represented across eight Co
columns and three pooled Ba views. 5421 have detailed records and
18379 remain in linked other-trigger totals. Of 69126 energy and
order combinations on 11521 modes, 48274 passed nominal kinematics.
Four parents have incomplete center modes and five have incomplete
transverse modes. Usable sets number 4034 and 4033. Session 91322
checked all detailed identities and waveform hashes, 48208 centered
finite residuals against prior cones and 48196 transverse parallel
residuals by independent vector angles. No truth selection or new data.

**Within-strip fits.** Under `spatial-input-dec15/lateral/axes`,
declaration 5ae160ac0099958bb86b21f06f99c72bd2c61c0408c108aeac6811de25cd8035
and session 89493 gave
614738c8adccdd547ff480d9fac8c8db9685771da9af2c67aa03b0777e0361cc.
The original 34-channel residual was checked before solving four
bounded transverse offsets. All 3990 parents are retained in 37 parts.
Of 11385 original mode entries, four were unconverged and two have
unresolved linear systems. All 11379 estimates were verified across
the 16 signs and physical bounds. 4765 reached a displacement limit.
No truth, energy, depth or onset adjustment entered these fits.

In `lateral/comparison` declaration
97cca02fc083d45f4740d973e86cc6cae911e4ffffefc7f3998a9d75f2d8bcd3
and result 0b38a489aff0f189f846c1a184b25f88f5417c036d9073f84eafccc7ffcac92e
retain the original 2040 reference pairs. The measured optimum gives
1180 smaller and 859 larger geometric angle errors, one unavailable
at cross-plus-160 and 887 at a limit. Weighted medians in degrees
before to after are 6.258 to 1.741 left near, 12.741 to 2.556 left far,
7.228 to 5.570 right near and 3.005 to 8.161 right far. Right far
has only 19 pairs and its weighted median waveform RMS decreased
from 38.38 to 21.76 ADC codes despite worse geometric error. Keep
both results. These are matched reference geometries, not blind
range estimates. Local HTTP and scripted Control display verified
all eight results. No dense grid, additional exposures or tuning.

**Within-strip response.** The six previously calibrated crossings
have both cells for three of the 3990 conditional measurements. There
are 219 with one and 3768 with neither. The corrected bundle under
`blind-position-dec01` matches the current center checksum.
Declaration e9eb75862903297f143f8fed656d5e6b29d802c30563bbe727a34850d52e250f
in `spatial-input-dec15/lateral` retains all 72 existing axial nodes.
Plan 4adf7b747f88cf1443d2eccc75844fd0748fcf53c80c772fadaf57c4692f6121
and session 8840 collected 2520 missing 34-contact responses in
242.32 s. All qualified. Result
bd12f3f563ad438100ee38010b22d89dae97ca57c5f0a448298319089cf6b54f
matches the original corrected detector and field. Each of the
210 additional cells uses four individual axial offsets of 0.4 pitch
at −5, 0, 5 mm with 500 keV injection. No new field solve, particle
transport or acquisition. Preserve original holdouts and other grids.

**Measured geometry and photon origins.** In `spatial-input-dec15/origin-response`,
declaration fcab5c2e90d7bf0a7d505b234a44e5d26e3a65c7d637cd755605593881e5c45e
and session 59600 gave result
a5ffee1451347a3126c84e6ae45b107ae3a8ec73734315e3ac17e37a98ae53bf.
Of 3986 comparable parents, 2040 have a matched pair of consecutive
photon origins. There are 851 with more than two origins, 564 with
one, 197 with multiple contributing photons, 123 incomplete, 119
split collections and 92 nonconsecutive or gapped. These are raw
calibration counts. Left near/far, right near/far have 21/51, 22/62,
1949/3775 and 19/46 paired parents respectively. Weighted medians for
the right-near subset give a 6.472 degree change between the two
source endpoints and a 7.228 degree absolute geometric error. Fixed
lateral coordinates alone give 5.687 degrees and fitted depths alone
2.332 degrees. These separate medians do not add. All reference angles
and shifts checked with independent vector cross products. Control
reopened all eight summaries over local HTTP and in scripted rendering.
Use known order and cell labels for calibration only. No source error
or independently measured resolution follows.

**Photon histories and terminal charge.** In `spatial-input-dec15/histories`,
declaration 11e83a40da36f9e70405a61ab8e39dd421ee5c9ac6927a79404c5a9a8f1ebb0b
and session 63012 closed all 14 paired components. The first archive
block stopped because the historical decay_photons field also includes
secondary photons. Recovery
69b0feacc4fe4d96b4aefa12c1aa832ad7af92f9019f5a39adfc937c888d4282
and session 49789 retained the original checkpoints, verified all
photon IDs and processes and used RadioactiveDecay for archive roots.
Result 62ea74d19f1dc28a750dfd569952fb9eeb46ee06fc1e936d12932eba249f0faf
covers 3986 comparable parents. All 155226 positive Ge steps checked
against the input, family energy and actual terminal contact rows.
Of 8422 original photon steps contributing energy via their families,
ten have no local photon deposit. Preserve all other chords and the
123 parents with unassigned contributions. No new transport or drift.
A parent, a deposit, an interaction origin and a collector pair are
different objects. Never use simulated origins as measurement input.

**Frozen spatial records and both cobalt lines.** Declaration
aaccf7a7cbc465364bcd0998d86c372047017b36dc84b954c65ccdb2f4aa6aaf
in `spatial-input-dec15/cascade` gave result
993b7f046453bb9413b87f02de75cc4473446adc4dc2c6d6256133f9284c624f.
The join used only calibration, after measurement and angle comparison.
There are no unknown track categories in the direct or guided ledgers.
At left near/far and right near/far the two-line contributions among
comparable parents are 8/51, 23/62, 164/3775 and 7/46. With the
original weights these are 2.244%, 1.624%, 4.344% and 0.557%.
Cross minus 160/200 and plus 160/200 give 2/13, 0/19, 0/6 and
1/14 with weighted fractions 0.662%, 0, 0 and 0.448%. These are
finite calibration estimates only. In the right-near archive 483 of
22412 first triggers have both line families depositing in Ge and 16
additional two-line cases have unresolved currents. No cell assignment
or single-photon purity follows. Preserve all original histories.

**Finite spatial calibration.** In `spatial-input-dec15/parallax/calibration`
declaration 2c6a68a3db2c7180cdbd1d3fab3fecaf992052e69aa480a650ca3fb5760f6c67
and result 32a6bd06191eb0e7e34243e0584f0939e5a574c9a64a59d63552aa70c3c88dfe
retain 172 marginal bands, 344 tails at 1/6880 for the spatial
analysis alone. The left allows a common split. The right cross-pose
identity failed on two initial Ba marks, ambiguous to far and near
to ambiguous. Preserve this failure. In `transfer`, declaration
e121b3288156591d222f10ac53c6db6e5bb50bc81af936a1da931f8a65b8b1a7
and result b26c8cf81fdb1f1c38de82f0c8cfcaa61b41373813a7f8dfc7da3a9cd063a17d
use exactly those bands and retain the left construction. A separate
common transition for each right cross-pose center class also works.
All 172 cells and all unchanged center totals checked. Both known rays
separately admit zero extra information from this vertex sign in the
outer sets, including initial Ba. No joint two-ray, energy-resolved
or continuous waveform equivalence follows. Control reopens the
result with its fixed-sample comparison. The scripted display test
initially misdecoded the separator in its copied fixture. The UTF-8
fixture verified both conclusions, six views and 18 distributions.

**Finite-vertex parallax.** In `spatial-input-dec15/parallax` the first
declaration b9c805500c2eb7c92bc76ffc774ba4a0dbc1d5ee17730c6a32a84d0242466bcb
stopped before any cone comparison. The direct count covers only one
stratum. Declaration a797b849303a994c9b6a3358a20c0de092a5237cdd12ec6cf50a500db0e2d6ce
checks that count and uses the combined first-trigger count with
unchanged mass. Result
5faa233ac2db10041b732963644d07fecf86ecb3b1f11252d6cf3b8972eaa25b
compares nominal near and far responses at each side and pose. At A
the centered to joint total variations are 0.133228 to 0.143175
on the left and 0.018433 to 0.020713 on the right. The added separation
is at least 0.009523 and 0.001715 under arbitrary missing currents
at fixed calibration. Reversed columns give the same comparison.
Both cross-pose gains are zero. Control links the local result via
`.local/gegi-saved-inputs/spatial-response.json`. Local HTTP and
scripted display checks reopened six comparisons and 18 distributions.
No sampling error, continuous inference or held-out error is measured.

**Right-near archive and initial barium.** In `spatial-input-dec15`,
archive declaration ea6621a51ae3c0d22687df99efa6223ed900a15358c3b27ead9d83aa2021d9b9
and session 87730 processed all 30 original Co blocks. Result
ef112a7eb04216a264c1e5684e180fd6397d590a10afe3a21076e6a8e1932cfc
keeps 300000 parents, 276662 zeros, 529 quiet and 397 unknown.
Of 22412 first triggers, 4286 candidates gave 3779 conditional
positions, 425 allocation failures and 82 incomplete fits.
Background declaration
6a06fceb9c31c5169900e8fff7da5ff9fb4e3a10e842705a85400a3ac72d4783
and session 86427 used those same rules on all 12 initial inventories.
Result f7f9932764508911cd905aebd3acdfe0da787a56cf3914765564aa4071c67796
keeps 14328 deaths, 13993 zeros, 23 quiet, five unknown and 307 first
triggers. Of 54 candidates, 48 yielded conditional positions, five
failed allocation and one was incomplete. Preserve all non-candidates
and the original ADC identities. These are isolated calibration inputs.

**Measured two-cell alternatives.** In `spatial-input-dec15/sites`
declaration 5d35ff7b94827758103143520cbe0bafa11b712ec31b6cee3974bd7658dad589
and session 29471 used the 216 corrected centers and both original
Co line energies. Result
6211ab36aa57059c8df5cf98ba7e2cbb756a146557247bbcd820635c62f125fe
preserves the 1081 first triggers. Among 241 distinct or shared
two-cell candidates, 211 gave conditional positions, 22 failed
allocation and eight require missing centers. Of 372 branches
153 failed energy checks. The missing cells are (13,33) and (14,19)
twice each plus (4,18), (3,32), (2,31) and (13,18) once each.
All 605 fitted modes include both orders. Verified unit axes and
vertices for 885 measured-sum and 1604 escape cones. The per-branch
best RMS over all ADC codes was 3.81–170.20, median 51.78 codes.
The lateral coordinates are fixed strip centers. No single-photon
assignment, independent sample count or source position follows.

**Measured isolated spatial inputs.** In `spatial-input-dec15`
declaration f07c7f72eca6ae5cf913c41a85a4df3ee3a46d97aa36f972f0af491e9760a465
stopped in 55228 before the first checkpoint. The ledger's importance
multiplier requires division by 500 to match the saved parent mass.
Session 73093 retained cross-minus-160 before the two earlier cross
stores were located through the original off-axis clock. Declaration
189199c5a09e63044dcc01a1d1d25a998292f447f14b6c1ce4060fdf9c1ef342
and session 37055 reused the first column. Result
30dd4a334bbfa06f3a1a9439c2246766fa6b79fa44c35009ca8175cf4a7407bc
contains all seven direct and complementary columns. All 1081 first
triggers matched the complete ADC digests. Their 34 by 29 short
windows also decoded and matched. Preserve 3692 silent, 23 quiet,
12 unknown and 33 masked entries. Of 821 qualified records, 131 have
two strips on each face, 110 have one shared face, 484 have one strip
per face and 96 have higher multiplicity. No new particle or drift run.

**Free-rate range ambiguity.** The same center calculation with
different feasible rates per candidate is sealed. Declaration
60177b37d3c9e0719ed55a90835fe8ff12e7a9cf4d5d89fef3b9f68d8418ebe4
and result 6271d291aace6e04e29b543a3a8b5c3234f771f745ced904fc3a0f050ea1aefe
are under `continuous-uncertainty-dec15/centers`. For every nominal
source on either ray the full correct ray survives. Both entire rays
survive for true distances 56.5685–111.1320 mm on the left and
60.3884–103.5693 mm on the right. The 20 by 22 projection retained
435 nonempty intervals and five empty ones. An independent check
of 870 ends, 6090 coordinate residuals and the hulls found a maximum
standardized discrepancy of 2.50165408425336 and a maximum numerical
hull excess of 7.11e-15. Left nominal strengths alone span 2.2741
scales. The right solutions at all same-ray endpoints have positive
Co. Right far admits right near at 43.1105 kBq and 166744.89 initial
Ba decays/s. All statements concern the calibrated mean model at
fixed band width. No measurement was refit and no physical resolution
or required exposure follows. End that comparison.

**Continuous model centers.** In `continuous-uncertainty-dec15/centers`
declaration c95760e9a69c8dc603e628e77d4269dbec2a0616967e5bf8a8b8596bb3c11118
fixed the 37 kBq and initial 175193.8858/s reference strengths, the
22 knots and the original seven coordinates. All nominal response
centers satisfy their training hulls. The largest coordinate span is
3.440111 scales at B-plus against 2.501654 allowed. No single pair
of strengths explains every center at every candidate. This stronger
condition differs from the actual free-rate problem. Result
d2cbd598ea3be069f8501146d5ed6e5f6c0a07d7de24e31b0bb475fd37e4641a.

**Incomplete-view limits.** New predictive imports keep the full
result unavailable when any view is open. A separate outer set
eliminates the unrestricted coordinates of the open records and
keeps all original input hulls. Training-only software fixtures
in `continuous-uncertainty-dec15` used the first training trace of
each pose. The complete, two-view and one-view calculations retained
all 20 segments and allowed zero Co. Every distance and activity
interval contained its counterpart before dropping a view. With no
complete view the outer calculation is unavailable. Control import,
reopening, scoring and display were checked in session 32432. No
held-out data were processed or replaced.

**First independent whole-record prediction.** In
`prediction-holdout-dec15`, protocol
bea9cd4225c0ace16a139dcbfc0e8e152c026559e665693fcf7020c2593110a9
and declaration a04d517670874e6321ceb78b45866765914b76dc3372b55004d72373f2c13fda
fixed one signal and its noise at source a10f7a0552f0. Session 61442
transported 245/223/252 Co parents and 1145/1207/1180 initial Ba
decays. Native sessions 35121 and 65584 qualified 24/26 and 81/81
groups. At A the unresolved Co parents 91 and 110 reached the step
limit at 27 electron endpoints on y = 45, z = 5.5 mm and 13 hole
endpoints at z = 5.447–5.500 mm respectively. No contact was assigned.
The 69/21/17 schedule was saved before a state-file sharing error.
The pending state was verified and installed without replay.
Session 74277 left A open at 2584138.907 ns with 29 committed
triggers. The second missing onset was 2955926.896 ns. B-minus
and B-plus closed at 20 and 17. Control sealed 8ba27a70 as open
(3807400e1762b27c56d86eb7e4fcf76d75584ca3054f9d5f916b296f0cc7130a)
before reading truth, right 97.676315 mm. Score
710866932bb2d40ab5d9a08e67cb8adcd6a736722e625a02ffe87fc0af12b7bd
counts one unknown and no hits or misses. No distance is estimated.
Reopened and displayed through Control. No replacement sample.

**M4 comparisons.** Control grouped five scored analyses by four
distinct signal exposure sets. The two matched results share one
signal even though only one uses a separate blank. The earlier
paired and cascade continuous records are open. Their linked results
stay with the original signals. The comparison request and rendering
were checked without changing saved records or invoking a fit.

**Whole-record inversion and Control.** The separate prediction
method shares the measured continuous template. All three training
hulls constrain one common pair of rates. Both source rays retain
all compatible segments and unresolved projections. The result
includes the initial Ba rate and an upper bound on the mean number
of unavailable inputs. The model conditions on qualified currents.
In `continuous-uncertainty-dec15`, 60 synthetic centers retained
their input rates and distances. Collapsing the bands for a purely
algebraic check gave maximum error 2.85e-14 mm or less. High inputs
were outside support and incompatible centers returned an empty set.
Two artificial Control imports (open and outside support) preserved
all unknowns, excluded duplicate observations from the unshared
score and reopened unchanged. Both displays were checked. These
checks provide no measured accuracy evidence.

**Whole-record predictive calibration.** Under
`continuous-uncertainty-dec15` declaration
878799dcdd3873b2c70a46e270f8049672f2323bb00ade4dfe09770c11d9000b
the 532 reference rows cover 531 distinct recordings on 133 schedules.
The shared empty-input recording stays within one schedule. Training
uses 19/19/38 schedules at A/B-minus/B-plus, totaling 304 rows.
The last complete cohort equal-3 provides the other 228 rows in
19 three-view blocks. The maximum standardized error is 2.5016540843
at order 19. Retain the outside-hull A left-far mean. Prediction
a4287ed73f1105bfb433c57f39add658956d9d04eeafd00eae812af31deaa033
keeps the whole-exposure and delete-schedule calibration scales
separate. Direct kernel sums checked all 57 pose maxima to within
8.35e-12 and confirmed 133 distinct noise seeds (verification
224f04a43845aac5075b37b5c503c78f0e22481b7e17c1d3c5f1a227020ea454).
The reference ensemble was used previously. No claim of independent
coverage, transfer across activities or new measurement follows.

**First independent matched observation.** In `matched-holdout-dec15`
protocol 249aac5e6f8ec780aee82e09649b3613d952b7bcd5eb8c8edc33f4991caa3675
and declaration 95775fb4c6adfe48d2d9b56a6163170a6e0fc01285c81c182c6935ea8697d7c4
froze one new signal at source 71aaef236e82. Transport 60226
gave 257/264/245 Co parents and 1184/1165/1205 initial Ba decays.
Sessions 52419 and 49760 qualified all 15 Co and 77 Ba groups.
Reduction 95899 gave 62/13/7 isolated first triggers, no unknowns.
The independent control has 48/9/7 with two unknowns on A. Control
saved 1942cc05 and sealed
6e99276ebdfb45232a623e38c74faf06610650e970f56335ed5c7809e1908976.
Both full rays and zero Co remain possible in all 20 segments.
Score ccd612d00a0199b005d60464a21315ad5aab8a815da1f58a67194447a07980ba
retains the true point but provides no distance resolution.

**Same clocks, continuous electronics.** After the isolated seal
and before comparison with truth, declaration
33bee26e7dc8b23f4acda2e6d322f088610f9d6d8833e51883864ae6e35318e1
bound the original 92 groups and three readout seeds. Session
27136 recorded 60/13/8 accepted triggers on the 68/13/11 scheduled
inputs. All three exposure windows closed. Control saved 74949288 and
sealed a1b9abbc1fefcecd08138d3617cb5f3b909ffbfbdefcb864ba6c7eafdcd00c86
using the separate 532-row continuous calibration. The blank is
specific to the isolated method. Score
0e23163fe033a20a88da2fe7da2ac0419c29c9f1ce0c409724d02f56c41bf85c
gives right 78.5288 mm against right 89.2910 mm, signed error
−10.7622 mm. All three fitted inputs are within their calibration
hulls. The Co fit is 21.9604 kBq against 37 kBq. The initial Ba
fit is 165750.3/s. Both validation reports reopened through Control.
These are two analyses of one acquisition. No interval or empirical
resolution follows from a single continuous estimate.

**Joint independent background input.** Under `matched-ba-rates-dec15`
declaration 9565f2777b185132ee66cb5891308797ce5b3c87b6db3183677d4c3b345eea4a
bound the original interior-r54 Ba-only observation. All 71 readout
records matched, preserving 48/9/7 triggers and 2/0/0 unknowns at
6.7567567568 ms per pose. Blank
1f4334becf46a24d36a9c449d1ac1f30a9d29654c5c0f65ef74a87b49494647d
projects to 61,690.05–310,006.33 mean decays/s. Algebraic elimination
reproduced both endpoints. Place the 36 original measurement tails
equally across primary and blank measurements with the same mean
Ba counts for each pose. Control's separate matched option and the
holdout roster preserve shared blank identities. Upload, saved reopen,
render and an empty joint region were verified on an artificial signal.
Use only for new measurements disjoint from these three Ba clocks.

**Remaining ambiguity.** Declaration
1a2a4eb9a2d41f5564d1e1f79789785248c30222cda3e105f275c72004e0a706
bound the left witness and blank. Result
5343a74fa06dcfe6ba8c46048eea79e3c21ad36c2e899a62cd26903eaaf28e10
intersects all 36 measured blank intervals for a common near Co
scale of 97,594.78–119,962.77 Bq. Inserting the midpoint into the
two sets of 210 joint inequalities gave maximum excess 1.43e-14
counts or less (262fb9c6cd72cd1e4b7a96104f3c2a22477cb5effc9816dafd317cbb907cc85d).
This tests equality of the primary rates with finite blank limits.
Blank expectations differ. The constructed scale is not the 37 kBq
case. No historical estimate was recomputed.

**Exact endpoint rates with both strengths free.** In
`cascade-endpoint-rates-dec15`, declaration
980be35a10ccc1acc9bb2e405cc0a93808bff732895ff9d3e83666a6c1b406af
precedes result 85378cb8148e777e926d5b4d299e76cbb3489c58f1cc85acb99c36393294cde8.
An independent decimal and rational check
bac134b1022bde67855d57d2b4b385bb25571d9659a625fd8cc1b38cdbbaf1d5
verified all 66 intervals, 42 differences and 15 identical left
rates at 56.5685 and 113.1371 mm. Near Co and Ba (1,1) and far
(0.5,2.56446105) use one shared response. In this outer set the
worst-case mean absolute distance error of a point estimator is
at least 28.2843 mm. Equality requires a Ba difference of at least
0.387728 times the sum of Co strengths. On the right equality
would require an above fraction at most 0.118149 against a calibrated
minimum of 0.390052. See tools/M3_SOURCE_LOCALIZATION.md. Applies
only to the isolated five-category model. No acquired cases entered
this check and no physical resolution was estimated.

**Anonymous continuous export.** The original paired and cascade
readouts yielded 72/33/2 and 46/15/25 committed cards in
`observation-control-dec15/stream`. The final paired view and first
cascade view remain open. All 193 cards and missing onsets matched
field by field, including 133 noncandidates, 34 guard records and 38
unknown energies. These categories overlap. No source coordinates,
parent labels or new fits were used in the comparison.

**Continuous verification outcomes.** The M4 scorer now accepts
saved continuous imports as a separate method. It reports errors
for unique local estimates and extrapolations separately. A software
roster with an open case, a zero-Co case, a repeated open case and a
missing result retained four rows, two unshared, with no error mean.
Two additional artificial point errors were checked algebraically,
alongside tied and unidentified cases. Both isolated fixture regions
retain their earlier counts. No archived observation was refit or
rescored. No continuous interval coverage is available.

**Measured continuous import.** Control now accepts independent
three-view trigger records against the existing 532-row response
0309a5698966373646fcd618c89c348ba9d04308d58d03e867fe63ae96cad4e8.
It exposes the calibrated template, strips truth labels before
storage, and uses the original continuous solver. Two software
fixtures under `observation-control-dec15/stream` passed local HTTP
upload, reopen, exact reuse and display. The open fixture retained
its 50,000 ns missing onset. The closed fixture returned zero cobalt.
The renderer separately displayed tied and extrapolated positions.
These artificial inputs are outside the measurement inventory and
supply no new distance or validation result.

**Open recordings in Control.** The three-view panel links all seven
original checkpoints to their extensions. The local HTTP route and
renderer reopened the two validation cases separately, each with its
own 50 extra frames and unchanged receipt, result and committed count.
The additional trigger belongs to the older mixed record equal-4-2.
No newly committed card enters a sealed estimate.

**Open readout extension.** In `unfinished-clock-dec15/readout`,
declaration 8543121f650b86af87796ccdf94e817dd90e4d4ebc3e817ae2b05dc32fb25729
bound seven distinct original checkpoints. Result
bb2fd2a2d929768715484843d70df0f322eb7654023bf4b693af5aaef7f5fb86
adds 349 frames before their respective limits. An independent
piecewise-current solution with the saved two-pole carry and channel
noise matched all 11,866 ADC codes exactly (verification
f20cfe85c590e30da0f74fe7addddfd8c86207740e336b33956dc15a8c8b1523).
Only equal-4-2 added a committed candidate, ID 2 at 1,841,240 ns,
before the 1,841,247.527 ns arrival. Guard collection and an unsettled
slow plateau leave its energy unknown. All seven records remain open.
For the separate original 22,552,158.191 ns measurement the two Cs
inputs at 80,359.098 and 2,116,419.358 ns add at most 644 and 999 ns
of support. Neither completes a reference. No fraction decision changed.

**Unfinished carrier times.** Under `unfinished-clock-dec15`,
declaration b4d4e024d005afb752e58b11fd3338757e4133b62780abd0623f5d269df44270
and plan f6dc092da2eb15ddd3bbeada8bf4d546e9ff9020b1a831425ba35c6858c5a149
preceded session 52052. Only unresolved species were propagated
to recover their missing times with the existing field samples
and drift settings. All 194 matched the saved position, step count,
species and contact status. Completion
7836554fa6899f19f93f51cf358c12799b9dcc75281c780e7fbae5e539400ff4
retains 11 step limits and two stops without contact. The first
two independent incomplete Ba groups support 998 ns each. The
five inventory and one equal-time Co groups support 998–999 ns.
The five original early Cs groups support 999, 44, 644, 998 and
998 ns in event order. No field solve, transport, new electrode
response or completed carrier was needed. No tail is qualified.

**Common-clock validation on that same exposure.** The predeclared
continuous branch of `cascade-holdout-dec15` used declaration
8c467767fb08a6c0571562b6ae547ecdc777c0fe67e7d761bd142f4f52c22efd
and 87/16/26 scheduled groups. Session 15088 recorded
f3281266c493e3a023fa43ae426f2ec600168bd10ebc6b10adce99ef1191b037.
A has 46 committed triggers and an unknown total after initial
Ba parent 758 at 4474135.498 ns. B-minus and B-plus closed with
15 and 25. Result 30196faef71a6d83275da3713e67278c9e6618418193e435458da5a381905408
keeps the full-clock distance unavailable. Link
c986a04a7c131e9bd543ad40d01ac059da326084dead3f48355d4addd2d5bd52
reopened in Control. The rendered comparison uses the saved
estimate and the shared transport and current stores.

**Prospective cascade observation.** Source
11da500822ec5d97e0b699f74163b6877e55d824 was frozen before
protocol bb81faea852b48f6c7ad13a6080a37d5bd5e70fd6777f1a74bd8424ac6ba43b1
and declaration f19b1904fff77610df08bbfbbc1bb69e0c3933c84046497ae7de60f6470b6113
in `cascade-holdout-dec15`. Session 51118 transported 264/259/259
Co and 1160/1227/1228 independent initial Ba parents at the same
6.75675676 ms per view. Sessions 23994 and 15144 qualified all
22 Co and 106 of 107 Ba responses. Preserve A Ba parent 758
at the original step limit. Session 42916 measured these groups.
The label-free observation 8102ad45b4f4e4d13b7fe8c0ebb9d9bce5e9c7b18f951c1d7b923d66b4333fd6
has 79/15/25 known first triggers and 1/0/0 unknown. Control saved
3d57070c40b115e5a012138b4677b5582c5a1f77a6df892731479200117c2f32.

Seal 61085b972540b26d9c8e9d2a622a86d274747824f0da779df57b33820b0820a7
preceded comparison 53587001ba3138670aefc82782cf0cc3b6f56521b7d7f81d94f06483ce388511.
The true right-hand range was 98.6506 mm. Both rays retained all
56.569–113.137 mm and every segment permitted background alone.
This is one non-detection. The full range contains the source
without resolving it. There is no point error or measured coverage
rate. End this comparison without changing the calibration or run.

**M4 interval-only validation.** The scorer seals and reopens a
cascade region without requiring a point or a separate Ba test.
The local software example and an explicitly missing case gave
one retained full range and one unknown, both in the denominator.
The first fixture put its saved validation links outside the
expected private directory. Corrected the fixture paths and
verified the saved comparison, display and both older result
formats. No scientific observation entered these checks.

**Control cascade intervals.** Linked the measured three-view
profile 30c23c664b9224764b32a1f315b9391e831acb1df463614ffe4f5392f349b04c.
The software example in `direct-pair-stratum-dec15/isolated/ui-fixture`
has receipt 0779f9d8a60b1e0474df61a1622769907e3d3c48a9e5f2306dc8880d8002a223
and result 21b649890684bef5ba45d21d07de92b8f5d8e62607642c50658d4d1342edaf83.
The single-file profile now keys the result by the installed
limits. The initial comparison assumed the formatted command-line
input and canonical Control file had identical bytes. Each digest
matches its own file. The parsed measurements and all region fields
agree. Saved reuse preserved file times. The new region-only report
and both older reports rendered in the scripted display check.

**Isolated direct-pair response.** Native session 45238 closed after
680.13 s with 715 qualified groups and nine step limits, global
events 13, 23, 39, 251, 422, 424, 804, 1241 and 1320. Completion
b3ef2e5e85c7eb761a2394d98343669aaaa4c86f788e2c7ac2ebb92bf31bbb30
uses the original fields. In `direct-pair-stratum-dec15/isolated`,
design 029ae75492d2e0440035dd9a65cd63711b762e2571e58957b4d3fedb753221f7
and declaration d1ffa2961daec8b3b0c28ca5b25922827dc7eeb9486830c00594ed413003fd03
preceded session 63789. It reduced every group, with 700 first
triggers, 15 quiet groups and nine unknown outcomes. Among 134
two-line deposits, 131 triggered and three are unknown. Preserve
the 617 zeros and all 381 known complementary triggers.

Result a1a707f2eb5c0cc01e0dfb8ecb9de3778c3c91675373b4b2934e898051f5cc3b
produced calibration b393b34a5d2700fd0a846fc364789d98f787fca3b06c95a4995de17b2a13cf1d.
Under the single 95% simultaneous construction the left-near
minus left-far trigger probability per Co decay has lower bound
0.0216790033. The two marginal bands still overlap. This contrast
alone cannot separate source activity and range. Only measured
first-trigger categories enter the new inference. The software
fixture retained the unresolved input, zero Co and both rays
over 20 segments. No held-out data were scored.

**Paired guide complement.** Declaration
7bba3eee3af03e5cbb4820f6396979d1123674182112d57b1c356e9bbc515fa0
gave 2035689a482fd9fc134511ba5eb3ea497bc84eae1576f2a87f46ebc6b2581408
in `direct-pair-stratum-dec15/complement.json`. The original
500 ordinals per position carry 381 known first triggers outside
the mask. Unresolved masses remain at cross-plus-160 and
cross-plus-200. The simultaneous 95% construction allocates
1/6160 per tail across 308 tails, including the 42 directed
contrasts, membership, conditional categories, archive, Ba and
future observation. Add the new conditional measured contributions
before applying any of these contrasts to an observation.

**Direct double deposits.** Under `direct-pair-stratum-dec15`,
declaration 6f0cf4bf544f04fa7edceea32fd3f871753a209d02192354cf91f94663011033
precedes support 8f5da7789aad30c8e2507e85ca3ddb9daa9f9b05b587401b7e388d77c6ac7c37.
All 724 positive groups close in Ge energy and track ancestry.
The two line photons both deposit in 3, 7, 7, 2, 39, 30 and 46
parents in the transport order below. There are 134 such responses
over seven positions with shared emissions. Left near has direct
mass 0.00139698 with simultaneous 95% limits [0.0008133, 0.0022201].
Left far has 0.00015333 with [0.00008399, 0.00025974]. These limits
cover only direct-pair deposits under the per-position independent
decay model. No double deposit was observed in the complementary
guide sample. Its physical probability is still open. No trigger
or measured-source assignment follows from simulated ancestry.

**Direct-pair transport.** The new calibration in
`direct-pair-stratum-dec15` uses declaration
b0bcad2438c41e61fafcaa622645e0d3a55eed00b724d96a6e00e9d87b39ceb0.
Of 300000 emitted decays, both straight line rays cross Ge in
7, 33, 35, 10, 5373, 366 and 390 cases at cross-minus-200,
cross-plus-160, cross-minus-160, cross-plus-200, left near,
right far and left far. The original guides have 1, 2, 2, 0,
13, 4 and 11 such parents. Partition
c08a0597a671064d1e5e03aadda466a7fd4326dfaf8ca39e83774e019fc255c2
selects the first min(500,K) eligible parents in archive order.
Session 63659 prepared their exact prompt particles. Session 9987
transported all 1341 decays and 78506 exported the result
bbc99b9b2b1835a071d7235f05c9931a59a873a48a8abe652d87318328cd44ad.
There are 617 zeros and 724 positive groups. Native session 45238
started on plan 853397087dc6ceb35736379e4fd68fa4b140ceb49b0b90bc92bc251887b14209.
Keep shared emission identities including those of the original
right-near archive. No change to its detector histories.

**Joint paired cascade calibration.** Declaration
dfa3ef33d216ce40f11920067ade5ee7eb7f1d0ce6b33d32fc81ed6e50fc3d45
in `paired-cascade-response-dec15` precedes result
6c4301059ef3d217e69aeac1cb878d5a0f904759e4bde0aa086ad346a23130ed.
Session 29847 joined all 412 positive groups to their actual
primary tracks and saved marks across seven positions with the
same 500 emissions each. Energy closes with no missing ancestry.
Only left far has double-line contributions, parents 490 and 496,
both triggered, combined unnormalized mass 0.000526027986824.
The other six empirical zeros do not rule out physical cascades.
Keep missing currents, both alternating proposal strata, the joint
21-variable covariance and the separate 300000-parent archive.

**Post-seal simulation comparison.** Declaration
9eaafdc73534bd43645e63f8f2af038340868d875fc8d0d4bb74a18543e11067
preceded the final readout. Only after sealing and reopening the
estimate, the separate comparison read the 100 bound transport
streams. Result ba59fea11360c988fe84cd1af2b942c9efb1568e51aaa01c38b3da4783ad52a8
reopened in Control as `line-validation` with separate truth and
measured displays. Of 4146 simulated Cs parents, 3935 were silent,
206 groups came too late and five contributed in time. None of the
five was a descendant of the 661.7 keV line. Of 854 Co parents,
787 were silent and 67 contributed in time, 34 from the first line
and 33 from the second. No double-line parent occurred in this one
realization. These are 72 input groups for 70 qualified cards.
There is no assignment to individual triggers. The configured
right-near point at 5/6 remains unresolved. Keep this result out
of fitting and calibration. It supplies no independent coverage case.

**Complete common readout.** Session 34628 exited normally at
11:17 UTC. All 4617 new responses and 76 prior signals are bound
by readout 23d417c58021b4750a8c94644dae1221b4e6cdcaa7c98ce9d61bc0bdbceebae5.
Result e57a07039558a443ad6d24f1146c88bb95a278193298d58e437a16b282edb509
reopened as `common-readout-fraction-dec15` with all four columns.
The 1931 right-near cells were excluded over the complete domain.
Only right far retains a band there. Above 0.2509671958447153
all four points remain unresolved. In particular the original
Cs fraction of 5/6 is unresolved, with no measured position or
distance. The pure-Cs case has no Co location.

**Independent Co cascade support.** Under
`common-readout-fraction-dec15/cascade-support`, declaration
f834a20b9e11ccd52a9745c4a88aaf900e0126c6152234afbdcdf352a1c6c5d3
gave result 1dc852176e3d1f423e2b618fe8476e7ea0d326e4e30992d341bb869dde785c49.
At (40,0,40) mm, both Co line photons contributed Ge energy in
499 of 300000 archived decays, compared with zero of 500 in the
frozen small library. The last positive step in each of the 499
fits even in the original tail. The saved isolated responses have
483 triggers and 16 unknown outcomes. For the original activity
assignment, the archive predicts a 75.0002% chance of at least one
such parent, with a one-sided 95% lower limit of 72.3596%. The
exchanged assignment gives 99.9027% and 99.8392%. This is a separate
forward prediction. Neither the position estimator nor its denominator
was changed. Never infer two measured triggers from the two photons.

**Initial barium at the original geometry.** The separate study in
`common-readout-fraction-dec15/inventory-support` uses declaration
5122fb2755be6b0e1a26faf8ac3678df5fd5fa7c2522d4812b89552f793f92d9.
Result 78cbbfab8839165ad72d9480345fde005dd2d45c2e1535dcb33659b90b571632
and manifest eb62eab62fb3bb262dc17fa30f1bfa420bcfe39fd69ec5d566254ecf0a5d6b5b
reopened in Control. The display check now uses the actual six-digit
format for the mean lifetime of 220.9055 s. Four matching A views
at (−40,0,40) mm supply 4764 independent initial deaths, 258 with
positive deposits and 228 with prompt 661.7 keV line contributions.
Keep all zeros and the two incomplete currents.

At 185 kBq Cs, the equilibrium stock predicts 3949.047 initial deaths
through the original last birth and a mean of 188.997 line parents
depositing before the end. The one-sided 95% lower bound on this mean
is 169.309 under the fixed transport law. At 37 kBq the corresponding
means are 789.809 deaths and 37.799 line parents with lower bound
33.862. Probabilities of an incomplete initial current are 80.95%
and 28.22%. This prediction leaves the original empty start unchanged.
It neither simulates readout nor establishes a measured peak count.

The right-far fraction column is complete at
1c86feeaeb7ac5655420922125318b04d6f5a93fa7667e42613dccf9da4a728d.
Its 489 cells retain (0.14665590263746897,0.2509671958447153]
within the complete range. The higher suffix stays unresolved.

**Shared clock and line ancestry.** In
`common-readout-fraction-dec15/line-support`, declaration
43f78dfc48f2291d84bb0735015aec2586194a3b64a9b2ef7c785480a34cd475
gave result 81049af7583bb256f0a4c6789567a7eabc22420aed584eb72d39a228b72e2ec9.
Control registered and reopened `mixed-line-support-dec15`.
The renderer showed both assignments, upper limits, all four Co
positions and the shared clocks. The 97 early Cs parents include
95 without line ancestry and two with line deposits. Parent 276105
first deposits at 9.230257 ms with 245.608932 keV total and 279706
at 5.569710 ms with 661.657283 keV total. Neither can arrive after
the fixed last birth within the 10 µs tail. The 19 paired reference
clocks contain no such Cs contribution at any fraction. No parent
in the four 500-decay Co banks deposits via both lines. These zeros
describe the finite histories only.

At the configured Cs/Co rates of 185/37 kBq, the empirical chance
of any Cs Ge deposit is 73.77%. At least one Cs line parent gives
1.84945% and two or more give 0.0172054%. The corresponding one-sided
95% conservative upper bounds for line contributions are 8.37277%
and 0.360661%, assuming independent transport parents. With swapped
rates the empirical line probabilities are 0.372657% and 0.000695093%.
These are pre-readout predictions with empty initial daughters. No
trigger assignment, photopeak efficiency or source distance follows.

The second completed fraction column, left near, is sealed as
6c47bc032a5ad2925b9964be06432cca0b496f74be1ac62a5238129562a55b47.
All 1819 joint cells through the first missing threshold were excluded.
Both left positions remain unresolved above it. The worker continues.

**First complete M5 column.** The running common readout has
sealed left far in `common-readout-fraction-dec15/column-0.json`
83a45e37a4ba26c04113bf79804450112c647ac99dff4c703f96952cdbdfc48f.
All 382 joint cells over [0,0.2509671958447153] have rank 1 of 20.
The exchanged assignment uses its archived decision. At larger Cs
fractions the position remains possible because the references
are incomplete. Preserve ordinal 20 in replicate 9 (no contact)
and ordinal 477 in replicate 3 (step limit). No position decision
follows across the full domain. Keep the original finite libraries.

The collector handles tied switches and endpoint equality on a
software example. The Control renderer showed the first complete
column, both missing thresholds and the standalone acquisition.
After the worker exits with readout.json, collect the remaining
columns and reopen the complete study over HTTP. The complete
region and that final registration remain pending.

**M5 original common-readout fraction.** In
`common-readout-fraction-dec15`, declaration
9408b08ac3edd98e2ce8465663ede3ca62eca42925208bbc363efa2416c34689
and plan 4b88fc6165bd833dbd9a331fd74d387d27e4d0a3781ef1b7872c476aa40ce822
reuse the original 19 paired clocks and whole-parent banks.
All 152 archived comparisons match, including eight unavailable.
There are 18733 individual clock cells and 18676 distinct inputs,
with 144 reusable, 1341 incomplete and 17191 other signals.
The paired Cs thresholds at 0.2509671958447153 and 0.41319470284414306
in replicates 9 and 3 admit unknown currents strictly above each
threshold. A missing reference prevents exclusion under the original
test. This limits evaluation, without measuring the isotope fraction.

Execution c9d6b910619a572fca166430843a338ddd3c0baa29ce57b313a96e36b4fe59fd
uses 76 old and 4617 new signals up through the first threshold.
The 12574 remaining known inputs cannot change the outer projection.
The five-worker job started at 10:50 UTC with one SQLite writer and
committed its first complete responses. Check the live session and
readout.json before any recovery. No final projection yet.

**Original mixed single-view outcome in Control.** Open the saved
`single-acquisition-outcome-dec15` study. Declaration
81b6c42ebcd6f99bbf4d5c94bd1684fb77b86109d6001158c2ac7a7ac78196dd
binds seven sealed analyses and the original report and archive.
Result 69030aea1b73d4aac903fc25746da72a521ae590a3542680f1e7571ca1003e9d
and manifest eb8775060040a7d15ed791a0e4eb12482c3c2b736120f7de33cf54f4d13a6cbc
reopened through the local HTTP service. The renderer check included
the timing interval, four independent cases, both conditional ID
groups and the position-unavailable status.

All 70 original cards agree in ID, candidate flag and energy.
Keep the 25 candidates and 12 missing energies. The simulated 5000th
birth at 22.542158 ms gives total activity 221.807 kBq with a 95%
interval of 215.701–227.997 kBq. The electronics tail adds 10 µs.
The fixed response count model prefers right far, both spectral
assignments prefer the left and finite calibration leaves all four
points. Both far holdouts miss the radius. The 26/30/31 conditional
signals have effective sample sizes of one. The separate 47/62
geometric solutions include parallel incidence. Neither position,
distance, radial interval nor source-specific activity is established.
No archived calculation was repeated.

**Linked validation in Control.** Under Saved analyses → Source studies
→ Analyze a three-view observation, reopen the paired 75/33/6 result
with ID starting 354aa004. Its separate validation link
c9ebb3e17efa69bffa4b608fa9034ece64da0ff5fee8b9311a9b46eeb941f4ca
binds the sealed holdout and the matching continuous prefix. An actual
local HTTP reopen and a scripted renderer check confirmed both signed
errors, the missing count and full-window failure. The original
measurement, estimate and receipt are unchanged. The independent
position label appears only in the previously scored comparison.

**Conditional continuous comparison.** The same independent case
has a separate result under `paired-holdout-dec15/continuous/prefix`.
Declaration cc574d8a3de356b3e19c7b7ca2fc0832b43df1790d4bdf8a8d4e8c244fdc2d91
uses the first missing onset. Session 8368 produced
7e20c8da41d105e7c07095c5f74d4b84eea3a6553fdae26da8ed4cb4440d9022.
All 228 B-plus reference rows use the original schedules, weights
and noise. Shared empty Co prefixes reduce storage to 199 traces.
All 537 reference cards matched the corresponding committed prefix
of their original stream. The complete A and B-minus calibrations
are unchanged. The full B-plus count remains unknown.

Comparison 12622ce0310c6524713aa9b60fce71b3e51134f9e265dc69d853392513bc8d55
retains the unique local fit at 97.017 mm left, +18.878 mm radial
error with 75.151 kBq Co and 196375 initial Ba decays/s. Its
predicted means fall inside the three reference supports. Treat
this as conditional on the observed interruption, with possible
selection effects. No calibrated interval or second trial follows.

**Continuous measurement of the same independent case.** Under
`paired-holdout-dec15/continuous` declaration
732aab14d8144953c04f975a6deb503422f6e6913ff16630c4ed49a5d3a1213e
preceded the isolated fit. Schedule
1686806e0f402ba63a7e18b0177847ef3002fbcdbe51eea8d483be7048be39fd
preserves all 75/36/7 groups. Session 26775 produced recording
2b3772e334033b5809d7bc841d776ad228cfd55dc0677232cf061321a4637933.
A and B-minus closed with 72 and 33 trigger cards. B-plus has two
committed cards and an unknown total. The first missing signal is
Ba parent 269 at 1544082.2810157852 ns, 77205 processed frames.
Full-window result
e44929daead67718c67a6df3b57dd5f44c1f856dd7aab11019d0d62eb88e3df1
is unavailable. Preserve the open checkpoint and original signals.

**Prospective paired M4 measurement.** The estimator at
9da701554b18730ba569e79f8324ed8a7e169779 was fixed before transport.
In `paired-holdout-dec15` the protocol
34f54751726f4a9132fb7ba6eec92823691fd1b1fd7bbf5264eb49dfb318a6fb
and declaration 40eafd1de6e471bb62541d7505ba8dc31dbd503f5ac56cd108d34fdb76ab4f1b
fix a single interior position and separate clocks using a reproducible
digest of the source revision. The original 37 kBq, 6.75675676 ms
per view, initial inventory and detector are unchanged. Session 19446
produced 261/224/227 Co and 1200/1239/1181 Ba parents. Transport
7fa8dbb4410839990b1842e25fd3f069e5d27afe524ba3f4597cbc2986ff0afd
retains every zero. Sessions 2618 and 44293 used the saved field
and qualified 23/23 Co and 94/95 Ba groups. A missing local state
binding was restored on the running Co session without restarting.
Ba B-plus parent 269 reached the step limit. Native receipts
82ff87476a000916a46f4c74343ea599c0ee820a016672c8e01692f1c8c0f008
and e6fee3d2ac2c3576cfbe6fc4457b2c811f5d2cec203c3da9b230bb216b609f3a
retain all groups. Isolated reduction 56788 and the new canonical
export give 75/33/6 known first triggers and 0/0/1 unknown.

Control analyzed only the measured input
4cf8483f9f4328d6e38196f894cbc33f26acf1b9780e3ed9102c1686af618a06.
Reopen 354aa004fa30a00efccda9c72ea992c74a56f5771b58f07bce9b92ada841743b.
Seal 7f1e4ef1f356038d5dc2d34c8fde94bed29dfe42ac10de364d3b18b354554625
precedes truth comparison
72e275381c26eac72cd34e167ea682c549ee9c013e35069480fae871ca994aa7.
The true position (−55.253,0,55.253) mm has range 78.140 mm.
The known-trigger minimum (−64,0,64) mm is a segment boundary at
90.510 mm with +12.370 mm radial error and fitted Co 66.257 kBq.
All twenty segments allow background alone in the joint region.
The separate conditional Ba test rejects with upper p = 0.0424422.
These statistical procedures use different measured summaries and
error allocations. Neither the rejection nor full-range retention
establishes source identity, resolution or empirical coverage.

**Paired projection in Control.** The separate linked profile
54d4e41711c1ae83c52d052a52f85137a4e728332c36f00ffa0b2be7a7c15ce1
uses the paired region with the existing aligned calibration and
initial Ba reference. In `paired-control-dec15` software receipt
5a3258ac154c75c17933a4891b84c76ceee1fabdf6ee2d2703e796087d6b4c9d
and result a7a3d404ed6db57d8070e3156bd889ccefff86ed6a18811cd39e26040d67a5f5
record a local Control import and saved reopen. The original fixture
was read in place. Point estimates and the background result matched
exactly. The observation and reference digests agreed while region
and result IDs differed. Both report variants displayed their actual
method in a scripted rendering check. All scientific cases stayed sealed.

**Paired trigger constraints.** Under `paired-trigger-difference-dec15`
declaration fdc4a62e336ec02707d5a2ea1a18e010b9a8df4846b692cc7d837e224cad81ba,
differences 423267f5eab41a92c07100d69d903be0541c1cbc6292515a7aac95150a7c8aad,
calibration 3ba4a71ab226e29a236bae3cdabe1d55da0e45a0447eba56a235cdf59aae2348
and algebra 761c97b0619338aceda7af5ec5723d9ff4dbc60ea26d5d98e386fdb8ddc2acd1
are sealed. The same 500 coupled guided decays at seven locations
give 42 one-sided trigger differences. The 168 marginal tails
were recomputed at the common 1/4200 allocation. All unknown mass
is included. The left near minus far probability has bounds
[0.0202497, 0.127602] under this independent-ordinal model.

At unit Co amplitude and zero Ba, the exact left equality witness
was feasible at each endpoint under the reallocated marginals alone.
Adding the paired constraints excluded it at each endpoint. Each
of the 20 segment models admits positive Co with free observations.
Empty input still permits zero Co on both rays. This is a structural
gain within the model. It supplies no held-out distance error or
experimental coverage. No prior observation was refit. The new
paired CLI uses a separate calibration from the Control default.

**Exact-rate ambiguity of the five-category calibration.** Under
`category-identifiability-dec15`, declaration
fac3bab9701207e3dd31ba06ffb65c3297bd0fcccf70f85c3078b551adf11f9d
and analysis c6ff6706cc1c5a8141126df19ab08af8c919de0d6f96d1410ef511bf4604bad8
use the frozen simultaneous bounds and one shared response per
column. Equal, strictly positive Co activity and unchanged Ba can
give exactly the same 15 isolated category rates at the left
56.569 and 113.137 mm endpoints. The common trigger intervals for
the two required column groups are [0.041310, 0.058343] and
[0.003334, 0.044292]. Exact rational probabilities satisfy every
category and trigger bound and reproduce the same three rows.
Within this allowed response set, the worst-case mean absolute
distance error is at least 28.284 mm at any exposure. On the right
the trigger intervals miss by 0.0106444, and for all four endpoints
by 0.0301117. These conflicts rule out this equality at equal rates
only. No measured resolution, detailed contact bound or conclusion
about a real detector follows.

**Separate truth for three-view validation.** The holdout adapter
seals a declared list of results and unavailable records before
reading a distinct truth file. It retains point errors, missing
outcomes, both radial and spatial containment, full-width bands,
Ba-only decisions and shared exposures. Under
`observation-control-dec15/holdout`, synthetic seal
370d71008495daa60461d03fa6f64eb98fd5ab3797db85fe1ee1947e832df3e3
and report feb84a271399bfe78e07a713d5847ce278999e42b97f27fc29a23859ebbe8d8e
exercise one saved software fixture with artificial labels and two
explicit failures. The mirror example has zero radial error and
160 mm spatial error. Opposite-ray containment, disjoint intervals,
undecided bands and ties were checked separately. No new independent
experimental or simulated cases entered the scientific denominator.

**Three-view measurement in Control.** Under Saved analyses →
Source studies → Analyze a three-view observation, the existing joint
position and conditional Ba routines now use the same isolated marks.
The installed three-file profile has digest
ab9f257d0f48777b9f09d4e21a4bb7d614093ddebfe7b9e954609338b15e98a2.
Results reopen by measurement and calibration content. Both rays,
the zero-Co possibility, activity bounds and background decision
stay distinct from the known-signal optimum.

In `observation-control-dec15` the local HTTP check used synthetic
counts 1/1/0 with 0/0/1 unknown and one guard with missing energy.
It stripped labels, rejected repeated contacts and reopened the saved
analysis through both routes without rewriting the files. Receipt
879ad2adb6316b1b2d72155eb64aa8e1a53eaf92461c1950f4e34c8d6806b8ce
stays with the isolated UI fixture outside the observation list.
The report renderer displayed both rays and both decisions in a
scripted DOM check. The first profile write failed on a synced-drive
hard link. The adapter now creates new inputs exclusively and verifies
their contents. No archived observation was rescored. These checks
provide no additional evidence of measurement accuracy.

**Archived Co-only positive controls.** The background test was frozen
at d70e9c2b6c804e6dfcc3be4338d0d0ba01b6dfae. Under
`background-controls-dec15` declaration
30d803c22ac8227e12dbf1bd7b5dc8b1bdc78b8bba4b485237a02c4de9821587,
execution/COMPLETE.json
57d7584d01fa6c89932497ce5c4ae0e5bae1097d229d2893988e82ba39a4e970
and reopened Control study
b763adc1ae133c72b48c8e5d083468002cf57b0470a189460b395b4976e8702c
retain all twelve independent Co exposures, 3,003 initial parents
and the one unresolved record. The observed marks came from the
original Co-only readout, separate from the Ba donors with the same
pose IDs. No earlier position estimate or mixed case was recomputed.

The left far, left near, right far and right near controls have
16/34/19/23 known triggers. At the fixed 5% level, upper p-values
6.10204e-6, 0.346188, 1.19902e-8 and 0.988037 reject the specified
Ba law for the two far cases only. Keep both near non-rejections.
These controls share a calibration. No general sensitivity, isotope
identification, range resolution or coverage follows.

**Conditional test for initial Ba alone.** In `background-test-dec15`
declaration 921933752098c23a529dce05de00e3efca01c004068aede85ac0db8acbd37353,
reference 544a2f7e238ceb9541f0a0ad59e9bda7e52f23242ac38a015ddf9d8d4d4694ba
and verification e969cf50645a278f98d6a9cbf9139059bfa1f5dd0151852a81820ba0151d21bd
are sealed. The twelve equal-duration Ba clocks give 238/56/13 known
first marks and 2/3/0 unknowns. Order by pose and then mean measured
kernel similarity to the eight Co columns, each normalized by its
own trigger mass before averaging. Condition on the sample totals.
Under the fixed-position Ba model, the unknown activity cancels if
each sample has equal exposure and stable inventory law across poses.
The maximum difference of empirical cumulative distributions uses
exact label path counts. Ties and unresolved assignments can only
increase the reported upper p-value relative to a completed test.
The small numerical check matched all 35 and 252 label paths and
bounded 64 completions. The empty check initially used the wrong
local path helper. After correction it returned unavailable.
No previous paired observations entered the construction.

**Ba control and symmetric midpoint observations.** The simultaneous
estimator was frozen at 3d6348eb2fb230608bf34054b7d81cbd1fd4b1ac.
Under `position-midpoint-dec15` declaration
361e8a08e2a650e3f7912e120bda7ba0f6d79a90aa7428bdb105fb7ec7534c04
binds the separate initial Ba store and new (±60,0,60) mm positions.
Each is at the geometric midpoint of A and its same-side displaced
pose. Keep the original r54 clock IDs and 250/244/246 parent schedules.
Sessions 8279 and 50172 generated 12/12/2 and 8/2/11 positive Co
parents. Sessions 10355 and 56409 qualified 46 of 47 native groups.
Right A parent 143 reached the step limit. The same two unresolved
Ba records 829 and 920 remain in all cases. Session 35576 consumed
inputs 237bdfa490cc646f8cb3db993608c768631fc926d325fc2dddf1d8c90a8bf154.
Control reopened study
232dceb6747cb338600c267859bc745586385b60fb3971d554dc5a7d908d7b99
and execution/COMPLETE.json
041b8221b3243af312bd7827adb9b43ef03eef94464a130d380bc66c3d78fd81.

The complete Ba-only measurement has 48/9/7 known first triggers.
Its known-mark optimum assigns 25.216 kBq of Co at 69.035 mm right
despite zero Co input. Never infer detection from this optimum.
With 37 kBq of Co at 84.853 mm, the left 60/21/9 and right 54/11/18
triggers yield known-mark minima at 73.539 mm left (−11.314 mm)
and 113.137 mm right (+28.284 mm, boundary). Their fitted Co rates
are 70.047 and 30.033 kBq. The simultaneous outer program admits
the configured position and both rates jointly for each case,
including the exposure-averaged initial Ba rate 175191.207/s.
It also permits zero Co and every modeled distance on both rays
for all three observations. These are shared comparisons, with one
Ba sample and common clocks. They cannot establish coverage.

**Joint position and rate regions.** In `position-region-dec15`
declaration eb70aef57557255ce3ebbf11c116565c874f554d10df84248906209c3897760f,
calibration b2013d1d2b2d21b6c6a94add9b47f15d3eb7e589b2e216076a855526590ac474
and algebra e1b4715f2c869a389f6bd1eaaf6c5b4f3ee4e732337aee574e3bc567cda36423
are sealed. The original five exclusive categories and trigger total
at eight Co locations, three Ba pools and three views give 168 tails
at 0.05/168 each. The known proposal bounds each guided weight by two.
The simultaneous construction allows dependence between the seven
guided positions. The two-ray model uses the saved geometric factors.
It relaxes equality of the calibration errors between endpoint
amplitudes while sharing each physical column across all three poses.

Both weighted tail polynomials agreed with a direct five-term expansion.
Fixed means on both rays recovered the 56.569 and 113.137 mm endpoints,
an 82.024 mm interior point and both specified rates. Empty observations
retained all twenty segments at zero Co. These are algebraic checks only.
The nominal 95% outer region assumes independent parent draws within
each bank, isolated Poisson observations and fixed response interpolation.
This provides no empirical coverage result or off-ray location.

**Aligned response calibration.** Under `aligned-cobalt-dec15`,
declaration 38430d8a174c0ac4e74e189ec4782195660fce0588a45f28bfde64e0b9efc646,
prepared 2b6ae3ded38d1b4fe9b99881ee4a4e3d16f77d9c3266c87a056a016e93b7dc7c,
transport d28b7e6b73620631e334e82019a56531a24822ac0987d12e133f5c3eae5cd2ac,
native plan 87c62da06ed4640b9538c016404203373bac7f5f391243b930932ea8893b2cfd
and completion 289628338d96bd2ceac7789aac56e8ca0ee76a49ba3961366f7cfbb0cf1573e4
bind the three matched training locations. Session 93458 qualified
146 of 148 groups. Retain right-far parent 496 and left-far parent
130 as step limits. Session 70772 used measurement declaration
64638c05347b91fc39eca55b33198aabd023ada903c812673c05a35788cced8f.
Control reopened study
f8a7f9afd8a9b0f80f2530f8244d52acc75ffd0fb81dbae5d4cbda8db9d692f2
with execution/COMPLETE.json
39e144b404b9c62bb2adb56d33dd931e3e49d65f8684707c4d7fee86127487c6
and execution/calibration.json
48f23ecc2e018d42fcbd43262edb562ac902d40a93ed2deea2ae9df3aa561679.

Left near, right far and left far have 448/447/457 zero deposits
and 52/49/42 known first triggers. The weighted effective sizes
are 45.37/47.54/39.87. Each uses the same 500 decay ordinals and
alternating photon guides as the four off-axis positions. The
trigger masses including missing-only bounds are 0.0873593,
0.0225638–0.0228216 and 0.0186086–0.0188768. The independent
right-near archive, four cross columns and Ba pools were unchanged.
An explicit seven-position covariance contraction agreed with the
paired influence sum on both rays to relative tolerance 1e-12
(`paired-influence.json`
175bebdfe68f48db80ec3b35e8d3d105b1e9e4d90930da27bf0cbc4422d15bb1).
This is a calibration update. Neither interior pair was refitted.

**Paired 93.338 mm verification.** The eight-column estimator was
frozen at a0f12f00ace50ee6059aaac59d99f36521ec67b5 before transport.
Under `position-pair-66-dec15`, declaration
6c808e23ce21453e7bafa4b065cdea0b1e18ff443b186bf49c13a88ac6713cab
reflects the 54 mm axis coordinate through the 60 mm midpoint.
The new world positions are (±66,0,66) mm. The r54 view names refer
to the original clocks. The manually prepared schedules bind the
existing decay-position transport, per-view seeds and 250/244/246
Co parents per case. Session 90957 generated 8/17/2 positive groups
on the left. Session 92187 generated 4/1/13 on the right. Native
sessions 8745 and 28169 reused the saved fields. On the left A
parent 160 stopped without contact and B− parent 38 reached the
step limit. The other 43 currents qualified. Keep the two original
Ba failures 829 and 920 on view A for both cases.

Session 70654 used inputs
cc904ace5be9c01d9891e8aee820b611e0e7d401cb21bd464f119ba05a5266bc.
Control reopened study
08f486e120a5fa136ae0084eaeedff12e3f0b8d5d1c158deca4d9aa9966c6fa3
with execution/COMPLETE.json
fa528a32209b113bdea5f9f168f684a983e69a711b91d3756176e2c4154e048b.
At 37 kBq Co and 6.75676 ms per view, left and right produced
55/25/9 and 52/10/20 known first triggers. Unknowns were 3/1/0
and 2/0/0. Both known-only minima chose the correct side. The left
fit returned 95.008 mm (+1.670 mm), 63.824 kBq and local SD 17.716 mm.
Contributions to local variance in mm² were 146.48 observation,
150.66 pilot calibration, 15.75 Ba and 0.97 guided calibration.
The right fit reached the upper boundary 113.137 mm (+19.799 mm)
and 34.276 kBq. No interior SD applies there. Missing-parent outer
sets retain all 20 segments on the left case and all 10 right-ray
segments on the right case. Neither excludes any modeled radius.
The examples share clocks and Ba, with transport seeds coupled to
earlier examples. No independent precision or coverage estimate.

**Position-specific isolated estimator.** `position-mark-range-dec15`
declaration eb5104d9df17adbad254fba85be1aae302dd3c5e1748593060796ec75c8f351f,
calibration 13726bc6c303899f7fa3899db75f933e62728f8395c47fab2a7bc3000fa61a4d,
algebra bca2a396ac03727d8807ef348f0873184ccf409cec64471d9621f96e19140809.
The frozen measured-input estimator uses four coupled off-axis columns,
the independent 300,000-parent right-near archive, three training halves
and the three initial Ba pools. The aligned left-far, left-near and
right-far columns have just 3, 15 and 6 triggers. Treat their sampling
errors explicitly. Local errors condition on the chosen ray, segment
and geometric calibration. Unresolved-parent bounds are separate.
All twelve endpoint mappings and the paired Gram matrix matched.
Zero triggers kept all twenty segments. On each ray an algebraic
forward mean with weights 2, 3, 4 inverted to those weights within
1e-9. These checks used no measured test data and imply no resolution.

**Four matched off-axis responses.** Under `paired-cross-calibration-dec15`
the new (−160,0,80) and (+200,0,40) mm simulations reuse all 500 donor
decays and both alternating photon guides. Declaration
d3c83f90d8dfcaaa5164c685752fc8f31ee73656e6c63e7a9d0ae31b2f27be2b,
prepared 200e9163ee562c796d40f924308ff085a10a3140324a8670eb2e16bf55bfc032,
transport 13804b838bff7e4593e686907e271664d8d1320db6482d02637104428b2c0a7f,
native plan 96e4b05f3a0c654ed12e06f6b6820df6606fb00be1a39e6713703317d622e97b
and native completion
5cfda32fd6ffe905fea868242a1e0e0055b4370ba1eddfb1b4703e081d2f20ec
bind 52 and 91 groups. Session 30289 collected 142 qualified currents.
Parent 411 at +200 reached the step limit. Session 31092 used measurement
declaration 6d0122c3854dc7b3e82ce929e8dc0e22578d7d6e832f1c8b10c821bdb60ca2e8
and reused both original measured banks. Control reopened study
7163e43a9827039d38416c78c74d4bc8d00d3cb1eed9a492f4442a00a37cfda2
with execution/COMPLETE.json
656ffe296e8ce7d7575207edceffe33833e445646688441d9eea418b44318fa2.

In order −160, −200, +160, +200 the counts of zero deposits are
448/431/448/409, measured triggers 50/69/47/90 and unknown currents
0/0/2/1. The weighted trigger masses per initial parent are
0.00695350, 0.00419421, 0.00652990–0.00679974 and 0.00548851–0.00554901.
The ranges cover missing currents only. The four columns share parent
ordinals. Centering within each guide preserves the paired covariance.
Both original bank diagonals agree with the separate calculation.
Left and right within-side response differences per direct interaction
are 0.11256 and 0.29626 with sampling RMS 0.15393 and 0.15963.
For shape given a trigger these become 0.11366 and 0.08731 with RMS
0.10669 and 0.10613. These dimensionless comparisons provide calibration
inputs only. Angle and distance change together. No source fit or
interval coverage follows from them.

**Energy and contact response by position.** `position-mark-response-dec15`
declaration a5f1292d51484bc0b6180f1697e05e7f687ca009e3c693ff876e2a2edb8b5dc6,
execution/COMPLETE.json
0539ffd0d2239a37d9b9ba42dec040e078d671297c18bd908543a72380835820
and study.json
4c94f71410b4ec804e9c4ffe5241f8755334cfaf1d0f8bcb1362b0c43895046e
are sealed. Control reopened the eight-position Gram matrix summary.
The aligned near anchors and the two guided banks use the original
measured marks, geometry factors, importance weights and silent parents.
No reserved or mixed observation was fitted.

Per direct interaction probability the left/right response differences
are 0.18429/0.13043, with estimated sampling RMS 0.24036/0.13262.
Given a trigger the shape differences are 0.17063/0.10474 versus
0.17111/0.08996. The missing marks alone allow 0.04765–0.16183 on
the right for shape. These dimensionless differences are comparable
to sampling variation. They cannot isolate angle from distance or
establish a cause for the wrong side. Keep the shared donor identities.
The other two cross positions have only three and two training marks.

**Off-axis isolated contacts.** Session 37123 read the saved 121
guided currents without new transport, fields or noise. Under
`weighted-contacts-dec15`, declaration
12cd655a9fc64368e5950d89150d62d0962444b3973c9e28fdf97616626c257e
and execution/COMPLETE.json
6da5a98217b30bfc73da92fae833526123217acc0d98a9215246b2a3cb1c19ba
bind both 500-parent banks. Cross-minus-200 has 431 zeros and
69 known triggers. Cross-plus-160 has 448 zeros, 47 known triggers,
three quiet parents with deposits and two unknowns. The estimated
trigger masses are 0.00419421 and 0.00652990–0.00679974. The latter
range only reflects missing currents. Keep all 34 contact envelopes,
raw parent weights and the dependence between positions. Neither
position entered a new source fit.

**Common open prefix.** Under `paired-prefix-dec15`, declaration
e9a94284826699d278f6e3bd34d3c09d4b8e680711f3d355e9c5fa8cd349f991
binds the first missing A input at 4726160.199874219 ns (236309
sample frames). Session 83287 used the 152 existing A reference
schedules and noise at this unfinalized cutoff. All 7211 committed
cards match prefixes of their original traces. The 380 B entries
and both complete B observations are unchanged.

Holding this cutoff fixed places both sources on the right. For
the left truth the estimate is 64.67535 mm and 28.13547 kBq, with
−11.69218 mm radial error and 100.07448 mm position error. The
best left alternative has score gap 4.38404 and paired simulation
standard error 2.91983. For the right truth the estimate is
82.61168 mm and 61.00340 kBq, with +6.24414 mm radial error. Both
winning fits are inside local reference support. Neither estimate
recovers the missing tail or establishes precision. The full counts
at A remain unknown. Keep both wrong-side results. Control reopened
execution/COMPLETE.json
1985de7689cb9adedef873af8d36c031fc8e640ccfd9ba89c17deeafb093037f
via study.json
3f120c8508acda4f7706a948f83a42f5abd960954a0ab928ae59db3106a07c94.

PR204 merged as ef16a486d9dc06d16c834d929d42f1e101ce99c2.

**Paired interior positions.** Sessions 23881, 74633 and 78188
completed the right Co (25/25 qualified), shared Ba (69/71) and
left Co (24/24) stores. Sessions 51554 and 70875 applied the frozen
fits. Under `paired-evaluation-dec15`, comparison/COMPLETE.json
4001612b689d2d1735c72e50d7c040730fd61020808032134db65e800fb54cd2
and study.json
cfcfc691769d78b20f64f2e50ca9b303bf2b7491b0148c465722ba7679ec3675
are complete. Control reopened the comparison.

Truth is (±54, 0, 54) mm, radius 76.36753 mm, Co activity 37 kBq.
Isolated known trigger counts are 64/15/8 left and 60/10/18 right,
with two unknown Ba parents at A for both. Counts select the correct
side with radii 67.88225 and 91.64480 mm. Both 95% simultaneous sets
admit zero Co and both full rays. Energy and step contacts place
both sources on the right at 85.52068 and 82.30457 mm. The left
three-dimensional error is 114.65507 mm despite a radial error of
only +9.15314 mm. The right error is +5.93704 mm. The marked Co
estimates are 18.699 and 67.170 kBq. The missing-mark envelopes
retain 20 and 10 segments. The two examples share background and
birth times and cannot measure coverage.

Both full continuous fits are unavailable. Initial Ba parents 829
and 920 at A reached the drift step limit. The first missing onset
at 4726160.199874219 ns leaves 46 left and 43 right committed cards
with an open clock. The B− and B+ counts are 15/8 and 10/18.
Retain the original continuous inputs, both checkpoints and all fits.

PR203 merged as 31f3e7818f40a5a34a6e731decc9d82b4aec043c.

**Weighted continuous response.** Session 94915 completed 121 guided
groups with the original fields. Retain 119 qualified and the step
limits for cross-plus-160 parents 42 and 411. Under `offaxis-cobalt-dec15`
native/COMPLETE.json is
c0b707c8415c6e448f5f76d4557bf1777e8c078954708ec32adb067d64cf055b.

Session 24218 changed 88 readouts and reused 824. Three scheduled
arrivals had unavailable currents. The fixed-rate comparison still
retains 3/1/3/4 candidates. Cases 1, 3 and 4 allow both distances.
Case 2 retains right far alone for a left near source. These are the
same observations with updated calibration. Keep the original results.
The 74 deferred entries now complete 532 full-window calibration
records with 15,415 trigger cards. Preserve the five open observations.

Under `paired-evaluation-dec15`, the COMPLETE.json bindings are
clock b8394c87627fe463cd1afb7effeeb1c2848d400c2b50ac6d41744bf545ed9427,
references 04b79153714623f226d17bf3aea7062a089e7a8bb0f04b849d0d136bf602cb7d,
rank d92f15a6881cd15b90f6b3b58856f2875af2731fd7d4e3870aa893c8148a54ab,
calibration 0309a5698966373646fcd618c89c348ba9d04308d58d03e867fe63ae96cad4e8.
Control reopened `weighted-pose-reference-dec15/study.json`
ba0a0243e9d3063e63f9a5fdfb853d0ddeb391af73ce62db495fb2e3a2a0cf50.

PR202 merged as 00daecb1a233cba72b220b1ec2611c623e0a7b8b. Release
student-runtime-f4ec735e777c includes the interval display.

**Completed Co-60 archive.** At (40, 0, 40) mm the original 300,000
parents produced 23,338 positive groups. The existing fields yielded
22,941 qualified currents and 397 unknowns. Sessions 9751, 44053,
14517, 3259 and 66861 completed measured blocks 25–29. The isolated
no-noise readout retained 22,412 triggered parents and 277,191 quiet
parents including 276,662 without deposits. The simultaneous 95%
trigger probability limits are 0.073446–0.077315. Two of 19 pilot
calibration triggers and four of 19 reserved triggers have exact marks
absent from this archive. Keep both pilot halves separate.

After both processes exited, session 19636 completed contact joins
11–29. Control reopened `cobalt-contact-response-dec14`. Grouped by
zero, one and at least two straight photon crossings, the parent
counts are 226814/67849/5337, triggers 420/19394/2598 and unknowns
44/302/51. A straight geometric miss cannot exclude an actual trigger.
Of the positive groups, 499 have contributions from more than one
source photon. These results apply only at this position.

Under `archive-cobalt-response-dec14`, native/COMPLETE.json
d14e31c5447b32c70767f72517cf5dc1053073ff3e6be9c5ceadfbbfc3b65847
and marks/COMPLETE.json
28069f07e1179e62ff4f5843b96f0141225ad946969f3485c69aef92e3136002
are sealed. Under `cobalt-contact-response-dec14`, execution/COMPLETE.json
8c5a73414b1517234c4641cef9402e67fdd3e63181a02063ee4dd6687e1b3a2b
and study.json
f159e82b9226f1c59081fd2293938632055bd30cafd10f67a5d702f2a9b3a5ec
bind the joint response. Session 94915 started collection of the
121 prepared off-axis groups after the archive lease was released.

PR201 merged as 01e3606b96f1ab86715b90fbd97edb4a5f8e98a1. Release
student-runtime-f603b1331191 includes the paired evaluation command.

**Distance intervals in Control.** Reopening the frozen four-case
`pose-range-profile-dec15` study returned both complete modeled rays
in every case. Each spans 56.56854 to 113.13708 mm. Background alone
remains possible under the simultaneous 95% limits. The new table
shows both ranges and their retained widths separately from point fits.
The display calculation preserved a gap and an undecided segment in
an in-memory example. Both interior measurements still await collection.

**Co archive.** Readout session 58824 completed block 24. The first
25 blocks contain 19,550 groups, 19,224 qualified and 326 unknown.

PR200 merged as aa7238a47e7467e7ddd626a9e3e34554f60e9ca7. Release
student-runtime-cab3a659e3d8 includes the independent observation input.

**Three-view evaluation.** The new `gegi_paired_evaluation.py` entry
point reopened `paired-interior-left-dec15/stream/schedule.json` in the
transport environment. All four plans were found. The 121 guided,
25 right Co, 71 shared Ba and 24 left Co groups await native collection.
Use `paired-evaluation-dec15` as the single output directory. The
availability check wrote no measurements. Weighted readout, both
off-grid estimates and their comparison have yet to run.

**Archive.** The recovered worker sealed block 23 in the original
store. The first 24 blocks contain 18,796 groups with 18,485 qualified
and 311 unknown. Session 6809 brought measured readout through block 23.
Continue block 24 from the running worker. Retain the deferred joins.

PR199 merged as 9f9fd127827fdb94a297e7ceacd3e764124fbf05. Release
student-runtime-a4d51a28761f includes the matched comparison in Control.

**Independent continuous input.** The new three-view interface accepts
accepted trigger cards without simulated parent labels, true Co position
or activity. The actual protocol export under
`stream-mark-calibration-dec15/observation-template.json`
8143d75d9f48464f5c29a4f92ecc12e8c3a695df3127626bfe1241009df0477f
preserves the A, B− and B+ positions, rotations, initial Ba position,
6756756.756756757 ns exposure and 10000 ns electronics tail.
All views start unfilled. No observed fit was run. It requires the
completed continuous calibration and matching independent input.

PR198 merged as 6eb473bf7214daf1b3ed4e4656b8c4bce8af4e2e. Release
student-runtime-0a280b619f82 contains both paired readout consumers.

**Archive continuation.** The original coordinator 14316 and Julia
23876 stopped with 23 sealed blocks (18001 groups, 17701 qualified
and 300 unknown) plus 104 saved groups in block 23. The last scheduled
input had no result. Preserve the old logs and native/interruption-run1.json
50edbbea1cf752c47de102edb37ab4686b3029a279ffd02059e991684da2c994.
The same plan, store and request resumed under coordinator 19152 and
Julia 21392. Use native/run2.log and run2.err. The partial block has
advanced beyond 104 groups. Readout session 98790 ended before saving
block 22. Session 11885 resumed from the 22 saved readout blocks and
completed that block. Leave contact joins after block 10 pending until
the archive and readout have exited.

**Paired evaluation.** The saved-fit comparison and Control view
are implemented. Both require the original count, measured energy
and continuous fits. Retain all tied, open, unsupported and extrapolated
results. Neither off-grid case has been scored yet.

PR197 merged as 0b211244be8d5c6621725d4dddc12bbd389b6558. Release
student-runtime-b5a6daa91827 contains the paired transport.

**Shared background readout.** Under `paired-interior-left-dec15/`
stream/schedule.json 1a5e31f2299125b68f66df330d0e7fb707214801cc02e90a075b75f67f576973
retains all 71 Ba arrival triples exactly from the right schedule.
The three left views have 71/16/8 scheduled inputs, including the
24 new Co groups. The paired isolated reader obtains the original
Ba marks by reference from the right result. The two consumers are
implemented. Only clock preparation has run. No independent trigger
or fitted position has been obtained from the new inputs.

PR196 merged as df1beedf02d32aa84c5cb68347f4507daef2a2e9. Release
student-runtime-c4ac339c1b57 contains the continuous range estimator.
Readout session 79369 completed block 21. The first 22 native blocks
have 17201 groups, 16913 qualified and 288 unresolved.

**Matched left-hand source.** The left-side strength bias in the
reserved comparison motivates a paired case at (−54,0,54) mm. Under
`paired-interior-left-dec15/` declaration
623e508d0d040f764fdbfc024ac82ae50504549b81ddc45415ffdabb27797808
was fixed before either off-grid result. Transport session 53278
completed transport/COMPLETE.json
4310d6cdd11faa54df5980545f4cdaeb75eb0ec9d0ec96528296a08eff85c595.
Retain the paired view IDs and all 250/244/246 original Co birth times.
The detector-frame positions (−54,0,54), (−66,0,66), (174,0,66) mm
produced 17/6/1 positive Co parents and 233/238/245 silent parents.
The new native-co/plan.json
092a4b056fc5d3f4d098f2dafa200bd0697f52217d0d4be79a782618304768c8
awaits collection after the archive and 121/25/71 prior groups.
No new Ba inputs, currents or readouts. The two cases share background,
source clocks and the continuous noise streams. Keep them paired.

PR195 merged as 13506c906dccf474bb41f98a399d1ec91f496cf3. Release
student-runtime-59b495cb9863 includes continuous calibration. Measured
session 94088 completed block 20, giving 21 completed readout blocks.
These native blocks have 16395 groups, 16117 qualified and 278
unresolved. The single worker continues with the original inputs.

**Independent continuous range.** Under `stream-mark-range-dec15/`,
declaration 3b6fec622a9f478ac1b51962af30de788b99e55dd11b77fb760e705a822d0d62
binds the original off-grid clocks, two-ray geometry and prepared
reference. The fit and Control consumer are implemented. Assembly
awaits the weighted currents and the independent observation awaits
the original 96 groups. Preserve every open observation as unavailable.
Keep the fitted activity and range conditional on each view's count
support. The paired linearized error on score differences includes
simulation fluctuations conditional on the libraries. It supplies
no location uncertainty for an experiment. No continuous fit has run.

PR194 merged as 7e24637df3b4d623932455217845ca4a4419e4ed. Release
student-runtime-92c49847cf85 includes the independent mixed mark interface.

**Complete-clock calibration.** Under `stream-mark-calibration-dec15/`,
declaration b7e356644469c2d6a94a7f46af2b277b8946c286755a82309ca8dd78004d5e79,
session 70721 saved execution/prepared.json
fd73f580292c035f9367202982a4ce2ef482b2d739a6c653734eebd460e878e5.
Seven windows share the full duration. Keep the other five open
horizons separately. The 458 ready position/replicate entries retain
14827 accepted cards including shared traces. Of 532 total entries,
74 await the original weighted update. No new readout or draws.
The independent target pools 4764/4844/4720 initial Ba parent records
per pose, giving known mean current counts 63.6090/14.1734/4.0126
and unavailable means 0.4969/0.7331/0. Finish assembly only after
weighted reference collection. No fitted continuous location yet.

PR193 merged as ba1777f5a8796e19aced124d8d48eda841969cd6. Release
student-runtime-69609cec86ef contains the reserved marked comparison.
Readout session 35104 completed block 19. Twenty native blocks
retain 15662 groups, 15397 qualified and 265 unresolved.

**Independent marked mixture.** The standalone isolated measurement
interface and the original interior count-fit adapter are implemented.
Under `measured-mark-range-dec15/`, declaration
015c9ee8ba71ef952a0d85618eba91cc8cc4e1951d9a40da16c2c1162bb6f32f
binds the sealed calibration and same off-grid transport. Use the
saved count fit and its measured rows once they exist. Its first
marks alone enter the new fit. The completion envelope for missing
parents is distinct from local sampling error. The new mixed fit
and its Control display await the 96 pending currents.

PR192 merged as cc4a22316f7e5b48bfc33a31284157f99389b190. Release
student-runtime-25373db8307b includes the continuous interior readout.
Session 83248 completed measured archive block 18. The first 19 blocks
retain 14884 groups, 14633 qualified and 251 unresolved.

**Measured energy and contacts in the reserved Co halves.** Under
`marked-pose-range-dec15/`, declaration
134041a04eafbe14c2a5a61dc3d92fc568aec752ca2a9ebfd6ff13cb189f6bc3,
execution/calibration.json 0304bda35bbae996df3a0e01f37e75cd3646ca5bbe7617e5ac4db8c7fde3eecc,
execution/COMPLETE.json 8864522a7324bc41570e342ca3bbca85d031759d712f266ecbd1d0dcbfd25a9d,
Control reopened study da5bafe9f1654837ef8d7cccae38655a8b99fbbb62da0a0790cef07d75415c7e.
Use the 48 calibration triggers and 59 disjoint reserved triggers
from 2000 parents per half. No extra transport, currents or readout.
The four original three-view rosters share some of these reserved
blocks. Their trigger totals were (5,22,0), (22,5,4), (5,1,19),
(19,3,5). The Co-only fit shares an unknown parent scale across views.
Both the count and joint energy/contact kernels select the correct
side for all four. Left far, left near and right far land exactly on
the allowed endpoints. Right near gives 57.04468 vs 56.69273 mm at
56.56854 mm truth. Local standard deviations are 10.1930 vs 10.2772 mm.
These condition on the selected branch and segment. No repeatable
gain or submillimetre precision is established. The left-hand marked
fits also overestimate the 250 parents at 358.27 and 362.60.
Keep this calibration frozen for the independent mixed exposure.

PR191 merged as 3955e6f7d531a300960c72bdc96889ac1c2bbf92. Release
student-runtime-0ea1ab4c6442 contains the count precision study.
Through native block 17 the archive has 14123 groups, 13886 qualified
and 237 unresolved. The original worker continues.

**Continuous interior acquisition.** Under `interior-continuous-dec15/`
declaration b15e86dc3158023085e5781701174c4893c0afe14cae3ea3a63a3ee22e4fa581,
execution/schedule.json 3dd6377db22c1c30fe88b6440452c2020aa6f3e0a3286d2a2414603db795c513
orders the same 25 Co and 71 initial Ba currents at the original
birth times plus the actual group delays. The three views have
67/11/18 inputs. Keep the original 6756756.756756757 ns exposure
plus 10000 ns tail and independent noise seeds 261221401–261221403.
Only preparation has run. Use the same two native completions for
isolated and continuous readouts. The latter preserves all closed
trigger cards, strip sets and energies and any open prefix. Register
both together in Control. No independent distance or continuous
trigger count has been obtained yet.

PR190 merged as c482dc4a2581bbc2e93438efbe07fac582fb565f. Release
student-runtime-de747d9ada87 includes the independent exposure workflow.
Sessions 65128 and 61684 completed measured blocks 15 and 16. Through
block 16 the 13338 native groups include 13111 qualified and 227
unresolved. The remainder and the deferred contact joins stay open.

**Three-count range information.** Under `pose-range-information-dec15/`
declaration 86ee500855bbb30e20cdcc80a339ec266439ae155c4ee9d2f462c5dfeddc7a3d,
execution/COMPLETE.json 97e79989c4433ba9a4bff11838125d270dd79e15cd6a89dfa02d9404a58c74f4,
study.json cdbf2916e6f0f4c637d4e6533e3e901d5fa77e31f8cc917de1e6be09f90164b8.
Control reopened the completed calculation. All 20 segment midpoints
use 12 completions of the 2/3/0 unknown Ba calibration marks. No
alternative segment exactly reproduced the three model means in
these 240 cases at fixed calibration probabilities. Both strengths
are free. This algebraic comparison assumes the two rays and exact
geometric response. It does not establish experimental identifiability.

At nominal Co 37000 Bq (effective scale 34672.8645/s), initial Ba
mean rate 175191.20655/s and 6.7567568 ms per view, the right-ray
54 mm midpoint has radius 76.36753 mm. The local Cramér–Rao lower
bound on range standard deviation is 70.450–75.613 mm across
completions for one set of views. With the same finite independent
Ba calibration the limiting bound is 29.608–31.769 mm. Counting
and calibration variance contributions match at 4.659–4.667 sets.
These are conditional design values for locally unbiased estimators
using three isolated totals. They exclude waveform and strip marks,
global ambiguity and model error. The independent observation was
not used. No empirical error or coverage follows.

PR189 merged as 47ffd9d45b2390be54cefd4a2dadc80789bb0a51. Release
student-runtime-5b788d1be8e0 includes the independent range input.
Session 28011 completed measured block 14.

**Independent interior exposure.** Under `interior-pose-dec15/`
declaration 7994b355572609d7d9f8f5a7581f8b35049c75ce97b2249e20ef619457549eef,
transport session 1162 completed transport/COMPLETE.json
8b5bf86af634172fe948ddba08874974acd95b57525369d77defbe984c1a69d2.
The world source at (54,0,54) mm is between the 52 and 56 mm
axis knots. In detector frames A, B− and B+ it becomes (54,0,54),
(−174,0,66) and (66,0,66) mm. Keep the original 37000 Bq Co and
initial Ba law for the 6.7567568 ms views. Separate clocks drew
250/244/246 Co parents and 1194/1136/1212 initial Ba deaths. The
fresh transports produced 13/1/11 Co and 54/10/7 Ba positive groups.
All 4186 zero parents and 96 positive parents remain represented.

Native plans are prepared under native-co/plan.json
e385f0c1984fa7ec8f4cf3fc86d39bb60a28a25fe10b48d7047bf29b8b572dc9
and native-ba/plan.json
ff13ce79fbbd966286d85799daa5d5ed402d64c7a9ba5762288209617f5b5552.
Collect in that order after the live archive worker and the earlier
121 guided inputs. The new readout, count-only inference, independent
error report and Control support are implemented. None has run on
this exposure. No coverage or location result is available yet.

PR188 merged as b4713bb926f3044ed064159def6618b9c8c7b41f. Release
student-runtime-b3fe3e629ff3 includes the two-ray isolated profile.
The first 15 native blocks retain 11706 groups and 11501 qualified.

**Independent range input.** The optional `--range-response` input to
`gegi_measured_pose_inference.py infer` now connects the two-ray
fit to independent counts. It uses the sealed independent calibration
and matching geometric endpoints. A zero lower Co bound at a feasible
endpoint certifies the full bracket at all poses. Otherwise a linear
fractional projection permits independent endpoint class scales, an
outer relaxation. Independent measurement execution is pending. The
four earlier examples contributed Ba donors and cannot serve as new
measurements with this calibration.

PR187 merged as af79679ad818f2d56f1ba8a73e15af0fb68cef03. Release
student-runtime-a89420b385db includes the geometric range control.
Session 95366 completed measured block 13. First 14 blocks have
10905 positive groups, 10714 qualified. Keep joins 0–10 and wait
for native collection and readout to exit before the remaining joins.

**Continuous distance in the isolated observation model.** Under
`pose-range-profile-dec15/` declaration
1ed2fa9794c9ff60bd1b629ffa59ab80d6b2f8feebb4913f926b48dbbea4f6eb,
execution/COMPLETE.json
0e40218c22305883c9c5f1b64c5a4bd76c1498e2dcb70d9393728e1f69e8ef7f,
reopened study 05483f2e87bec69575dfb9d8b0e481e2bc367f4fcc63fcf971b87c7f99b5526c.
For case 2 the known-only maximum is on the left at 61.413 mm
(configured 56.569 mm), Co 63.349 kBq and mean initial Ba 116229/s.
For case 3 the maximum is on the right at 109.848 mm (configured
113.137 mm), Co 32.776 kBq and mean initial Ba 224341/s. Cases 1
and 4 remain unsupported by the calibration categories. All four
cases have saved feasible background-only solutions with zero Co
activity and zero Co intensity in each category. These witnesses
remain valid for every interpolated offset. Both entire segments
remain in the conditional simultaneous regions. The two errors
cannot characterize localization precision. No new input, transport
or readout. Preserve the separate continuous-acquisition failures.

PR186 merged as ac46958f0afec3ed8e6730ff53449fe7d78cb5e6. Release
student-runtime-10372ea8a152 includes the continuous two-rate fit.
Session 29047 completed measured block 12. Through the first 13
blocks the current worker recorded 10178 positive groups, 9997
qualified. Contact joins after block 10 are deferred until exit.

**Direct response along two rays.** In `pose-range-response-dec15/`
declaration f46fc89b5e06ed7f563ea8459869a0158f38b062b503320ce7fa3b47e47ad35b,
session 92140 completed execution/COMPLETE.json
d391903498f9562b2d2c57f91a731b48b8834cb9f209be0539086b54eb0da992,
reopened study 9882cda6a508200460b59b2109da561a7a3557092c8552f47145b0fb159f7bed.
The first local comparison indexed the stored nodes as the simplified
Control array. Reading the actual nodes field confirmed the same saved
midpoint. No repeat of the calculation. Two rays have 11 nodes each,
at (±d,0,d) for d from 40 to 80 mm in 4 mm increments. Reused all
eight old coordinates. The 36 new local maps use the two nominal lines
at 1173.228 and 1332.492 keV and the original volume rule. At the
84.853 mm midpoint, A/B−/B+ shares are 46.173/46.173/7.655% on the
left and 46.133/7.735/46.133% on the right. These are equal exposure
direct estimates before trigger selection. Preserve the approximations
of interpolated endpoint corrections and linear segments. No inference
off the two rays or outside 56.569–113.137 mm.

PR185 merged as 0e579ef8432e613b67ce7d764a315a45b090d9b3. Release
student-runtime-225a376bd240 includes the paired reference update.
Session 2354 exited 0 with 12 measured blocks. The automatic reviewer
declined the contact join citing concurrent writes during native
collection. Keep the first 11 joins. Batch the rest after the archive
collection and measurement processes have finished.

**Continuous two-rate profile.** Under `continuous-rate-profile-dec15/`
declaration b1ffbd5b7d62fd96e29167128af1be1ad269f80844bc4270cd297a06f7d0f050,
session 4841 completed execution/COMPLETE.json
4c9dc27393edcb0fcbfcbce3868a7e6c2441dff92fa9ad0c7db4411ec550d89e,
reopened study 0d3d33c1746e9f94a85c0228218f461c35194f536f53879b0909539aa1c9e0eb.
The local mean response uses all original controlled readouts and
observations, with simulated input counts confined to calibration.
The lowest joint scores chose left near, left near, right near and
left far, at Co rates 58.146, 32.628, 33.686 and 23.422 kBq.
Only case 2 matched the simulated position. Cases 1 and 2 have minima
outside the simulated input-count hull in at least one view. Every
case has extrapolation in at least one candidate. The score gaps
to the closest alternatives were 0.680, 4.866, 9.549 and 0.237,
with paired simulation standard errors 1.955, 8.734, 8.569 and
1.950. The errors describe finite reference fluctuations only.
No stable distance or validated coverage follows. No new random
draws or physics executions. Leave the controlled comparison sealed.

PR184 merged as fb2d5ed092e784ff0d40b25af06000aa0eb91e12. Release
student-runtime-a65b930518f1 includes the weighted deposit clock.
Session 84960 completed measured block 10. Once it had exited with
status 0, the next batch joined blocks 9 and 10, resolving the earlier
deferral. The first eleven blocks now have both measured and contact
records. Native collection continues from 8575 groups, 8416 qualified.

**Paired reference update.** In `weighted-pose-reference-dec15/`
declaration b136b282da67123d336abddefc4b64ee0095564a42dba0a13c3d9805b62e87b4,
execution/arrivals.json
7e1cfc58fe5ee9e59ccd7695f78c44ce018699fa5ec36a156a68bc61106a9713.
Used only the previously empty cobalt streams. There are 148 potential
deposits from 81 distinct weighted parents. At most 89 of the 912
reference traces change. In B−/B+ order by case, the numbers of
replicates with additional deposits are 10/17, 9/18, 14/16 and 0/5.
No new charge calculation or readout from these schedules yet.
The update and scoring commands are implemented. Wait for the declared
121 native groups, then use the frozen arrivals once.

Left far and right near have identical inputs to their original
comparisons. In cases 1 and 4 both points remain admitted, regardless
of the new signals. In case 3 right near remains admitted despite the
configured right-far source. Thus only case 2 can become uniquely
correct under this particular change. These constraints use unchanged
ranks and are independent of the pending charge response.

PR183 merged as b09ab0fc06145f2009b1691b2477cf54be28c55a. Release
student-runtime-d4f49682091f includes off-axis emission sampling.

**Weighted off-axis clock.** In `weighted-source-clock-dec15/`
declaration a822617949cd58048b12c024bf5d449ec258d33fb5bdf935e0b00f7ff0bd8e30,
execution/prepared.json
58b8fd74145318b87212456d68b9615b64789f5e1668cdf31e6bf853af47bcf0,
reopened study 5e585a2b901bcf3f7772abf132bb0227e80e79ed750c08840b115ee17381c07f.
All 1000 raw weights and the exact 121 pulse inputs and delays are
bound to their two relative positions. For the right-far hypothesis
at B−, mean positive decays before the original cuts are 0.80925,
1.04855, 1.04855 and 0.21060 in case order. For left near at B+
the means are 1.80305, 1.80305, 1.80305 and 0.49134. These are
predictions before electronics. The other 40 cells are unchanged.
The source0 emission donor is separate from the twelve observed
exposures. It shares a numeric seed with the original right-near
calibration pilot. Do not assume independent calibration errors.
Attachment to native currents is implemented and awaits collection.

PR182 merged as b5fc7e216c7a3a30c2da35f9086ba1870a6ef078. Release
student-runtime-e9e3b1cb7d3e includes the three-view rank comparison.
Native Co block 9 closed at 7766 total groups, 7627 qualified.
Session 10279 exited 0 with 10 measured blocks. Automatic review
declined the subsequent contact join due to possible concurrent writes.
Joins 0–8 remain sealed. Retain measured block 9 for the next batch.

**Off-axis calibration for the two empty banks.** In
`offaxis-cobalt-dec15/`, declaration
39488d9e47e1e66be50e179d4acf1f22e9170ba99cfd6d8227e66fb41106faeb,
prepared.json 38faae7de286d38232ecd671e4beb8c62b4a813b16ce225b7431047814db7116,
transport-complete.json 9e2618d9a28a59d0aab59643356156ad4311fe821f0e27a449cf2e09de155a85.
Both runs used the 500 existing source0 trees, 998 decay photons
and 2498 leaves. Use the two photon guides with equal allocations
and the original 50% full-sphere mixture fraction. Position-specific
transport used the existing binary and per-pose seeds with MTwist.
At (−200,0,40) and (160,0,80) mm, 69 and 52 parents deposited energy
in Ge, with 431 and 448 physical zeros respectively. Weighted per-decay
deposit estimates are 0.0041942 and 0.0072122. These are coupled
transport estimates before electronics, without measured trigger claims.
Neither earlier training set nor any held-out observation was replaced.

Native declaration 678fafd71011aaad9c3989fd54932f5351c8f3645ce01465905966c27bd5c203,
native/plan.json f33683b021851f41ab0402b0323d2427b8ac5d9f1277c1e3a999b583ef35878a.
All 121 groups prepared. After the existing archive worker releases its
lease, use `gegi_parent_history_native.py collect` with that native
directory. No drift, noise or scores have run for this new bank.

PR181 merged as ec2bd9e290e371d2b11e6d1dac09230b4f8c84d4. Release
student-runtime-3e3e2cd9871d includes the continuous source clock.
Session 44699 completed measured Co block 8. The contact join through
that block is complete. The single native worker remains active.

**Controlled three-view continuous readout.** Under
`continuous-pose-reference-dec15/`, declaration
5991992df6abe3591b635caa4126ae999f8223dc2892b94473cb513e4220ed92,
session 97797 completed execution/COMPLETE.json
aada5c15a92380f5370c421e04f6afd1a8c5833af245945e9f9babfa69849f95.
Session 25070 completed rank/COMPLETE.json
4d9cc2f935868859beda1669153bb94de50dda118fa81826b3c8654d4c53c38a.
Control reopened study
88cf8f6ecd65b57ed7e6e6cf1dda489d9ea995a0d2e63a8d07dc903ac1ebf1eb.
At 37000 Bq Co and 175193.88581432044 initial Ba decays/s, the 912
references used 842 distinct readouts. Each replicate shares Ba and
noise across candidate positions. Identical empty Co inputs share a
trace. All 253 committed cards enter the joint time, contact and energy
category comparison. Treat the five open horizons as fixed external
cuts. Numerical failure times supply no location score.

In left far, left near, right far, right near order, inclusive ranks
out of 20 are (10,2,1,2), (1,1,2,1), (1,5,2,9), (11,6,14,3).
Only rank 1 excludes. The only unique result located a left near
example at right far, 113.137 instead of 56.569 mm. The other three
retain both distances. No unique correct result, calibrated coverage
or unknown-rate estimate. Training sets cross-minus-200 and cross-plus-160
have zero currents out of 250 parents each. This does not imply zero
physical interaction probability. Keep all original references.

PR180 merged as 9c2c997f1b2b275703b3309febfc8d47beb26876. Release
student-runtime-dd30e3463272 includes the independent measurement command.
The Co response worker is still active. Blocks 0–7 have both the measured
readout and the parent join. Session 10802 finished measured block 7.

**Continuous source clock.** In `continuous-source-clock-dec15/`
declaration 74a2fbb23cf119756cfe7675dec1b0dde8ddf8a28a69d5d13892eabfc1f4c395,
execution/COMPLETE.json
6efe18ce634133db81fe5162e0c413cdb4d0138447ea44e6981c64b80a2c51e6,
reopened study 7e03cf76ccdb42ca3d124086699c12ac44a1ce284d917ee368e8f3668475f653.
The actual streaming readout propagates two analog poles including
50 µs feedback. Its baseline, recent samples and ongoing groups persist.
No finite quiet gap unconditionally recovers them after a missing current.
The original 12 records have 253 committed triggers. Seven are closed.
Five retain their exact right-open ADC windows and checkpoints, with
8182, 260736, 152002, 67856 and 92063 frames before the unavailable
current. The previous settled intervals also remain intact.

The empirical library law integrates each current onset delay against
the actual finite Co exposure and decaying initial Ba population.
Use the original Co training halves and disjoint Ba donors, including
quiet and unavailable parents. The open equal-4-2 trace has no
corresponding unavailable mark in its
empirical calibration. Use its original cutoff as a fixed horizon.
No position information is assigned to numerical failure times.

## Continuous local development — 2026-12-14

The owner requested uninterrupted development within each activation.
The existing 20-minute reminder was updated and verified active in this
window. It recovers idle work and proceeds across individual milestones.
The owner explicitly authorized science and requested focus on the
principal problem. The active reminder now permits scientific calculations.
The owner explicitly restored automatic GitHub synchronization on each
deliverable, including scheduled activations. Continue without waiting for
the whole M3 milestone. No competing owner, production acquisition or reset.

PR136 merged as 98cf772229c4b50908be708e82c24ca3fed8b6da from
0d2d4efadb056c78a6703ad1c6b0a146937942b5. The package builder found
that the existing correlated emission generator named in the manifest
was excluded by the transport source allowlist. Include that source
with the manifest. No calibration or scientific data are part of the ZIP.
PR137 merged as 23fd6dc15692f22fa00e42baf5d4db79d04d60c7. The shared
software release student-runtime-2727be631686 was published.
PR138 merged as 1e56705263508b98d5983a2584873f985fcd12a0. The shared
software release student-runtime-944f5bd92c4e includes the precision fix
and the independent fixed-direction distance study.
PR139 merged as 13add4b2d7145a2122e703ff1ab6ca0103dbfc37. The shared
software release student-runtime-f692989f40d2 includes the two-energy
response and the independent transport entry point.
PR140 merged as 560af5eb318d4b871702e0311ddaca4b7521b419. The shared
software release student-runtime-79fb12c182f3 contains the four-position
photon analysis.
PR141 merged as 37c58229d02ef8d62dff9c2e58d2c5276cc99964. The shared
software release student-runtime-95f3e3805e85 includes the whole-parent
Co60 comparison.
PR142 merged as 7e12393bdd6a0bb0305590dbd04d7d86f1ea665b. The shared
software release student-runtime-2926d13cd12f includes the continuous
mixed-source finite-grid comparison.
PR143 merged as 04c4c2bd7eae8aee885a5b589d41702b0a0876ad. The shared
software release student-runtime-ef808ab32789 includes the independent
mixed physical cases.
PR144 merged as b845efc7489672a90251ef86bdafdc34624d6998. The shared
software release student-runtime-2a549bf02592 includes the causal bounds.
PR145 merged as 25f2cb54148222ff58829594e01bbaa5f0419033. The shared
software release student-runtime-38610ac19d79 includes the two activity
assignments in Control.
PR146 merged as e85f8e90a2ddde65380b65ff56ad53af06b82cb7. The shared
software release student-runtime-d5381e912b8c includes the early Cs137 bank.
PR147 merged as fcf4ef98127eb260a2402839384d0e510319d251. The shared
software release student-runtime-3e6e4a4de515 includes the strip profiles.
PR148 merged as 160d6245f35037f6e68d3261299b6b7972ade15e. The shared
software release student-runtime-174b8de73a5c includes the two poses.
PR149 merged as 315e6caa35dd6bbb9500273ca51f03e17baf8743. The shared
software release student-runtime-50dd2f0392d6 includes the three poses.
PR150 merged as 828db9e70568a42df048b389e44f1d09c253a64f. The shared
software release student-runtime-300a1e7fe4ae includes equal-time views.
PR151 merged as af95e622933865ffeb8a498b7328b2fedb097ba5. The shared
software release student-runtime-da9b28c00a50 includes continuous views.
PR152 merged as 51c19158ad9b5d0d574d569a6316c15121141be4. The shared
software release student-runtime-dcf94e3db1ba includes joint activity.
PR153 merged as 24e6934cc814f6bc01e0c9ce467e93aafb2c749e. The shared
software release student-runtime-6984d3cf997e includes the count-stop model.
PR154 merged as 05229b6d19acc01b76888cac9af7c668a395adc3. The shared
software release student-runtime-2dcfc31e6ab6 includes independent mixed cases.
PR155 merged as 5bf46b38244b2c6b2e7397e048f5980c4c055a5a. The shared
software release student-runtime-4f1758078fe2 includes mixed three-view clocks.
PR156 merged as 0c60cf003c9f48127049cb255496ed8109f6052e. The shared
software release student-runtime-dd7207a64cae includes the initial inventory.
PR157 merged as 827bbae972002577b6759e61f63b33a1622cd583. The shared
software release student-runtime-c91c98510fab includes the two-rate fit.
PR158 merged as 0323df990b09e3b81a6018d32ab9f180d321c4ca. The shared
software release student-runtime-17f58e4e3a8f includes continuous spectra.
PR159 merged as f68dc64b761154a8f4497a383351c3f5a0ad77f6. The shared
software release student-runtime-5381a6d49beb includes count-stop spectra.
PR160 merged as cf88011c028f78385bf14ec40caef12e50eb338a. The shared
software release student-runtime-bf5345e1c01b includes measured pairings.
PR161 merged as e726c39d1effae89754ffd609102e3145896798f and records the
missing center response.
PR162 merged as 492583e2921681281bb2c1c1137973fefb9947e6. Release
student-runtime-1508672a0cdc includes all-order geometry.
PR163 merged as 577950c869492024b299a81f75561ca8c6d84652. Release
student-runtime-ae3d1b875dcb includes measured strip footprints.
PR164 merged as b347d24d3c347e6d65f1917d8b567f06c7c82210. Release
student-runtime-814aa6710638 includes the continuous radial families.
PR165 merged as 97591cfadf140e6f37d53482cf77ab7494b78066. Release
student-runtime-a776befa84eb includes the nine waveform comparisons.
PR166 merged as f5537e0c73a0dd85fd2af5f708578aced02e4e50. Release
student-runtime-a9fbb6b3fe7e includes three-view pattern comparisons.
PR167 merged as ae40107f610ed11a104c4dc2760d4a4713af1a59. Release
student-runtime-f20522938d0f includes the isolated response matrix.
PR168 merged as 0afbdfbc594204ad78dfac064f910122faa20547. Release
student-runtime-a60ab7b8e506 includes joint response regions.
PR169 merged as 79cc5946957d948d7b4032d85f82e8c916481f6d. Release
student-runtime-d094990fac57 includes isolated known-trigger likelihoods.
PR170 merged as 8276eccff5446fd8ae238bd30bb16990f126b703. Release
student-runtime-ff4b63258513 includes the current-boundary archive worker.
PR171 merged as b912e5ce161c5be4957dd2b030483dbdee7acd2a. Release
student-runtime-cbe79b7439cc includes the isolated archive measurement.
PR172 merged as e608c130b3bbae4b767eabc43f564ebdb0cd5e05. Release
student-runtime-724c13a15deb includes direct photon maps.
PR173 merged as da26ada8eaab5a3710944b3e5243e1f2280aad1c. Release
student-runtime-eed311ed6a07 includes archived X-strip contrast.
PR174 merged as f9400d57386bddf08e6834ebac3d115a2ce9c1a1. Release
student-runtime-1e38cad031c2 includes three-pose line inference.
PR175 merged as 05fbcff7c5e61f163e86714e4af9fe354633e6da. Release
student-runtime-1b5725ca0635 includes the independent Ba constraints.
PR176 merged as cae589837ffd6e6dc300d02920899bd0e4f06da7. Release
student-runtime-d94aed54458b includes the full emission geometry.
PR177 merged as 95a8da86e648b567aeca9ec9161dfe822738d851. Release
student-runtime-8c7368968ee3 includes the whole-parent contact join.
PR178 merged as a191a7425e84f8049f844d96c9e0dfdd9eae162f. Release
student-runtime-4e5c1f0d0bd8 includes direct parent probabilities.
PR179 merged as 66671f2430dd8a89a46aeb9c0950f23f695e6621. Release
student-runtime-21aebef3f8ec includes the pooled measured response.

**Independent measurements.** Under `measured-pose-inference-dec14/`
reuse declaration 65d69f399d37d623300cc936533906012e59df0b5552cb76910d6545ed534776
and exported execution/COMPLETE.json
d20d1bc96af8c40f6ad249329844b886e3c9ddf1866831f57ca3b19e40596dfd.
The standalone inference command takes three measured category vectors
and live seconds. The export used 4764, 4844 and 4720 Ba deaths once
at A, B− and B+. No new independent observation has run. The export
contains donors from every previous case, so those cases cannot be
evaluated with it. Their disjoint results above and below stand.

**Pooled measured response.** In `pooled-pose-response-dec14/`
declaration a593d0bdf947a7f6dc6c8fc945039f0887157bba47155eadc735448f450f37fe,
execution/COMPLETE.json
acc82442e00c8c96705454454dbfbb1d1000cce938b4dd25f0d8539f97f90b8a,
reopened study 322f77e52d30ed42318cb151ccb6f32bb80bbe6a642fca383017f773f03bb15f.
The common trigger scale was 0.93710445. In the independent reserved
halves, 48 predicted triggers compare with 59 observed among 2000
parents. The known-only maxima in cases 2 and 3 select the correct
left near and right far at 58.704 and 30.412 kBq, respectively.
Cases 1 and 4 have unsupported observations. The B− missing-energy
and B+ line categories respectively are absent in both corresponding
calibration columns. Preserve these failures. All four cases retain
all four points in the conditional simultaneous regions. Conditioning
on the finite geometric factor does not establish absolute accuracy.
Session 3011 completed measured block 5. The geometry join through
that block is complete. Continue the existing native worker.

**Direct response per decay.** In `cobalt-direct-parent-dec14/`
the 41 exact energy keys were missing. Rate declaration
0c11d9530d72cca61fececaa9a0e51bd5f937f5c898f3429c4f4363e0966af69,
rates/passive-rates.json f45c3db944e1eab6e2fb0ae216ffd73949b121636cfb9cc58c327f59014e2db9,
zero primaries. Direct declaration
52182ec3ec5e33d574e2e39a37aba931b281505642a19316769756bfa647ff87,
session 30800 exit 0, execution/COMPLETE.json
106d3e2f95d2770c538a047c4314b49db4ab8645ccab5ed62127754b58e8f27f,
reopened study d27e9eb9502bbfdc5add034ed1f8494a3b109de593316b32f890ec60cc8b2ce7.
The same 300000 emissions at eight positions give direct interaction
probabilities per decay of 7.1885 ± 0.0247% left near, 7.1858 ± 0.0247%
right near, 1.9454 ± 0.0138% left far and 1.9171 ± 0.0137% right far.
Errors reflect emission sampling. Retain the joint covariance, exact
line and X profiles, and zero/one/multiple photon probabilities.
Multiple direct photons contribute 0.1396% of all right-near decays.
This is a physical offset for a response model, not a trigger probability.

**Whole-parent contact response in progress.** Use the declaration
`cobalt-contact-response-dec14/declaration.json` with SHA256
2cbde422d4455e7f40c9167e63b3fdebdd3c214a9ff4bc160b83834e3e05f91f.
Blocks 0–4 are joined. Session 73624 supplied readout block 4.
Of the first 50000 parents, 3859 deposited energy in Ge. There were
3698 known triggers, 80 known quiet positive groups and 81 unknowns.
122 positive parents have no straight source ray through Ge. 83 have
energy from multiple source photons. Six have deposits without any
radioactive-decay photon ancestor. There are zero unresolved ancestry
chains in these blocks. Categories may overlap. Keep these outcomes
without assigning a passive mechanism from the ray comparison alone.
Aggregate probability columns and Control registration require all
30 measured blocks. Continue the single resident native worker.

**Original Co emission geometry.** Reuse `cobalt-incidence-dec14/`
declaration 292b08e335097174e50a310057d17acf33f482be4de6200872ee2ea346a7e819,
session 60652 exit 0, execution/COMPLETE.json
4f2dd1aede8455cb00b080eb8a05259e5d98f57a48f3337465f613805daa1ab3,
reopened study 86b2bb0ac2ef44ea4ecfac4fbecd1c319d6c191121457265df30d8772ede3f8f.
All 300000 parents at (+40,0,+40) mm are represented by the original
track tables. Of 599594 radioactive-decay photons, 299550 and 299958
are in the original 1172–1175 and 1331–1334 keV windows and 86 outside.
299510 parents emit exactly one photon in each window. Geometric
straight rays miss the crystal for 226814 parents, cross once for
67849 and cross multiple times for 5337. These counts use the actual
birth coordinates and momentum, without transport or readout cuts.
Do not substitute nominal energies or assume a straight arrival from
a ray crossing. Session 66315 completed measured block 3. The current
native worker continues separately and must retain its original plan.

**Independent Ba leakage constraints.** In `pose-leakage-bound-dec14/`
declaration f817fc8eba50a3cc319db8a5bded163f7726569635804bae57cc5456031c5cef,
execution/COMPLETE.json
d55250f391b60abf0304b56483fe7f5b08e4c449a5e7bdd0db4551a8a3ea5bc0,
reopened study e55caeb64c0919bfe692a749a56ba174ab9967173dab36c97ecc81b4a0ccc2f5.
The same 17 completions use disjoint Ba donor triggers and the observed
total in each pose. Joint bounds retain the same 1/4/1/4 locations.
For case 2 at left far, a 16.08–100% Ba share is allowed. The wrong
maximum at 83.52% remains possible. Stop refining this projection.
The original whole-parent sets and the six unresolved observations stand.

**Conditional three-pose range.** Under `line-pose-projection-dec14/`
declaration a1b9c8174a497b3ef667aa4979c684dd869c21be4687c25bc99ab9b686c72e29,
execution/COMPLETE.json
4b879d8a3461947d475998d900f55404833196c6358ac80a4e41986a1440aea9,
reopened study 82c7e5b3469054196380094033fda61e4c34021ba1767fa156adb224e57bbeeb.
Above-window A/B−/B+ counts are 1/6/1, 9/4/1, 2/0/7 and 5/0/2 for
the four cases. All 4/1/1/12 count completions stay in the result.
Under the projected constant per-line acceptance model, the 95%
per-case construction retains only the correct far point at 113.137 mm
in cases 1 and 3. Both near cases retain all four points. In case 2
the maximum favors left far (56.569 mm error) with 83.52% of the class
attributed to Ba leakage. Case 4 admits right near or far maxima across
completions. The category was chosen after aggregate counts were seen.
This exploratory result does not certify coverage or supersede the
whole-parent sets. Keep the failures and all previous unknowns.

**Archived measured strip contrast.** In `photon-strip-contrast-dec14/`
declaration 03f5330fe2271b1e1636f0418e75e7fa49b752e36bbd7b220b70880b7a4004b7,
session 53717 exit 0, execution/COMPLETE.json
992df397e9c09b97e5ebf783fbf4c70d1c475a13f511673269f46d0f552594f5,
reopened study 475af65e02f136d7f614f582c63938aa6f73fe7d796304d9c428be88bb499849.
The direct X contrast identified the side in all 20 left and 20 right
10,000-photon batches at fixed radius. Left/right accepted 9731/9614,
known rejections 33/29, missing 268/274. Full missing-score envelopes
per 1000 emitted photons were [−9.642,−6.962] and [6.854,9.594].
These are deterministic completion ranges under the historical readout.
Neither single-event accuracy nor a distance measurement follows.

**Direct single-photon response.** Under `first-interaction-map-dec14/`
the missing 662.0 keV initialization declaration is
bb2b2875bd06cee022a0b289af5a4b12cc238aa39822af37ce3fec8260b3e8ae.
Session 81942 exited 0 with zero primaries. Reuse rates/passive-rates.json
0ef73d1031a82f5642d5dcbb80cbae0bff288f841458fd1a389ab29f1126a3c7.
The 661.657 keV line remains separate. Map declaration
af11010305c3681d771c28923917c8e048a9a98dc68c66bd3373a4e2f45e498f,
session 34056 exit 0, execution/COMPLETE.json
2532457002f8510bbf4c90de6a991da5a77ae287f27221615b82e8fd0bcbe991,
reopened study c29589121a2880e896c485db90528419d7a536a3428f878a01649a97bcee13dd.
The order-8 volume rule covers 73812.857 mm³ at 292864 nodes. For
662 keV and the two near points the direct first-interaction probability
is 4.69385%. Any nonzero Ge deposition in the independent full transport
occurs for 10032 and 9917 of 200000 photons per side, respectively
5.0160 ± 0.0488% and 4.9585 ± 0.0485% (binomial standard errors).
Different observables preclude assigning the difference to one process.
At equal exposure A/B−/B+ direct shares for left near vs left far are
73.72/19.43/6.84% vs 20.02/75.94/4.04%. No quadrature accuracy, measured
angular reconstruction, mixed-decay distance or coverage follows.

The independent measurement reducer is implemented. Its declaration in
`archive-cobalt-response-dec14/marks-declaration.json` is
e17758f8ced1d80ce38b60c27fd2afd484cc0a50507e24cd93fb819c27c3442d.
Session 63758 completed block 0 with 741 positive groups, 728 qualified,
708 known triggers and 13 unresolved groups. Continue only on newly
sealed blocks. Full readout and Control reopening are pending.
Session 77698 completed block 1 with another 776 known triggers and
22 missing responses. The first two blocks include 1484 known triggers,
35 completed quiet positive groups and 35 missing among 20000 parents.
Session 48036 completed block 2. For the first 30000 parents, 2366
nonzero groups gave 2258 known triggers, 53 known quiet groups and
55 unresolved. The current-boundary collection continues from block 3.

**Current-boundary cobalt archive collection started.** Under
`archive-cobalt-response-dec14/` the declaration is
25c32526c50b82e7c68815958ed32f027ac48439997bb26500a646605d2c82c7,
native/plan.json c96a445f1d22f23008502ce579edd8efd7cdc51ebe39679854ad44999e653b82.
The first metadata preparation used a path where the native identity
requires a basename. This was corrected before plan creation. All 30
original Co-60 blocks have the same transport model, geometry, decay law,
materials and (+40,0,+40) mm position as the independent pilot. Keep all
300,000 parents, 276,662 zeros and 23,338 positive groups. Archived drift
uses a different producer. Retain its 256 failures and original results.
One resident worker started with the current analytic boundary and
saved fields. The first 36 new transactions were observed in block 0.
Use state and actual SQLite progress for live counts. No new transport,
emission, field solve or production acquisition. This single reference
position cannot stand in for the remaining seven local positions.

**Extended known-trigger likelihood.** In `parent-mark-likelihood-dec14/`
reuse declaration 9e1aaa1a7091ffd6c0411615ac4f4f8aff906e59b0365bd8662a803ad67a461b,
execution/COMPLETE.json
64352070c289fda922710c5f4d7ff72c2989756c2c00ebc598e1b71ae9a1ca1e,
reopened study 98f979883a4adad42720c662f2b19a7e14ea4944fbeb20ee14b87a3a715175c4.
All 16 fits reached small objective changes after 13–16 updates. Each
highest iterate chose left near. Position errors in mm are 56.569, 0,
126.491 and 80.0. Far radii were underestimated by 56.569 mm. Of
104/91/109/95 known triggers, 79/65/90/68 had no matching joint marks
in either corresponding calibration column at those highest iterates.
The fit pushed the initial Ba mean rate below 0.001/s and cobalt to
186.6–222.9 kBq. Keep this failure and all six unresolved observations.
The EM stop establishes neither a global optimum nor calibrated accuracy.
The conservative response regions are unchanged.

**Joint response sets.** Under `parent-response-sets-dec14/` reuse
declaration ab14ffad05143e4be427b8872de3de79b85427d7bd6af03c6cff45057f553644,
execution/COMPLETE.json
8a69fe8e367136479f6d987e1e4a127a23cbe909139a58104ce6d39ad9fe9b4e
and reopened study 771ab7c68962d5040f453974e3f1e5c6a305d210ac574b08e660b5ee57137bdb.
With five exclusive trigger classes plus the total, all four isolated
cases retain all four positions and both 56.569 and 113.137 mm at 95%
per case. All 16 projections completed. Individual lower rate bounds
reach zero at the four reference positions. The two lower endpoints
need not be achieved jointly. Within the earlier simultaneous calibration
boxes five of six pairs admit identical categorical responses at equal
activity. The exception is left near versus right far. This construction
does not compare unequal strengths or the full electrode distribution.

**Single-parent measured response matrix.** Under
`single-parent-matrix-dec14/` reuse declaration
70fa5c58968a21281c789b8226762233fc484e031d8537a23856fcda1279f015,
session 50123 exit 0, execution/COMPLETE.json
e9561c700182dcc8caaf834c78dd212791c3e7aa1c43b9776576bb671ecd8c5e,
reopened study 80333289be601e7f862153f0198b533903e07a6545e38166cac69b417399986f.
Recovered the previously unsaved first-trigger energies on 506 isolated
records with identical ADC digests, sample counts, flags and trigger
decisions. No new random draws, transport or drift. The calibration Co
half has 48 triggers in 2,000 parents with 40 distinct measured patterns
(9 guard, 20 below, 19 above). The second half has 59 in 2,000 and stays
separate. Independent Co observations have 92 triggers and 1 unknown in
3,003 parents. Initial Ba deaths have 307 triggers and 5 unknowns in
14,328 parents. Preserve their 66 guards and 27 other missing energies.
Per exposure only the combined marks enter the observed counts.

All 16 known two-rate response designs have rational rank 2 and all
24 pairwise designs rank 3. These are empirical frequencies. A 0/250
trigger block still has an upper simultaneous probability of 0.03102.
Keep the per-case calibration envelopes and every quiet parent. Rank
cannot assign a source or certify separation with finite calibration.

**Three-view spatial marks.** Reuse `three-view-strip-patterns-dec14/`,
declaration 92da5b8957829ecfb9d0c24ab0094b3420ce1842539f5fd4146bf568b8cfa526,
execution/COMPLETE.json fa851893bc675226b7259d469669748cd4276a0be9fee0b37204872b13aed3af
and reopened study 811a2d4066f534426916a8572637da0071429c12eba5e0af7abd058ae01b1800.
All 12 continuous observations and 48 templates retained, with no new
drift, readout or random draws. Empty measured or predicted prefixes
prevent a normalized pattern comparison in 2/1/0/1 of nine view pairs
per case. Three cases remain unavailable. Right far selects right near,
signed radial error −56.569 mm and position error 56.569 mm. Its three
individual background choices differ. Preserve the misses and the five
open recordings. The four cases reuse prior templates and give no
independent estimate of population accuracy.

**Waveform evidence for the nine original strip witnesses.** In
`strip-pulses-dec14/` preserve the pre-native startup failure 64860.
The old request pinned an earlier tools/scenario_workflow.py. No events
were written to site-basis/native.sqlite. Keep its failure and stderr,
original declaration fa3bd1739030218f1332f1ca37b376084c9a2dc18ae92cc967f3a9d7134346ac
and plan 91458b19f5af6b24669456b125a283c6f9824a5695192adc7e8f6bf2cb31bcaf.
Only that launch source binding changed in the request. All 28 node
records matched exactly. Reuse current-declaration.json
e89d090ee635911a0e8ca0b1be2d7ad0322755da3e15e78eff66b13c4b7c091f,
active-basis/plan.json d8d3858aa6cdebb957d682ee4622b90ee379cb6ff9338fcfd40e27bc22a9cdde,
active-basis/COMPLETE.json 5384a0e043e8c12d5cd5e7751b0cee3ca9c3b665228a5821a2eecbb0a7c5d73d.
Session 9851 completed 28/28 new qualified 34-channel signals in 43.35 s
with no field solve. execution/COMPLETE.json
10f745dbb8e27c7e0eed0cc09b18a19152a7f152a56a55cd808e91a3586e4c29
and reopened study b26eef1ce3f2b343addeaf826e7645e8176ee0d15f6e6a8cc13a9d2e1837fbc5.

Measured 34×81 windows, nominal 15.1608 µV noise, fixed path energies
and internal delays, original first-onset interval [−40,20] ns. The
smallest grouped RMS for near/far/parallel is 14.98/56.24/98.86 for 47
and 52.33/71.39/87.32 for 62. For 47 the near full-channel RMS is 201.48.
Its single point per group omits split charge. The three 62 order 0
solutions hit +20 ns. The saved paths are examples, not global position
fits. Neither their ordering nor residual size estimates distance.
No change to 26/30/31 or to the original calibration failures.

**Continuous ambiguity in the original single view.** Reuse
`strip-ray-bands-dec14/`, declaration
b9419239a9aa8ec6e09e99a2e1de1baa73d0e5c6f281cb28702c1bd00a2d8cf5,
execution/COMPLETE.json
365e9f5acdb5f82dfb6a5eda3611b80904522da42eb4c40d2be4b833f61ca6b5
and Control study 003a5f724643133cc206281556aed53f49d8437c4e02763cdd2306b19c1d4d23.
All 115 interior paths propagated without new fits. On the (+1,0,+1)
direction both original IDs 47 and 62 have paths passing the measured
group rule at every detector-centered radius in (56.56854249,3534.11969237)
mm. For each ID the right-far order 0 family alone spans that full open
domain. The lower bound comes from the nearest input, the upper from the
world screen. The near points and the parallel limit have separate witnesses.
The opposite X sign has no demonstrated path passing that rule and remains
undecided. Without the rule both rays have full geometric support. These
families preserve flight lengths after the first site. Geometry alone cannot
isolate distance for this pair under these assumptions. This result is
independent of numerical precision in the old source integrals.

**Grouped strip footprints.** In `strip-footprint-dec14/` reuse declaration
7a67a61c8250110a32352e70346635f52a6586caff4b8ca6fae6809639036cde,
session 55299 exit 0, execution/COMPLETE.json
3b6555d509f1a79a56d45317ac66c773f8b8e4bd6623d6bdeecae290ec6602c8,
reopened study 2d93d4ea9277010328119ed062f743415be47c2b6d9db270c41f78a63891d3b1.
47 and 62 retain 8/42 assignments, 40/684 orders and 9/357 unsupported
orders respectively. Of 2,148 attempted paths across four positions and
two parallel limits, 47 has 31 interior paths and 62 has 84. All other
attempts remain undecided. Each event has one assignment meeting the old
pair rule applied to group sums. For 47 this uses (10,22) and
(13+14,19+20), 1004.6773 and 327.8361 keV with largest gap 0.118409 keV.
62 keeps four single-strip pairs with largest gap 0.058762 keV.
Within those assignments 47/62 have 1/2 interior paths at right near,
1/2 at right far, 2/1 at right parallel and none found on the left.
Maximum cosine discrepancy among these paths is 2.23e−16 or less.
The right ray admits multiple distances under the footprint model.
No left exclusion, waveform fit, interaction count or isotope follows.

**Measured order geometry, original 47 and 62.** Under
`ordered-line-geometry-dec14/`, declaration
6f1a64720177e9702ff0591ba20b9d04dd5324823a006fe528e0897a02edc938,
session 93167 exit 0, execution/COMPLETE.json
b4a86394f1b12ff23ca16dd006c22f505177f4da9d86c21175f167b856f21dad
and reopened Control study
dfcfcd757a0170ec4c6c39d7ea18b57fb5f381931d89bdd47a1460c98c5f1491.
With measured sums 1332.51336 and 1332.57463 keV, 254/330 and
4734/10464 paths have supported free-electron angles. Keep 76 and
5730 unsupported paths, 12 missing orders for 47 and summary-only 59.
Minimum worst internal discrepancies are 2.687° and 2.024°. Across
both events the best available worst angular gaps are 47.202°/44.451°
at left near/far and 13.002°/14.619° at right near/far. Parallel limits
are 44.451° left and 16.418° right. At right near, the angular witnesses
have peak X–Y gaps of 106.706 and 0.059 keV respectively. Neither the
geometric preference nor window membership identifies a physical source.

**Missing X14/Y02 calibration for 47.** Contact IDs (14,19) were absent
from both source archives of the 216-cell center calibration. Session
51580 reused the identical field and native response. All 11 original
500 keV center injections at depths −5 through +5 mm ended at step_limit
in 56.25 s total. None qualifies. Keep both unavailable pairings.
No replacement template is available and no empty bank was merged.
Under `measured-line-topologies-dec14/` retain cell-14-19.json
1c70502236144a3f64719d91779571697a88c87b3853a36a4f62065b7ac9e731,
cell-14-19/plan.json e9d6ecdb80a7cc3c9a445f018bd7e717ac7bbd30b4019da97699b41d3f6a7750
and cell-14-19/native-complete.json
cabe0b83736b0c3943f24c084326a9b4c2a54dd9a67131e7db7f8706fa83187c.

**Measured line-region inputs and published methods.** See the
[M3 literature and code comparison](tools/M3_SOURCE_LOCALIZATION.md).
Among all 70 triggers only 47, 59 and 62 lie in the original 1331–1334 keV
diagnostic window. The other two windows contain none. ID 59 has a
single X and Y strip and only a rejected summary. Reuse the old two-cell
unknowns for 47 and 62. No changes to 26/30/31 or the twelve null energies.
Session 27444 used the original center config for 47 at three sites.
All six covers remain, 216 starts and 55 initial states. Two covers lack
the (14,19) center template and have no starts. Session 96926 used the
same config for 62 at four sites. All 24 covers, 3,888 starts and 436
initial states are retained. The smallest possible worst absolute
X/Y pair discrepancy is 66.67963 keV for 47 and 0.05876 keV for 62.
These are model-dependent charge comparisons. They cannot establish
interaction order or full absorption. Control reopened the derived study.

Under `.local/gegi-reconstruction-v1/m3-candidates-dec03/measured-line-topologies-dec14/`,
declaration.json c385d4622703381bd00deebffc71a65cd0dbadcf0a0c92069f5924ebb0488c0a.
47/execution/COMPLETE.json 3b47a1d81395c7bb8fb6a471aadf5232ffd58da59e975febce2b4e13872e60f9.
62/execution/COMPLETE.json 3eaade36c2be0ce67bff943d60a2b1ba991abd5d5c64f6b58cb821180f4de68c.
Windows denied a hard link on the derived index. Retain the pending file
484140e9d9a035073113a90f91c7d607a2fbd7bde7799e403906dfb6037a29c8.
Exclusive creation used both saved inputs. Only the producer binding
differs from the pending index. No fits repeated.
COMPLETE.json cfbe7d0961a1cfd725417f62bca3c7e4be83127ade1d2e6779054b85a63e261d.
study.json ba8851c79e97b264facbbf7e55980630963fc50ce55aa00f8150bad65b7e05ce.

**Original count-stop spectral comparison.** Session 28344 used the
original 5,000-parent stopping rule conditional on the final arrival,
empty initial inventory, 300,000 archived cesium parents, the original
500-parent Co60 banks and one common paired clock and noise realization
(541281901 and 541281902). Keep the entire input bank including its five
unresolved early Cs groups. All eight new spectral readouts closed.
The configured Cs/Co 185/37 kBq split drew 4,195 Cs parents. Its closest
spectrum was left near with gap 571/152. The exchanged split drew 824 Cs
parents. Its closest was left far with gap 1060/152. The original configured
point is right near. Both miss the side, and the radius changes when
activities are exchanged. This is a single paired template comparison.
No calibration accuracy or confidence interval follows. The source clock
still estimates only total activity. Control reopened clock-spectra-dec14.
Under `.local/gegi-reconstruction-v1/m3-candidates-dec03/clock-spectra-dec14/`,
declaration.json 46082de8a1d7e276fe207034772aa8ec6fc9445e69296a3bf5ee4c3783e346b1.
execution/schedule.json 040a8b70ec6eb0de14377e4c103f661f6b3e5129ef1942ed2b230bbe3204202b.
execution/COMPLETE.json 4632fc8c7e3cbaf4b67c8f321bacbd25d1f6fff91767c081c0fe043e4235d1f7.
study.json 773aae3827ce2fde1b64ae3234442af33d173b2c6d2285b8e13c4618b4a5d5e4.

**Continuous three-view spectra.** The single-view archive stores 25
candidates and 45 rejected summaries, distinct from the 24/46 strip
partition. Retain all 70 identifiers, including 26/30/31. The 58 measured
energies reproduce the combined 20 keV spectrum. Twelve energies are null.
Only candidates have full timestamps and face sums in that archive.
Session 98037 used the original 250-parent Co60 calibration halves and
independent ordered uniform clocks 261220001–012 on the original physical
exposures. Each of the four hypotheses shares the same Ba137m and noise
within a view. The 48 templates use 44 new continuous waveforms and
reuse identical background-only records. No new native or transport work.

All 12 observed mixed records retain their original triggers and five
open prefixes. For each case use the other three background exposures.
The closest mean cumulative spectrum gives left far, left near, right
far and left far in case order. The last result is wrong for right near.
Its settled windows end at 3.03940, 1.35648 and 1.84062 ms. Different
backgrounds change individual decisions in three cases. This compares
finite templates and supplies no coverage or off-grid accuracy.
Control reopened continuous-spectra-dec14. Bindings under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/continuous-spectra-dec14/` follow.
declaration.json aa1d199a7ea997557a0e6b97a48ed099dd7dd42427884997d14da1a16f7edc32.
calibration/schedule.json 329c64fc0dbfe953920ddcea2bcfec375bccadce186ee5d0aa8d6420ed9a77c3.
calibration/COMPLETE.json 7a6d68b7328e3c6c849494f5165e614d0c477f7cbd624e4a166a53fda2c161a8.
execution/single.json e563dbf8f4cbffff5e10fd0e0ef3bfd5449b66427d428a030d29b7e6487d3be2.
execution/COMPLETE.json 6e36f06568f6bd93b614c5db5630132d46322b4a9b2a5c6cfa8a06be718862fd.
study.json 4fdff8b79afc92fa7ad6f0b366ff3190064efee34acd55095c39b5ac73963759.

**Isolated two-rate position fit.** Session 8031 reused all 335 initial
Ba137m groups and completed 330 isolated electronics responses. Of these,
307 triggered and 23 stayed quiet. Keep the five unknowns and 13,993
zero deposits. The same Co60 calibration and isolated measurements were
reused. Each observation used mixed marked and unmarked counts only.
The initial daughter calibration used the other three cases at each pose.
No new transport, drift or random draws. Cases share calibration data.

All 162, 60, 60 and 486 count completions had a supported fit.
The plug-in maxima for left far and right far recover those points.
Left near gives right near. Right near gives either far point across
completions. Preserve both failures. The per-case conservative 95%
outer projection allows all four positions and both 56.569 and 113.137 mm
in each case. It accounts for finite calibration under the independent
isolated model only. Quantitative source position remains unresolved.
The separate continuous records, incomplete signals and original 26/30/31
remain unchanged. Control reopened initial-inventory-location-dec14.
Under `.local/gegi-reconstruction-v1/m3-candidates-dec03/initial-inventory-location-dec14/`,
declaration.json aee954de85dc1dc7e69b6d8b19f665c03d563e3ab06f3724e723d45a816a5ef0.
execution/readout.json e02a8ac28686d5312decdf85b180649823d497e78f08078cb97892e97865d081.
execution/COMPLETE.json d821f0e8ed2bde994812452043b1db291a268a74ee1367c0fb60d95104f5fbdd.
study.json 75d1a043a57d3d3959120746404ac5834d5c27cfe5dfe0584d31a77e5fc22cc9.

**Three views with pre-existing Ba137m.** Session 83135 used the installed
secular law at the same 185 kBq Cs137 point, inventory seeds 261219001–012
and one Geant4 block with seed 261219101. The original exposures exclude
the 10 µs readout tail. Of 14,328 initial daughter deaths, 13,993 had zero
Ge deposit. All 335 positive groups entered the readout window. New Cs137
families retain their own daughters. Session 22074 reused existing fields
in 145.28 s. Of 335 groups, 330 qualified. Keep step_limit in ba-equal-1-0
ID 40, 1-1 ID 971, 4-0 ID 554 and 4-1 IDs 268 and 369, plus the earlier
Co60 failure. No incomplete current was treated as zero.

Session 39158 combined the three stores with original noise. Eleven traces
changed. The four added signals for equal-4-2 all follow its existing
missing onset, so reuse its open prefix. Seven complete recordings changed
from 54 to 202 accepted triggers, with 78 candidates after superposition.
Keep the five open prefixes. The two complete triplets give (69,16,4)
for left near and (74,16,17) for right far. Both retain just the two near
points under the frozen pure-Co comparison. This misses the true distance
in the second triplet. Do not transfer pure-Co coverage to these data.
Control reopened initial-inventory-poses-dec14. Bindings under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/initial-inventory-poses-dec14/` follow.
declaration.json 5d18fde12ae44021af5598a66d0d81a05219bd3749510c9017907cefc5b4f6f7.
inputs/schedule.json 67806e38c10fc3d110accd64aae6d131d74ec363710f51ded15f04108aa52bbb.
inputs/batch.json 30127a5e3e3336fa302b1b616f68d28fc0be9dffdb1ff7e9d113c6c272aa6d75.
native/COMPLETE.json 1f425807bd95cdd42c4abe49e61919be9871b784d39253ee6892358710943bdc.
execution/COMPLETE.json 4d6419d4af91c5351a1342839d2745e704bef5bd610638470d526a68ee8c3ea4.
study.json c92c344ea4cd66fe08fcfbb13c55c9e39008d1fa07d6dfffbdd9a846c853e965.

**Independent mixed three-view exposures, empty inventory.** Session 6988
simulated 14,867 new Cs137 parents with Geant4 11.3.2 at the three
detector-relative points (−40,0,40), (−80,0,80) and (160,0,80) mm.
The world source stays at (−40,0,40) mm. Preserve the twelve clocks
261218001–012, transport seeds 261218101–112, 185 kBq Cs137 and the
original 37 kBq Co60 histories. Of 14,867 births, 14,573 gave no
deposit and 294 gave one group each. All 294 onsets were after
6,766,756.756756757 ns, including the tail. No drift worker or new
electronics ran. All 12 records were reused, including the open
equal-4-2 prefix and 89 accepted triggers in the 11 closed windows.
This finite startup observation does not describe an equilibrated source.
Control reopened mixed-equal-time-dec14. Under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/mixed-equal-time-dec14/`,
declaration.json 3fb42e3e5a27db308fc56c6c0cd28b3aa46d371323ec69e907f7296dc986cc2e.
schedule.json 9f18732084ba529cc2e1f608bbeb840b7974fb195c23e6dcfe6f225b83d9e805.
inputs/batch.json 220d2fd04caa2ae9678c328e17e204e5ca12e81a1641a725e575fb6f9876eb03.
native/COMPLETE.json 26f765cedc3df65b215ee816657c546b59ef231432cc1c8993a4257442510c96.
execution/COMPLETE.json 70caeab41a92c38bbde0c44af0336e7c644ca385c2f1953e804f506ceb054b76.
study.json 2a23ed69c757deab5adb06d183fa7f579344bc3ac00945d25bb8ab50dd09ed2d.

**Independent mixed count-stop cases.** Session 95663 reused the four
5,000-parent libraries and 161 current records. All 156 qualified groups
received their previously absent isolated marks. The same five responses
remain unknown in the original three incomplete continuous cases. Known
trigger/mark counts were 19/9, 52/26, 10/6, 70/17. The 21, 210, 63, 63
combinations of observation and calibration completions are alternatives
for four cases, never 357 independent observations.

The maxima were left near, left near, left near and right near. Both
near points are correct. Left far has wrong radius. Right far has wrong
side and radius. These outcomes hold for every completion. Even with
isolated data the count and X1–8 mark do not reliably resolve distance
at unknown strength. Do not tune this estimator or repeat the exposures.
Control reopened mixed-count-holdout-dec14. Under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/mixed-count-holdout-dec14/`,
declaration.json 7f04d9436e8f04f1f3efa1d27dbd43ab5c2d7babfc452ad5460200d940cf86f7.
execution/readout.json ac328686287cbdd02923eaa851a659a89afbbb054e8ee8a6a3ea4daa6041b364.
execution/COMPLETE.json 6615493fbb1264a5f9fa00fa4723f7669e903491357bc5eec2d257af90b7f082.
study.json 2b09f1dc240200f84e7bbe3019ef388c91e49bfd15bd2ff7906d68a2ef56b337.

**Original single-view count-stop mixture.** Session 85561 reused all
70 accepted cards, 24 marked and 46 unmarked. The separate isolated
Cs137 marks for parents 276105 and 279706 both trigger and hit X1–8.
At delays 9,230,256.587 and 5,569,709.749 ns the uniform-birth eligibility
weights are 0.5909772 and 0.7533639. Both are ineligible at the last
birth. No transport or native recalculation. All 21 count completions
of the five missing currents retain their original identities.

The fixed empirical maximum incorrectly chooses right far in all 21.
It fits Co60 at 139.788–139.891 kBq and Cs137 at 81.915–82.019 kBq.
The configured right near has relative likelihood 0.8402–0.8532 and
fits Co60 at 40.088–40.140 kBq. These ranges only span missing-current
outcomes. The total rate comes from the separate saved timing fit.
Both left-hand relative likelihoods are below 0.000036. Retain all four
positions in the finite-calibration outer set. The isolated fixed-bank
likelihood does not establish position or a confidence interval.
Control reopened count-stop-mixture-dec14. Under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/count-stop-mixture-dec14/`,
declaration.json 07952b40580c4c47d59b866112442c5624816c66eaf3c5ee0c1ce4a5f1c4fcbb.
execution/delayed.json 74fc2a958dafd2c005be81dc7bc72e16de9b96360ad70a8df2a3591d340c7a35.
execution/COMPLETE.json 8b69bc1b0a9374a42972c84c04cd202255daf909aeaaa04cdaa8ead0badff139.
study.json 5ee522974067228e0ff681ac6727c21bc8274c96b3ea08bc68d38207dcb57f14.

**Joint source activity and position profile.** Control reopened
marked-poisson-location-dec14. The joint isolated-parent likelihood
uses the three finite calibrations at each candidate, Poisson trigger
counts and the original conditional X1–8 marks. It profiles source
activity and response probabilities together. All six observation
completions across four cases were retained, including all three for
the missing fourth-case parent. No new draws or detector work.

Left far and right far maximize at the configured positions at
29.603 and 28.106 kBq respectively. Left near incorrectly maximizes
at right near with 44.936 kBq. Its actual left point has relative
likelihood 0.2733. Right near maximizes at right near at 30.484–31.780
kBq across completions. All maximizers get the radius right on this
grid. Do not turn maxima into probabilities or replace the original
order sets. At input 37 kBq, the separate 95% activity envelopes over
all four points in case order are [4.988,142.406], [13.625,252.743],
[6.342,161.415], [8.213,192.431] kBq. These wide bounds do not give
joint coverage for position or transfer to continuous trigger counts.
Under `.local/gegi-reconstruction-v1/m3-candidates-dec03/marked-poisson-location-dec14/`,
declaration.json 133fd2e8cd611f43482c31ac2424e98fa9871d5450bcc35adcf679dfc751f7e2.
execution/COMPLETE.json 4d2ca53ce4357f751997cf0688628dbc2e2e195aad40a40c04c0b316d823ecb2.
study.json 1fa4797cbff456bf65ebbd25e4a104d96c7a025bdd4e3095640fea1556ecfeb3.

**Continuous three-pose electronics.** Session 73837 replayed only the
new independent clocks and saved signed currents with the original
34-channel electronics, 10,000 ns tail and noise seeds 261217201–212.
Eleven windows closed with 89 accepted triggers and 35 candidates.
All eleven counts agree with the respective isolated totals. This
agreement does not establish independent triggers or equal distributions.
The last view of right near stopped before 1,841,247.5270688639 ns at
the missing current for equal-4-2 parent 68. Preserve 92,063 frames
of progress and one committed trigger in the open checkpoint.
The first three cases retain their isolated sets. Right near retains
both near points plus right far. This leaves one resolved radius and
zero unique locations in the exploratory continuous comparison.
Control reopened continuous-three-poses-dec14. Under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/continuous-three-poses-dec14/`,
declaration.json 7ce84a377a8c9a1edf3ca2b653c37eb9397edb7c5943f9850f420ea03cc4a0c8.
execution/COMPLETE.json b1a985a2419000e902cf71cc4d0ddc4adcc1db2d54b0ea08fb5078bc5cdfe7af.
study.json 6a684ba51eedad53cf86974226bf77c863734f4dfdff409e1eba6b79ed678852.

**Independent equal-time observations.** Control reopened
equal-time-poses-dec14. Twelve independent Poisson clocks at 37 kBq,
250/37000 s each, produced counts (236,243,239), (256,243,237),
(247,239,290), (260,251,262). Seeds 261217001–012 drive the clocks.
Transport session 60270 used 261217101–112, Geant4 11.3.2 and the
original model. Of 3,003 complete parents 2,908 give no deposit.
Session 50935 used the existing fields and finished 95 groups in
78.55 s. Preserve the step limit at equal-4-2 parent 68, group 0,
event 2809. The other 94 qualified. Isolated readout session 63620
gave 92 triggered parents, 2 quiet and 1 unknown among the positives.

The original calibration and pair rule saw only observed counts.
In left far, left near, right far and right near order these were
(3,12,1), (23,8,3), (5,0,14), (18,2,3–4). The near cases retain
both near points. Each far case retains its correct far point plus
both near points. All four sets include truth but none is unique.
Only two resolve distance. Preserve this loss of resolution relative
to the matched-emission examples. These are independent simulated
exposures with shared calibration, insufficient for measured coverage.
Under `.local/gegi-reconstruction-v1/m3-candidates-dec03/equal-time-poses-dec14/`,
declaration.json 0af0edff6725099b9ef6eb37ee1b05c8a92ed6b3608ea3980977e51603baa897.
schedule.json 0c4f1bad50b459402f3825b364fe66ac0709ac9159c5c36d147902f1d51ba577.
inputs/batch.json f08e6e0c18563701dd4c84fb36eeb65a1e8e5d507f0f60b6009e6bac357dfd63.
native/COMPLETE.json 8d32cf236f010968124171a5b2d2524684fd8916ce601b66c3491610b29392cb.
execution/readout.json fae5a8acdcf1ba9e22e2eac17e546f508c575332872354ee73d34785431c5de2.
execution/COMPLETE.json 136607d45bf3ddf1ecffcf0e7ad5e3f667a98d6cf8e5967a19791380bab2d46e.
study.json b8b0bea8ab72f6949c2841729d65ecb3dd6c1a892d5f4c4319218420bc26c768.

**Three fixed detector poses, unknown side and matched emission counts.**
In `.local/gegi-reconstruction-v1/m3-candidates-dec03/three-pose-location-dec14/`,
session 89144 simulated only the four missing Co60 local positions,
(−160,0,80), (−200,0,40), (160,0,80) and (200,0,40) mm using seeds
261216311–314. Preserve all 2,000 parents including 1,986 zeros.
Session 58709 used saved fields and completed 14/14 native groups
in 53.34 s. Of these 13 triggered in isolated readout. The original
four blocks were reused at matching local positions. The first 250
parents of each block calibrate and the other 250 enter the examples.

All cases use the same A, B− and B+ poses. Held-out counts are
(5,22,0) for left far, (22,5,4) for left near, (5,1,19) for right far
and (19,3,5) for right near. The simultaneous order comparisons retain
only the correct far point for each far example. Each near example
retains both near points. All four sets resolve the radius on this
two-radius grid. Examples share saved blocks. This is not a coverage
estimate or a location for the one-view 70-card record. Control
reopened three-pose-location-dec14 with all four decisions.
declaration.json 2f5c5558bc6a48f7324e4cbd6de4d74c1b731d839e60be0872b406f62b945850.
inputs/batch.json 26bcb2f73978def6910f643db63cbd7dfedf3377d782601421815776b5935916.
native/COMPLETE.json 20c6e8211cd8010220db663caf9581c364ced63d5ef27c73613a41155d22ad47.
execution/readout.json 2400ac6b0459237d770c592c961cd0a5e8167d2454a6b96d54d6bf3b05fe4190.
execution/COMPLETE.json af5f7b1339b3833a90c0bd35b416b5934e4d1f784ed72f85e1a7864cf149ba56.
study.json 65766294901248c220e8cef433baa8146356136a0dc36de6d22c0ce9843c061f.

**Matched exposures along a known ray.** Control reopened
two-pose-distance-dec14. Pose A is at the origin, B at (±120,0,120)
mm, rotated 180 degrees about Y. Each direction needs its own B pose.
This exchanges the two candidate positions. Reused the original isolated
Co60 blocks with the original half splits. No new physical exposure.
For the negative-X ray the calibration counts 15/3 give Fisher p=0.006546
and observation 22/5 gives a two-sided upper bound 0.001514. The positive-X
counts 19/6 and 19/5 give 0.012313 and 0.006611. Each test uses a 0.025
threshold for a per-ray 0.05 budget. Both examples retained the correct
near point at 56.569 mm. Both chose near at A by design. Do not reverse
the pairs and count new observations. Unknown but equal parent counts
are required in the observation. Equal live time alone does not ensure
this. The original single-view mixture remains unresolved.
Under `.local/gegi-reconstruction-v1/m3-candidates-dec03/two-pose-distance-dec14/`,
declaration.json 16b30d7cbe4782788b3110006a32ac8689d10b4bd09a5e1c5195a9e11715f904.
execution/COMPLETE.json 268832781b75ea31c5a31f3167c1678dfcee846467035cc6aa7a32e176a02daf.
study.json e28d98075dcd316ef31eeb5a1ab171206c4194f58ded968c0b03ec260101fea8.

**Continuous Co60 activity fraction from measured contacts.** Session
92668 used the original 70 accepted cards, including 45 noncandidates.
X and Y prefixes and both guards are present on both card types.
All 98 isolated Co60 responses were reused, with 8/37/11/38 triggers
in left far, left near, right far, right near order, each per 500 parents.
The new isolated Cs137 readout gives 77 triggers and 13 quiet records.
Five missing currents and two birth-dependent delays remain open.
The full Cs137 denominator is 300,000. No new native or transport work.

The 35 simultaneous binomial bounds project analytically over all Co60
fractions. Holding the simulated banks fixed leaves left near
[0.127907,0.187433] and right near [0.125790,0.240863]. Including
calibration sampling uncertainty gives left far [0.171078,1],
left near [0.064581,0.490584], right far [0.153697,1] and right near
[0.063333,0.516588]. Both radii survive. These 95% outer sets assume
isolated single-card parents, fixed phase and no electronic noise.
They do not give coverage for the shared continuous readout. Control
reopened strip-activity-profile-dec14 with both projections. Under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/strip-activity-profile-dec14/`,
declaration.json 7d094acfa525244f14704dd452cb694b1f4650e75abe5a1de21924a3919c669b.
execution/cesium.json ac3a35f9ab68c90233377033402cca6df0bc0af9cc34606124c816036d989baa.
execution/COMPLETE.json f2d0490a8bcc78a79e5067f2cc2bd59570e0501af06484fcdc669a6f20c60e8c.
study.json e0e87aa8b13e7416c235c391e6bf69972b4fb6ff159b08bfa16e1b6b0fb0038b.

**Early Cs137 response in the mixed acquisition.** Reused all 30
archived cs137-left transport blocks from gegi-10m. Of 300,000 parents,
285,682 give zero and 14,318 give 14,326 groups. The parent clock puts
14,229 beyond the live window even at birth time zero. Session 69611
computed the other 97 using the current boundary model and saved fields
in 93 s. Preserve all 92 qualified responses and five incomplete ones.
Block/local IDs 6/4026, 16/9948 and 18/3113 reached the step limit.
6/9443 and 7/4881 stopped without contact. No new transport or field solve.

Session 51922 reused 80 complete readouts, computed 64 with new currents
and retained eight unknown. With Cs137/Co60 at 185/37 kBq, replicates
3 and 9 (zero based) used 6/4026 and 7/4881 respectively at all four
positions. The lower rank is 1/20 in all four comparisons, leaving each
unresolved. With 37/185 kBq only (80,0,80) mm is retained at 2/20.
The union still allows both sides and 56.569 or 113.137 mm. The first
independent observation also admits all four in the outer set. Three
others remain unavailable. No continuous location or coverage claim.
Control reopened mixed-prompt-cesium-dec14 alongside the earlier model.
Under `.local/gegi-reconstruction-v1/m3-candidates-dec03/mixed-prompt-cesium-dec14/`,
declaration.json df66069e3db08f8f5657f0cbb211bf6a50f215c7ca008bf94141f5f1f5547e9c.
inputs/batch.json 9b32b561cc0f6d126a949a6d368419085f5ae9ef32b7c4ffe03d7dc133ccdeb0.
native/COMPLETE.json a7b9d5db555ea87d115a17a2be0d7dce085d1115c0a42dfc45e00d9b661a60d2.
position/COMPLETE.json e1d4ed523af24f29d2c0b302c03e749a0ce65db09c87d76b93fdddfc23fba19b.
study.json 8f55bf88b2f9c5a9de51aa5639bdad44ba3d29dff1a677dcaba779b61ddea58f.

**M3 activity and distance.** The original acquisition has 5,000 births
in 0.022542158190979045 s before the readout tail. For the configured
homogeneous Poisson clock, the total activity maximum likelihood estimate
is 221,806.624 Bq with a marginal equal-tail 95% interval of
[215,700.695, 227,996.585] Bq. The clock does not measure isotope fractions.

Session 12926 retained the original 76 references and ran only the
exchanged activity assignment. The detector, positions, parent uniforms,
clocks and noise realizations stay coupled. At 185/37 kBq Cs137/Co60 the
original 24/46 counts admit only (40,0,40) mm, rank 13/20. At 37/185 kBq
the counts admit only (80,0,80) mm, rank 2/20. All other ranks are 1/20.
The projected distance set contains 56.569 and 113.137 mm. This is a
direct activity-distance ambiguity on a finite grid. Neither rank is
a source probability. The sole available independent case still keeps
both far directions. Preserve the other three unavailable observations.
Control reopened `mixed-position-activity-dec14` with the original
25 candidate IDs and the 70-card measurement. Under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/mixed-position-activity-dec14/`,
declaration.json c7ba8a4117308a018683cedd14c97aed5a37c50f69625bdb0585e661a53adf36.
execution/COMPLETE.json f5a26c50353970ed4c235f19cb58aa355a39493b43fe04b4767c2df0ed6ec720.
study.json a8582846e209dced793f0cd474b07c059a59ca719ddfa60b42be9ddc970846e9.

**Partial observations before missing current.** The pinned GeGI_3D
model has semiconductor half-width 45 mm and guard outer half-width
41.999844994 mm before the diagonal intersection. Its drift law and
saved aggregate 34-contact histories do not specify eventual surface
capture at the three edge groups. The two broad-face groups retain
time-limited motion. No final contact or permanent trapping is inferred.
Under `.local/gegi-reconstruction-v1/m3-candidates-dec03/mixed-causal-counts/`,
the first command used the wrong path suffix and stopped before loading
the declaration. The corrected run completed. Cases 2/3/4 stopped before
7,143,637.298 / 5,811,753.062 / 554,821.456 ns. The open readout states
retain 357182 / 290588 / 27742 processed frames and counts (5,7),
(1,0), (2,2). Keep all three checkpoints, unresolved groups and case 1.
All four hypotheses have an integer extension satisfying the original
full-record rank in every partial case. This supplies no new exclusion.
Never score these prefixes as full measurements or change drift limits.
declaration.json ee4063609e9a8042f76a7c6b76fd20e1dd0e28c02daa9a5784a4b61c6903f168.
execution/COMPLETE.json 988a81a1a3f318c70ee3eb36b1603f9997ad08044fb5befb85be34c6cfa01503.

**M3/M4 independent mixed observations.** In
`.local/gegi-reconstruction-v1/m3-candidates-dec03/independent-mixed-cases-dec14/`,
session 2573 supplied eight fresh isotope-specific transport blocks.
The four positions in frozen case order are (-80,0,80), (-40,0,40),
(80,0,80) and (40,0,40) mm. Each recording consumes each fresh parent
once. The four (Cs137,Co60) counts are (4141,859), (4181,819),
(4213,787), (4190,810). Of 20,000 initial parents 19,038 have no
deposit, 962 have deposits, and 801 groups start after the recording.
Only 161 groups need drift. The four Cs137 groups inside the window
have parent-relative delays of 0.1314, 0.2780, 0.1940 and 0.1485 ns.
The frozen 500-parent Cs137 reference has no such early Ge group.
Preserve this finite-library limitation. Do not add validation parents
to the calibration library or change the original rank threshold.
declaration.json 4a2c5cc904aa849c8c5de8b08e8ab44d2b13d6b4c441eb7bbd517cbdd13b9f7d.
inputs/batch.json c7e49ba50c97619d540da517ba3a1fa5d11802f5a77200180acaa77756be2662.

Session 44671 used the original fields for all 161 groups in 144.32 s.
156 qualified, 5 remain unknown. The Co60 failures are case 2 local
IDs 266 and 416 (step_limit), 269 (stopped_without_contact), case 3
ID 202 and case 4 ID 25 (step_limit), all group 0. Saved endpoints
for 266, 269 and 25 include electrons at x or y = -45 mm and z = 5.5 mm
in detector coordinates. Cases 2/416 and 3/202 also show unresolved
carriers near the broad faces away from that edge. Preserve every
partial trace and both charge species. They are not completed contacts.

Session 91625 retained all four independent cases and reused all 76
frozen reference counts. Case 1 had 9 marked and 10 unmarked triggers.
The upper ranks in case order are 2,1,10,1 out of 20. Both points
at 113.137 mm remain, including the configured point. Cases 2–4 are
unavailable due to the five response failures. Outcome over all four
cases is zero unique correct, zero unique wrong, one multi-position
set containing truth and three unavailable. No coverage estimate or
validated position uncertainty follows from one available case.
native/COMPLETE.json 8a932550721095f170e2eb73d25aeebb4465330e170e0a979854f54071f8bc3d.
evaluation/COMPLETE.json 15fbf1cefd082dcc1431f8b3e5f08dc014c45827e87f07afe8dd4d6145757f3d.

**M3 mixed-source position result, finite empirical model.** Under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/mixed-position-readout-dec14/`
session 68181 finished all 76 continuous 34-channel readouts. The
original corrected-m3-5000-dec03 measurement has 70 accepted cards,
including 25 candidates and 45 noncandidates. The measured card field
x_collecting_strips gives 24 triggers with X1–8 and 46 without.
Original IDs 26/30/31 are retained, with marks false/true/true. No
parent association is used. This is a coarser observation than the
full ADC windows. It does not repair their earlier unresolved integrals.

The model conditions on the 5,000th birth at 22,542,158.190979045 ns
and the 10,000 ns readout tail. Initial daughter inventory is empty.
New Cs137 and Co60 have known rates 185,000 and 37,000 Bq respectively.
The four Co60 and one fixed Cs137 libraries supply complete parents
with replacement. All original zeros and daughter delays are retained.
Every recording has 1,127,608 sample frames before preamble. Between
139 and 203 groups per recording begin beyond the observation window.
Use the 19 independent indices with coupled clocks, uniforms and noise
across positions. No new transport, native drift or field solutions.

The mean (marked, unmarked) counts and symmetric upper ranks are
(17.947,47.158) and 13/20 for (40,0,40), (38.105,23.421) and 1/20
for (-40,0,40), (5.842,11.684) and 1/20 for (80,0,80), and
(11.421,2.053) and 1/20 for (-80,0,80) mm. The predeclared p>0.05
rule retains only (40,0,40) mm at 56.5685425 mm. The other three
are exactly at the coarsest rejection threshold. The configured
geometry and original trigger count were already known. A rank of
0.65 is not a source probability. Exchangeability under the finite
empirical model, finite library accuracy, independent coverage and
continuous position uncertainty remain unestablished. The empirical
simulator used NumPy 2.5.3 and the original acquisition used 1.26.4.
Reuse the original 76 checkpoints and ADC digests. No seed ladder.
declaration.json 1fa33d78a7c663f05543f3bf5da768e5f7d48025921a577e1a3192de672e44f1.
execution/COMPLETE.json 519eaef015839c9249fd5030280f816533d6ae6426bca9d61fa66bad80ae5c19.

**Whole Co60 finite grid.** In
`.local/gegi-reconstruction-v1/m3-candidates-dec03/cobalt-position-holdout-dec14/`,
reuse the 500 original independent parents and 41 native groups at
(40,0,40) mm. Session 13395 supplied only the other positions
(-40,0,40), (80,0,80), (-80,0,80) mm, each with 500 complete decays.
Their 38/11/8 positive parents each have one prompt group. Session
46138 qualified all 57 in 75.45 s with zero field solves. The 2,000
parents retain 1,902 zeros, 94 triggered, 4 known rejections and no
unknown decisions. The quiet-start measurement uses the first accepted
coincidence of each parent, with no incident energy labels.

In the above order, the first 250 parents per point gave 19/15/6/3
triggers with 6/9/2/3 X marks. The other 250 gave 19/22/5/5 triggers
with 4/14/1/4 marks. The two-sided 95% Fisher sets at known exposure
all retain both sides at the correct radius (56.569 or 113.137 mm).
Conditional on triggering only the first case excludes the opposite
side. All four retain both radii. The methods are separate. No joint
location claim, population inference or continuous coverage follows.
The reference geometry and reference library were already known.
declaration.json 4371b30f11cc6fd101a86e2b89c3c23f84877ef2b99eaafd4504c5b7325c3f13.
inputs/batch.json 42a97d6bcca780958e7e95ed543ec29c517d53173953048c06f4d3a2f4aac019.
native/COMPLETE.json 6ac232d01e5bb5b42db2e73c26375b24f0649cc9ae0a34a988a4364967d62d52.
position/COMPLETE.json 84bea83e2086e7f5bde32565fe2d80ccb993709fb57eaea0c7d9b5f1c5c64d52.

**Four-position isolated-photon result.** Under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/transverse-line-holdout-dec14/`
session 18594 completed four independent negative-x blocks of 5,000.
The 1173.228/1332.492 keV lines gave 38/33 positive Ge events at
120 mm and 10/7 at 240 mm. Session 84580 used existing fields for
88 groups in 187.63 s. The 86 qualified groups all triggered. Keep
side-120-line1 ID 2009 stopped_without_contact and ID 3070 step_limit.
Reuse the first 20,000 positive-z primaries and all 104 saved groups.
Their deterministic first-step extraction recovered the original ADC
hashes, flags and decisions. Total 40,000 primaries, 188 triggers,
108 with the declared first-trigger X mark, 3 unknowns.

At nominal 95% each test compares the two line blocks separately with
Bonferroni correction, retaining every completion. With emitted counts
known the four held-out cases (31 plus one unknown, 9, 39, 16 triggers)
each keep both directions at the correct distance and exclude the
other distance. For side-120 the front-120 alternative depends on
the unknowns. Conditional on line-specific trigger counts, the X1–8
mark admits both distances for every case. Both side cases exclude
front-120 and no other point. Both front cases keep all four points.
No case establishes a unique location or mixed-source coverage.
declaration.json 9111d76d8ff405ea8895020cb99d0f62c9df28a3fb4893f62b494b026b2d293b.
transport/transport.json b1c98c175596d7fe2d2a2712e24206684b7960ca45c60eefd23ce69dfcd72236.
position/COMPLETE.json 84ea0ab58820dbaab2ca593117104294815ead4afcb00370094c806a070f5639.

**M3 two-energy continuation.** Control reopened 17 bound artifacts
in `measured-two-cell-terminal-dec14`. Session 20509 completed under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/two-cell-terminal-dec14/`.
All 2,208 conditional terms retained all 2,060,274 empirical atom uses,
the stationary controls, and the original 11 absent two-site records.
The off-diagonal covariance sets the conditional second-energy centre.
Two positive probability-space nodes per nonempty Gaussian half and
eight azimuths preserve physical recoil support and Ge exit attenuation.
Both rates and attenuation use the original initialized Ge tables. All
terms have support. No convergence, incoming flux, full ADC probability,
trigger normalization or source ranking follows. No missing coefficient
run is needed. Reuse the 22 checkpoints and Control output.
declaration.json 3fe339ae54907e72bf14a355abac0bbcd15f3e912c09862f14f7ba9feb0e31da.
execution/COMPLETE.json b6cda5e645c294b84909bf83a7022b9bf154ab1fdd7e82c36d69754efa495f98.
The independent transverse mono-photon positions are complete above.

**Independent known-fluence distance measurement.** Under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/isolated-line-holdout-dec14/`
the initial observer run (62914) recorded GPS rounding to 1173.23 and
1332.49 keV. Retain that raw evidence. Double precision fixed the
mono-photon generator. Session 44768 reused all four original seeds,
geometry and observer. All 20,000 corrected first photon steps match
1173.228 or 1332.492 keV. Use precise-complete.json only for analysis.
At (0,0,120) and (0,0,240) mm, each line has 5,000 independent incident
photons. Positive Ge counts are 29/49 and 13/13. Session 4608 ran all
104 native groups in 79.94 s on existing fields, 103 qualified. Preserve
front-120-line1 event 291 as step_limit. The 34-channel nominal isolated
zero-noise readout found 102 triggers, one rejection and one unknown.

The predeclared split uses the first 2,500 of each line per position for
calibration and the remaining 2,500 for evaluation. Counts are 14/23
(one unknown) and 4/6 for calibration, 15/24 and 9/7 held out. Inverting
the two-sided line-specific Fisher tests with Bonferroni gives discrete
95% sets {120 mm} and {240 mm}. The wrong-point adjusted p values are
0.00277246 and 0.00646725–0.0101859 across possible unknown outcomes.
Neither estimate uses the test label. Two successful simulated cases
do not validate coverage or unknown-strength, noisy mixed-source inference.
Keep the original 26/30/31 study separate. No production acquisition.
declaration.json 8e30b05b8951bf8562b1034b1f41706cf21e5939ff16d3cbf1bfd4eb6ad82dae.
precise-complete.json 036d07ea2fe24a3ce5a55f47a8dc89e41862a57fb67e87de33a0788d7ccfe548.
native/COMPLETE.json a0ef457345530a6018bc0cdfe50a3e4dfd419c696d8b29bcbba95bae95f0f564.
distance/COMPLETE.json 0346ad5f76fcad93adf731d5223e2c6ffb5e364794e037e21debd376953e4b7f.

**M3 first-recoil response with electron motion.** Control reopened
`measured-two-cell-recoil-dec14` with all 16 artifacts bound. Use
`.local/gegi-reconstruction-v1/m3-candidates-dec03/two-cell-recoil-dec14/`.
The original fixed-site first energy and its marginal variance come
from each ordered full-window quadratic with the second coefficient
free. The Ge empirical law retains the full local conditional mass
and separate angular density. All 2,208 terms are available, with
2,060,274 weighted atom uses, no new random draws or native calculations.
The same 23 directions for 28 favor finite over parallel in 9 cases
for stationary electrons and 16 for the empirical law. For 18 the
counts are 23 and 19. The best branch may differ by law or distance.
These counts show sensitivity to the scattering model. They do not
measure source odds. Preserve the missing Windows SciPy import in
startup-failure.json. The existing transport environment completed it.
declaration.json 62a9da31a9a432ebc5877b67a30067a6dd596d4a586d3f4fb0206dc9efdd0817.
execution/COMPLETE.json 2d18d6dbbea2ce45830e9d7e6e1ebe93098dcf7bec232a170a3412d6088bca00.
The second-energy calculation is recorded above.

**M3 finite-clock background and predictions on the remaining original records.**
Control reopened `measured-quiet-trigger-dec14` (14 bound artifacts)
and `measured-two-cell-predictions-dec14` (15). All paths below are
relative to `.local/gegi-reconstruction-v1/m3-candidates-dec03/`.
No new native groups, fits, transport, acquisition, random draws or
selector calls. The results are local. No calibrated position yet.

In `quiet-clock-dec14/` merge parent birth intervals before integrating
over the original empty-start Co and Cs clocks. Keep the zero masses,
delayed daughters and unresolved native parents 362 and 196. The joint
probability of no additional current over the three windows is bounded
by [0.9774891081,0.9966945021] for source0 and [0.9959372203,0.9990374229]
for source6. No possible prior onset has much smaller mass 0.0013004143
and 0.1408765810. The conditional means and full 204×204 covariance of
signed 50,000 ns and 20 ns pole voltages retain same-parent cross terms.
Keep startup-failure.json (channel lookup) and interval-failure.json
(reversed possible-start interval found by the containment check).
declaration.json 88e9a7aeee16116cefd2552fced5acb0a8e8ea54cff5b187639dfc4a70accb08.
execution/COMPLETE.json 69977e0b43d01772ae8909add82b0f100c2f81f0960e4fc2948032876ef3e1fe.

In `quiet-trigger-dec14/` the joint candidate probability for 26/30/31
is at least 0.5644575 and 0.8221896 respectively for either fixed test
pattern. Use the guaranteed quiet mass, the two-pole moments, a rail
envelope, one-sided moment bounds, 15 µV Gaussian noise and half-code
quantization bounds. The closed rise block 32–40 admits all last changes
through 43. Both face steps and two active strips on one face are covered
for every end. No independence across cuts or windows. The upper bound
is 1. The old unstable +1.83257 estimate remains intact. These bounds
cover the tagged injections only, not an arbitrary physical source.
declaration.json 408202c4f954853973b8be873f036be367b1811b7f65bf15d7304ecec568b35d.
execution/COMPLETE.json f3c622d184e245dc545c731f0f40f5503ecf3c4af9a1bc857b9f0a5b2597df7b.

In `two-cell-predictions-dec14/` reuse 26/30/31 as the generators of
the 23 fixed points and keep all 22 other IDs from corrected-all25.
11 have no saved two-site alternative. The remaining 11 are unresolved
and have 12 retained reconstruction alternatives including both for 25.
The 24 ordered full-window quadratics use 24 existing native centres.
Keep all 1,104 finite/parallel branch pairs with absorption and continuous
escape separately. The best finite and same-direction parallel RMS
minima across rays are 4.113 and 7.309 for 18, 1.909 and 0.988 for 28,
29.428 and 10.253 for 33, and 3.029 and 1.053 for 63. These four have a
model-compatible local alternative, none a resolved overall fit. Minima
can occur on different rays. The comparisons assume fixed positions,
onsets and free stationary electrons. No common membership, probability
or independent acquisition follows. Reuse each original-ID checkpoint.
declaration.json e42a75658eab2dc50686dd39b0fa338dea123c7b37be2f129c684fbf42b8020a.
execution/COMPLETE.json 4083b80f9a2fbb589cbe83a0b93f28495c4dc39faabdd61c43f6fe25fbb1a719.

**M3 differential response at the original two-site peaks.** Control
reopened `measured-two-cell-transfer-dec14` with 12 artifacts bound.
Under `.local/gegi-reconstruction-v1/m3-candidates-dec03/measured-two-cell-transfer-dec14/`
all 69 generating terms are known, the 12 internal chords and outgoing
integrals are saved, and all 23 source-coordinate derivatives are locally
regular. The 24 missing exact material energies used zero primaries.
For example, trigger 26 in the 15-point pattern has incident optical
depth 0.3904–0.9839. Each photon coefficient already carries the first
energy Jacobian. Integrating the cosine delta over source volume uses
only the inverse cosine determinant. The separate volume per three
recoils includes the energy Jacobians. Never apply them twice or treat
either value as probability mass at a root. No physical event product.
prepare.json 99f64e9c0b7e539784e9417cf13f992064b66d302361264831621736f9515462.
inputs.json 4957d32cb0d183c6133c339086bd6bff7f760f815cdac1e5852055d327e7482b.
rate-declaration.json 78144692d6297098e0fd9689f48bca8b8b821cd541888525e9390400d2dc24ba.
rates/passive-rates.json 296fba49ab115bb60b4c2210dd75cd24b5c8e4a7157838165c3b9cdbfb5ced05.
declaration.json e84b8169f00636843e1e47073e215368c92a340d04ef5f32420747092635baf4.
execution/internal.json 68fd30a8967623dbf910d0cf279a37e50ac40ac35c27c29e7c3107213b05fc13.
execution/COMPLETE.json 1cc490a889e246024266b2ddb1f0a326ca95db903339b6de379a7a67d994c55b.
The finite-clock and fixed-injection results are above.

**M3 original two-site voltage and fixed-anchor electronic response.**
Paths below are relative to `.local/gegi-reconstruction-v1/m3-candidates-dec03/`.
Control reopened `measured-two-cell-adc-dec14` with all 11 artifacts bound.
Preserve original 26 and 31 fitted, 30 unknown_model_incompatible on the
x1 boundary. Each has a single archived alternative. Reused all six exact
native centres, original first onsets and both internal flight orders.
No new native, fit, transport, population, noise or acquisition.

In `measured-two-cell-union-dec14/` the common sample grid, ordered raw
voltage columns, all fixed backgrounds and projected energy quadratics
are complete. At the original locations and clocks, unrestricted full
34×81 RMS values in nominal noise units are 0.99235/0.99057 for 26,
1.18271/1.18075 for 30 and 0.99824/0.99009 for 31 in orders 01/10.
The 64 peak-energy triples have 378 complex, 108 opposite-sheet and
three outside-world/domain roots. All 23 nominal external intersections
(52.508–214.620 mm) are conditional on the failed 30 model as well.
The radial scales include only energy noise at fixed sites and clocks.
These are neither a localization nor distance bounds. Two preparatory
exceptions (constant location and tuple/list order) are in failures.jsonl.
declaration.json f030fd14cdeae3eb761d71a13f17017543821645c491d454a14fa21d37ad0ced.
execution/union.npz 23f4a695cd99d8de0a5d3e8d50a5842c9fea348fbf1e02128e1f7dcee5cfb8a0.
execution/intersections.json 4d328400c2d39b10673774c7b2b6126152a7bdbfc0ae6101e863096d5d0a5acb.
execution/COMPLETE.json 8b1aa72e8640bad221812eda69015de39b5ff2905c9436e091ad2dd266cd4c8e.

In `measured-two-cell-adc-dec14/` the 23 peak intersections reduce to
two exact pulse templates, 15 in order 01 throughout and eight in order
10 throughout. At fixed deposits the electronics cannot distinguish
locations within each template. Each added signal is distinct from all
parents in a complete retained background. Use all 16 joint integer
scores and 64 uses of the 16 saved noise residuals. Preserved the donor
NumPy 1.26.4 and current 2.5.3 identities. The initial version mismatch
before scoring is in startup-failure.json. Actual donor centres, labels
and residuals matched the saved hashes without replaying the generator.
192 fixed-anchor evaluations. Every template/background bank had 15 of
16 selections, one rejection and no sample unknowns. The original native
unknowns 362 and 196 persist. Both effective sample sizes remain one.
The log selection estimate +1.83257 is above log(1), direct evidence of
unstable importance sampling. Do not clamp it, rank, or claim integrated
probabilities. The new injection cannot replace a physical parent law.
declaration.json fe2e5127eae1d47b6b5b420ef8638e5276fbfac7d878d1dbd6387b87ab74c549.
execution/COMPLETE.json 6c074fb8dfb4f4ba855b5c9898974ded355e68a46e86f2582ce68d1c533ecbf1.

**M3 shared-clock and stopped-fit results.** Control reopened
`measured-clustered-history-dec14` and `measured-clustered-linear-dec14`.
In `clustered-history-dec14/` retain all 8262 unique codes, 12 signal
columns including later tails, eight order combinations and
eight fixed background rows. Preserve full cross terms in joint.npz.
All 24 windows have fully terminated earlier native currents, 16 include
new onsets. Earlier contributions reach RMS 235.524 before per-window
two-pole projection and at most 1.16e-13 afterwards. Before the first
positive measured arrivals, projected RMS is 0.98545/0.99767/0.95894.
The earlier tails cannot explain the old residuals in these examples.
No occurrence assignment or general absence of overlap follows.
declaration.json 8143a3424fed588888fad227b72df053e3300414054dcb84702bd13a9ff14a2f.
execution/union.npz 4fb10f9964b920b176da8c85691f2475d348ac591a39c6cadaee4f808342e544.
execution/joint.npz dd73b7b5ab75c1377157029995e5d4e70878be84d3a15894c93d4ffb8a3f118e.
execution/COMPLETE.json 90275bebc57292e2a3492b0cc8b013ba65418f0e76434d5c91ee199f6f69f40e.

In `clustered-linear-response-dec14/`, analytic projection onto the saved
three-slot energy and onset columns alone leaves RMS 12.4503/4.8146/5.4289.
Adding spatial derivatives formally leaves 1.6614/1.4552/1.0069, but
both 26 and 31 require nonphysical negative energies and out-of-cell
positions. Only 52/312 constrained tangent optima remain inside the box
on their positive face, all from 30. Do not adopt these displacements.
No original fit, derivative or waveform was extended or replaced.
declaration.json 26be6fa2d2ec033879f9ff7f907d45b722594cf1d1b69454dab3af27c40fe15b.
execution/COMPLETE.json 05f225a8ad5b0332034fe2c21ce378efd0b47ad6c5e4ed8acd3dc740ec5a874b.

**M3 measured two-cell waveforms and continuous recoil energy.**
All six studies below reopened through Control. Paths are relative to
`.local/gegi-reconstruction-v1/m3-candidates-dec03/`. No earlier fit,
transport, field solve, noise draw or failed response was repeated.

In `clustered-readout-dec14/` session 33096 exited 0 in 44.844 s.
Control reopened `measured-clustered-readout-dec14` with seven bound
artifacts. Four single-positive cells reuse their exact old nodes.
The largest recorded difference from multiplying and dividing a
singleton by its weight was 1.8311e-15 mm. The two positive-pair
centroids of 26 and 31 required two new native nodes, both available.
Use first positive slot 0/1/0 and one internal flight. The retained
zero slot of 30 starts at −2.74313824 ns. Its first positive pulse
starts at −2.74115734 ns relative to the same original trigger.

All six ordered 34×81 voltage bases and 312 conditional response curves
are complete. The projected residual sum of squares is exactly quadratic
in the second recoil at fixed first energy. Keep the raw centre and full
physical support including the 108 boundary limits. The unrestricted
two-energy least-squares lower bounds for orders 01/10 in nominal noise
units per code are 12.45176/12.45279, 4.81496/4.81209 and 5.49836/5.48640
for 26/30/31. Changing the source direction alone cannot remove these
residuals at the declared cell positions and clocks. This does not
identify their origin or establish overlap. The projection removes two
homogeneous poles per channel. No ADC likelihood, selection probability,
position choice or calibrated interval is implied.
declaration.json a8d07f70b820dfac98abce51c73fcabc1c8a500ab79f9beafdf8e7e407fafac2.
execution/COMPLETE.json 082045f873fb9d9c7405295d5d4c48e68fb938f6123f30dde86ac9e656d303df.

**M3 two-cell physical response at continuous source positions.**

In `clustered-escape-response-dec14/` the initial Windows import lacked
SciPy before any inputs were evaluated. Used the existing WSL runtime.
All 12 branches require 20 distinct energies. The two lines were already
available. Initialized 12 post-first and six outgoing energies in Al,
air and Ge with zero primaries. Session 68573 exited 0, Control reopened
`measured-clustered-response-dec14` with six bound artifacts. Reuse all
12 internal paths and their original eight-point outgoing azimuth rule.
The 26 intersections each retain every line and order, 312 known factors,
zero physical zeros and zero unavailable factors. At fixed centroids the
source flux includes the inverse square and full uncollided transmission.
Both Ge Compton rates, both cosine-energy Jacobians, the internal inverse
square, flight survival and world escape multiply a delta in the first
cosine residual. Its coefficient is in mm^-6 keV^-2 per emitted photon.
The separate fixed-branch Gaussian in that residual is a local guide.
Neither is an ADC likelihood or a source prior. No trigger product,
selection, posterior, source ordering or calibrated uncertainty follows.
prepare.json 909bca2d638d5a15b342e90e338d1fa0be9fea7e5fb80b74a9d26706734dba03.
inputs.json a88d938ef1774cb3d8b5f500cec1cfff143ce1c565595ebf56bd2b37eb6dd478.
rate-declaration.json 17f8056350b0251432d626a72ece5bf5c6f5373ec12e3485115a7a8d9808d853.
rates/passive-rates.json e62d84ad5384ffa55fbf7b700399b615b7b79224912b019d6860623f35b38779.
declaration.json aa7f28aa56ff263da5377d585e8a75435e566dd1d89b33e70d6133058885a674.
execution/internal.json e855383ae589d770f0d199f78686aa1b460095a0ceb594da6bab9e8d4236c954.
execution/COMPLETE.json 68db81d4676d210885804d2743fb07cb0bebb1f9232273d93b5476283ab97a37.

**M3 measured common-source geometry and local noise propagation.**

In `measured-clustered-cones-dec14/`, the saved measured profiles of
26/30/31 each give two distinct strip pairs. Combine slots 0 and 1 only
for this energy-centroid approximation. The fixed zero in slot 0 of 30
and its old M1 unknown remain. Two Co60 lines (1173.228, 1332.492 keV)
and both orders at each trigger give 64 triples. Of 512 algebraic roots,
302 were complex, 166 on the wrong sheet, 18 outside the declared domain
and 26 nominal external intersections from 55.0557 to 1718.3700 mm.
No triple was numerically unresolved. At the original 5 degree tolerance,
42.389–3341.158 mm is compatible. The adjoining 41.213–42.389 and
3341.158–3475.408 mm bands remain undecided. The separate far-field
angular comparison is compatible. These radii describe conditional
geometry within the declared world. Control `measured-clustered-source-dec14`.
Declaration 5f02d4ca3d53c78cb1c5f69cd7be6e27586e8672f96c1292b6796bf13227ae75.
geometry/intersections.json f0d1083bb9459a8714214ae75341dacd4bd18d5c70043baf1d0216b4990fed15.
geometry/COMPLETE.json 838b98ab4f4cb7b028801fea4ea9ea3659794e92f3c1b46df4957884741f6fec.

In `clustered-source-sensitivity-dec14/`, session 22324 exited 0 in
50.406 s. All 48 missing spatial derivative groups were saved, reusing
eight old centres and cached fields at the original 0.02 mm and 0.1 ns
stencils. The joint position, onset and active energy metrics have ranks
13/9/13. All 26 unsquared intersections have local radial noise scales,
0.222–789.168 mm. The most distant intersection has scale 789.168 mm.
This propagates independent perturbations to disjoint readout samples
on a fixed branch. All fits stopped at the original step limit with
nominal residual RMS 12.453/4.815/5.444. Model error, alternative branches,
selection and physical trigger dependence remain open. No calibrated
source position, distance or uncertainty follows. Control initially
assumed an optional kind on older profile references. Matching geometry
by role and binding fixed reopening without touching scientific outputs.
Control `measured-clustered-sensitivity-dec14` reopened all five artifacts.
Declaration f06f8d828f29ad3fedf3aed9c56bfc62b27da39bd452e4a9d6c6b96380dbbd71.
execution/COMPLETE.json ff4f9c2ee4a8ac9fc2516210d091cfab8b22aee8d269a588cdb14e32e5cefb0a.

**M3 paired conditional Co60 histories and response-specific selection.**
In `conditional-cobalt-marks-dec14/`, session 74977 exited 0. Four
populations retain 9130 parents and 1578 Co marks. Each position has
ten Co arrivals in the three original Palm supports (4/3/3). Sequential
guidance used the 34-channel observed window, all earlier responses and
the archived prior-only uniforms. The proposal mixes 0.1 physical mass
with 0.9 normalized known mass times window probability. Keep the zero
atom, both native unknowns and the product p/q times marginal Palm
weight for both lanes. All ten guided marks at each position have known
nonzero responses. Both unchanged p0 rows were reused. Control
`mixed-conditional-marks-dec14`.
Declaration e655f71fa81a7aeab9f3ffa0c55cb16aee3305f4837f620b6cf6e1789b7c0c86.
comparison/COMPLETE.json 2eaad4cf059013e2845db8b96f866b406c4ccc3d86e47bc5475e5f203e7eda6a.

In `cobalt-selection-dec14/`, session 55697 exited 0. All eight summed
voltages matched the archived hashes. Reuse all eight numerators and
the same 16 Gaussian residuals and mixture labels at both positions.
The changed proposal centres required 96 anchor evaluations. Each
position had 14/16 selected and two rejected under the proposal. Use
the full integer-cell mixture masses. The counts alone give no physical
probability. Known log numerators were −1345523695.49/−1142973563.86,
log selection −22448966.21/−33691473.37. ESS remains one in both lanes.
Source0 parent 362 and source6 parent 196 remain unknown. No ranking.
Control `mixed-response-selection-dec14`.
Declaration f2f71ee2c8cfeed2d88e48b3114130522dd3c41527bee8c4622d62847f60da71.
comparison/COMPLETE.json 323a9c09db2e9060663965550cc15c188aeee794cb1985fd67c879e9a1da9a12.

The shared readout is now complete above. Keep the signal model
conditional and distinct from a complete untagged population likelihood.

**M3 correlated Co60 emission guidance and paired readout complete.**
Control reopened `mixed-guided-cobalt-dec14` with a bound result in
`.local/gegi-reconstruction-v1/m3-candidates-dec03/guided-cobalt-dec14/`.
Declaration 28b8a155b1c14a6ceda39ae81a3dc4f1349b834cf471a4bb1fd4ed6e8e166e19.
The common source0 bank contains 498 prompt two-gamma decays and two
single-gamma decays (232 and 466). The original photon diagnostics
include ten transport secondaries at source0 and eleven at source6.
The generator followed the ion tree only and propagated 2498 leaves
per location including electrons, antineutrinos and final nickel ions.
Intermediate ions stay in the ledger. No old hits were rotated.

The hardest decay photon supplies two isotropic coordinates under
the unpolarized at-rest model. A rigid rotation carries the roll and
all other momenta. The equal mixture uses uniform slopes over the near
bounding rectangle and the sphere (234/266 branches). Both densities
enter q with the slope-to-solid-angle Jacobian. Serial remage retained
seed 261017304 with MTwist for propagation, distinct from the original
JamesRandom emission stream. Keep the pre-event CLI flag failure in
`source0/run.json` and `run.log`. Both corrected transports completed.
The one-vertex particle table numbers particles from zero. The export
correction reused the raw files and preserved `export-failure.json`.
`transport-complete.json` is
c37cfc555e5e207b165efdaf527845ccacebdb9e1062eed4b92a1eed31ba5773.

| Distance | Nonzero / 500 | Ge rows | Weighted deposition probability ± empirical standard error | Deposit ESS | Largest share |
|---|---|---|---|---|---|
| 120 mm | 105 | 3254 | 0.017264 ± 0.006912 | 6.174 | 23.17% |
| 240 mm | 135 | 4081 | 0.005092 ± 0.003999 | 1.619 | 78.56% |

These coupled estimates precede selection. Each uses the original
denominator and w = 1/(4πq). Session 93325 exited 0 in 128.0 s for
240 native groups on reused fields. Of these, 238 qualified. Keep
source0 parent 362 and source6 parent 196 as step_limit unknowns.
`native/COMPLETE.json` is
c6a90b120423c5e075ee2aee9de9a4d573c24d20207469924f5300fd25af0166.
The finite response law uses f(0) + sum w[f(V)−f(0)]/500, with
unknown masses 5.05490759e−5 and 8.07452351e−6 respectively.
Each of 1578 original Co ordinals was refined with an independent
conditional uniform recovered from the old prior-only inventory in
draw order. This auxiliary stream contributes no physical daughters.
Keep all 9130 new parents and the original Palm correction.

Joint declaration ae6ff8a48c02e65e24b7b38c80d15ec54aba6728c555e0ec9270cdf7617eb4a8.
Preserve the plan-save permission and Windows SciPy failures before
any score. Session 50938 used the existing Linux environment, exit 0.
`comparison/COMPLETE.json` is
d4bd35e95e398579bb66719d24851490c3014a8753fcfa8d82ad4c61e3ecd062.
All eight rows are known for their sampled marks. The 120 mm rows
had 10/5/6/8 signal onsets before the final sample, the 240 mm rows
3/2/1/2. None began within the three original ADC windows. All group
delays are below 1 ns. The nearest sampled signal to trigger 30 still
precedes it by about 79 µs. Both lanes at both positions retain ESS 1,
and both libraries have unknown native support. No ranking, location,
distance or uncertainty is available. Reuse these calculations.

**M3/M5 alternative Co60 positions.** Under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/co60-position-libraries-dec14/`
inputs ad3064396b2566d08d936b55e45a8a1df29091e48838f26c7f8bbee2dd053719
bind the original two test positions. Session 60818 completed serial
transport and export using the same geometry, cuts, at-rest Co60 law,
seed 261017304 and 500 parents per position. The libraries are coupled.
At 120 mm there were 493 zero and 7 nonzero parents (154 positive Ge
rows). At 240 mm all 500 were zero. Preserve every parent. This does
not exclude the more distant source. No change of sample count or seed.
Session 57548 collected the seven native groups in 48.6645 s, all
qualified with no field solve. The all-zero library needed no worker.
The two native library hashes in source0/source6 order are
955317c255cfb8f31e0281e2ae09cd9b1214147d5f6b7801b8f68fceff7bdd34
and bfa6ec569780f128eab227d6167cffcb010669a7e5dd781c8dec00fd1a400be9.

**Paired calculation completed, location unavailable.** The same directory
contains `position-declaration.json`
ba3ead75939de6560450f83774a0b47a2a0d05fd41e01b3be7ca81dc349cc5ed
and `comparison/COMPLETE.json`
ca43c315ad01c703d3e58559d45d4cff2a8f5e427ae11930002fc327a50f54a5.
Session 78474 saved all eight rows, then failed to encode a NumPy
Boolean in the summary. Preserve the empty pending file and
`finalization.json`. Finalization reused the eight completed rows,
serialized the Boolean and exited 0. Control reopened
`mixed-paired-positions-dec14`. The four original absolute parent clocks,
uniform mark ordinals and marginal proposal are shared across locations.
Each uses its own actual cobalt library. The 120 mm case has 6/5/11/7
parent signals starting by the last sample. The 240 mm case has none.
Earliest Cs native group 8385450158.065233 ns, last sample 10403140 ns.
Both ratios near −1.950595e9 in log space have ESS near 1 in both
lanes. Their near equality supplies no evidence of equal physical odds.
Address the missing rare-hit support with normalized angular guidance
for complete emitted histories. No repetition of these transports or
scores, larger library, new seed or candidate-dependent filtering.

**M3/M5 mixed readout with empty initial daughters complete locally.**
Study `mixed-empty-start-dec14` reopened in Control at both fixed input
positions. Retain `.local/gegi-reconstruction-v1/m3-candidates-dec03/empty-start-dec14/`
declaration 5ddd3cc59ccf0e59bbeea907f1246634924d1536a7e243f549f81cefb19ebea6
and `experiment/COMPLETE.json`
35ae28547f77b6df93058d41d0475b7529829e5f39f5d199df8ae8e944184705.
Session 52292 exited 0. Every new-parent mean matched its saved hash.
Four projected populations retain 9130 Cs and Co parents, 8691 zero
marks and all descendants. The 7133 separate initial-stock deaths were
marginalized out of the proposal. Each old Palm group retains its original
probability of inserting no new parent. All 16 selected or rejected union
cells were retained. The denominator includes the admitted cell once
and reweights the remaining outcomes by their exact full ADC probability
under the new target divided by the original whole-array mixture mass.
No new noise, native, population or selection. Joint log ratio
−1443855027.71434, both ESS 1, no unknown populations. The original
proposal may poorly cover the new mean. No precision or ranking follows.
Keep this result separate from the prior model with initial daughters.

**M3 physical energy integration complete locally.** Control reopened
`measured-energy-incidence-dec14`. In
`.local/gegi-reconstruction-v1/m3-candidates-dec03/energy-incidence-dec14/`,
`inputs.json` c404ad029e733ea57c1579b41b522eb8b73b8253ec98bb35c4190a6f17317c4e
binds the actual original positions and clocks, 36 combinations of ID,
order and line and 144 pairs of energies. The 228 missing exact energies
were initialized with zero primaries, receipt
f843d5b4d9dbab798f965181e576eae98999d5eab5e976773fd8c79c2585df6d.
Preserve the pre-execution syntax failure in failures.jsonl. Session
16141 completed the corrected operation with exit 0. Reuse all 144
checkpoints and `experiment/COMPLETE.json`
3242d5c46b26290e16306b04924ca7831c0573cf677603e4bb411fb51f0e0655.

The 72 direct contributions were reused. Across two sources there were
139 positive incident terms, 125 without positive leg and 24 with empty
material support in the fixed rule. Both internal inverse squares, terminal
absorption and continuous escape, three onset periods, original ADC and
fixed anchors are included. 675 shared conditional scores and 2700 uses
of saved noise yielded 901 selected, zero unknown. No new spatial samples,
noise, native or transport. The six ratios are finite under the conditional
model, still one outer draw per ID. There is no defensible ranking.
The post-calculation configuration display separates the 120 and 240 mm
hypotheses from Cs137 at (−40,0,40) and Co60 at (40,0,40) mm. Neither
input point nor the common 56.57 mm radius occurs in that test grid.
No original trigger assignment follows. Address the mixed shared readout
with the original empty daughter startup, retaining the old inventory model.

**M3 measured photon paths and upstream transfer, completed locally.**
Control reopened `measured-passive-transfer-dec14` with all three bound
artifacts. In `.local/gegi-reconstruction-v1/m3-candidates-dec03/measured-physical-source-dec14/`
reuse the following files. Two Windows starts without SciPy are in
`failures.jsonl`. The existing Ubuntu runtime completed the calculation.

* `result.json` c82171d86b39f93f26d8d8b34cbc351b369f959c477512376cb1d70d009856d6
  (session 16146). Guide 0 per ID, same 34×81 codes, nine saved bases,
  first-active time and ordered internal flights, six orders, two lines,
  absorption or continuous final Compton escape. The best direct pooled
  residuals at source0/source6 are 149.31/156.74 nominal noise units.
* `vertices.json` 86d32c6c5b0c2808207df4ab7d0ec546ab2c971ea12ac9fb9cc0fe4738550a1e.
  Of 144 source/ID/order/line/end combinations, 40 have Al or air
  vertices at the profiled energies, 54 have a zero recoil and 50 have
  no positive incoming leg at those angles. The best attainable RMS at
  either position is 12.455/5.457/5.442 for 26/30/31. These are conditional
  extrema. Original 30 slot 0 stays a hypothetical centre.
* `incidence-rates/passive-rates.json`
  21998b4890b17419a5eae35df8bd1c67cbb585e1e083f51140bdce78f3f8842e
  (session 37001) added 19 exact energy keys and zero primaries.
  `transfer.json` 5e1bcefee824d2e36f5de8b2ed20061ac9a43f28ec32462fea33f137508083b5
  retains 33 known terms and seven material length subtraction failures.
  `transfer-complete.json` 0d2763b222ebf8c01e3ecf390a7e6533b8f6dde8627c09606c1f691ac6fdd65e
  reuses the 33 and continues only those seven by disjoint chord intervals.
  Eight angular midpoints per nonempty material at fixed energies, with
  the two Compton changes of variable, attenuation and both interactions
  through the first Ge site. No new native response, ADC score or noise.

The 120/240 mm differential density ratio ranges over 2.04–17.44 (8
pairs for 26), 3.23–15.67 (4 for 30) and 2.00–113.38 (8 for 31).
Numerical accuracy is unresolved. Fixed extrema do not carry probability
mass. The subsequent energy integration at the original spatial inputs
is recorded above. Do not repeat any of the fixed extrema or weights.

**M3 measured positions and arrival, completed locally.** Control study
`measured-position-onset-dec14` reopened all three 34×81 profiles.
Each uses hypothesis 0, alternative 0, original slot order, detector,
clock, local box width and three accepted steps. RMS below is per code
in nominal noise units. The initial RMS uses the same start and the saved
relative cost decreases, not the earlier incident-path sample.

| ID | RMS start → final | Onset (ns) | Positive slots | Native groups | Run time (s) |
|---|---|---|---|---|---|
| 26 | 15.9092 → 12.4533 | 3.41864 | 0,1,2 | 52 | 61.14 |
| 30 | 6.5378 → 4.8150 | −2.74314 | 1,2 | 45 | 63.54 |
| 31 | 7.1611 → 5.4436 | 12.15237 | 0,1,2 | 59 | 64.30 |

All three stopped at the original limit, unresolved. 156 new native
groups, none unavailable. No new field solve, transport, noise, ADC
score or source assignment. The first worker for 30 (29840) stopped
before readiness on the changed Python workflow hash. Preserve c30/execution
and its failure. The current request updated only that hash and omitted
the old cross-request store. Sessions 57846/18248/7540 completed 30/26/31.
In `.local/gegi-reconstruction-v1/m3-candidates-dec03/measured-position-onset-dec14/`
use `c<ID>/current/COMPLETE.json` and `study.json` SHA256
0b958efc846b457e58aa5c005bf4799f158263ffa72fe107c89c8a24c836b262.
The assembled `position-guide.json` SHA256
1ea93083df452c7762f9376c727f755f87f040f7d0b3ecd1a041f4f96fcd72aa
retains all 92/72/75 starts. Only guide 0 changes in each roster.
30 explicitly uses active_slots [1,2]. Its first centre stays unmeasured.
The old draws used guides 55/13/13. Never relabel their sampling densities.

Control also reopened `measured-common-source-dec14` using only the old
period sum. The two fixed distances 120 and 240 mm cannot be ranked
with one outer draw per ID. No position, distance or interval estimate.
The original write failed with WinError 5 after the complete pending
file was flushed. The exact result was linked and retained without
recalculation, SHA256 eca8158d42c3736ab588268ebf4b15e35f25574f8c457427d471ae5e9fdc9cf3.

The measured spatial component is implemented but unexecuted. Preserve
the broad mixture, all six order densities and the physical clock.
No extension of the completed one-draw calculation.

Joint rate laws can now append explicit zero-rate alternatives.
Only fixed backgrounds can switch off during localization. At known
geometry any parent can switch off. Photon rates retain their energy,
emission units and any existing external prior. Background-conditional
locations, distances and differences use the joint population errors.
Spatial holdouts keep the marginal estimate when grouping by other
active isotopes. Use the original full or proven
nonzero counts and exposures, including the linked initial Ba process.
Keep sample support, isotope presence and joint parent activity distinct.
The known-site holdout scores positive and negative cases and activity
sets separately from position coverage. The spatial reader now keeps
its location mode when reopening activity updates. Cs/Ba links use
original parent occurrences and strictly disjoint ordered sample spans.
The source rows now separate zero rate, activity without a deposit
and activity with deposits. The conditional deposit probability combines
positions before division. Paired and library errors include the rate
mixture within each original population. With both controls selected,
trigger drift uses the same family and occurrence as positive steps
through the trigger time. Keep later steps in the complete window.

The spatial and known-site holdouts now accept fixed_parents alongside
the designated group. Each variable family retains bias, RMSE and
paired changes in Bq, plus set containment. Repeated isotopes also
support individual on/off probabilities, conditional spatial shifts
and separate decision errors. Partial occupancy at an indistinguishable
site stays unassigned. Keep all originals and all sealed results.

The isolated-photon branch now resolves the common finite position
and radius by whole-group incidence and terminal state when supported.
It uses the original numerator within each state and keeps selection
unchanged. The shift errors use the original paired draws. Both
integrations retain the marginal estimate when a split is unavailable.
The joint passive and escape group probabilities now use all six
per-trigger cells at one common position. Five mutually exclusive
states distinguish an individual photon with both processes from
separate photons only. Both integrations carry the paired errors
through conditional odds, positions, distances and spatial shifts.
The distinct-photons case requires at least two original triggers.
The finite source consumer now forms differences directly from the
stored event offsets, maxima and log relative sums, retaining the
original totals. Control shows the original trigger contributions
to likelihood contrasts and numerical mean variances in both runs.
Whole-population contrasts now restore the site-specific absolute
lane maxima before comparing positions across a rate grid. Preserve
the saved ratios, pairings and concentration records.
Held-out distance intervals now retain near and far misses, gaps,
paired endpoint changes and scores in mm against the frozen prior.
The pooled radial decisions retain tied directions, unassigned cases
and original-count weighted simultaneous coverage bounds.
Both finite models split posterior position variance within equal
radii and between conditional centres. M4 compares posterior variance
with held-out squared displacement and radius error on matched cases.
The saved population branch now compares same-parent pairs given
two identified Co lines or ordered Cs and Ba signals. Keep initial
Ba, unresolved cobalt ancestry and the paired and library errors.
With timing enabled, cobalt drift pairs must qualify at one trigger.
For each rate, selection and readout retain separate population
offsets when comparing their complete totals.

Both integrations now use all position and rate cells for covariance
and correlation of each variable rate or isotope share with x, y, z
and radius. Numerical and optional library errors refer to covariance.
M4 compares the reported moments with signed error products for the
same originals with attributable nuclear activities. No location
estimate at known geometry and no external photon truth assignment.
Control compares joint positions and parent vectors, also pooling
equal radii before comparing distance and activity. M4 distinguishes
wrong coordinates, wrong rates, both, unresolved and missing. Optional
simultaneous bounds include applicable joint sets on the frozen grid.
Previously saved bounds keep their original three spatial targets.
When paired selection terms are present, the joint position and
distance log gains use the actual accepted activity law within each
position. M4 reads the true combination after sealing. Keep the common
readout normalization and the two independent integration streams.

The complete readout now retains conditional locations with and
without designated deposits. A second comparison joins each raw step
to its original active drift group at a trigger. The same group
identity now qualifies cobalt line timing. Preserve occurrence-level
counts and the distinct initial inventory. Optional
`save_family_voltage_products` in a new explicit population config
keeps signed cross terms and mean squares per original window and
deduplicated union. Default off. Control uses both integrations and
any requested shared-library errors. Old waveforms are aggregate only.
Grouped cross terms retain the linked inventory and the signed
contribution of the designated group against all other families.
The same population weighting now gives deposited Ge energy in keV
per family and for the total from original marks. Shared steps count
once in the union. No family voltage data are needed for this path.
The step ledger now resolves Co birth lines, Cs direct deposits and
explicit daughter ancestry. Keep other and unresolved ancestry, plus
separate initial inventory. In the isolated photon model the common
position now supports a whole-group line comparison and the incident,
Ge, passive and escape energy budget. Shared position uncertainty
enters after combining events. No measured branch assignments.

Nuclear totals in Bq are now summed inside each rate vector, including
zero totals. M4 scores matched totals even for interchangeable families.
Both integrations split position and radius variance within and between
nuclear vectors after pooling external photon settings. Keep errors from
numerical sampling and shared libraries separate. Only the retrospective
comparison with a unique true vector can use known activities. Leave the
marginal position estimate and all existing coverage decisions intact.
The population model also conditions the common position on resolved
cobalt line pairs or ordered Cs and Ba deposits. It keeps the actual
mass of eligible pairs at each position. The 26/30/31 position, distance
and uncertainty remain unresolved.

The joint population consumer now accepts an explicitly known location
for mixed-rate inference without a second spatial hypothesis. It uses
the full grid, independent integrations and original anchor admission.
Input geometry stays out of position estimates and holdout scores.
The rate table keeps complete declared vectors and pools external photon
rates for parent choices. M4 counts correct, wrong, unresolved and missing
parent vectors and compares activity errors on matched originals.
Shared-library odds use the same mark across positions. Sparse rate
derivatives and packed coordinate terms retain the original denominators.
This is a local implementation. No rate result or new data were generated.

At known geometry the saved fixed-rate path also supports window and
group deposit and timing summaries. New parents, external photons and
the initial inventory keep separate family identities. At a trigger,
the saved drift spans distinguish starts before or within the window
and internal overlap from overlap between occurrences. The Control
catalog retains compact metadata for matching inputs only. The sealed
files retain all rows. New Cs descendants use explicit Ba-137m track
ancestry only. No tests, calculations or remote delivery.

The local finite-source view now connects the original period sums to
direct, aluminium and air incidence crossed with absorption or escape.
It retains the declared photon lines, paired selection and readout
errors and group probabilities at one shared position. Only an eligible
isolated-photon result can supply this view. Original 26/30/31 still
have one outer draw each. No new calculation, test or delivery.

Both finite source paths now retain all six coordinate and radius error
covariances. M4 uses them for nonzero held-out displacements. The M5
deposit view distinguishes cobalt line pairs from the same and different
parent occurrences. Independent readout timing uses saved drift spans
and summed voltages only. The four trigger states now include the
matched no-drift zero-mean label. Mixed origins must share one trigger
sample, even across a group. These local changes have not run.

The finite position consumers now compare competing positions and
radii with paired errors. M4 reports held-out log score changes,
including the position at the true radius. M5 separates the effects of
anchor selection and recorded signals on parent activities, both at a
fixed position and with location uncertainty. Control displays mean
differences in mm and matched errors on the same original cases.
Local implementation only.
No tests, scientific execution or delivery. No eligible estimate for
26/30/31 and no independent holdout.

M3/M5 now support a declared group of isotopes at one common location.
Joint sets pair actual parent activity vectors with positions or radii.
The two numerical integrations retain their own membership, with separate
primary and optional library errors. M4 scores the joint outcomes, keeps
ambiguous assignments unavailable and records separate radial choices.
Missing library seeds leave descriptive results only. Local changes are
unexecuted. The 26/30/31 source inference remains unresolved.

The optional M5 deposit-coincidence display uses complete weighted
populations for each original window and the whole group, distinguishing
shared steps from histories reaching disjoint windows. Numerical and
library errors remain separate. Control shows prior and posterior masses
per position and radius, building large details on demand. No trigger
classification. No scientific execution, tests, build or remote delivery.

The owner requested a lighter project and one separate documentation
agent. The agent edited 37 guides including retirement of the launcher
acceptance guide. The main thread removed 32 review, publication and test
files (7,073 lines), inline security tests, one-time angle and source
bootstrap options and repeated packaging and web checks. The student
builder reads one manifest. Website publication stages only docs/ and
no longer polls the live site or edits the handoff. Keep actual session
access, input boundaries, original scientific identities and saved data.
These edits are local. No installed environment or remote setting changed.

M3/M5 now separate empirical library sampling error from numerical error
and support joint position and rate summaries on an explicit finite law.
M4 can compare a designated isotope's activity with sealed acquisition
truth after estimation, preserving unavailable cases and separate Bq and
photon-rate units. Rate sets pool equal values before including tied masses.
Pairwise rate covariance uses the joint vectors and retains the units.
Control can score a sealed holdout declaration and display pooled and
per-position errors and descriptive activity containment. Its result view
now reads each study once per request. No eligible original holdout or new
estimate is available.

On codex/measured-position-onset-dec14 the following additions are local
and uncommitted. No tests, scientific arithmetic, simulation, acquisition,
package build, commit or release of these changes has run.

M3 now has an explicit finite-source analysis and Control action after
common-source evidence. Require a declared exhaustive conditional prior,
separate numerical streams on the same observations and agreement for
every event, joint factor and paired contrast. Return position covariance
and separate crystal-centred distance probabilities and credible sets.
No eligible estimate exists for 26/30/31. Each has a single outer draw.
No new prior, replicate or ranking. Shared quadrature bias is unassessed.

M4 now has a separate post-estimation consumer for frozen source holdouts.
It keeps every unavailable outcome, separates replays and reports bias,
wrong choices and position/distance set containment by true position.
The confusion matrix retains destinations, including wrong choices at
equal radius, undecided cases and unassigned truths.
No independent roster or score exists. The original acquisition records
two active sources at distinct world positions. Nearby input groups do
not establish a common true position for the selected triggers.

M5 now supports separate positive nuclear and emitted-photon rate scales
on an already joint marked population with the original clock, including
the linked initial Ba inventory. Complete and zero-marginal consumers and
Control preserve the separate units. New grid comparisons use paired
signed-log influences. Control has a new explicit input action only on
mixed weighted-selection studies. The old five-point and projected-noise calculations
stay sealed. No background rate was chosen or added to the old target.
An optional shared background-rate prior now enters both lanes before
conditioning. It requires complete predeclared rate vectors for each
nuclear setting. No prior is set by default. None of this has run.
See the current sequence in tools/NEXT_DEVELOPMENT_PLAN.md.

M3/M5 now has a local designated-family position consumer in
`gegi_population_position.py`, an explicit registered-study action,
saved-result reader and optional manifest. M4 can score that named
family against a separately declared held-out acquisition. All changes
are uncommitted and unexecuted. Use distinct saved forward libraries
at the actual positions. The positive rate grid holds geometry fixed.
It cannot move a source. Neither two coexisting sources nor a replay of
one library can supply the required alternatives.

Joint position comparisons now support disjoint integrations or explicit
within-run population pairing. The new local
`tools/gegi_population_rate_selection.py` connects a sealed full or
zero-marginal grid to the same populations' stable projected selection.
The original numerator and projected baseline stay intact. Count the
admitted ADC cell once and preserve the outside estimate and its unknowns.
Control can choose the matching registered pair. A separate optional
pre-selection prior integrates the complete physical rate grid at every
position before conditioning. No actual rate law was supplied.

Both finite models now separate posterior spread from the Monte Carlo
error of the primary XYZ and radial means. They return a central interval
on distinct radii in addition to the discrete sets when eligible.
M4 compares interval and set coverage with returned mass, keeps all
failures and can bound the fraction returning a region covering truth
under an explicit independent protocol. Forward-library seed overlap
withholds that sampling bound. These are unexecuted local changes.
No inference, calibration, test, commit or publication followed. The
saved projected baseline has effective sample size 1 in both lanes.
No second placement, unsupported prior or new science is implied.

## Common-source evidence — 2026-12-14

Local uncommitted code now connects the sealed incidence and period sum
to `gegi_incident_source.py` and Control's `Save common-source evidence`
action. One position is shared across 26/30/31. The distance reference
is the bound crystal centre. Per-event and joint errors retain original
outer draws, paired lanes and cross-source covariance. The completed
derivation above used `incident-paths-dec14/phase-marginal/COMPLETE.json`,
SHA256 68eb91701803e80ced75f3daad46868c146e8f7bdb85f0b10bd6e8b2a5c61aff.

The two declared positions and single draw per ID cannot supply a
location estimate or statistical uncertainty. The original and period
sum share samples. Never treat them as independent numerical evidence.
Next address the quantitative branch for explicitly declared finite
source support with independent saved numerical evidence. No prior,
additional draws, second calculation or source ranking is authorized
by this handoff.

## Measured positions and first active arrival — 2026-12-14

PR135 merged as 95275d302f27dc7b2459e7581dac57d502ea8348, runtime
student-runtime-20f6d5107480. On codex/measured-position-onset-dec14
the local single-case fit, preparation, stop/resume, Control reader and
runtime manifest are edited and uncommitted. The three cases above
are complete. No test suite, package build or publication followed.
The measured fit binds one archived three-site alternative, its original
full ADC and clock. It profiles nonnegative energies while varying ordered
positions and arrival time. Inactive positions stay fixed. The prior 239
starts, 54 fits and 600 comparisons for 26/30/31 remain sealed.
The optional `saved_position_onset` physical chain start is also implemented
locally, uncommitted and unexecuted. It transfers ordered coordinates and
first arrival only, preserves exact native cache reuse and keeps each
original ADC window separate from the shared detector reference. Held
sites and failed profiles give an unavailable physical start.

The optional `measured_position_guides` input to the multi-event incident
integral is now wired locally through preparation, resume and Control.
One eligible profile updates its own spatial mixture mean in original
slot order. All original alternatives and all six order densities remain.
An unavailable requested profile blocks sampling without losing the ID
or reverting to a center. No tests, new samples, scoring or delivery.

## Measured active-energy relaxation — 2026-12-14

PR134 merged as 43fa178d7628aaff8cffafbead9c3096084f65e6, runtime
student-runtime-b947071c46c1. Under the same incident-paths-dec14 folder,
site-fit-declaration.json SHA256
5643946ed9f5c4120aeda79a5ac55bfb6c10d472e12c9cfb52abc0bcc5bbe002
binds the sealed phase calculation. Session 42496 exited 0. Each original
34×81 window used 18 order/time fits. All 54 projected designs have
rank three. No rail codes, failed fits, new native work, likelihoods,
draws or selector calls. The 198/192/210 ordered comparisons retain
exact absorption, both outgoing energies and continuous escape support.
Result d63a86f15061855381e0d4fcfdb3a02107dea56eb4e5d666c5c3819934b8e76f
reopened as measured-three-site-energies-dec14. Manifest
96b259109c785fc317654873a0f379a01fd06f02b9bf6c8bf74688ca205df51c.

Minimum projected RMS per original code, in units of 15.1608258 µV,
within each event's retained positions, orders and clocks:

| ID | Declared absorption or escape | Continuous escape alone | All three energies free |
|---|---:|---:|---:|
| 26 | 136.866 | 136.789 | 113.019 |
| 30 | 309.770 | 318.508 | 306.721 |
| 31 | 278.550 | 295.061 | 276.074 |

Continuous escape alone excludes the discrete absorption alternative.
The free fit relaxes energy closure and scattering constraints. Its best
solutions for 30 and 31 put two and one energies at zero respectively.
This does not identify physical multiplicity. The large residuals persist
even after freeing the energies, so prioritize joint position and onset
fitting. Do not run a denser recoil grid. Reuse this result and keep
source inference numerically unresolved.

## Whole-period onset marginalization — 2026-12-14

Under `.local/gegi-reconstruction-v1/m3-candidates-dec03/incident-paths-dec14/`,
declaration 3859bb3c8a50cd295a867b808353240b53473eed9b4a5038123e59bb80787ed9
conditions on the original within-period phase and sums the three 20 ns
period indices in the declared 60 ns first-active interval, each with mass
1/3. All 29 pre samples have zero trial signal. Keep the original pre
integrals, residual posterior and noise realizations at their original
absolute sample times. Only the analog signal changes. Include the
original time contribution once. No shift of measured codes or anchors.

Session 3679 exited 0. 1,200 additional complete conditional ADC scores
and 4,800 additional decisions reused all 2,400 original draws. Across
7,200 dependent uses, 2,388 passed (785/757/846 for 26/30/31), none
unknown. No new random draws, drift, transport or exit rays. All 200
path factors and all six source/event ratios are finite. Sixteen exterior
zeros remain. Phase completion
68eb91701803e80ced75f3daad46868c146e8f7bdb85f0b10bd6e8b2a5c61aff
and the unshifted result reopened as measured-three-site-terminals-dec14
in Control. Manifest 57cd6c59fe2ce6b9ab19ada5a754ff11a4524a2590f4aea31d629b27cba53203.

The separate isolated single-photon model uses the original disjoint
partition 92f06c5135b15f5de6fcc117bee29d6769f6d33df95aa1136d96dafd8897b604.
Under that assumption only, conditional joint log ratios at source0 and
source6 are −325569901.14760625 and −278824425.4642174. The first two
events and the third favour opposite hypotheses in this finite calculation.
One spatial draw per event, unresolved continuous phase and coarse energy
and azimuth integration preclude source ranking. Position, distance and
uncertainty remain unavailable. Preserve the original M1 failure for 30.
No repeated runs, count or seed extensions. Next isolate the measured
position fit from the energy constraint as specified in the current plan.

## Measured competing terminal scores — 2026-12-14

Score declaration af5be2d321c6fef3f35c7985749ecf67390fa6a60fb38b4e1d11bb88c22e687a.
Session 84151 exited 0. Absorption once and two outgoing-energy nodes
for each of 200 paths used all 3,200 escape rays and 600 complete
conditional ADC scores. No unknown rays or scores. Four noise draws
per node (2026121402000 + 3 × original term index + node index) gave
14 selected, 2,386 rejected and zero unknown. No new native work or
transport. Completion cb458f5bc3972aefc53142d0e19c4c981aed6e545cb7fbf1b04e8ea7230d21a0.

Combination 0ceea0cf08bc1988fd5e9e27ab1902c747db7f2f7594944d165762273b097162
produced integral.json
8407857863aacc947084c41c71811b908a926530d7fb200bcdcd5324bc23f32d.
The 14 selections all came from 31 (10 at source0 and 4 at source6).
Both sources have empty sampled selection for 26 and 30. Their ratios
are unavailable. Keep this unshifted calculation with no event product.
The first 26 and 30 terms have simulated trigger starts two samples
early in all 12 decisions each. The fixed anchor remains unchanged.

## Independent site responses and measured terminal inputs — 2026-12-14

PR133 merged as eccca4a7d9a03a77102e14a318cc2ae973f72945. Runtime
student-runtime-6b2a2d781954. Continue in the incident-paths-dec14 folder
below. The 200 absorption paths give 600 active-site uses at nine exact
positions. No position matches a previous December 7 basis. The native
request has diffusion and self-repulsion disabled. Each genuine independent
500 keV basis at t=0 serves only its identical position.
Site declaration dc95de997b3b02240b9a9382c64635f080ed037c8b1e173d6538ddecd267a585,
plan 59c08e0325ad1a0b7da7954f4202b82589d2bffc17979b8838458d1280db041a.
Session 26350 exited 0 after 50.9123 s including 37.0967 s loading.
All nine groups qualified with 34 channels, no field solve or transport.
Completion 9d9670c6ea1709f547f45a4194b3b08917e4fca198e11dc97bf9ca15b7903efb.

Column declaration decce0c3afe808c199c4f719bb9d544eeb4cfaad06170edbe7fe1a0d29e4865b
uses the actual per-ID 34×81 clock. Session 89274 exited 0 with 200
fixed analog and last-site volts/keV pairs and all 16 exterior zeros.
Completion 762ac961c639d4ab9876b9eadb2da8a7e28ec8ea89cc38980bc1dd795e664921.
The fixed full kinematic outgoing-energy Gauss rule has two nodes with
eight azimuths each. The 400 absent exact keys span 67.28651828080649
to 356.28846061512354 keV. Rate declaration
103c06398eabb3dc26443d3f5eecc09a8082a5df132c2c38c7371904e5778dfa
produced three-material receipt
8216b28b147fd2625cad140706e177d0324060d3d83005e32b6aa197f716b8f6
with zero primaries. Preserve all input tables, terminals and original
noise streams. No accuracy or quadrature error is established.

## Measured three-site incident paths — 2026-12-14

PR132 merged as 6b6db971b1e0cd4a12fa436ddb1b50d156c9cf22 and shipped
student-runtime-bae9f4e0fd51. New inputs live under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/incident-paths-dec14/`.
Reused all 92/72/75 saved starts for 26/30/31, each original 34×81
readout and clock. One declared three-position draw per ID, seed
2026121401, six orders, source0/source6 at [−120,0,0]/[−240,0,0] mm,
direct, one Al or one air scatter, equal 1173.228/1332.492 keV photon
masses, uniform first-active offset [−40,20] ns. Declaration SHA256
481a9655b811249aeba9679b0a32a1e107e5407bbf94e68c0d570a589a1b94ce,
prepared 9862de19372255883859796453acd6f833b2cb4b18a7d1ad1d167b6199520f38.

Inventory f7de2617c13ddebd6307663df33a642718857ef13127fc674a892f75eb7a4f87
retains 716 missing material/energy keys of 722, and four geometry
unknowns. The separately initialized 528 energies used zero primaries.
Receipt 525690651b915cd9bfce25c23aef596b5fff9311cc8f51202b62a7ff6ed05f7c.
Original first-leg evidence
a0a8ee19ef9d7021841c6ff214e2024acfb26b0de23d9762d1eb263727f63ca1
shows cancellation after subtracting the long air path. Subtract Al
and Ge directly from the inner envelope. Vacuum is now exactly 0 mm
for 122/123 and 182/183 without changing tolerances.

Incidence declaration 30625320a1f7c3d1f5e400fc05d64b68f1689a16b950cb12c237b1bc22aecf0a.
Session 39600 exited 0. Completion
3421dda762dd56b7394069e8a108ca27376fa68a0fc6aacf5924831606059a14
reopened in Control as measured-three-site-incidence-dec14. Of 216
terms, 200 have a known absorption density and native input, 14 are
outside the specified material and 2 outside the world. No transport,
drift, ADC or noise was run in this preparation. Nine distinct Ge
positions have no exact match among the 32 sealed December 7 bases.
Reuse every term without resampling. The combiner has no measured
terminal results yet. Neither multiplicity, restoration of 30, trigger
independence, quantitative position, distance nor uncertainty follows.

## Uncollided incidence — 2026-12-14

Direct incidence now has distinct absorption, directed escape and
competing terminal model identifiers. It retains all material attenuation
and uses the first active point as index 0. This has no empirical first
atom and no passive vertex or passive volume element.

One forward input only was calculated under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/direct-incidence-dec14/`.
Declaration SHA256
87a44f3a126c982907f3c8e858000aa9f10e8bf485e1b947c97e6c2b1076bdc8.
The original 1173.228 keV line at [−120,0,30] mm reaches [−10,0,0] mm
without a preceding scatter. Air, Al, vacuum and Ge lengths are 62.32959,
9.12140, 21.66333 and 20.90322 mm. Flight time is 0.380321584 ns to the
first active interaction. The nominal direct photoelectric spatial density
there is 8.208615e−10 mm^−3 per emitted photon. The only native input is
1173.228 keV at index 0 and relative time 0 ns. Prepared SHA256
f6d00f4c042d4be17251caa77c9cf0fe215be08b9e5519e2bffc801cf86804cf
reopened as `declared-direct-photoabsorption`. Reuse the input without
recalculation. No new rates, transport, native drift, ADC or noise. No
measured assignment, direct escape or source integral was evaluated.

## Original ADC input and competing terminal integral — 2026-12-14

The explicit terminal integral and Control reader are implemented. The
read-only observation path loaded the actual archived 34×81 codes and 29
pre frames of **each** of 26, 30 and 31. The saved parent-history plans
under `m3-candidates-dec03/parent-history-model-dec05/c<ID>/plan.json`
bind anchors 444132, 512880 and 520108, respectively. Their common channel
and pre-frame reference is 31. Each window keeps its own observed codes,
record and clock. The c30 plan SHA256 is
7d672b747d5ca51ad35a3daadcf530aad8a09abff4817c40ca1f77b7109545d8.
Only the saved observed-anchor decisions are reused. No new admission,
score, noise, native group or selection was executed for these records.

The score path has **not** run. It requires an independently specified
incident path, first-active onset on that actual ADC clock, one matching
absorption response, a declared partition of the full outgoing energy
range and a matching azimuth result and response in every interval.
The separate 167-point artificial forward example below cannot supply
these inputs. Do not invent a physical assignment or width for it. M3
source position, distance and uncertainty remain numerically unresolved.

## Competing terminal readout — 2026-12-14

The fixed recoil required a different Ge group from absorption. Under
`passive-escape-dec14/`, `native-declaration.json` SHA256
6d899206e935e4b02a2b2b43b9bb3c5a816d0d290ff920596a17d8db8cc1199e
bound one such group. Session 82225 exited 0 after 46.36555 s. All 34
channels qualified, no new field solve, transport, ADC or noise. The sealed
`native/COMPLETE.json` SHA256
8696f1b406afb24b9c3c709c80363be2c6e2d1a0f835fc1a19ccc925772114b2
reopened in Control as `declared-passive-exit-native`. Reuse this same
group for every azimuth at this exact recoil, positions and timing.

`terminal-declaration.json` SHA256
8f35cf95e0ad3d2f84035446fa03099ca4803e3a21a17fa6960b1504c8709f0e
specified the two sealed readouts on the nominal −320 to 3000 ns grid in
20 ns steps relative to first active interaction. Both 34×167 voltages
are available. The largest absolute difference is 24.754 mV at contact 11,
200 ns (48.450 mV absorption versus 23.697 mV escape). The original fresh
write failed at the final hard link (WinError 5). The complete synced
pending bytes were linked without a second sampling operation. Preserve
the pending evidence and `terminal.json` SHA256
f54630e35996f48aab677d82323d410a1b91f0882bc4d448db4bbdae89c5e58c
reopened as `declared-passive-terminals`. This compares forward means,
with no measured trigger, outgoing-energy integral or selection ratio.

## Fixed-recoil exit azimuth — 2026-12-14

The separately declared fixed-recoil integral in `passive-escape-dec14/`
is complete. `energy-declaration.json` SHA256
3a3c4d8f7068ec77ea3bbed0a5c86f399c426518165a655b967f519780a35edc
binds the directed result below. `energy.json` SHA256
9aa8ed4bd3b96467c444a128f998c882ac857f7891e9796e843de9611faa64d2
reopened as bound in Control under `declared-passive-exit-energy`.
All 256 periodic nodes are known, including the reused phase-zero path.
The mean survival to the world boundary is 0.4570321534 and the spatial
and outgoing energy density is 5.266850052e−21 mm^−9 keV^−1 per emitted
photon. The finite sum has no missing rays. Its quadrature error remains
unmeasured. No new transport, rate initialization, native, ADC or noise work.
Reuse this output without new angular orders. It supplies one energy density,
not an energy integral, probability of detection or source localization.

## Directed escape after a passive scatter — 2026-12-14

One new terminal outcome reused all three saved incident legs and the two
preterminal Compton scatters from the sealed absorption preparation below.
The fixed +z world exit has an outgoing solid-angle density, with no extra
inverse-square factor at the world face. No observation was assigned.
Under `.local/gegi-reconstruction-v1/m3-candidates-dec03/passive-escape-dec14/`
preserve the first missing-rate result and `exact-key-recovery.json`. The
initial unquoted numerical argument arrived as 274.368461282409 keV. That
distinct rate table remains unused. The file-bound 274.3684612824095 keV
key supplied the only missing energy for Ge, Al and air. Both initializations
transported zero primaries. No interpolation, clamping or old calculation.

The resulting `prepared.json` SHA256 is
45ca0ece05be9651be7c0b0c81fc244e76c113bf32538b857e48a22f72590858.
For 1173.228 keV the passive, active and escaping energies are 278.9157202791,
619.9438184384 and 274.3684612824 keV, with −1.14e−13 keV closure residual.
Exit optical depth 0.3287359917, full directed density 1.9449322186e−19
mm^−9 sr^−1 per emitted photon. Control registered and reopened
`declared-passive-directed-exit` as bound, with zero observed IDs and no
new native, field, noise or ADC work. No angular integral or source accuracy
is implied. Reuse the completed inputs. Never add this directional value
directly to an absorption density or borrow the absorption waveform.

## Resumed development — 2026-12-14

The owner resumed development after the pause below. This window owns the
current work. The one-time audit and active order are at the top of
`tools/NEXT_DEVELOPMENT_PLAN.md`. The existing 20-minute reminder is read-only.
M3 now includes continuous common-source radial constraints with an explicit
angular allowance, measured-sum absorption or declared two-scatter escape.
The one new geometric calculation used the original 26/30/31 selected map,
two Co-60 lines (1173.228, 1332.492 keV), ±5 degrees and [1,4500] mm covering
the canonical external world. Declaration under
`m3-candidates-dec03/common-source-range-dec14/declaration.json`, SHA256
9e203e7bac59e039d1e4b03272dfb19d2490735c16de63e8cd507925d951484f.
The result at `.local/gegi-candidate-runs/corrected-m3-5000-dec03/candidate-range-common-escape-dec14.json`
has SHA256 0565271808b55e8b3dc74722a16da823a58dc6fa268cffa90d0a3c624766079b.
Control reopened it with the same bindings. The 48 branches each for 26 and
31 admit distances from 37.0334 to 4304.1040 mm and the far-field limit.
36.2091–37.0334 and 4304.1040–4328.3950 mm are undecided. The upper edge
reflects the finite world. ID 30 has unknown mass 1, so this is a subset
constraint only. No calibrated interval, unique distance or source position
follows. Full ADC inference remains numerically unresolved. No new transport,
native, ADC, noise or random calls. Reuse this result without widening the
search or tuning the tolerance. The pause record retains the previous inputs.

## Owner pause — 2026-12-14

The owner paused development and requested a separate project-use chat. The
20-minute development automation is PAUSED; no scientific process or subagent
is running, and this supervisor's ownership record is released in place.
Latest publication is PR131/source25b86e91fbe9816c2c6ddb62e9cb5904ca705932,
main095b2bd72cc9aa45cee406759ae42aaf6a8d23a0, runtime student-runtime-25b86e91fbe9.
The independently declared passive-chain input and native response are complete
under `.local/gegi-reconstruction-v1/m3-candidates-dec03/passive-photon-chain-dec07/`:
prepared SHA256 aaa8f588c8ccd7ac0004d6223cd4a1f4c5229f441700202a05bd741bf8ba159e;
native COMPLETE aec38042170e291ac3bac71520aee64d9f6f58095ddeea944aabf421a4717470.
One new group qualified all34 channels in54.4425394s with0 new field solves,
transport primaries, ADC factors or noise draws. Original missing-rate evidence
and the two-energy/zero-primary coefficient initialization remain saved. No
source accuracy or M3 convergence follows. Do not restart or recompute this work.
Later resume must use this current state over the older delivery text below.


## Current delivery — 2026-12-07

PR130 is merged: source99df0fdc1a987b97f3eda8ed5cf1dfaf4a9d38d5,
main7d6142daa753cb19082bea8069bddf94d98ce9e5. Shared Windows/macOS18-model
software-only `student-runtime-99df0fdc1a98` is published:2,590,979bytes, SHA256
e7b280c9ca4a8a689223e3015dd9250706be5c0de67d78592789e0ba094085f7.

The current concrete model dependency is `gegi_passive_photon_chain`: one
caller-declared Al/air Compton vertex before ordered active Ge vertices ending
in absorption. Canonical material paths, exact saved multi-material rates,
explicit three-material coefficient initialization, preparation and existing
native/readout/reopening integration are now implemented together. No new
physical calculation, transport, native group, ADC factor or initializer has
been run for this capability. The separate nominal free-electron KN angular
model is not the old empirical-first target, Livermore final-state physics,
complete passive multiplicity/cascade or a source-accuracy result. All passive
energy loss remains in the ledger; only active Ge deposits enter native drift.
First-active onset and preceding passive/source flight are separately retained.
The input path keeps original receipts and all Ge tables, requires exact energy
keys and reports all missing material/energy support as unknown. Its optional
three-material initialization accepts explicitly declared missing energies and
uses zero transported primaries; it does not start from a preparation/reopen call.

The conditional-noise factorization core `tools/gegi_population_noise_factorization.py`
is implemented, SHA256
efe3d11a99c21a3a4dd1b29e78263f43bc07d8bb6733bd2dc286de3f710e5aa4.
Its unique `population-noise-factorization-dec06/declaration.json`, SHA256
5ffe1038e344051f6ba08d626e6930c61831c5e9387cd44ae3e346cd743a68b3,
was executed once; result SHA256 is
b6a2c34d24e99134820f2c2bb62615205e95c105e483f679b5b8ff936644aa33.
K=3 disjoint components each retain34×81 samples, original population N=4 and
noise M=4. The24 distinct-old-draw tuples, (4)_3=24, are derived combinations,
not new draws or independent MCSE replicates. The log-domain U-statistic uses
the actual marginal q of the old shared-label proposal, retaining the observed
cell and every original population/ID/noise denominator inside the population
integral; it does not assume physical-event independence. This is saved arithmetic
only, with0 new science.
Saved logN/logS are-1513779581.1193979, known log ratio0, ESS1 and formal MCSE
unavailable. Derived combinations for `p1` expose an old per-component unknown,
not a new native/noise failure. The derived finite-Monte-Carlo unknown envelope
[-362167417.300081,0] is not a confidence interval or evidence of improved precision.
Control's unique register/results operation completed as
`corrected-population-noise-factorization`, receipt SHA256
06d87367fd7c3e26fd082401cd4aebd406032dd5f6d9ef097e74131895c66180.
This factorization and its original result are published through PR109; do not
recompute them or extend counts/seeds into another loop.

The metadata-only anchor-ownership adapter `tools/gegi_population_anchor_ownership.py`
is implemented, SHA256
b5091ffef838f5492af3a96afb214fa7eeacf31d2499091d34f8c295544134e6,
and was executed once under `population-anchor-ownership-dec06/`. Declaration
SHA256 is1705e451586f34c2c63e77b0b79c904d5c29c01b61ad30d46eba37c628031761;
certificates SHA256 is
36ec9000eaef763b83e74f880d2a421ded86f6111f1802201afdc4b96d8a9cb0.
All4 populations/16 draws/48 anchors remain:47 known decisions are unchanged;
the sole old unknown, p1/draw0/ID26, is certified by an existing proof as not
belonging to original anchor444132, with right-open group_start444168. This
records anchor ownership without overwriting the original unknown or updating
old integrals/MCSE. There were0 new selector/noise/native/score/dynamic-programming
(DP) calls. Control registered and reopened `corrected-population-anchor-ownership`,
receipt SHA2566d9954045f0d38d7438c8262e4db90a591b9ad517bf37637234f40f88800b479.
The certificates and their consumer are published together through PR110.

The independent `gegi_population_anchor_refinement.py` consumer is implemented,
SHA256b9846416000b5a7dfcfdca9d491de6af74179f25fd90552abe188be7d6a14dcb.
Its unique `population-anchor-refinement-dec06/declaration.json`, SHA256
665266da9d6b6e282bc71ed9c7b511f9d66678600443538a227a1cf8a1f0bd12,
was executed once with exit0; result SHA256 is
62bb43b72199854bd08f221127c1ee418670534dff3ab254eaf30aa13d7ed72f.
The complete certificates exclude p1's derived upper and leave
`unknown_population_ids=[]`. Known N/S, log ratio0, ESS1 and original complete
paired error are unchanged; formal MCSE remains unavailable. The derived
envelope[0,0] means only that this finite saved estimate has no remaining unknown
contribution, not a confidence interval, exact probability or convergence.
There were0 new q/marginal/DP/selector/noise/native/score evaluations. The consumer
removes an upper only if all unknown components are certified False and nothing
is missing/native-unknown; otherwise it retains the upper conservatively.
Control registered and reopened `corrected-population-anchor-refinement`; the
single receipt SHA256 is
ae94a498d5c985da5de184e7e856ecf9635389688471de2799f9e292199f3ea6.
The proof and its consumer are published together through PR110.

The projected-noise core, runner and unique declared calculation under
`population-projected-noise-dec06/` are complete. Session9276 exited0: the4 original
populations each used4 new noise draws,16 total with48 selector calls, yielding
14 selected/2 rejected/0 unknown. There were0 new populations/native/transport/
scores/admissions; original data/results remain. Control registered and reopened
`corrected-population-projected-noise`. Its frozen bindings are:

| Binding | SHA256 |
| --- | --- |
| Mathematical core | 376489519fb85792418d428d4088e96493b2fce6e74bf139fe1c9aebdafff69c |
| Runner | 46fe1318bb5d5f84504b3f946a0d3cda42b4acc2f937a95d7b82fdc9ffee307e |
| Declaration | dba7090ec08daa51b9b3b1908c4aca8f1309cd7124109203106c94c7f8796a80 |
| Execution plan | edc40373b4b3f22e1fdb53db9f6a5012dbf624a2cc245d1c35be4429fdaef9e1 |
| COMPLETE | cf56c42b6917ae4cb2c16506d96571f05c71ad03539a1e82c45575a4772db9b5 |
| Result | c78c57c78edb6e22bda3ebbc25ad499979ed78853cba27f01061b467f56695cd |
| Control receipt | 444852456bb00b1bbff60a92c07d90e9a36938aaa52b0f65a2afd5f2fe25afdc |
| Stable moment core | 01a69d8cc6b1d75a39f75080d0bea093cc9cf630dffca9cb9d79516fa5382c70 |
| Stable declaration | 44d161a0c43fbfeac6067fb26342b01e06669c523eb02f08f209790297ded1d6 |
| Stable result | 12a435b6549945d33069251936e9f9ed4db1a0f0d1f59d31322ee1d358282423 |
| Stable Control receipt | dcc2a31c0ee0c3429a88ec7cf12e87cfc83b10cdd174d0375b7e94e9292ad7b3 |

Saved logN=-1513779581.1193979, logS=-19688845.229801033 and
log ratio=-1494090735.889597 retain numerator/selection ESS1 and unresolved status.
The old `_paired` calculation uses exp(logrow-logmean) with large common offsets;
subtraction roundoff contaminates its saved first_orderMCSE3.725290298461914e-9.
That number is preserved in full as `original_numerical_error`, not presented as
precision. The independent `tools/gegi_paired_log_moments.py` repair and unique
new saved-moment arithmetic under `population-projected-noise-dec06/stable-paired/`
completed with exit0. Control registered/reopened
`corrected-population-projected-stable-paired`. Stable ln(MCSE)=-70133048.28269036
and ln(variance)=-140266096.56538072; linear MCSE/variance are None with underflow
true and empirical_variance_is_zero false. New `numerical_error` uses this stable
representation; original N/S/log ratio/rows/ESS remain unchanged. Overall inference
remains unresolved, without accuracy or coverage evidence. There was0 new science,
with no old normalization or old moment producer rerun. Do not start another
noise/count/seed/floor/interval ladder. Projected noise and the bugfix are
published together through PR111.

The finite ordered N>=2 single-photon chain core and prepare adapter are implemented,
with SHA256f0f2f8afbf45ed73474d6e9faf515a9be9b99867037786903718719b4f11db03
and f484d7003807c4cb53e2c04c4d1ae785a7b66143c2828b7ce06baeead9608754.
N=2 identity coverage was corrected statically, without old scientific reruns.
The unique `ordered-photon-chain-dec06/declaration.json`, SHA256
27ffd25db5530b7897e6ea0aef95147712c44ec54eaba2d4fddc24a05e0e1c51,
completed deterministic forward preparation once, exit0; prepared SHA256 is
93c7216afdb987efc3408eed08b6d81b2d4e760cdf7f3f309cc94b5596537d8a.
This is a declared forward chain, not candidate reconstruction: source[100,0,40]
and vertices[[-10,0,-2],[0,10,0],[10,0,2]]mm,1332.492keV, atom0, absorption,
horizon100000ns. Density is3.5857587130644086e-22mm^-9 against first-atom counting
measure (log-49.37990195876569). Deposits are1088.964139801922/77.54961442893256/
165.9782457691452keV, closure-1.1368683772161603e-13keV, with L/c offsets
0/0.04764248224378513/0.09528496448757026ns. That preparation produced all3 positive
native steps and their actual-identity proof with0 native/transport/ADC/RNG calls.
The initial PV SciPy-import failure and default-permission WSL refusal each had
0 evaluations; their logs remain, and the existing authorized WSL environment
succeeded without creating an environment.
Control registered/reopened `declared-three-vertex-photon-chain` once, exit0,
receipt SHA25680673234638a2fe9d204577309a3e07cf0ef37aa4ef4d6f2c9a1629185e6e42b.
Original-ID/modeled/covered lists are all empty, status is
not_an_observed_event_analysis and no ratio is supplied.

The collector `tools/gegi_photon_chain_native.py`, SHA256
0e6f43032b648d1dec3385e923d75147fda8c2be1c2c74a1ef6b36bdd8aa963a,
and its reader/manifest/maintenance integration are implemented. The separate
`ordered-photon-chain-dec06/native-declaration.json`, SHA256
bec2cdfc2dffeca586069bdd284224f3fcd240e180426d3513fd4dae6c0b1a95,
retains unchanged prepared SHA25693c7216afdb987efc3408eed08b6d81b2d4e760cdf7f3f309cc94b5596537d8a.
With6851600384bytes available and one cached-field worker, session70313 exited0
in45.1222597s: one new group/3 deposits,34 channels, native-qualified and terminal
complete, with0 field solves/transport/noise/ADC/density evaluations.
Native plan SHA256 is5339decc32e46bd83df8c6a4cc4fe5f54a2d7abc8b633a752ec15bc64472cae4;
COMPLETE is982623f27c7adee29a772552ba7d607b1f331d36a1781f7be8ee89fd67640b5b;
input SHA256 is5861a5efa7604397f1f019bd02862e9cd50a1318cc99acdfaa4fac2acfd4a0f5.
Control's unique register/results operation succeeded as
`declared-three-vertex-chain-native`, with empty observed IDs; native-control-receipt
SHA256 is970ee9e4a37660adee81cbcc7f4cfc6f809c09b76acb8c0e0cd4ec6dec6f1246.
Do not rerun this native calculation or its preparation. The adapter is published
through PR113 and its shared runtime above.

The independent `gegi_photon_chain_response.py` is implemented, SHA256
8623007ac6d6392e22f668bc02ff9f870cc284e90364530672c9e01ebd5c7dcd.
Its reader consumes sealed complete34×T native means with first-interaction
onset applied once; the lazy context reuses KnownHistoryContext's exact
full-ADC/pre-evidence engine. The new `tools/gegi_photon_chain_adc.py` entry,
SHA256d3dcc88dddc590204c6784115204f796b81ea4f420d1d93ce623ecdfa8fde12c,
and artifact/manifest/maintenance integration are complete. Its explicit score
declaration binds native_complete, full_context_prepared, original ID, absolute
first-interaction onset in ns, original pre-signal support and quadrature. The
command reuses the original ADC/exact known-history engine and saves only one
fixed-chain conditional factor and pre-evidence, preserving all original group
IDs without multiplying physical density/priors or forming a source ratio.
No new score/native/noise/ADC-sampling execution has occurred; an arbitrary
one-point score is not a routine delivery gate.

The analytic `gegi_photon_chain_embedding.py` is implemented, SHA256
f3f1d81946e9e5102273352c4ffcf067e142d27e856ef05eae452c1a4fe3f318.
For fixed original empirical atom/source/line, it maps3N positions, optional escape
terminal energy and first onset to all5N position/energy/flight-time quantities
and their analytic Jacobian. It reuses first-energy derivatives and canonical
Klein-Nishina (KN) recursion, retaining the separate identities of native first-
scatter electron-rest energy and canonical continuation constants, with source
flight separate. Density measure is unchanged, with no added N prior or weights; no new
mathematical case or call has run. These three implementations are published through PR114 and its shared runtime above.
The finite-N `gegi_photon_chain_forward.py` composition is implemented, SHA256
d671f20ed0d049d0bd7b31bbcd2aa35f29da7b005751277eceadf1f80456c849.
It combines the existing per-keV site response with analytic energy/flight
mapping, preserving raw and mapped full34 derivatives. Prediction skips exact
zero-energy vertices; linearization keeps their genuine per-keV energy
sensitivity and skips their identically zero position/time differences. No
callback, mathematical case or native computation has run. The integrated
fixed-N source-constrained native local fitter and explicit runner are complete:
`gegi_photon_chain_fit.py` SHA256
e90f6b2a0024bbfdd9c019e0a6a523e155e85ec239c48a2d4bb279edab1942e2,
`gegi_photon_chain_fit_runner.py` SHA256
ec61edd9b6d55c529790d9f73e2527ea568691ca2c1e6fda57a67d64bbea4d66.
They reuse bounded Gauss-Newton, original full ADCs and one lazy cached-field
resident worker. Prepare/run/stop/resume preserve exact saved successes and
failures, while only current accepted-point arrays/pending state enter the
small checkpoint. The free onset is relative to the original trigger; add that
trigger once to obtain the absolute onset for a later explicitly requested ADC
factor. Box stationarity, stagnation and configured limits remain unresolved;
raw-gradient local stationarity is not scientific convergence. The read-only
Control role `photon_chain_fit`, runtime manifest and maintenance path are
integrated. No prepare/fit/math/native/score/noise execution or result registry
entry has been made for these new modules. They are published together through PR115 and its shared runtime above.
The normalized continuous `gegi_photon_chain_proposal.py` is now implemented,
SHA256c73db899612f98a44df3c1ff3812ff106cb7d9d84812d57780b84116c8a04dc0,
without model/logq/sample execution. It uses only the sealed current complete
full-rank projected Jacobian, with no extra native calls, ridge, pseudoinverse
or center shift. Student-t shape is Gaussian inverse curvature times the
declared scale multiplier squared; covariance exists only for df>2 and equals
df/(df-2) times that shape. Full continuous support, raw random values and every
original draw index remain, including numerical unknowns. The independent
identity-aware physical target and resumable preparation entry are implemented:
`gegi_photon_chain_target.py` SHA256
32bfb8b3a2ebb20c89a3338173a176dd6a58b8b2d0acf5d7b55c981d5cae0fa2;
`gegi_photon_chain_proposal_prepare.py` SHA256
35370cf4939cbd658b6526c646cb74dcff595e4a574d2e6a1ff9754600c668c8.
They bind the original empirical atom rather than a changing angular-roster
ordinal, and explicitly declare a uniform first-interaction onset prior before
forming dimensionless raw target/proposal weights. This conditional single-chain
target does not replace old source/population targets or their normalizations.
The explicit preparation saves plan/model/all original samples/per-draw records
and an independent reopenable result, with no native worker or ADC/noise call.
Read-only Control, maintenance and shared runtime integration are complete and
published together through PR116. Unavailable models also reopen without
requiring a missing fit or claiming observed-event coverage.
The pure paired fixed-stratum `gegi_photon_chain_integral.py` is implemented,
SHA256b0de9f1e5ab059b1d1183d7f4b1e8ad50da511b00c3071d971deb611af96a815.
It includes the same raw target/q and D_scaled pre-evidence in both lanes:
numerator multiplies the exact conditional ADC factor, selection multiplies
the fixed-anchor k/M frequency. Each lane uses original N before their ratio;
saved stable paired moments retain unknowns and do not assert convergence.
No available proposal means zero actual draws and an unavailable result,
never fabricated N zero terms. The staged resident runner is also implemented,
`gegi_photon_chain_integral_runner.py` SHA256
2519ea63f0ddb6ac5834145f677835d8cc5e9f566b743d86790d178df03157c8.
Its explicit prepare/collect/score/stop and resume retain one lazy Windows
worker/shared native store and separate existing WSL mathematical scoring.
Each original response, conditional/pre factor, full noise packet and fixed-
anchor decision is saved for exact reuse; failed native groups remain unknown.
One initial shared-store authentication and one noise-file hash per history
replace repeated whole-file hashes inside the sample loops. No new environment,
per-draw field load or measured speedup claim is introduced. Read-only Control,
maintenance and shared-runtime integration are published through PR117.
The saved bounded-native input lookup is complete: all28 cases retain their
true final point and complete current J, with linearization_pending=false.
The first original execution case has all14 exact center/xyz-difference native
nodes in its original sealed store. The old position differences also change
L/c, whereas the new chain composes position and time differences separately;
do not relabel the old matrix as the new chain derivative. No new derivative
is needed merely for a numerical proposal: explicitly labeled old current-point
inverse curvature may guide a normalized Student-t proposal whose actual q is
used in the physical importance correction. The independent saved-metric source,
explicit mutually exclusive preparation inputs and Control/runtime integration
are implemented, with no fallback between source types or fabricated fit
completion. Original optimization states and physical-order coordinates remain.
The provider `gegi_photon_chain_saved_proposal.py` SHA256 is
d26fcbb32abf0a8b0411604b1b5c3754e82c0bd518a148cd1c65090db3883c8d;
updated preparation SHA256 is
5ce48e82044f63ed2a4b35ff87f6d8dc391e8e6e10ab86df0ddd7159eab1aa15.
The integral changes only two provenance fields, SHA256
127cae4e202b4bf8ad9c443b8bc306a3fe3ca58344dbcab8943dfaf4d2a9a7a0;
its formulas are unchanged.
Reuse lookup evidence under
`.local/gegi-reconstruction-v1/m3-candidates-dec03/multimode-source-native-dec06/bounded-native/`:
RUN_COMPLETE SHA2566a6171fcbf7e8ae8d34fe7a606bf0666904c28f32bc297ac31662435664d72f0;
first original case `cases/trigger-3-mode-6--line-0--order-01/COMPLETE.json`,
case-result SHA2561599c2a2b5564eb79620f9dbaeae59dce0b28abcf871eac56f975ec857464d37,
arrays SHA256943894f6a70ad646e0e92df918e0e733dd8f304d5808b1c906b0d03049fdd7ed.
Its original source[-120,0,0]mm/1173.228keV/escape/order01/cells15-24,16-23,
atom(1173.228,12,433,-0.12167611017144137), stopped_no_decrease and current
8-dimensional physical-order point remain unchanged. Native store SHA256
1f612775e072cdb86d5ff38e7e30756b47ea7ff34b1da36ee228e4e266b8a2b6 retains
1142 groups; this case's14 exact qualified nodes are original event0–13/group0,
with complete34-channel arrays and terminal contacts. No response sampling,
matrix/covariance calculation or scientific producer ran during this lookup.
The separate model-only declaration
`photon-chain-saved-metric-dec06/model-declaration.json` SHA256
c34c40bd5a092bff2bdb712a1958f3f8f486bded8e379a68daed315d3059d085
then executed once with exit0, using that first case and the original experiment's
explicit df5/scale1. The command took5.6683s including environment/file loading;
this is not a measured overall speedup. Its `model.json` SHA256
a71a80ef0949e8cd84fc60c88411a3fc87220e66fd71c2d797a5acb42732b393 is
available_numerical_student_t_proposal, rank8, with unchanged
stopped_no_decrease/backtracking_did_not_reduce_native_chi2. Reuse this saved
model without another construction. There was1 new numerical model and0 new
random draws/derivatives/native/physical-target/ADC/noise calls; no source
likelihood, posterior or coverage is established. No new sampling or physics
calculation follows automatically. This capability is published through PR118.
The measured-only M1 interface lookup is complete: candidate.observation retains
all34 channels, but the existing center-template fit uses its genuine29-sample
window. measured_hypotheses only enumerates distinct-cell single/two-site matches;
the original3 saved initializer has7 alternatives, all two-site. No evidence
from this lookup establishes original30's true topology. Next implement an
explicit finite-N initialization entry, retaining every measured strip-covering
cell multiset, including repeated cells, and all center-fit basins. Keep the
complete original ADC/clock binding separate from the29-sample initialization
projection, and checkpoint each topology. Counts are declared hypotheses, not
inferred multiplicities or priors; common onset is numerical guidance, not an
already physical cumulative-flight chain. Reuse the center engine without
changing its original single/two-site default or rerunning old M1 results.
This finite-N core is now implemented as
`gegi_photon_chain_initialization.py` SHA256
19aa1a998d7ae54a26c88d3de324016682a8f4320f995676e87631ae477551ad,
with the existing center engine's optional-interface SHA256
935e6897b9129d22a2ee7b38d3356c201d60c103713f4ad3f66f4ff8a56cf177.
`gegi_photon_chain_initialization_runner.py` SHA256
1eacf2605f445c5701759db940d8083f660ae4989e098103f113134526519606
provides explicit prepare/run/resume/stop, complete original ADC bindings,
per-hypothesis persistence and read-only saved-hypothesis access. Failed starts,
missing templates and all topology alternatives remain; no center-residual
ranking chooses a topology or source. The positive marginal-sharing energies
are initial guesses, not a claim of exact individual-strip conservation.
`gegi_photon_chain_fit_runner.py` SHA256
1f06cde72f1dc5e5cc8cd0ff1656bf8e48e572b92ad00118148897797004f390
now accepts one explicitly indexed saved hypothesis/alternative instead of
hand-copied cells/free coordinates. It authenticates the same original ID,
complete ADC/clock and native/calibration identity before using the start;
the source/line/atom/N/order/branch/bounds remain explicitly declared. The raw
declaration and resolved fit configuration stay distinct and hash-bound.
The separately declared actual three-site initialization is now complete under
`measured-three-site-initialization-dec06/execution/`. Its declaration SHA256 is
853112e2a2e9995f64c2d92a11fc7708d56072e9d441c089f111f9185572598a;
plan293f9bf0dad0e4bbb62e99e71e5a51e7c2c07f39b16cb5e8261860d356f6551a;
result32fb69fbb4e026e2c20fda021c977dd8b2ad1c7402de33b3df9c18b24ca74e8d;
COMPLETE7dd8f73cf91efb7b1483b8333670a37738b005e108e09371507326355a5d82db.
Prepare session16001 and run53204 both exited0. Fixed original26/30/31 and N3
retained2 measured topologies each, including repeated cells:6 total,324 center
optimizer starts and239 distinct retained starts (92/72/75 by original ID).
The original seven center settings were unchanged. The saved fitting stage took
9.12494s, excluding plan/calibration loading; this is not a general speedup.
There were0 missing-template/optimizer-unknown hypotheses and0 new native,
transport, physical-target, exact-ADC or noise calls. This is only center
initialization: original30 remains unknown/model-incompatible in its old result,
and none of these starts establishes three physical interactions or source
accuracy. Reuse all completed starts and full original ADC bindings; do not
rerun initialization or extend site counts/settings into a ladder. A later
physical chain fit needs its explicit source/line/atom/order/branch declaration.
This initialization/fit-bridge/Control/runtime delivery is published in PR119.
Next reuse one lazy native worker across explicitly declared chain-fit cases.
The actual ResidentWorker accepts a separate store per call, and the existing
SourceNativeResponses already reads exact sealed old nodes, including failures.
Keep each case's store/checkpoint/completion separate, bind identical request
bytes/native identity/channels, and retain exact prior-case reuse provenance.
The implementation is confined to the existing fit runner plus its integration;
no shared writable SQLite, solver change, new case selection or physical run is
needed to implement it. The already saved three-vertex native completion records
32.878724s worker loading within45.122260s total, with0 field solve; this is the
existing measurement motivating reuse, not a new timing run or speedup factor.
A performance improvement from the new shared path is not yet measured.
The shared path is implemented in the existing fit runner, SHA256
0b4214843eff1206d650d5c45dad0b08918adb23d5a2e4e0e099785834a2012d.
NativeFitSession/run_cases preserve explicit case-plan order and individual
stores/checkpoints/completions. Only the session owner closes the lazy process;
exact sealed earlier-case successes and failures are read through old_sources,
with real COMPLETE/store/request/readiness/progress bindings in each case.
STOP/resume retains the accepted point and native transactions. The shared path
has not executed any API, fit, native response or timing case. Its read-only
Control integration and maintenance entry are complete; no manifest dependency
change was needed. This delivery is published through PR120. Next address proposal coverage through a single explicitly
declared normalized numerical mixture of existing compatible Student-t models.
The full mixture density must weight every draw; its numerical component weights
must not become physical source/line/order/atom/N priors or duplicate the target
measure. Retain unavailable components rather than silently dropping them.
The mixture must bind an independent target_model explicitly, separate from its
ordered donor components and positive numerical weights. Reuse saved shapes
without new SVD/fit/native calculations; source/order/atom differences in donors
remain guidance provenance. Preserve one PCG64 stream and the full mixture q
with each original index/raw draw, including unrepresentable draws as unknown.
The original PR121 delivery did not execute the mixture; its separately declared
December7 model and fixed16-draw calculation are recorded below.
The pure mixture API is implemented as `gegi_photon_chain_proposal_mixture.py`,
SHA256685676a75daf8ca461338a6730a82d049e541ebcd647e542511d9cf43a30aa35.
It reads explicit target and donor bindings, validates saved positive shapes,
retains all positive component masses or marks the whole mixture unavailable,
and uses the existing stable log-sum and normalized t densities. One PCG64
stream records component choice, normal/chi-square draws and full mixture logq.
The third mutually exclusive preparation source `mixture_model` is implemented,
prepare SHA256fad792e30953cfe10e8ff525ab68b16728ba5032acab0455aa0bf33f97079689.
It loads the saved model without rebuilding shapes or overriding df/scale and
preserves target/component provenance through the existing physical weighting.
Control/runtime/maintenance integration is complete and published in PR121. No constructor, Cholesky,
SVD, logq, sample, target, native, ADC or noise operation ran for this delivery.
Next reuse the actual old16/4 saved model inventory, reading only its bounded
metadata to identify compatible shapes; do not recreate those completed models
or repeat one model twice to manufacture a mixed-input demonstration.
That read-only lookup is complete. The real
`multimode-full-context-dec06/bounded-centers/trigger-3-source0-models.json`,
SHA256b2301b44f245561d5717249e05fa6439a2d0b25a97b758044051fac9dc874fc9,
contains the distinct original second mode trigger-3-mode-1 at JSON pointer
`/models/line-0:escape/modes/1/continuous_model/components/0/subcomponents/0`.
Its base_student_t_floor_v1 already saves physical-ordered mean8/scale8x8,
with parent df5/scale1; no curvature reconstruction is needed. The real bindings
include full34x81 ADC, original first onset and intervertex flight. The old
floor is numerical guidance without a fixed atom, so it may only be a donor,
not a target_model or fabricated chain fit. Its old0.1 mixture mass is provenance,
not a new numerical weight or physical prior. The donor-only reader and minimal
mixture/Control/runtime support preserve the old values and original pack identity
and are published in PR122. The donor reader is implemented as
`gegi_photon_chain_saved_donor.py` SHA256
3c5516d8e2fb1d100131edf47719ea46f68f797bced0dc133adac3ee364c0583;
mixture donor-only compatibility is SHA256
a03a2244a608238f2dd84c8b625a94d84b7a0278d5baf74d45287298af0c37df.
The separately declared extraction is now complete, session71975 exit0:
`photon-chain-mixture-dec07/donor-declaration.json` SHA256
cebf32802b811428d24fc9d0ef651ccef9d1db7c22761efee345edc649f1e4aa;
donor-model.json SHA256
a491b0cb7b179540e762fa4459c2519c1bae0774b5bdbef855d5db41ce8bc093.
It is available and donor-only, with0 new shape factorizations/fits/native.
The independently declared equal numerical-weight mixture of original mode6's
saved a71 model and this distinct mode1 donor is also complete, exit0.
mixture-declaration.json SHA256
07848237da7b047c75803befd63fbab23512454fbbbc726d7f4f61344513a70f;
mixture-model.json SHA256
dddb1d5f534b0db2c602d4a0d633b8073bb7737fb97cff25b22133d1fd6f6fb2.
Both components are available, with declared alpha0.5/0.5 and the independent
original a71 target identity unchanged. This one model construction checks the
two existing positive shapes, without new SVD/derivatives/fits or re-estimation.
This construction made0 density evaluations/random draws/physical-target/native/
ADC/noise calls. Reuse both saved models, never extract or construct them again.
The subsequent fixed-stratum integral is independently declared under the same
`photon-chain-mixture-dec07/` root. `integral-proposal-declaration-v1.json` SHA256
aba811b89b059e3690d26c085b37419f46f9f33fbb0ccd5dd5812a6dec803e34
fixes N16, seed2026120703000, numerical alpha0.5/0.5 and an explicit independent
uniform first-interaction onset prior[-40,20]ns. M16 noise draws per contributing
history and ordered seeds2026120704000..2026120704015 were fixed before sampling;
the original3/source0 full34x81 ADC and physical inputs remain bound exactly.
`preparation/result.json` SHA256
e1db11eb1f1654118e0d9d6e86b0047c6676f4e1edd5990ee90130c097da11d7
is complete:16 original indices,8 physical zeros/8 positives/0 numerical unknowns.
Never repeat those draws or targets, alter component weights or extend N/seeds.
`execution-declaration.json` SHA256
3fc97884b62d758543747d97bdd2f25f84d68c0476c2e6b3597868bc2618aa74
and `execution/plan.json` SHA256
eab81a7152ce68fc941dee31c5b1264acd6c3efb18d2fabb627b080de0590e07
retain the same prepared samples and independent new selection design.

Actual preparation exposed an ndarray metadata JSON defect. The minimal
`gegi_photon_chain_adc.py` fix, SHA256
4961ede767bf562bdcb6185eaeaa02645a5ce171d2c3234b232f7e6e6d441d37,
copies context and converts only adc_codes to an equal integer list after the
original code/clock/hash checks; original records and ADC codes are unchanged.
Preparation then succeeded without resampling. The first collect attempt hit
sandbox WinError5 while saving native-ready after loading but before any group;
the pending bytes and failures.jsonl remain. Same-plan elevated resume completed
session28028:8 new groups,8 qualified/0 unknown,0 new field solves/transport,
33.2625698s loading and45.9299395s total. `execution/native-complete.json` SHA256
2660075cb3c62439bcfb86944a5a5c409bdb9fae19ddd225ed75274a0a197ec0
is sealed and must be reused. Score session40547 exited0:8 new conditional ADC
factors and128 new noise/selector evaluations,128 selected/0 unknown. The sealed
`execution/integral-result.json` SHA256 is
3d8867ad5c189652f971e0e6b225293788ca7a57c66932d0edf82991d6f390ae;
`execution/COMPLETE.json` SHA256 is
9ecc3700e41d2bfce267ce88950f93785e507b72186bae9455aa0a29bbc4e81f.
Known logN=-5950.806842849059, logS=-2093.0428500214857 and log ratio
-3857.763992827573 retain all16 original histories. Numerator ESS2.3979991238
and selection ESS1.0075120215, with99.626129928% of the selection estimate from
one history, leave numerical inference unresolved despite finite empirical paired
log-ratio MCSE0.8189854106. All128 sampled selections being true does not prove
selection probability1. No unknown contribution remains in this finite estimate;
its coincident completion bounds are not a confidence interval. Never repeat
completed draws/native/noise/score or normalize with an old selection result.
The focused read of the8 saved positive terms is complete. All logD values are
exactly-2016.3632149782688 and each selector count is16/16. Logrho varies by
only0.0231 while logq varies by8.9466; physical-target/q variation directly
explains this selection concentration, rather than conditional ADC or noise.
The next implementation uses the existing normalized box-and-ray spatial q and
uniform escape E2 in[0,E0), with the same physical-ordered fixed-atom measure and
explicit onset[-40,20]ns. The saved box is read from
`corrected-all25-co60-source/candidate-3/source-0/kn-a/plan.json`, SHA256
ce4fb6f8da372021684b3731b5b0f8902f9bf1a7174da762734427263191f20d,
pointer `/proposals/line-0:escape/box`; its geometry identity must match the target.
Reuse the box without a new linear program; do not reuse the old KN atom draw,
energy law, selection result or normalization. The physical base supplies only
normalized numerical q with q_atom=1; the unchanged target alone supplies the
original atom's physical conditional mass. It is limited to N2 and its declared
support, with outside-Ge/unsupported draws retained. A separate explicit mixed
kind combines this base with existing Student-t guidance and uses the full q
for every retained draw. Existing Student-t-only models and random-stream
semantics remain. The physical component is implemented in
`gegi_photon_chain_physical_proposal.py`, SHA256
329c3485993be55b83e39c34bb7d5238cc730820af2963f32bf8956dffe34a10;
mixed core SHA256221be7a3cdda73345b860e881a05bf7145fb3d83076c0a8538684cb326f93256;
prepare SHA25677e9381ca2d0f23fb7bf2eaa4354151d96ed945cbe70164e70d3dcc63897e43b.
The old Student-t kind/status/stream remain; the new physical mixture has its
own kind/status. Physical outside-support logq=-infinity is retained as a zero
component term with explicit JSON encoding, not dropped or mistaken for an
unknown full-mixture draw. The base's time domain is numerical support, never
a replacement target onset prior or a new preparation restriction.

One separate new algorithm calculation is predeclared under
`photon-chain-physical-mixture-dec07/calculation-declaration.json`, SHA256
3b50cded9a6f8b43935f5d3e9c5f51a068293555904763615d4b18d0779febf2.
It retains both old t guides, weights1/1 plus physical-base2, hence alpha.25/.25/.5;
N16/M16 remain fixed, new seed2026120705000 and noise seeds2026120706000..6015
were frozen before any draw. The physical target and onset prior are unchanged.
One model construction completed without new box extrema, SVD or fit:
physical-model SHA2568e202eaf3f3cb04159450e1efb3808c9f23145545a8d41a51f96790b83369d4b,
mixture-model SHA25637b7847de999a836f3b4b9e38e386b213ca8f1d11a6d1b2eed3abea23b46a3f8.
Preparation is complete, result SHA256
a400edaaacfc159fccaea59be41dd106e27efcd092fc2533e9cc864a0f204d78:
16 original draws,12 physical zeros/4 positives/0 numerical unknowns. Component
draw counts are3/6/7, with3/0/1 positives; no component or zero was removed.
Session79985 completed all4 requested native groups,4 qualified/0 unknown,
0 field solves,31.1885063s loading/43.2196601s total; native-complete SHA256
e7e0d96ff83287b0659a1e96f91901f2f409da52a8dc56c9f89fc5c1994eb509.
Score session16383 exited0:4 conditional ADC factors,64 new noise/selector calls,
48 selected/16 rejected/0 unknown. The whole-geometry positive draw's16 trials
were rejected; it is retained, not deleted or given a fabricated probability0.
Result SHA256ece1a7c02105c651b9bc0944b5bf67881050eef35e95bb7a6ef806b0fac86ec5;
COMPLETE SHA25636dd6d2cc544cc6b2cc4d55fa583d26a694ba2d7197e1a27b611d443438b8c21.
LogN=-5948.442376799156, logS=-2095.9546533451608 and log ratio
-3852.487723453995 retain N16. Numerator ESS1.0000000000001017 with largest
share0.9999999999999492, selection ESS1.6696898576 with largest share0.7268753954,
and empirical paired MCSE1.2997361234 remain numerically unresolved. This one
new algorithm calculation does not establish improved accuracy or convergence;
no sample/seed/weight ladder or expanded source survey follows. All model,
draw, native, noise and score outputs are sealed and must be reused.
The physical-support implementation and this completed calculation are published
in PR124. Next address the explicit model-scope gap: the current integral covers
one fixed original empirical atom. Introduce a separately declared complete-current-
atom counting measure with normalized conditional atom proposal and exact joint
q, using existing original identities/rosters and the unchanged chain target.
That capability must retain its changed target and fresh selection accounting;
it cannot relabel this fixed-atom result as a complete source integral. It does
not resolve uncertainty, N/line mixtures or physical event dependence by itself.
Implementation is complete: `gegi_photon_chain_atom_proposal.py` owns the
complete original roster and conditional categorical draw; the distinct
`gegi_photon_chain_atom_prepare.py` owns explicit target_family, independent
declared atom_seed uniforms and original-index persistence. Only the necessary
integral consumers and existing runtime/read-only artifacts are extended.
For the full saved physical masses p_j, the numerical conditional proposal is
q_j=p_j/S with S=fsum(all original p_j); original physical p_j remain unchanged
inside rho_j. Retain every original identity, zero mass, S, q and CDF; loss of
positive proposal mass is unknown, never subset renormalization. The joint
proposal is q_cont(x)*q_j and target is rho_j/onset_width against dx times the
complete original-atom counting measure. The original guide's fixed atom is
only reference provenance; no old conditional selection normalizes this new
target. Core SHA256c3f2cc56d823353bbfdfd6428829b6eb3ab17f82127e57818c78b86ca6f241b5;
preparer c3b44660edf538c6cc5dd0e4861ee7a4a9910d00f559bb066c1e5d67bcc89bc5;
integral8b6732dd4eec365b0a73d707407c8f336bb3a7be1dff45531df22329d711fa44;
runner b120c08ed21a5365ada6cedee7651890d60ec748569feed94584a52b6d5a81ee.

One new complete-atom operation under `photon-chain-complete-atoms-dec07/`
is complete. Declaration SHA256
f90f57140139ca33b648f96cf02e2a1267b96bd8ab98f4f74ac5cd7cd3d8db18
explicitly retains source[-120,0,0]mm/1173.228keV/N2/escape/order01 and the
same onset prior, while changing the target from one atom to the complete roster.
It reuses ALL16 continuous samples from the previous packet SHA256
e487a577ae864f0f941491a5cd46f98463c0020e113a5a958b7286a43e1ef44b,
original seed2026120705000, without sample/logq/model-construction calls.
New atom_seed2026120707000 and M16 noise seeds2026120708000..8015 were fixed
before execution. Preparation96418 completed7 positive/9 physical-zero/0 unknown,
result SHA2567bafa04f1f5ab64161a938b2fd126e83c4e9dd7c99901e845928f55e252d971c.
Collect96841 completed7 new groups,7 qualified/0 unknown/0 field solves,
31.6449220s loading/43.8273444s total. Native-complete SHA256
a8a662d388e5d0cbd85aba3ca8be5d540944b038e8c67fe97880aeebcbb8d0c5.
Score25507 completed7 new conditional ADC factors and112 noise/selector calls:
48 selected/64 rejected/0 unknown. Result SHA256
2521c0929122439853baf954b2980d72ef358742efddd27d3c49dc2b34dd364f;
COMPLETE SHA25649228e1bd84bc37f8d36519e65b22ad8a769f6a37eb7dc2ef7a31051a43f1907.
LogN=-1794587.2702022633, logS=-2087.3815295195814 and log ratio
-1792499.8886727437 remain numerically unresolved: numerator ESS1/largest share1,
selection ESS1.6580748901/largest share0.7310750337, paired empirical MCSE0.3877580.
The complete-atom target contains the fixed-atom submeasure, but their finite
Monte Carlo estimates cannot establish that nesting numerically here; this is
not evidence of improved precision. Reuse all completed records/native/noise/
scores. The complete-atom capability and this operation are published in PR125.
The focused saved-input lookup is complete: the existing full9 conditional-energy
guide is original mode6 at `/models/line-0:escape/modes/0/base_model` in
`multimode-full-context-dec06/bounded-centers/trigger-3-source0-models.json`,
SHA256b2301b44f245561d5717249e05fa6439a2d0b25a97b758044051fac9dc874fc9.
Both saved order shapes retain their9-coordinate mean/metric and actual native
frame. Reuse `gegi_measured_conditional_atom_proposal.build_distribution` through
one explicit adapter, with physical p_j unchanged and normalized baseline p_j/S.
The new guidance fraction is an explicit numerical choice, not an inherited
physical prior. Reuse all16 saved continuous rows, complete atom rosters and
original atom uniforms; no anchors, sampler, old shapes or old scores are rerun.
Only proven all-atom zeros carry forward, never old selected-atom zero outcomes.
The adapter, preparation/consumer and package/artifact integration are implemented.
Core SHA2562bac654e62e007d04f16430c9c01c4835d1df2389a4a03066a7ce12fab3a5476;
preparer7f1830e7b71a109ace328d08073e412308d4842dbe533e103ee266fc516937c1;
selectorca998e01f939ecfb43089469fb1107cd9ca1b5a0d19507f858c08eeb0be562da;
runnerc85eb6970908fb2b8d52edc77c99969700cc55de36ddcc98b40bbe3a5f9de172.
The separately declared operation in `photon-chain-atom-energy-guidance-dec07/`
fixes numerical physical_mass_fraction0.1, the same16 continuous rows/rosters/u
and new M16 noise seeds2026120709000..9015 before results. This common-random-
numbers diagnostic is not an independent replicate or calibrated precision claim.
Declaration SHA25665fa9e86bd4c2a2b0bf2f5c4dc4b2ed2124b2ee0f5aa4be910845b2735d42200;
unique saved-guide extraction is complete, model SHA256
524561adce7921d208448c71a6566db74a0a8096b868500daeb602171d580164.
Preparation completed7 positive/9 physical-zero/0 unknown, result SHA256
e460505b4b682e35741b8fd01d5e46492305304031c6ebdda0b6f3eb1e2ecfed,
with0 new continuous draws/atom uniforms/roster calls. All7 positive actual native
inputs differ from C; collect session6706 completed7 qualified/0 unknown with
cached fields and one worker:30.7902738s loading/43.4643466s total,0 field solves,
after measuring6,630,817,792 available bytes. Native-complete SHA256
bff81f1c4dce46f01039faf340b75149ef5d410db01a5b4d036c19899bb871df.
Score session94829 completed7 conditional factors and112 new noise/selector
calls:48 selected/64 rejected/0 unknown. Result SHA256
4b7f41627bd98440398617b491246b2d00d0564ca4c49d4cebc12476a7000b59;
COMPLETE3a13908c253e2bcf5a321b1be84ab2ca611b7a8e553f901b52489eacc4c9715b.
LogN=-5947.714162034284/logS=-2095.348940747423/log ratio=-3852.3652212868606;
numerator ESS1.0000000000000866/largest fraction0.9999999999999567 and selection
ESS1.7498253292 retain numerical nonconvergence. Paired MCSE1.2864889279 is a
finite conditional numerical diagnostic, not source accuracy or an independent
comparison with C. The saved guide repairs the gross energy-guidance omission,
but does not establish stable source inference. The preparation's final
sandbox hard-link failure was recovered by publishing its exact pending bytes,
without rerunning preparation; both pending file and failure record are retained.
Do not repeat these completed stages, extend N/seeds or add per-outlier components.
The new optional `saved_native_sources:[{completion:{ref,sha256}}]` fit input
binds the genuine old bounded RUN_COMPLETE, its sealed500keV store, request,
ready and progress identities. The runner SHA256
911388a805d8c2598b1a5b113304e1a509615cf38a3cf17dc545ee39fb8976f7
passes those exact nodes to the existing response cache, retaining failures and
historical producer provenance; it does not import old J or old fit outcomes.
The first genuine physical ordered-chain fit under `photon-chain-native-fit-dec07/`
is now complete at the same original3/source0/1173.228keV/N2/escape/order01/
original atom and a71 accepted point, with unchanged old bounds/scales and3-step
configuration. Declaration SHA256
d8cfd1111d50ba9044b9360d79cb4fee2bcb938abfe7c6175f5f76f2c830a480;
plan1d9a1724b404377d4edf69efce026396bfbab828770b5a49c27c92a9ba36c3b0;
resultbbd00e670357ecb4576c639f6c6dba5786dbce2d761d52df76ec622f89e05044;
COMPLETEbc9b13be52227aed3c853808ed39fabf6384ba1ab9dccfee18c6926eaa31179c.
It reused14 distinct native nodes across20 requests, with0 new nodes/unknowns,
native_started=false and0 field solves/noise/exact-ADC calls. The fit-stage
elapsed time0.1559653s excludes preparation/process startup; it is not a whole-
workflow speedup factor. The genuine chain linearization is saved; a71 remains
its separate old composite numerical metric, not relabeled as this derivative.
Stopping is `stopped_small_step_unresolved`,0 accepted steps, chi2=2934.932651887378,
weighted residual RMS1.0323265620. Raw/box-projected gradient norms2173.7716931/
19.5567430 and local scaled step0.0002343153 versus declared0.001 retain unresolved
status; the bounded linear subproblem's KKT residual does not prove nonlinear
convergence. Do not lower tolerances, change bounds or rerun this completed case.
The new pure `gegi_photon_chain_atom_marginal.py` core implements finite first-atom
marginalization, SHA256781e51cea0941709d1a85b4b7f861e43638c44ccab4a12cdcf322faf468cb23d,
summing all original
atoms within each original continuous history before outer-N moments. This
removes one discrete sampling dimension without pretending atoms are independent
histories or changing physical masses. The7 previously positive slots alone
contain11191 atoms; this is not the full16-slot count. A read-only inspection of one
actual D group confirmed that only the34 summed electrode waveforms persist;
input-step identities/endpoints exist but independent step waveforms do not.
Never infer a per-site response by splitting that saved total waveform.
The new `gegi_photon_chain_site_basis.py`, SHA256
114f82fb53d00bee2eb1bdc1ac3a299db995b869e18407a350851909a8223f17,
prepares/collects explicit independent500keV,t0 single-deposit native groups,
using the existing worker/store/terminal/all34 qualification and full original
slot mappings. Only proved all-atom-zero slots may be skipped; selected-atom
zeros are not such proof. It preserves exact-position deduplication and failures,
actual geometry/native identity, diffusion/self-repulsion-off linearity assumptions,
and no experimental energy-linearity claim.
One independent basis operation in `photon-chain-atom-marginal-dec07/` is declared:
declaration SHA256a264f1c5b45e42ebd785393246c6a8cf2a3a9badd3dd3b4e31a9121a544ac23e;
preparation completed, plan605a55bb096dbb1f84b6f914036462fb0f005c51b53e755647b0ab5a132cc3ee.
All16 slots retain complete rosters and none has a saved all-atom-zero proof,
so32 distinct sites were requested. Collect session24506 completed32 qualified/
0 unknown/0 field solves,29.3135309s loading/43.0747481s total, after measuring
6,610,182,144 available bytes. COMPLETE SHA256
bbd2b175ba4a2f95f21cdf3ce740466710ed85180a87945b0997967be57dafd1.
There were0 new target evaluations/ADC/noise/transport. Reuse all32 saved bases.
The independent-basis response consumer and complete marginal runner are now
implemented, with real per-atom target/history, conditional ADC/selection,
stage checkpoint/resume and original-slot paired arithmetic. Response SHA256
dd6b4105d7338af76cad5658124998f7eb3d4ee029ae85fb252d0c5c2d9101e2;
runner4c01f618cea5cc2192d58093a188b965ff3609799262bab826de56ed05405da8.
Transient atom records do not accumulate in shared response provenance, avoiding
quadratic metadata growth. Only the fixed bases and current atom are bound.
The separately declared `marginal-declaration.json`, SHA256
7cdaf3ad6babe9579ea8226ff9c3f5ac035c84995b435948a020b06d64c24d4c,
prepares all21734 original atoms across the unchanged16 continuous slots.
Plan SHA2563d0aa28e968fc9a5277675e8176c0d820cc5f3b2dd8690ef42e8786324bd4b0d;
Session53776 exited1 after4995 saved atoms: the next progress-only atomic
replacement raised WSL PermissionError errno13. The failure ledger and original
pending progress file are preserved; this does not establish the exact external
holder. Session90520 resumed the same plan/producer and has exited0 with all21734
atoms complete. It reused4995 saved targets and123 saved response/ADC/noise stages;
only16739 targets and11327 response/ADC/noise stages were new in that activation.
Windows progress reads explicitly share ReadWrite|Delete so observation permits
replacement. Failure/pending evidence and the original plan remain unchanged.
Independent per-atom noise M=1 and seed base2026120710000
are predeclared, with ordinal streams reserved even for zero atoms. There are
no new continuous draws, atom uniforms, rosters or native groups. This removes
categorical atom sampling, not continuous-weight concentration; no convergence
or source precision is established. COMPLETE SHA256
08dd2e197b5645dc91e44cca9f7eb65cb1942a928579a1d83df4e6b82d1cb380;
integral-result SHA2560981b34503342b1f3f96f0d5cb798b9b705380d9074e5be1fcd6493abee6abf0.
The saved totals are21734 target evaluations,11450 positive response compositions/
conditional ADC factors/noise draws/selectors,10284 physical zeros and0 unknowns.
Original outerN remains16, not21734. Saved phase times are target387.2495251s,
response778.5423823s, conditional ADC3143.6293994s and selection229.6237972s;
these exclude orchestration, restore and publication overhead.
LogN=-5947.877774013437, logS=-2026.5365300172189 and
log ratio=-3921.3412439962185 are finite, but numerator ESS1.0000000000000853 and
selection ESS1.0013102186022367 retain extreme continuous-weight concentration.
Their dominant original slots are10 and7 respectively; paired empirical MCSE
1.4601156103356348 is not calibrated source precision. The exact finite atom sum
removes categorical atom sampling, but has not solved continuous integration.
Do not repeat this calculation or add counts/seeds/noise to seek convergence.
The focused I/O diagnosis is complete: at1304 atoms/41 positive responses,
saved scientific phases total33.503s, versus approximately146s between the first
record and progress timestamps (different timing boundaries). The runner writes
reconstructable progress twice per atom plus positive-stage updates, an estimated
2731 progress fsyncs for that prefix. Shared large-input authentication is already
cached; sampled record payloads are approximately18KB, without growing metadata.
After terminal completion, the narrow progress-only writer repair is implemented,
runner SHA256ec6e6a96d5b367d5b233aedd1e22a519d5aa9bff15386c926f4cc14deba80b8c.
It omits fsync only for reconstructable atomically replaced progress and retries
observed WSL errno13/Windows5,32,33 at the existing finite delays. Final failure
retains pending evidence and raises. Scientific writes, algorithms, old producers
and saved results are unchanged. No API, benchmark, tests or science rerun was used.
The separately declared actual-chain model construction is complete under
`photon-chain-current-metric-dec07/`: declaration
c8fb370e42fce978fd9783df463d052d442f70af25af10d1a8bbe11e6efd9aa2;
model0f4b55e304d7ac253120aaf58005cc5ed1694e44e463d89f5f58f3421c001013;
COMPLETE90fa4a1092350baaf5f58c5e1f2d90b568e03cfd3b3dd811d783bbddee8d4ecd.
The existing constructor used E's saved current J once, with original df5/scale1,
in0.642234893s; no fit/derivative/native/target/ADC/noise/draw was run. Its numerical
model is available while the original small-step unresolved fit state remains.
The construction's comparison guard expected the wrong literal available-state
name and skipped comparison. The original completion is preserved; a separate
saved-only `comparison.json` performed that unexecuted arithmetic without another
model construction or SVD. Centers are identical, all marginal scale-standard-
deviation ratios differ from1 by at most1.28e-9, and maximum absolute correlation
difference is2.11255e-9. Therefore do not start another integration merely replacing
the old composite metric with this numerically equivalent current metric.
The genuine per-position native/ADC joint first-atom/last-energy guide, exact7D
position/onset marginal, resumable preparation/scoring and saved-result reopening
are now implemented. The separately declared calculation under
`photon-chain-native-energy-dec07/` is complete: preparation6674 and score23874
both exited0. All16 original positions/onsets and32 saved site bases were reused;
there were0 new spatial draws/native groups/transport. Original34x81 ADC, physical
atom masses, exact target rho, onset prior and downstream ADC remain bound.
Declaration74971ddc19968e3b329e0c3ad9203a11c075024826fb22e0933fb821b9af6ab3
fixes df5/epsilon0.1, joint seed2026120800000 and noise M16/seeds2026120801000..1015
before outcomes. Preparation retained16 positives/0 physical zeros/0 unknowns;
result18dded1db8e7e51c4ff9ac82c851ff692afa357196a51f6969be64910c2f3798,
COMPLETE3064b34194d068f3b16a70020549a69bc147a5a68d41f955715afddadc3e9046.
Score plan084aaaf746b696f5dd5c73e82745ec37bc2255395c52503ec3cfa25c0c2b0376
completed16 basis compositions/16 conditional ADC factors/256 noise selections:
80 selected,176 rejected,0 unknown. Result SHA256
462f013d4b6404a921f62754d893ea1977ad8a9d5c7d33fa361f551ef2173d7a;
COMPLETE7114dd859f86f890b087e9bf6e792d0abd472e1e97aa1109c297a52c8270450c.
LogN=-5947.796582328142, logS=-2023.7921311219159 and log ratio
-3924.004451206226 remain numerically unresolved: numerator ESS1.0000000000000062,
selection ESS1.221913557195846 and paired empirical MCSE1.3927003975025607.
No source position/distance/coverage claim follows. This method uses three new
joint uniforms per original slot, not a new independent spatial replica of G.
Saved preparation phase times total10.6314s and scoring phases12.8976s; these
exclude setup/I/O and are not a controlled speedup comparison against atom sum G.
All models/draws/targets/means/ADC/noise/decisions are sealed; do not rerun.
The narrow saved mode1 lookup is complete. The second donor intentionally remains
an old proxy, without a current-fit identity mislabel. Its actual saved native
case stopped after3 accepted steps with weighted residual RMS257.24729647630653
and chi-square182249176.43319184. Its bin13/residual599 identity is distinct from
mode6/a71; replacing it merely because a current point exists is not an evidenced
correction. Case-result1847c4363ac5eec01f4185b9102a4ec458da26f74f601009d8e35ced38f739ad
and arraysc93ff21b735cc0a3ac19bb184616070ee8d50e735715a1dcdf3a3e42a6b57d96
are retained. No further local proposal/seed/fit ladder is planned. Proceed to a
concrete missing physical-model capability without claiming M3 stability.
Initial declaration
overflow/CLI/serialization failures are retained in startup-failures.json.
This is one explicit fixed stratum, not a source comparison, event recovery,
convergence demonstration or source-accuracy measurement.
This nominal single-photon chain is not full Co-60 decay/
cascade/passive physics, candidate reconstruction or a restoration of30.
M3 stable multi-event source inference remains unfinished.

The observed-ADC-cell selection core is implemented, SHA256
6fa51d7f3a4dbf8263a6e39bedf770f4442873c0eaeaccc4a947b1ed3f9f2068.
The unique `population-observed-cell-dec06/declaration.json`, SHA256
8877bd9e1f0f89d10458f97280ddca57d55e64e35a3569258f843b81dbcef7aa,
was executed once with exit0. All3 new deterministic admission checks at the
original26/30/31 anchors are true under the original full34x243 union, selector
versions and covariates. Result SHA256 is
717a11c2e5c252aadd5757b003b1c96f73586f74f2b55264dc16bd45cb4f9293.
All4 original populations,16 old noise rows and26/30/31 remain; there were0 new
populations/native/noise/numerator scores/transport. Original files remain
unmodified, and old normalization/full/RB profiles were not recomputed.
Saved logN is-1513779581.1193979 and new logS has the same value, with log ratio0,
numerator/selection ESS1 and unavailable formal MCSE. The outside-C contribution
remains insufficiently resolved: this does not prove probability1 or improved
precision. Control's unique register/results operation completed as
`corrected-population-observed-cell`, receipt SHA256
b56cdc566de742ffbf2276f1f248ca37b1f7bb2565524bb386b5694f4e62ebbc.
This observed-cell change is published through PR108; the conditional-noise
factorization's completed saved result and current next action are recorded above.
The fixed16-path AIS calculation completed in session92307 with exit0.
`annealed-source-dec06/execution-native-pipe/COMPLETE.json` SHA256 is
f56b8106ed0194087fd6791b782232aedd6bc50bdefc3bf333d9cadbfb6ba326;
result SHA256 is60838bc6863c69980bdbc35a4a05f1f795f8c00e1c010202ed31f01fe809295a.
All16 paths remain (4 per original stratum):12 positive and4 physical zeros,
0 unknown,280 exact evaluations,269 qualified native nodes and0 field solves.
Log numerator is-3043676.430127741 with relative MCSE1.0; every stratum has
ESS1 and maximum share1. Status remains numerically_unresolved_annealed_source_diagnostic.
Linear0 is numerical underflow, not physical zero. This is a source-numerator
diagnostic with no selector normalization, source ratio or accuracy claim.
Reuse the completed science without rerunning it or adding an AIS parameter/
temperature/N/seed/move ladder. The focused source-target assembly comparison
reuses the same native group steps, flight, onset, `prepare_native`, `_sample_pulse`
and `ConditionalContext`; no coordinate, energy or clock difference was found.
This does not prove that every bug is absent. Two saved paths have final logF
about-3928.857/-3899.543 versus initial values about-3.743e8/-8.965e7; better final
matching does not erase earlier AIS weight factors or establish stable integration.
The M5 complete marked-Poisson population source-activity profile core is
implemented in `tools/gegi_population_activity_profile.py`, SHA256
9c84276fea3618b797ea595cf0ac949a5e24a55553601635d0ec85bd20a7e0f3.
It applies exact Radon-Nikodym (RN) reweighting to saved ADC/noise-importance-
sampling results, including zero parents and the Cs-linked initial Ba inventory;
numerator and selection are reweighted together with original q, geometry,
marks and clock unchanged. This is separate from the delivered single-photon
fraction profile. Existing Control registration and reopening are complete with
the same original IDs and5 points. The single control-receipt SHA256 is
3390bd5d00fb30f0345421aa2d863431d8fe1a72f92e8cb65c31694fc9116b69.

The unique5-point `population-activity-profile-dec06/declaration.json`, SHA256
bb198da04ea18c9de22d7057c62b3641ac1e8b709853a5858ec09636a462c106,
fixes baseline Cs185000/Co37000Bq and four additional points varying each activity
by±1%. Its single pure saved-arithmetic execution exited0; result SHA256 is
95e03a216936987278764e9252aa0007fad20887dafd505f9f5d73e59506f221.
There were0 new populations/native/noise/ADC scores/transport. All original
26/30/31 IDs and four populations4114/4101/4009/4039 remain; baseline numerical
values were reused completely.

All5 numerator ESS remain1 and formal MCSE is unavailable, with status
numerically_unresolved_finite_population_activity_profile. Each point's known
log ratio is335482.005153656 in saved Float64 arithmetic; equality does not mean
activity is determined, precisely insensitive or a flat physical likelihood.
This finite grid establishes neither stable inference nor source position/coverage.
Reuse this completed arithmetic without repeating science or adding a grid/count/
seed ladder. The core, actual saved arithmetic and Control integration are
complete and published through PR106. AIS tails must not block
other core capabilities. Startup/continuity evidence is below.

The independent physical-zero Poisson Rao-Blackwell (RB) consumer is implemented
in `tools/gegi_population_zero_marginal.py`, SHA256
747205c6ea797a49f2d4e32fab913d87755a0a14fd86c6e69acf5929276b9281.
The retained static evidence has138 Palm guide kernels on actual nonzero marks,
Q=P_zero×Q_nonzero and an exactly zero zero-input response; native failures and
out-of-window nonzero marks remain retained. Complete library nonzero masses are
Cs20/500, Co41/500 and initial Ba5/230. Their full lambda×library-mass intensity
integrals are76.983384,31.56318744 and39.62015457479018 respectively, in
dimensionless expected counts; the initial Ba process remains tied to Cs scale.
The unique same5-point `population-zero-marginal-dec06/declaration.json`, SHA256
d1df212254f8ffe57c1fcf434c8ccbe0c70ed82bed1528608d437ddc29427f30,
was executed once as new pure saved arithmetic, exit0. Result SHA256 is
cc4559315687e4679087774d3d1e9b5ca088af9e3e9357e9d8fb442609314626.
There were0 new populations/native/noise/scores/transport. All original zero
IDs/counts, four populations and original N, and original26/30/31 remain;
baseline values were reused individually. All5 known numerator ESS remain1,
formal MCSE is unavailable and saved log ratios remain335482.005153656. This
does not establish precision improvement, activity being uninformative or a flat
physical likelihood. Control's single register/results operation is complete as
`corrected-population-zero-marginal`, receipt SHA256
629090458f2ee0c268d30b7f302caa69c2dbceb3f52ed73558efe92a482a21c7.
Historical/current producer evidence matches; unknown versions are unsupported.
This zero-marginal consumer is published through PR107; latest runtime is PR108 above.

The original `corrected-all25-co60-source` study is complete: session56917 exited0,
all419/419 stages and the registry are completed, and all25 original IDs remain.
Its `comparison.json` was saved at22:49UTC with `status=numerically_unresolved`
and `full_joint_status=unresolved_original_cases_retained`. The common modeled
subset has13 IDs:3/18/21/24/25/26/28/31/33/43/55/58/63. Of52 independent A/B
consistency checks,23 failed and0 were unavailable; `conditional_model_preference`
and `source_distance_mm` are both null. Completed execution does not establish
reliable source selection, distance or convergence. Do not rerun any of these
completed stages or the saved comparison.
The existing `all-retained-source-dec05/derive_event_likelihoods.py` saved-result
arithmetic completed in session28857 with exit0. For both source0 and source6,
`full_joint_status=unavailable_missing_event_factors` and
`modeled_subset_status=conditional_model_only`; missing original IDs are
1/8/9/12/20/22/30/32/37/47/62/68. The isolated-event-likelihood SHA256 values are
source0:869b6c25d267bda4c46027e1d75bb6b0ce3d99de5ec65365c7b7ead94c05260c;
source6:de33b007a649c7f200f4c97b8c2a8a0f671b5c61162bf4d9e48a359db9b6be1b.
New physical/native/noise/score/normalization work was0. Reuse this completed
arithmetic without rerunning; the isolated-independent-photon subset does not
supply missing event factors or a full25-event joint likelihood.
The separately declared28-case bounded-native run completed in session17773
with exit0:28/28 available,0 unknown,1142 new native groups and no field solve.
Elapsed time was136.7103917s including34.2773025s loading. All28 cases had actual
native residual decreases, with81 accepted steps total;26 stopped_max_steps,
1 stopped_no_decrease and1 stopped_small_step are all non-converged states.
`RUN_COMPLETE` SHA256 is
6a6171fcbf7e8ae8d34fe7a606bf0666904c28f32bc297ac31662435664d72f0.
Cases/configuration and saved initial matrices were unchanged; reuse this result.
Read-only consumption found all28 proposed native-metric centers
`parameters + full9.shift` outside the original bounds. This does not relabel
the bounded actual native points or the physical target as unsupported.
Raw shape conversion completed in the existing WSL environment, session25804
exit0, producing4 complete models with SHA256
ac7290125c974a562c22f930f702a4d130100ebb0ccc60a46c74a94a8a7a5c81.
The first PVpython attempt failed importing SciPy before output/new science;
`raw-shapes-failures.jsonl` retains it, and no environment was installed.
The independent `gegi_bounded_native_shape_centers.py` consumer is implemented,
SHA256671ea3555e45251f66fcb38257466599ad8e6b668ae55da27dd04e95a4404b27.
It retains SHAPES_KIND/algorithm_identity and adds derivation/provenance; covariance,
whole-atom/base-floor structure and the physical target remain unchanged.
The new `center-declaration.json`, SHA256
eb0039f450ee5a341797ba557715331f89d5a0dfd0661a7ea87ab1d62f5a2a50,
fixes28 new center quadratic subproblems and14 complete escape-model atom
reprojections, reusing existing bounded-center algorithms without rerunning old
science or old quadratic subproblems. Session63830 completed with exit0:
all28 new centers and4 complete models are available in `centered-shapes.json`,
SHA256c960e2d03ad85f9564ecc72fd60f2b0f70a7a522ebd5970183dee0a17aca3d90.
The fixed-N algorithm calculation declared under
`bounded-guided-dec06/declaration.json`, SHA256
6cd2b64e9146a0df80beb2d0d70bf0077777fa95658f04c7342a54a801ff4d61,
is complete through A/B, normalization and the new diagnostic; all sessions ended.
Original3/source0 retained16 draws per stratum,4 strata, two independent64-history
batches and fixed seeds202612240000..007. All128 histories remain:102 native-qualified
and26 physical zeros, with0 new physical/native/numerator unknowns;4 old selection
unknowns remain. New and old common_target SHA256 both equal
a85014a88fb7264bf2f0520deec49a83f1bf3e74e63303fbcea5c2411284f637,
so the exact old selection diagnostic/noise/denominator were reused directly.
The diagnostic SHA256 is
e70e9982695775828c2e5c944c935c1497daf66c3ba5220a6926300886c2bbb0.
New pooled log numerator is-3925.5411293210345, with A-3929.0766348382126 and
B-3924.862661365276. Saved ESS is1.0400100090776927, maximum share0.9804563037836647
and top-two share0.9950279360326272. New log conditional is-3917.2247686541823
with MCSE1.0393319950956317: still numerically_unresolved; small changes do not
establish error improvement, reliable source selection or distance. A displayed
linear0 is numerical underflow, not a physical-zero history.
The native run, center derivation and this fixed guided calculation are complete;
do not repeat them, add N/seeds/steps or continue tail reports.
The original paired request's metadata preparation completed in session5994:
`corrected-id3-paired-source-dec06/study.json` SHA256
bfea6e34ec25c5d9640832d54e2f7933d709c20ed65d821789643ca7ceb1a677.
Its execution completed in session34853 with exit0. The execution COMPLETE
SHA256 is20d0ceaa3847fb4780364fe7d4848cf7d7095a679662d7e8f283fef84cf479e3;
candidate3 contrast SHA256 is
abb2237da6044f90006b3d31d6ea2aa800058a39463b7a41736e20edf11187a1.
Known log contrast is11.603111896970404, with finite unknown envelope
[11.590787121122958,11.612916056164522]. The known empirical first-order paired
MCSE is0.05860473074499995, but formal MCSE is unavailable. Source0/6 ESS are
1.00377426/1.00000000008 and maximum contributions0.99811646/0.99999999996,
so status remains numerically_unresolved_paired_source_diagnostic; the envelope
and empirical MCSE do not establish variance improvement, convergence or accuracy.
Per source,128 numerator histories are108 computed plus20 physical zeros with
0 unknown;256 selection histories are197 computed plus57 zeros and2 native
unknowns. All25 original-ID context is retained. This fixed common-random-number
experiment addresses only two-source contrast variance, not proposal/physical
support or source precision. Do not repeat it or start an N/seed/step/tail loop.
The separate execution-continuation.json SHA256
1d61cfdf1d43e24d77d62bccb1180afde5021fd1b97346bf26bab64d1c77f8af
records only the already published PR98 orchestration change; all originally
declared scientific/RNG producers, request bytes, guidance, N and seeds remain.
All preceding fixed experiments and the first AIS calculation are complete.
Earlier complete-q/full-ADC-target weight concentration motivated the fixed
Annealed Importance Sampling (AIS) implementation; its completed result above
does not establish a new failure cause, effectiveness or convergence.
`gegi_annealed_importance.py` retains independent path streams, pre-move weights,
exact Metropolis-Hastings (MH) corrections, recoverable evaluation identities and
separate stratum denominators; `gegi_tempered_source_evaluation.py` supplies the
actual native/ADC declare/run/resume adapter. The complete target/q, line/branch/
mode/atom accounting, original IDs and unknowns remain unchanged. The fixed
`annealed-source-dec06/` configuration SHA256 is
7fb2a6a055b6192b38d1ea3ac24cbedbc792dd57a1b83196a6423127e8c6f400:
original3/source0, all4 strata,4 paths each, seeds202612270000..015,12 positive
temperatures and2 moves except0 at final beta1. Fixed random-walk matrices are
the complete mode/order-weighted saved scale matrices divided by dimension;
q refresh probability is0.2. The declared368-evaluation maximum belongs only to
this completed calculation. Original metadata plan SHA256 is
23427082669b2ba9943d9ddd5792d139b858a83f120aee4881d7f9987506cf13.

Three pre-native startup failures remain permanent evidence:44914 hit the
non-iterable VTK stdin object in `execution/`;24588 hit whitespace-truncated JSON
in `execution-stdio/`;39717 waited on buffered ready output in
`execution-native-stdin/`. No Julia/native/ADC result preceded these failures.
Only the verified owned PV helper was stopped for39717, which exited1 on EOF;
its `interruption.json` SHA256 is
d1ef6753b64d5c7b5dbda2a34fe79db45ef38e4ee3c473f68787efa2335a79c4.
The local fd0/fd1 input/output repairs are supported by `probe-stdio.json` SHA256
0644561f6c062ead010374659eecbe694582b20defb32efa4647e2343cb16df1
and `probe-persistent-fd1.json` SHA256
8f6363405d265866fb1473a852a9d0a02d1bcfa1060bfd92d71f7dfe9e1a0573.
All three failed roots and the exact first state/atom468/RNG/config/core/NumPy
remain preserved; do not restart or redraw them.

Explicit execution-binding continuations used0 new draw/evaluation/native calls.
Their receipt SHA256 values are
1fe2d14ead7e36cfcd36dce4bf14e015066752049227824a41384fe0e462d761,
744d27e88563462e984660c11e0adde713b50d337ee622fb3fe280501cd412c0,
and a19fa59e87a9fdb23059021ccf8a34a375a3cc2f0a0673ce016501fe74023bd5.
The retained stdin/pipe checkpoints are respectively
c7c2f3a3d5fa4738906a0dd68ca0720e24315345f3cf8e5867d474f0c1336feb
and b581f92314b1f6a0200bf41f1f849ee1128da337ff06896d08b2c4a83ddc88c3.
The completed `execution-native-pipe` plan SHA256 is
a722f38e2c65b3c8630ce8de2b9e88c88321acc06fd530883d752f71f31a82db.
Its one native worker reused fields and stored exact responses/unknowns without
rerunning old science. AIS retains the finite physical-model scope: no complete
decay physics, physical-support repair or25-event joint likelihood is supplied;
those gaps remain unfinished in the existing order. PR102 delivered the AIS core,
PR103 the pipe repair, and PR105 is the current published runtime recorded above.
The supervisor owns the population-activity core and execution/resource sequencing
recorded in the current paragraph above.

The owner asked about duration/parallelism and authorized useful acceleration.
A concrete dispatch bottleneck is fixed in `gegi_study_control.py` and
`gegi_study_artifacts.py`: parent and child inspected all419 stages for each
single-stage decision. Dispatch now uses the identical per-stage artifact/hash/
identity logic directly; full results and final completion accounting remain.
Saved43/source1 native timers are44.6–49.5s versus182–184s output intervals;
score timers11.8–25.8s versus274–289s intervals. These differences include other
overhead. The first natural continuation measurement is now saved:55/source1
guided-a native-complete→prepared took4.662s and prepared→score56.079s, versus
133.570s and273.904s for saved43/source1 guided-a. Internal score times were
14.556s and12.102s respectively. This supports reduced orchestration overhead;
different events and one observed segment do not establish a whole-run speedup
factor or a revised remaining-time estimate. No benchmark science was rerun.
The original worker7272 stopped cleanly at the existing boundary after
55/source1 guided-a preparation, with324/419 stages completed and no error.
It exited0. First resume62246 was refused by process/lease admission before any
scientific stage. An authorized identity/lease probe found every old driver ended
and the real lease free; no lock or job record was cleared. Fresh authorized
session56917 resumed only the95 unfinished stages under the new dispatcher.
At the historical21:33UTC snapshot, the registry was running55/source1 guided-a
numerator, with native and full-context preparation saved; that continuation has
now completed. Startup/full-view and final accounting remain intact. Do not use
the interval spanning the deliberate pause as a speed measurement.
`all-retained-source-dec05/orchestration-continuation.json`, SHA256
4fc39ab3f551588a5d3975cb60e20b08d6176fb0c29dea2baea83f607e836234,
records the changed orchestration hashes without altering the original scientific
declaration, producers, counts, seeds or outputs. New bounded-native work remains
serialized; no parallel scientific worker or global thread setting was changed.

PR98 is merged: sourceb39d3507cb2b4506122d921c0721633730b3ea32, mainedd171f.
The dispatch correction is published in shared Windows/macOS18-model software-only
`student-runtime-b39d3507cb2b`:2,255,735bytes, SHA256
f1b86febc9396288c73e66d5bc3da0609d01ec239542bab8c864c9c9ee037711.
PR99 merged the handoff/receipt documentation only: source06e4524cb269532e4eb819fed70909e9c0f5e5e3,
mainfa0a3d6. The shared runtime remains PR98's `student-runtime-b39d3507cb2b`.
PR97's preceding source301ab95c8ac76c53a8869e76fdaa17cc820b6a7b delivered the
saved complete bounded-native models' direct guided-history
preparation entry into the existing native/full-context scoring interfaces.
This entry and PR96's source-native adapter, saved-node tangent/bounded-step core,
actual-native fitter and independent runner/shape converter are delivered in
shared Windows/macOS18-model software-only `student-runtime-301ab95c8ac7`:
2,255,670bytes, SHA256
3e8218c3c506aeaa550d234670b1350ac69e777409937763e57bdfdd723cc97f.
PR95's full-mode ordered shapes, bounded centers and shaped-mixture consumer
remain delivered and their saved calculations remain reusable.
The declared34 shapes/34 bounded subproblems, certificate-only repair and first
bounded4-model construction below are complete. No physical sampling/native/
noise/score/normalization ran and current study producers remain unchanged.
The source-native adapter is delivered; its first metadata-only
28-case preparation completed in session76845 under declaration
6f51cd14d1ad2a672b61fff667b977c16085682cda623473598c4a5af27f41d1,
`multimode-source-native-dec06/declaration.json`. All28 cases are ready metadata;
the saved plan SHA256 is d2e5ba60a8b8df00af4e814e5d8ab6db0478979148d365eef46e521c9dd38dc8.
That metadata preparation ran no native work. All28 original starts would hit the existing stencil-versus-
fit-box guard before linearization. Do not launch that known-stopping run or
increase its step count. The new saved-node source tangent/bounded-step derivative
is complete: all28 cases have rank8 and solved local subproblems. The old direction
has0/28 feasible cases across all four existing backtrack fractions; the bounded
full step is feasible in28/28, with positive predicted chi2 decrease in each.
This saved-step output establishes no trial native residual or accepted native step. The result is
`multimode-source-native-dec06/saved-step/result.json`, SHA256
7a7cf75e3a360038321a3cd53b736ae9e3b2336834871f8be5ac4229d66b703e;
arrays SHA256be00182170933242e0d9ec1538991909f0ee740702b22d40414c7cd08b6d0f2b.
The original declaration e6b27f9d9488e5a0c99ce1f86bcdf1fa06412a7bd7b087dba70426fb66a32ccf
failed at case index3 on redundant bit equality of derived first energy (1–2ULP
across runtimes). Raw error/corrected attribution remain saved. Repair declaration
7c7530bdeb3b7c5df81b10f5dba5b3b14b513433437f17aa517fecee8c954b79 moved
all admission before numerical work, retained exact free-coordinate/input identity
and recorded energy differences; at most3 lost in-memory local subproblems needed
reconstruction. No old native/noise/score/sampling was repeated. Reuse all28 arrays.
Source-constrained bounded native acceptance and its explicit separate runner are
implemented. New metadata preparation completed for all28 unchanged cases:
`multimode-source-native-dec06/bounded-native/plan.json`, SHA256
7d17006298765baadb8c8519d8d5f595fb764cab91c50727d25b31c8188e6eae.
The adjacent `execution-declaration.json` binds the unchanged3-step new algorithm.
After the all25 study and its saved likelihood arithmetic completed, its28-case
run completed in session17773 as recorded above. Reuse all28 saved initial
matrices/directions and completed native outputs. The old
worker measured3.44GB native plus0.827GB Python peak; serialize native workers
in the existing8GB WSL environment. The completed paired CRN request retains its
original bytes/configuration. No local prediction
establishes native convergence, source accuracy or a reliable source interval.
The independent core implementation now connects the saved bounded-native whole
models to actual guided-history preparation. The old multimode prepare branch
always rebuilds its model and cannot consume this new artifact. The separate
`gegi_saved_multimode_prepare.py` reuses the existing physical evaluator,
whole-mixture density and draw accounting without changing frozen producers.
Its frozen implementation SHA256 is
42bcbb00a48e441f8f8670ff90b8ea235b509b73e4532ea32c38bd9c1f03e2f3.
The output retains the existing candidate-latent plan interface for native
collection and full-context scoring, plus explicit saved-model/algorithm binding.
The4 raw shape models are saved; centered-shape and new history-sampling status
is recorded in the current execution paragraph above.
The original source study56917, saved arithmetic28857 and bounded-native17773
are completed. Actual native decreases do not establish convergence or source accuracy.
Continue concrete correction work without a new review.

## One-time owner-requested progress/value review — 2026-12-06

The owner requested one progress review, future plan and a candid assessment of
whether the current effort advances the usable scientific result. This does not
create recurring reviews or interrupt the healthy source worker. At16:47UTC,
session7272 was processing original33/source6:13 of22 new diagnostics and253
of419 stage outputs were saved; four old26/31 diagnostics remain exact reuses.
These are execution counts, not a completion percentage for M3 or source accuracy.

The completed new diagnostics show a common unresolved numerical problem. Their
dominant nonzero numerator stratum has effective sample size1.0–1.1414930533,
with one history supplying93.4482671%–100% of its estimated mass. For original3/
source0 the fraction is99.4724557%, ESS1.01060654. Original18/source0 independent
A/B log numerator estimates are−10033782.835266681 and−5123228.915776163, while
the pooled reported relative MCSE is1.0. Finite first-order MCSE is not evidence
of convergence or a calibrated interval here. Evidence is the immutable
`candidate-{3,18,21,24,25,28,33}/source-*/diagnostic.json` under the active study;
only completed diagnostics were read, with no new scientific calculation.

Useful delivered foundations remain: exact original-ID accounting, measured-ADC
fits/direction, reusable native responses, complete-parent/shared-readout models,
and the existing student workflow. However, broadening source-case coverage while
all11 new event fits remain numerically unresolved has a lower immediate return
than repairing the common estimator problem. The completed two-mean finite-window
repair is local capability, not a source-inference milestone. Do not expand it,
the current sample/seed counts, or the declared paired request into another ladder.

The fixed study and its saved event-likelihood arithmetic have since completed.
The bounded-native run, separately declared center consumption, guided A/B and
original paired request have since completed; their current results are above.
Saved-data cause determination can proceed without waiting for the worker: separate
proposal/likelihood mismatch and numerical stopping from physical-model support,
then implement an evidenced generic correction or the explicit missing model
capability. Common random numbers can reduce contrast variance; they do not repair
missing support, establish physical event independence or provide continuous source
position/distance. Stable multi-event source inference, statistical uncertainty,
independent source-position/coverage evidence and full complex-source inference
remain unfinished. The revised current order is tools/NEXT_DEVELOPMENT_PLAN.md.
That new saved-data cause determination is complete for original3/18, both fixed
sources and8 old guided A/B batches/512 old histories. No native/noise/score/
normalization, fitter or sampling ran. `all-retained-source-dec05/saved-proposal-cause.json`
SHA256dd74777aa3d796ec8895d031321be2cb28d6b666dfac5c8dfed11ca3fea0cf49
and `diagnose_saved_proposals.py`
SHA256cd9026ce0e9f3b28623ec3643c72e475016658511c6bbcbccee0d9d3f7b03ad9
are sealed; do not repeat this analysis or the old original31 diagnosis.
The multimode builder uses raw M1 mean/metric and rejects the existing ordered
full-context/source-native shape inputs. Saved3/source6 A has a77.1251keV atom
energy mismatch with only0.418 local waveform-error chi2; its mode/order/atom
coverage and conditional coupling matter. Saved18/source0 B starts from a
stationary M1 mode but shifts8.0925mm under the source constraint, with native-
linear waveform-error chi2 about3.264e6. Thus stopped M1 modes alone do not
explain the problem. No physical-model invalidity or missing target/q constant
is established by this decomposition.
The new `tools/gegi_multimode_full_context.py` is implemented, producer SHA256
984ddfab05cad032498cd87616f393850edd3a095e6e32fb046bc975b3c2dfd7.
Its declared saved-node derivation is complete: original3/18 retain all7+10 modes
and14+20 ordered full34x81 shapes, all numerically available. No native/noise/
score/normalization/fitter/sample ran, and all original M1 statuses remain.
Declaration `multimode-full-context-dec06/declaration.json` has SHA256
c2b12470412684b28ddac6f168f6979a3489367e83dd69e42358e1996fa3dc58;
`trigger-3-shapes.json` is51068f89150f6aae27fb8572ead921ac37af4777329545e930df1a927026c223,
`trigger-18-shapes.json` is77f67c7e58ab6349fc017f9e12ed08c61f48e5950e50dab95443f2a9a7c57f13.
Reuse these shapes; the actual export sessions42574/19167 both exited0.
The separate `tools/gegi_multimode_shaped_proposal.py` consumer is implemented
(SHA25694f8e6ba9aba08a998ce505111825473e21397f4ba38e978e99052974e97bada),
preserving the existing exact whole-mixture density and full mode/order/floor
census. Its new deterministic preparation is complete:3/18 at both original
source0/6, all4 line/branch strata each,16 models total, with7/10 modes retained.
No sampling/native/noise/score/normalization or study registration ran; original
M1 statuses remain unresolved. `multimode-full-context-dec06/model-declaration.json`
SHA256d856b0ee58724261881c029851aaa50434d835db4e5af27663237186d77a97a0
and `MODEL_COMPLETE.json` SHA2568b4fd7ff0e4ee0c7b82f480d5921eff095788cefe36c51928592b54734f26500
bind all4 saved outputs. Reuse them; do not repeat their composition. Current
producers and StudyControl remain unchanged. Source-native relinearization must address large
nonlinear shifts; shape availability does not resolve joint-atom coverage,
convergence, source position or calibrated uncertainty.
Reading the new saved means shows32/34 unconstrained ordered means outside their
original M1 fit bounds (3:14/14,18:18/20), with maximum six-position displacement
14.61096046/6.10535604mm. This is not proof of zero physical-target support.
The next native adapter therefore uses each exact original M1 point uniformly
as its numerical start, with ordered positions/second energy and the common-onset
value as an initial first-interaction time; exact fixed-atom first energy is then
embedded by the existing function. No clipping, residual-based start selection or
change to these saved models is allowed. Truly infeasible starts remain unavailable.
The bounded saved-matrix derivative is implemented and its34 declared quadratic
subproblems are complete under `bounded-centers/declaration.json`, SHA256
b23b4782596cdf37272dafa543bb6e6a0ffa6c88f04173646465af73f9bcd955,
producer f911ce3c20a5eafff68724ccfd63ebbef4be3cc63ec15aca71f69670f8bfa567.
It retains the original covariance and full-support Student-t distribution,
without truncating the physical target. Original18 has20/20 available ordered
centers; original3 has12/14, with2 extra post-center KKT checks rejecting mode6.
Both rejected cases had already satisfied the existing full-rank, unshortened
box solver and exact closed bounds; the extra recomputed KKT is2.26e-10/2.42e-10
versus its reused internal tolerance1.94e-10/1.71e-10. Exact-rational decomposition
identified physical-coordinate reconstruction roundoff; the inner KKT remains
satisfied. `roundoff-cause.json` SHA25648b2e8157d8e38e9568342e3c8adfe7b04c8b50123a9d853f440a25dd9f3c620
records this cause. The duplicate post-center rejection is removed, with its
diagnostic and original inner tolerance retained. Preserve both original artifacts:
3=7490ad5df979ef71d9575efe7455ef2b01fe9e5f68fbb49aeb74206a0664b23f,
18=83f4b27d3624d9107ad47ddee37d3663c961e7f66e9d9d7a8d0e1111f7d7fb33.
The certificate-only repair is complete under declaration91fb36a8219b97cf9c782db6d8fbe10aaacb64b31b0797439a792291280626b4,
using corrected producer4690f97664acae57206e81786ed868abc0b903fd787af6afbdf9d4a576ce0100.
Original3's `trigger-3-recertified.json` is a35ba5e97be4a091322d505d3f592fb566ce698641eb5bf1b03a8a41c8078dd3;
its12 unaffected order records are reused exactly and2 saved solutions are
recertified with0 new QPs. Original18's20 records are reused whole, giving34
available ordered centers. The first bounded consumer is also actually complete:
original3/source0, all7 modes and4 line/branch models, result SHA256
b2301b44f245561d5717249e05fa6439a2d0b25a97b758044051fac9dc874fc9,
declaration41b6cad3aac3722681e6198bec7573b0f2fd8f45372b72508be39fe505599579.
These are new numerical proposal models only:0 new native/noise/score/samples,
no original M1 status promotion and no scientific convergence claim.
The agent now owns only new `tools/gegi_multimode_source_native.py`, reusing the
existing source-native runner/solver for mode/line/order cases. It has not prepared
or run any native case. Its existing Cartesian8 mechanism covers escape; absorption
models remain unchanged rather than being labeled source-native corrected.
That independent adapter is implemented as the next unshipped WIP, SHA256
ff992d9599f61b00c33a570895ecc508c0b249bff8dfc6fd559981cab750ef41.
Its prepare/run/shapes path has not been executed; current source-native stencil/
unconstrained-step limitations remain explicit, not repaired by the adapter.

## Active continuation — 2026-12-06

The owner requested automatic development every20 minutes in this chat and
explicitly said not to stop. Heartbeat a865f2b7-4c7e-4fc6-b446-d0c2e48867d1 is
ACTIVE, targeting chat01a2475a-db07-7cb0-8837-7b3d4c0fe345. It performs actual
next-step work, reuses existing ownership/checkpoints and continues after useful
deliveries; a GitHub sync alone does not pause it. Older paused reminders remain
unchanged. Source-constrained native relinearization and the exact-line mixed
single-photon input capability are implemented below. Quantitative source
inference remains unresolved. The fixed new native-proposal calculation below
is complete; never repeat it or the old tail ladder. Spatial single-photon
mixtures now have a Control entry and saved-result reader. PR86–88 deliver the
complete-population importance integral, explicit cascade identity and separate
external-photon inputs; their completed calculations below must not be rerun.
Current work uses all25 original retained candidates from the same acquisition.
Three sealed results are reused,11 observations/topologies remain unavailable,
and11 candidates completed a new center-initialization then exact-native local fit.
The full216-cell center calibration supplies initial values only; no8712-node
direct-grid expansion is started. Center initialization is now actually complete:
all18 legal matchings/324 deterministic starts retain80 distinct modes across
the11 events,118.764245986s total center-stage time, with0 native calls. The
remaining11 new records are sealed unknown (7 unqualified strip energy,
4 unsupported measured topology). Original26/30/31 keep their exact results.
The first native solve is declared separately at32 steps with unchanged
convergence tolerances and early stops; its worst-case52,320 node-query bound
is not a predicted cost. No new fitted position or source result is established
by the center stage. Evidence: `all-retained-candidates-dec05/` beside M3 inputs.
The single-worker native group ran under execution-plan-v3.json
(SHA2561cb5137918bf15f1cc277ffedbd5e20334bad4b514bc93f9a34f3f518bf1fcb4).
One actual launch blocker was a completed October job retaining a protected
reused PID. Recorded system-boot time proves that original driver ended; only
its reference was retired, with original identity/evidence retained and no lock
removed. No scientific work ran during the two refused launch attempts.
Actual native work then completed IDs3/18 (17 modes),392+308=700 qualified
nodes/0 native unknowns,66.3028475+63.9005302s including worker loading. Both
results are sealed; the group stopped cooperatively before the next candidate.
The measured defect is the old unconstrained Gauss-Newton step rejecting every
backtrack at a parameter boundary: ID3's first six modes stop at their first
step, and its seventh reaches the same obstruction after23 steps. The feasible
bounded-step correction retains numerical/KKT stopping and the original bounds
and tolerances. Its explicit derivative reuses those700 available native nodes
and all80 center initializers. No old26/30/31 or earlier source calculation reran.
The center-only bounded-step implementation is complete. Its one saved-ID3
linear-subproblem calculation found feasible descent for all seven modes;
`bounded-linear-diagnosis.json` retains the exact executed-version qualification
and original matrices (SHA256341bf124483b5b58e6575c44e35f0b43c2414aa48f836cbc356a13b4f222803a).
That is linear numerical evidence. The repaired native execution is complete
under `bounded-repair/execution-plan.json`, SHA256
1424d1a5625fcf5fbe24b8f0812cc21d7b46cfde974d1efccce0b53d0a089218.
Repaired ID3 has now completed all7 modes in225.0181121s with2766 new qualified
nodes and84 distinct old nodes reused exactly (392 old nodes available). One mode numerically
converged, three exhausted32 steps and three stopped without further decrease;
best chi2 is1165.68355762647, but the complete event remains
`unknown_numerically_unresolved`. No per-mode failure is hidden or dropped.
Repaired ID18 also completed all10 modes,3352 new qualified nodes/0 unavailable
in284.4682432s. All11 new events/80 modes are now sealed, with30374 newly executed
native groups,0 unavailable native points and2623.5742687s summed native elapsed
time. Every new event retains `unknown_numerically_unresolved`. The full25 census
is2 old fitted,11 numerically unresolved,7 unqualified strip-energy unknowns,
4 measured-topology unknowns and original30 model-incompatible. Run-state SHA256
5e5d1bdb81e0eabbb124f2a062c08d68d6d9b99b4a61b4009699e9df27f9c9d5.
Do not restart any center/native stage or repeat the original boundary attempt.
PR89 is merged (source2e4a32f916f4fddc5241e298b852ca9474c52d1a,
maind1e190d). Shared Windows/macOS18-model software-only
student-runtime-2e4a32f916f4 is published:2,160,219bytes, SHA256
7c0e5cf173a9994f5497648a6a354f5d48f4f94c74c781b70139c9f4880c3753.
Manifest SHA2565a49a680aa86ec6b17167baa8d7274c0e84b277b28d09d34f68f738e5c3a0d7b;
guide build26ed898d6295892c70a13dbaed60c576f922f7264c1ff305b5a83675bd958622.
The completed native calculation is not a completed source-inference claim.
The generic complete-mode source proposal and existing preparation dispatch are
also implemented. Actual metadata-only admission of the sealed3/18 ledgers
retained all7/10 distinct modes with valid numerical guidance while both original
fits remain `unknown_numerically_unresolved`. Receipt SHA256
640b729c94be0e6f4da64e3728a3a6cee7613106dce0c5be3bc3d518cee8ea15
is `all-retained-candidates-dec05/multimode-admission.json`. No source point,
history, noise draw, native call or source score was generated by that admission.
The next all25 source calculation is separately declared in
`all-retained-source-dec05/declaration.json`, SHA256
42b671e16e3fcc0b1195710f6b3432af674ab0fcd0fb8a366815f3cdedf76d4c.
It keeps the two original predeclared source0/6 hypotheses and original exact
Co-60 isolated-single-photon profile, reuses the four sealed26/31 diagnostics
whole, and retains every unknown original ID. All11 new complete-mode guides
are admitted, producing22 new event/source pairs. Fixed guided16/KN32 per
line/branch, independentA/B and16 future
noise draws per KN history use6160 predeclared distinct streams (base2026122100),
disjoint from the reused diagnostics. The upper bound is2816 guided+5632 KN
histories and90112 conditional-noise draws, not a cost prediction. The existing
Control study `corrected-all25-co60-source` is running in session7272 after its
normalization interface repair. Its first source diagnostic is complete. It uses
study SHA2560f875d3f8c3d1806c63f5e4e0792adab86206065e25bc034c733398806262c90.
Use `run_source_study.py --stop/--resume` at existing stage boundaries if needed;
never restart sealed stages. This is not a full-acquisition or source-distance claim.
The new all25 observation partition is complete:25 full34x81 contexts,300
original-variable pair comparisons,0 shared-ADC pairs and0 recorded isolation
conflicts. Parent/background assignments remain unknown and physical independence
is not established. `all-retained-source-dec05/observation-partition.json`
SHA2563ada42a9299408ddd8937e713bc2396ed3d8d1f4fee37690915e82039681c428.
`derive_event_likelihoods.py` in that directory will apply the existing explicit
isolated-independent model after every declared source diagnostic completes;
no source score is silently relabeled a full selected-group likelihood.
The separate generic weighted-noise selector is implemented and its one new
fixed calculation is complete in `population-selection-importance-dec05/`.
Plan1850ccdf741cf37a12736bfe911d580474b45cfb3467f5bce81de80a8c56ff87
retains the old four complete populations, mean responses, numerator scores and
outer weights; it declares4 new noise draws per population, prior floor0.1,
guide scale1 and seeds202612220001..4. All16 new draws completed:13 selected,
3 rejected,0 unknown;0 new populations/native/transport/numerator scores. The
weighted estimate is not13/16. Old log numerator remains−1513779581.1193979;
new log selection is−1514115063.1245515 and the finite log ratio335482.005153656.
Empirical paired variance is0, which the algorithm correctly leaves with
unavailable formal MCSE; status remains numerically unresolved. No convergence,
source position or probability calibration follows. Result SHA256
907afce372ede897747eef2a47fde4f699655f3c87083758e09b508241249467.
Keep this result and the original16 rejected-noise records; do not rerun or
extend either calculation. Continue the all25 native/source calculation above.
The saved weighted result has actually reopened through the existing artifact
reader, with0 new science (reader-receipt SHA256
613ec35121201035573f616c70b5f77d83ae27535c96860370e6542fbf81f20e).
Its study has now actually registered/reopened as
`corrected-population-weighted-selection`, completed with0 new science after
the source worker released the registry. Control receipt SHA256
76c300d4795d6b4a407704e27189dffd0ee821222006802e0bb2361e34ab6442.
The original study stays unchanged.
PR90 is merged (source985178efbdd5ab4111b8f3ca3ebb89eb1162f404,
maine36ec4f59f6d911211402a71060da1f0cd21b428). The shared Windows/macOS18-model
software-only `student-runtime-985178efbdd5` is published:2,177,048bytes,
SHA256e9729c955643a17f3e568875c9abc27dabe45e479c9e3f20c12c88751ce87547.
Manifest71561ba04916fe36f42cf86eb9ad0e23200c910876cead10a1e0e32d15e72e51;
guide build260533eef3cf72921c51f34ab52ff1cf91d7a95b2b1ecf3dc4be9b1d52fd88dc.
Source session14067 ended at the first candidate3/source0 normalization after
18 completed guided-A/B and KN-A/B preparation/native/full-ADC/score/selection
stages. The actual defect is `target_signature` requiring old fixed-component
`component_masses` for the new complete iid mixture. Failure receipt SHA256
446ccaeb6920628578f62a205cc5c66638b12d42c6fce67123b5bb855db30446
is `all-retained-source-dec05/normalization-failure.json`. The saved-statistics
correction is complete: stability637129da3a81d8f3fccee9c2e3f97b611f9e418888c56bc7266fa7cb1dd2f96f,
normalization70a357b9987cbe54895e77c353d04f2818323805b8a9fb4e71d6a32efb923749.
Session7272 resumed only unfinished work, completed candidate3/source0 diagnostic
and continued to source6. No plans were rewritten and none of the18 completed
stages reran. Old fixed-component calculations and their exact signatures remain
unchanged. Delivery does not stop authorized work.
The first diagnostic SHA256 is
f14df46ac54e01d2ee0dd0c084559b7ba0d61007b1ec4a7d5197aba04d19d6e0;
its128 guided/256 selection histories retain unknown contributions and numerical
MCSE1.0525533502023932. This is completion of the repaired interface, not source
accuracy or a resolved full-group comparison.
PR91 is merged (source6843431f70bd94235d057c98d8f05c38732ff522,
mainae26fce40ffa119ddce068518c78404eed757ae9). Latest shared Windows/macOS
software-only runtime is `student-runtime-6843431f70bd`,18 models,
2,178,518bytes, SHA256
927284446b549a0f01782a6a0fdb99ec57233d5578e1efadda17b833b0082f0b.
The source study continues in session7272; no completed science is repeated.
Separate paired-source covariance/execution modules now implement a fresh
common-random-number study with actual full-PCG64-state execution records,
whole-stratum/batch replicates, saved four-lane covariance and existing
run/stop/resume. Complete-original-ID group aggregation is connected, with
separate full-group/subset scores and explicit cross-event stream accounting.
At this implementation snapshot no paired calculation had launched; the fixed
request has since completed as recorded in the current handoff. No new source
target or old-comparison rerun was introduced.
Its separate first request uses original ID3 (first newly admitted event in the
original order), the same fixed source0/6 and saved multimode guidance. The
pre-execution seed base202612230000 avoids the active study's stream range;
it is not an outcome-driven seed change. The then-active22-pair study was unchanged.
The now-completed request is `paired-source-dec06/request.json`, SHA256
b0ec4befae8c03fe6f24f9fdf6019b081fa7888718303e2aefca210486e2e6a8;
declarationfa0d206d5f00a636ea885d9aedd63c2454da8ce484ea52fb9cfc6734052e1704.
Its fixed280 role/noise roots do not overlap the current6160 streams, old1120
streams or15 population/noise roots. Both4-stratum/7-mode guides reuse the same
sealed M1 and forbid new source-native fits. Do not prepare/register while the
current source worker owns the registry.
The first completed source0 selection's four native unknowns are actual
step-limit/unfinished-collection records (KN-a73/79/100 and KN-b63). Saved
34-channel signal prefixes exist. The separate finite-window adapter is
implemented and its new deterministic saved-data derivation is complete.
Declaration0ad317fc88b691dfe963220666c0d1df42c809b804ae6e5b5d29d70d676ea1b2
is `all25-finite-window-dec06/declaration.json`. KN-a73/100 have genuine
34x81 means: their latest required times972.021164986/980.762060300ns are within
the proven998ns prefix. KN-a79 needs999.987028866ns and remains unavailable;
KN-b63 has two unfinished carriers without individual time support and remains
unavailable. Derived input hashes are2d48c412d5826e6c48837fd7acb0dd6b637e06a95aa591c85570cbe0232ae4c8
(a) and3cb5f9bd8b5cdceb670bb2936f7af1788ef06603f2db51a9994cbe8b88bac92c
(b). No native/noise/score/normalization ran and no original global status was
promoted. Reuse these derivatives; do not repeat them. A separate consumer for
previously unavailable factors is next. Neither delivery establishes source accuracy.
PR92 is merged (source87e13a5236ff9b0ce208c9a36642e39bf1818fbc,
main15e06edf2df449e447703b13d1e7d0554f06b76b). Shared Windows/macOS18-model
software-only `student-runtime-87e13a5236ff` is published:2,205,153bytes,
SHA2562927665a39a7c31f72f4390c1cf5d8e5dd36b96012b187be471b3cc44d10667a.
Guide build6d00f894606ef9ffb2580152ae36ea2f0ee264689bb0270296e4b1adb855611b.
Session7272 has completed both ID3/source diagnostics and continued to ID18.
Keep the source worker active. The separate finite-window consumer is implemented
on `codex/finite-window-factors`: existing prepare/run/assemble/score now admits
saved means without repeating their derivation. Its fixed calculation is complete
in `all25-finite-window-factors-dec06/`, declaration236179c4d87c56508aefaae27ed9adc9386028ad694fe81ee3bcbc6dab26f627,
prepared07f19140cbc3a162a70afa839a143e6fb693cf70722b260e7fe9483d342dec6c.
Original KN-a73/100 each completed16 new conditional-noise draws (all selected,
0 unknown);2 previously unavailable scores are now computed. The128-row
derivatives retain126 exact old rows and1 remaining unknown (79); KN-b63 and
all original aggregates remain unchanged. No native, means, old factors or
normalizations reran. Selection artifactb0df4971a5af671ec0cef3a549d0896f717d48ea2b45392ed7cb29f66bcf4b5c;
score53fd4c180cd3f8b28c16133e5784a1fb3d5c63a578c88cd986b9160e973a8a16.
The separate KN-score log numerator is−274986437.2030189 and selection log mass
−8.540764840409473; these are not a new guided-lane normalization or source result.
All32 selected draws do not establish true selection probability1. Reuse this
completed work; no further count/seed or unknown-specific retry is queued.
PR93 is merged (sourcef570a5a01ec9f275dac07640cf3de1c347797e2e,
mainefc45b37483661093985e93184e0cdf9061dbd2e). Latest shared Windows/macOS18-model
software-only `student-runtime-f570a5a01ec9` is published:2,207,276bytes,
SHA2569a72f93f623065214dee12f3defd180dd7a8238465c598ee3834cea362dc8ab3.
Current branch is `codex/source-followthrough-dec06`.
Session7272 remains the active source worker. Continue
its existing stages, derive the grouped likelihoods once its comparison completes,
then prepare/run the already declared paired request when the registry is idle.
The twenty-minute heartbeat remains active; no next science requires another
routine approval. M3/source distance/coverage are still scientifically unresolved.
Initial daughter inventory and the joint ADC factor are delivered in PR85.
Complete Cs/Co
parent inputs and the shared-clock finite population response are delivered in
PR83/84; their completed20-group Cs native calculation and365-parent response must
be reused. The isolated multi-event, fraction-profile, known-history and finite-
background models below remain available with their original assumptions.

## Finite background-history library — completed calculation, 2026-12-05

The implemented mixture uses sum(pi D I)/sum(pi D S), with declared prior pi
before observed pre codes and common-measure pre evidence D. The saved functional
1:1 zero-external-current/known-history case reuses completed calculations only.
Scaled log pre evidence is−1996.9500796186228 and−10161540.895716209, respectively.
The latter after-pre log weight−10159543.945636591 remains stored although its
linear display underflows; it is not removed or declared physically impossible.
The log known ratio is−16679.318712045664, finite-MC unknown envelope
[−16679.342298541207,−16679.318712045664], paired first-order logMCSE
0.5685604583317395 from24 original batch/stratum/component groups,12 paired
groups and408 distinct streams. Variance is centered per original batch; the
older pooled-A/B finite-sample variance differs without changing the estimator.

Evidence is `background-history-mixture-dec05/` beside the current M3 evidence.
Actual Control composition/save/reopen completed as
corrected-background-history-mixture. Selected26/30/31 remain; only31 is covered,
26/30 are missing and original unknown mass remains. This finite background
library does not resolve the full selected population, stochastic background,
source distance/uncertainty or cascades. No old science stage was rerun.
Next retain complete independent forward source-parent histories and their
native response; zero-deposit parents keep positive prior mass and failed groups
remain unknown. Do not infer that measure from a candidate-only archive.
PR80 is merged (sourcea3a60e7bc7c5dfe5fdbdb3df9d9b750c05eb9cac). Shared
Windows/macOS18-model software-only student-runtime-a3a60e7bc7c5 is published:
1,982,190bytes, SHA256
b4938763330bbfb817efe9d9fa147ab57051e46ad31e4967979d0bb00d1fe501.
Guide build287e7098ead509ef1781cbf7655c475e363ee1035e8b8dc2bc72a02ec6fb9471.

## Complete parent-history model — active, 2026-12-05

The new full-parent input and finite measure are implemented. Actual read-only
export/load reused the independent Co60 pilot raw transport at[40,0,40]mm,
seed261017304, all500 original initial parents:459 zero deposits and41 nonzero
parents/41 drift groups. Zero parents retain original emissions/tracks, and
the identically zero detector-response aggregate has prior mass459/500=0.918.
The41 initially unbound native responses were unknown. No transport, native,
likelihood or noise calculation was launched for that export. Original1021 photon records,
raw nuclear data, diagnostic labels and ground-daughter policy are retained;
this is not the exact-line independent-photon model or angular validation.

Evidence is `parent-history-model-dec05/library/`, with complete parents.jsonl
and library.json SHA256
f96f546cc0dbc84b6e32630e782ffd27d9ffe03a020768cf4dfa3f32a4d606cb.
The model keeps the original source position, detector geometry and1/N measure;
it cannot move these histories or train the library from observation truth.
Whole-parent conditional response and a resumable finite-library numerator/
selection evaluator are implemented, including pre-code evidence for every
parent and a declared fixed parent onset. Explicit original IDs can read their
own complete ADC/clock from the archive without a successful prior M1 fit;
the old full-context reference supplies only native/channels/conditioning-frame
identity. Each result remains separate; no event-independence product is assumed.

The explicitly declared new complete-parent native calculation has finished:
41/41 groups, all1072 original positive Ge rows, complete native responses in
54.63891030000377s and no new field solve. Actual free memory before its single
worker was5,673,091,072bytes. Original500 parents and all existing calculations
are retained. `native/COMPLETE.json` seals those outputs; never rerun this work.
The declared new calculation is also complete for original26/30/31: fixed
onset−120ns,42 finite response atoms (one459-parent zero aggregate plus41
nonzero parents),4 fresh noise draws per atom/ID and explicit seeds in
execution.json. All126 response/score atoms and504 new noise draws completed in
114.251174405s. Each ID has0 sampled fixed-anchor selections,0 unknown noise
draws and0 unknown native prior mass. The conditional ratios and noise MCSEs
remain unavailable; sampled zero does not establish physical zero probability.
No count, seed, source point or onset was changed to seek a pass. These targets
do not resolve the old M1 unknown or establish full-population/continuous source
inference. Reuse COMPLETE.json and all per-atom response/score/noise checkpoints.

Actual Control registration/reopening completed as corrected-complete-parent-model.
It retains selected/covered26/30/31, no missing IDs and all three numerically
unresolved ratios, with distinct per-event results and no joint likelihood.
One actual export defect was repaired: a newly native-bound library must not
retain its predecessor's0-bound/41-unknown header. The original executed
collector source is saved exactly under native/producer-snapshots; its old
plan/COMPLETE remain unchanged. Read-only export authenticates sealed outputs
and retains both collector and export provenance without demanding a rerun.
The native-bound library SHA256 is
1d0f783aadf1e56713885b169796f2e7fe577605a8560b1237f2a059c7c5f7cb.
Next combine explicitly declared complete-parent source components using their
initial-parent priors before pre evidence; retain fixed-onset and finite-library
limitations and never average conditional ratios or infer event independence.
PR81 is merged (sourcee7f7bbf9ebb593e7ee66f5325bae17952c82d65e). Shared
Windows/macOS18-model software-only student-runtime-e7f7bbf9ebb5 is published:
2,018,401bytes, SHA256
d2bd71e656c404779404248df4c418f828a469a55b9cd065999d682d1984bdb5.
Guide build45df0196a244345a7993a232f9d20aebc0477fc32a8a9b92bfbe8857a007da53.
Source-component arithmetic and Control integration are implemented. Actual
Control inventory returned one distinct real library and
unavailable_need_two_distinct_parent_libraries; no mixture run or artificial
second source was made. The separate continuous arrival-onset core is also
implemented. Its predeclared calculation is complete under
`parent-arrival-model-dec05/`:123 parent proposal fits,246 saved onset rows,
246 new scores and984 new noise draws, plus12 exactly reused zero-response
noise draws. No field/native/transport calculation or old target was repeated.
The declared uniform prior is[−1620,980]ns (2600ns),2 onset samples per nonzero
parent,4 new noise draws per sampled onset, uniform proposal floor0.1 and
explicit seeds fixed before fitting. Original29 pre frames and−620/−600ns
residual coordinates remain unchanged. Zero response is time invariant and
reuses its exactly bound original factors/noise. The model conditions on one
parent within this finite interval; it is not a Poisson/activity/pileup model.
All parent priors and D(pre) precede integration; shared onset rows support
paired numerical error. No native/transport or old fixed-onset stage is rerun.
Original26/30/31 have log known ratios approximately−23656400.15538438,
−136283264.699119 and−306103211.201955, with paired first-order logMCSE
1.6154124423215288,1.07869013191853,1.41421356371985. Each has0 numerator
unknown rows; selection retains10/10/9 unknown arrival rows. Zero/one noise
frequencies make the plug-in conditional-noise variance zero here, not proof of
no noise uncertainty; boundary rows and finite-sample scope remain explicit.
These finite-library results do not establish source preference, continuous
source accuracy, physical-event independence or coverage. Counts, seeds and
the interval were not extended. Actual Control registration/reopening completed
as corrected-parent-arrival-model with all26/30/31 covered and unresolved.

PR82 is merged (source906a3096af72707f4e08acb1c995198e0c4b53f7). Shared
Windows/macOS18-model software-only student-runtime-906a3096af72 is published:
2,048,985bytes, SHA256
26e7cf2103ce2ee8effad9b87155617540b5bb077382a3f6a3f3fd5d916a7455.
Guide build646a27d83840971450fbe06ddb58bd4d8b0c5a31c62e8e73d153bf42e79a2808.

The separate anchor-ownership certificate is implemented and exported for all
three saved targets. Each retains83 arrival rows/332 noise decisions;40/39/36
original unknown decisions are proved false for the specified anchor, leaving0
uncertified decisions in these cases. Only right-open groups with a closed left
boundary strictly after the anchor qualify. Left-open, crossing, matching or
insufficiently supported groups remain unknown under the generic algorithm.
Original decisions/results are unchanged. Three new anchor-refined-result.json
artifacts and actual Control registration/reopening are complete as
corrected-parent-arrival-anchor; all26/30/31 remain covered, with0 remaining
selection unknown decisions. Known numerator/selection/ratio/paired MCSE stay
exactly unchanged, and source accuracy/coverage and original M1 status are still
unresolved. No re-scoring/noise/normalization/native rerun is allowed. The quota
interruption has ended on the owner's explicit resume; no reset was used.
Complete-parent input now supports explicitly admitted Co60/Cs137 independent
raw histories. The actual Cs export is cs137-forward-library-dec05/library/:
500 original parents (seed261017303, source[−40,0,40]mm),480 zero with mass0.96,
20 nonzero/20 groups/486 positive Ge rows. Library SHA256 is
f24d46b71bb4347d32d6a1ede31dbea86bd1db0950702dcf4d9bef9aa9add1bd.
The new temporal contract preserves the original unlimited Cs daughter policy,
all ancestry and the8.385450158–1154.315588s group delays. Initial Ba inventory
is a different source measure, and the old short parent-onset prior is not reused.
Its newly declared20-group native response completed20/20 qualified in
47.02137539999967s, with2,880,458,752bytes free before its single existing worker,
unchanged cached fields and all original steps. The native-bound library at
cs137-forward-library-dec05/native/library.json has SHA256
ddb63540aeb7cb4755de66317e5ae5a66cd85c140ded2b9b45204b856f0bb3ec.
Export completed before the local runner's final print used a wrong path;
the derivative was renamed library.json and the print repaired without repeating
export or computation. No old transport/native/score/noise is repeated. The next core implements
shared-clock multi-parent overlap with explicit finite source-history assumptions;
it does not infer an equilibrium inventory or source accuracy from these libraries.

PR83 is merged (source0ff923d1d1547dcbc17d8eac24f97f088bc5decb). Shared
Windows/macOS18-model student-runtime-0ff923d1d154 is published,2,064,252bytes,
SHA2562319d26d61ecd98b4283d8a88a4edc00d24bf907aca9d14227df80263e6d3260.
Guide build7686fe0178c821052be9f82d21b580d55e78c3e399f3e845d317be57b08607ce.

## Shared-clock complete-parent population — 2026-12-05

The new population core explicitly draws independent Poisson parent-origin
counts per source, uniform finite origin times and complete1/N library histories,
including every sampled zero. It imposes no count ceiling or tail truncation.
Saved parent IDs, PCG64 states, original source geometry and all daughter delays
remain bound. All parent means enter one shared response before residual state,
noise/ADC and selection; any missing required native response leaves the whole
population unknown. This finite startup law is distinct from equilibrium nuclear
inventory, and prior single-parent score/normalization cannot be reused.

The declared actual call in parent-population-dec05 used existing Cs/Co native
libraries and rates185000/37000Bq, seed202612080001, with a finite parent-origin
interval from the earliest original26/30/31 frame minus1000ns through the last
frame plus20ns. One draw retained365 parents:309Cs(293zero/16nonzero) and
56Co(51zero/5nonzero). All365 identities remain in roster.json. A shared34x243
response spanning all three original sample clocks completed in3.8283479s,
with0 new transport/native/noise/likelihood calls. Seconds-delayed Cs groups were
not moved into this short observation interval. This is a response calculation,
not a source likelihood, production acquisition or physical-event product.
Next reuse the existing initial Ba137m inventory implementation and an explicitly
independent daughter-family input to support the missing pre-existing nuclear
population; retain the difference between new Cs parents and initial daughters.
PR84 is merged (source547294a24c798bda02468ef87edc413b591cf422). Shared
Windows/macOS18-model student-runtime-547294a24c79 is published,2,072,538bytes,
SHA25644c899eaaa6bd9e3c6223108d2ef1d137ebb86f3747cb54664c42e061552d356.
Guide buildd4414067805889e1523a727ce20afa846b37fa29d5f78a1271fc8a929b52f8b4.
The independent saved forward prefix has now supplied a concrete daughter input:
all230 initial Ba137m roots (225zero/5nonzero) in its predeclared500-root block,
distinct from corrected-m3-5000 observations. Preserve the whole block provenance,
scheduled absolute decay clocks and initial-daughter identities; no observed-fit
or deposited-energy selection defines this family. The daughter exporter and
measure admission have now actually completed. The230-family input has97 Ge rows
in5 groups, source-family IDs44/50/124/201/224 corresponding to original drivers
96/117/294/450/492. Independent forward library
initial-ba137m-library-dec05/library/library.json has SHA256
8d5dcfb602e336146a13aa15763237d7ed541b6174fb94429565bd3ca7ecd11e;
its embedded original inventory contract has SHA256
e70540237d7e1369ad337621dfbe3a9fd359e67bcd7a94b8264c46ef690355ba.
The original500-root block composition (229newCs/41newCo/230initialBa) and
all zero families remain. The explicit response view uses decay-relative time;
original scheduled absolute time/null-parent/prehistory are retained separately.
The five newly declared current-identity native groups completed5/5 qualified,
0unknown in42.3843693s with no field solve. The native-bound daughter library at
initial-ba137m-library-dec05/native/library.json has SHA256
d4830e36b543a59f8d9fc69f40aa581f86e384c42e74ae4b9fe8850e7b2c0905.
The shared inventory adapter and explicit quiet-state joint ADC/fixed-anchor
intersection are implemented. Inventory deaths use the existing pinned Poisson-
stock/exponential-death law, not a second lifetime draw. All initial daughter
and new-parent identities remain separate. The new joint factor deduplicates
original ADC samples, counts raw pre bins once and draws shared noise before
taking the intersection of original anchors; archived baseline is an explicit
fixed finite-context selector covariate. This is a new quiet-state target, not
the old flat-tail conditional target or whole-acquisition selector.
The new inventory/parent response is complete under the predeclared
0–10403160ns interval,185000/37000Bq and seed202612090001. It retains4052
families:1824Cs(1750zero/74nonzero),364Co(331zero/33nonzero) and1864initialBa
(1823zero/41nonzero), with0unknown responses. All original26/30/31 windows remain
in the34x243 union. Response time19.6758657s,total22.403265s. The completed
response/mean SHAs are a99797ac8cee550bbf60ba3265c187d83c4bd679bff2e707c0729940aa468019
and c10ccb7f2f0b4660976f9015247c4f3c8c33edaa17cb52fc2d8c7cfd3ad5811a.
The first loader failure is retained: acquisition_live_samples is each original
window's received-prefix watermark, not one common final length. Per-window
covariates were retained; no roster existed before repair, and none was redrawn.

The predeclared one joint score and4 new noise draws (seed202612100001) also
completed in2.721128029s. Given-population log ADC probability is
−2521619625.000161; all4 shared draws are rejected,0unknown. This is not a true
zero selection probability or a source-likelihood integral. Exact original
decisions, seeds/states and factor bindings remain under
inventory-population-dec05/joint-adc/. The factor binds the complete response by
hash instead of copying thousands of full family records into every output.
No old scientific stage was repeated. A generic full-support population
importance proposal now retains the original physical target and exact
population-density correction, reusing all123 old Co onset proposals.
The15 new Ba fits completed in57.389468496s with422 saved-native
objective queries and100,802,560bytes peak WSL RSS. No new native/noise/exact
score/draw occurred. The138-kernel index at
population-importance-dec05/onset-kernels/kernels.json has SHA256
76a4a7fdd5093a3fd48a94e2821484746a661a0bb14330efd8493c5ec9e38bf7.
All old kernel bytes and source priors remain unchanged. Each model's
fit.best_chi2 is the saved all34 two-pole-projected residual over sigma_V,
not an exact-bin likelihood or source probability.

Before any new importance sample, the actual proposal is an explicit
prior-floor Palm mixture: with epsilon0.1 draw the original full population;
otherwise add exactly one normalized full-family guide per original anchor to
a fresh independent prior population. Pairwise-disjoint marked-space supports
permit the exact unlabelled density ratio; this is not the Poisson-intensity
compensator formula. The original physical target, all zero families and complete
priors remain. Old4052-family data are retained, never reinterpreted as a fresh
proposal baseline. The frozen proposal is population-importance-dec05/
palm-proposal.json, SHA256
dd53cbab4fb80f8c423539cacf310d1a9a1971b53090b6549301f781219cf024.
Each original26/30/31 retains all46 nonzero guide marks with normalized mass
0.1/46+0.9*softmax(-best_chi2/2); this changes only q, not the physical prior.
The single declared calculation is complete:4 fresh independent populations,
4 exact joint scores and16 shared-noise draws in458.042698537s. No new transport
or native response was run. Family counts are4114/4101/4009/4039; all responses
are available and all16 joint selections are false, with0unknown. Ordinary IS
log numerator is-1513779581.1193979; the sampled selection estimate is zero,
so the conditional ratio and paired log MCSE remain unavailable. This does not
establish a physically zero selection probability. Execution declaration SHA256
0d3b2c7dbe665dc805728071e047bd2245b81a3d4e0d6c39c6819d04f516d036;
integral-result.json SHA256
30e43cd61f331de73ef865694d016d29c2632b47f20f8d30aec52c28a9809bdd.
All stage checkpoints, original26/30/31, priors, seeds and completed old data
remain. Actual Control registration/reopening completed as
corrected-population-importance, with stages=[] and no missing original IDs;
execution-completed and scientific-numerically-unresolved remain separate.
The general shared Windows/macOS prepare/run/stop/resume/status CLI is
implemented; its own science execution is untested, distinct from this completed
fixed local case. Do not rerun or extend this calculation. The finite complete-
parent response bank and global background proposal still do not establish a
usable quantitative source result. Continue concrete model capability work,
beginning with explicit cascade angular-physics identity; no N/seed ladder or
source-accuracy claim follows.
PR85 is merged (sourcebbfc40751c1a7c025943d77b44890291b76cdda1). Shared
Windows/macOS18-model student-runtime-bbfc40751c1a is published,2,096,005bytes,
SHA2561c7faa6378413d9694c05c1d26dd09bea85a5aec336feb115c45ae71f9d96b0a.
Guide build71859067abab614678b43a3631f481027ca294eb8dfd5699decb999249cd82b4.
PR86 is merged (source2a28cc13bb08627ac1ce5177328ecd05a3bc66c5), including
the ordinary Palm integral, saved Control result and general execution CLI.
Shared Windows/macOS18-model student-runtime-2a28cc13bb08 is published:
2,128,995bytes, SHA256
2646f6affef4eaf94013e4b8461ceb640bd1051e2c0c51ad372ffd533343e6b9.
Guide build252a4bba72b2e2186c4ca29a5b8fc263931aaf615e513e4edcb5c87d70cb7453.
Active next work retains explicit cascade physics in input/model identities and
adds a separate complete emitted-photon family for user-declared external
background. Emission rate is photons/s, not radioactive activity in Bq; no
background intensity/source point or new simulation has been selected.
Cascade identity is implemented in new parent/daughter exports and population
admission. One read-only extraction of the old Co/Cs/Ba libraries is saved under
.local/cascade-physics-identity-v1/: all three have known remage1.1.0/G411.3.2
gamma correlation enabled and maximum2J10. Remage overrides the lower-level G4
disabled default. Only the evidenced Linux package builds are admitted; other
builds remain explicitly unsupported. Original library/roster/geometry bytes
and completed calculations are unchanged. These settings are not angular-
distribution validation. No scientific calculation was repeated.
The existing complete Cs/Co plus initial-Ba declaration also admitted through
the new combined-model path; population-admission.json retains that result with
zero new population draws, native calls, noise draws or scores.
PR87 is merged (sourcefe9579f6af0216e419940c8c7e7dcc66dec8752b).
Shared Windows/macOS18-model student-runtime-fe9579f6af02 is published:
2,134,311bytes, SHA256
d392fabfaceff0c42813c23c84dba7ab4a4c18e6d57e19f8bf57eb22c756b90c.
Guide build418c63fa1e332832aaeffffe41bbb58d52ca1057c7269ca3a12124873e6100d6.

The complete external-photon input and typed population-rate path are implemented.
Actual read-only export/admission reused both independent gamma pilot500 runs:
left474zero/26nonzero and right472zero/28nonzero, preserving all1000 emitted
photons and original662.0keV, source points and seeds. Evidence is
photon-background-inputs-dec05/; input library SHAs are
77641d34f4a136f3bd428ab3ff683e8e7f7199d17f40fa5738a62060b48acf66 and
2902cc801e6afceefee336a0e0c5c1b9542371a85e7416eca14c2db3148baecd.
No photon background rate is selected and the old M3 target is unchanged.
Existing54 native groups use the oldb249 response implementation, not current
612d, so they are retained but cannot supply the current response. A separate
new54-group/984-step correction is declared in native-declaration.json
(SHA2569c8d7fcdc503ee849558e8bf93957d13290cc21b2267a78bf03271a350aa2a9d).
It uses the existingf752 field cache without a solve, one worker at a time,
with4,960,858,112bytes host free memory and no other science workers before
start. Both collections and native-bound exports are complete:26/26 qualified
in47.70522940000228s and28/28 qualified in46.76934079999046s,0new unknown and
no field solve. Their native/library.json SHAs are
5d755c45633e99ebe30f2a1989410f3f8c80e69d9aa376f191afc22082cd7fdd and
9144bd600bac69570629e5a47232a6fd05378b345414c7c188202d2b5f4776f9.
All old native results and original1000/946zero counts remain. Reuse these
completed54 groups; never rerun them. No background-rate population, transport,
noise, score or source-estimation run was launched for these new inputs.
PR88 is merged (sourceaeabe2d4a04985f72f260179f09d8e45cafe5504).
Shared Windows/macOS18-model student-runtime-aeabe2d4a049 is published:
2,141,587bytes, SHA256
95180647dc96e362cc94c53ffd67679f7faeffe36c199ef49134c770b481ae41.
Guide build44a1a71152828903261cc0f04f8fb244728575d1f26d99706003a447fb3d8cfd.
The next mainline action uses all25 already-retained original candidates in
corrected-m3-5000-dec03 through the existing group reconstruction. Select only
the saved candidate decision/ID order, never truth/source labels. Reuse sealed
26/30/31 results including30unknown; prepare only missing work, retain every
unsupported case, and do not launch saved source-comparison/control plans.

## Exact-line mixed single-photon inputs — 2026-12-05

Implemented a common-source independent-photon model with exact661.657,
1173.228 and1332.492keV lines. Users select installed Cs/Co profiles and explicitly
enter positive relative emitted-photon weights in Control. Composition copies
original per-line empirical groups, atom IDs, denominators and seed/producers;
it requires common native physics, angular grid and coefficient identities.
Raw weights/total and normalized line masses remain bound. Creating/selecting
the profile starts no calculation. Independent software/calibration/physical
input distribution is retained, including portable mixed-profile export/import.

The declared functional composition used1:1:1 photon weights, not inferred
activities. Actual existing-loader use accepted all three exact lines and the
shared coefficient support44.98947062660872–1332.4980931528798keV.
Evidence is `.local/gegi-reconstruction-v1/m3-candidates-dec03/mixed-photon-input-dec05/`.
Profile SHA2566e66fc835f9074e82317ca2249b58d6ea6e41f0df4c39d8ae23d5ebfc2a0f746;
kernel SHA256f049dff5083326e0667ed79f061ec2c7d03aab84149c9457ca147f74edb4ff17.
The separate physical-input artifact was built and installed as
photon-mixture-2e3f28b3fa336e3c8061 (376262bytes); this explicit functional
profile does not choose the owner's source weights or source positions.
No new physical/native samples, coefficient queries, noise or normalization
cases were calculated. Different isotope positions, full decay/cascade,
overlap, background and passive-scattered incidence remain unsupported.

PR75 is merged (sourcef58e21bacfcb7cf00e99edde4e340a792e6b45ff).
Shared Windows/macOS18-model software-only `student-runtime-f58e21bacfcb`
is published:1,908,462bytes, SHA256
ffb0a480f8c5e880772570354a0881bb2ffe3ca190514f57cc3eb5fb63e4f350.
Guide build48caa572ffba4b09e8bf025bd1a24cae26dcbb58121ee869a877351769b1b004.

## Completed fixed new-proposal integral — 2026-12-05

`source-comparison/native-proposal-integral-dec05/` declares four new31 batches
at the original two sources, A/B seeds andN16 per line/branch:256 histories,
241 native-requestable,15 physical zeros and0 physical unknowns. Original26
numerators and every old KN selection/noise result are bound for reuse;30
remains unknown. Original inputs/seeds are not changed to improve a result.
The new algorithm deliberately shares random numbers with its old counterpart;
old/new estimates must not be presented as independent replications.

Exact injection-group comparisons found143 unchanged requests (128 absorption,
15 escape) and98 changed requests. Exact native/conditional ADC reuse is
implemented and merged inPR76: preserve old response/likelihood bytes and
unknowns, recompute contributions using each current proposal weight. Actual
seeding retained all143 old qualified responses; the98 changed requests then
completed with no native unknown. All241 qualified and15 physical-zero rows
remain. New native batches took47.4885,45.4104,45.3615,48.4476s sequentially.
The full-context preparation accepted all four saved ADC targets for reuse.
Scoring and the new comparison are complete:143 exact ADC responses reused,
98 evaluated anew,0 new unknown. AllA/B checks now pass within2MCSE; contrast
MCSE improved1.5192298649993947→1.0269942023870775 but still exceeds the
unchanged1 threshold. The result remains `numerically_unresolved`, with26/31
modeled and30 unknown. Do not extendN/change seeds or rerun this calculation.
`COMPLETE.json` and `comparison.json` (SHA256
0369b9bafb6d2ffde15f7fad1f6b275b26c64046911b7d8f9588031817c6d13c)
retain the new result with all old26/selection/noise bindings.

An actual finish failure identified only two target-field differences: the
full-context execution wrapper hash had changed for reuse/receipts/CLI. Its
physical sampling, observed codes/clock and likelihood law were unchanged.
`physical_target_signature` now separates that wrapper provenance from physical
target equality; every actual physical/ADC operator and complete raw target
remain bound. The resumed derived summary reused all finished scientific stages.

PR76 sourcebb51aad02cc7b8a3ac10589847acb638a2069bf0 is published as the shared
18-model software-only runtime `student-runtime-bb51aad02cc7`:1,916,385bytes,
SHA25649af828f3a774441910a338167ecb244a1932ad5b1c49b00ed222d196d8984a8.

## Spatial single-photon mixture — 2026-12-05, current implementation

Implemented saved per-original-ID mixtures as sum(w I)/sum(w S), combining
numerators and selection masses before conditioning. Explicit positive emitted-
photon weights and component-specific source locations/line kernels are retained;
complete common geometry/native/ADC/clock/selection identities must match.
Exactly reused numerical estimators combine their coefficients before variance;
partial stream overlap without saved covariance leaves numerical error unavailable.
No product across physical events, source posterior or calibrated interval follows.

The explicit functional1:1 spatial mixture is saved in
`.local/gegi-reconstruction-v1/m3-candidates-dec03/spatial-photon-mixture-dec05/`.
It reused old26 and the new31 diagnostics at source0/6. Per-ID known-part log
values are−3797.360669375619 (26) and−5638.43921522992 (31); first-order log
MCSEs are0.39316539830982833 and0.3753918239080817. Their original selection
unknown upper terms remain;30 has missing component evidence and stays unknown.
No old physical/native/score/normalization stage was rerun. The existing Control
study now accepts explicit positive weights for each declared source point,
saves a separate mixture analysis and opens its bound per-ID results. The source
study and full selected group remain unchanged. The actually executed arithmetic
source is retained under producer-snapshots with its exact recorded hash.
The completed native-proposal study and its declared1:1 mixture were actually
registered through Control as corrected-native-source-result and
corrected-spatial-photon-mixture. The existing results path returned bound,
modeled26/31 and unknown30; control-receipt.json retains this outcome. A real
metadata-registration failure came from an old completed job's Windows process
identity being unavailable. Pure saved registration/mixture no longer requires
the unrelated scientific execution-idle gate; run/start exclusion is unchanged.
Full cascades, overlap, background and calibrated source position/distance/coverage
remain unresolved.

PR77 is merged (sourcecc2e6b772a1119d85d10bfc8e4e38c2a9f56117d). The shared
Windows/macOS18-model software-only runtime student-runtime-cc2e6b772a11 is
published:1,927,530bytes, SHA256
8fd736fa5478817af13edc68578a5af684bac852d6f38416900ee5d93f26f14b.
Guide build17069c1d0e62107a31a87c208fbdf84a8233121782b362a11008dee70c277744.

## Multi-event conditional model — active implementation, 2026-12-05

The new observation partition read the original26/30/31 archive and retained
their full34×81 windows. Absolute sample intervals are[444101,444182),
[512849,512930) and[520077,520158); all three pairwise shared-sample counts
are0 and no recorded readout pileup flag was present. Evidence is
`.local/gegi-reconstruction-v1/m3-candidates-dec03/independent-event-model-dec05/observation-partition.json`.
This excludes duplicate ADC variables only; physical-parent independence,
background absence and cessation of prehistory current are not established.
The implemented model explicitly declares independent isolated photons and
factorized conditional initial states. Its actual saved arithmetic retained
full26/30/31 as unavailable_missing_event_factors because30 has no factor;
the explicitly modeled26/31 subset has log known part−9435.799884605538,
finite-MC unknown envelope[−9435.968256493607,−9435.799884605538] and first-order
logMCSE0.5435973251269381 from8 estimator groups/1120 distinct direct streams.
These are conditional-model quantities, not a full-population likelihood,
source posterior or coverage. The result is saved alongside the declaration
and observation partition. No numerical/native/scoring stage was rerun.

Control registration/reopening completed through the actual backend operation,
saved as corrected-independent-photon-model with a bound result and the same
full-group unavailable status. control-receipt.json retains the outcome.
PR78 is merged (sourceef07ffe2a9ae946ea20fb4d6735dfb79ec312642). Shared18-model
Windows/macOS software-only student-runtime-ef07ffe2a9ae is published:
1,941,028bytes, SHA256
0d2122f7d345429dfd02614fe136fe094119811ebc3b569eaf9ac90956afea2a.
Guide build2793ed6dd3b0137fe7177a251aafab1a9b1b13cdf477606272081bcf17f34045.
The next concrete physics capability is an explicitly bound known native-history
current on the same absolute clock. Its full prediction, pre-code conditioning
denominator and conditional draws must all include that known contribution;
remaining homogeneous pole states represent residual unknown initial state.
New background targets must not reuse old selection/noise results. Existing
scientific outputs remain unchanged; the completed new target is recorded below.

## Photon fraction and known-history response — active, 2026-12-05

The two-source fraction core is implemented, with exact0/1 endpoints and a
declared finite grid, fixed original-ID subset, shared-estimator covariance and
correlated grid contrasts. Actual saved arithmetic at f=[0,.25,.5,.75,1] for
the original component order0/6 remains full-group unavailable because30 is
missing. Modeled26/31 log known values are−9434.545582617688,
−9435.23605980123,−9435.799884605538,−9436.557470157652 and−20476.2518603035.
The middle point equals the original equal-weight result. The finite-grid known
maximum is atf0 with unknown terms retained; this is not a continuous maximum,
preferred true source, posterior, confidence interval or full-group inference.
Evidence is `photon-fraction-profile-dec05/` beside the other current M3 evidence.
Control integration and actual registration/reopening are complete as
corrected-photon-fraction-profile; control-receipt.json retains bound full IDs,
full_profile_unavailable and original30 unknown.

The separate known-history conditional-response kernel is implemented without
changing old producer bytes. A new declaration under `known-history-model-dec05/`
fixes native ordinal0 of the first declared source at trigger−120ns, without
gain, truth selection or waveform cutoff. Actual loading reused the sealed
native response; all34×81 known means were available, ranging
−0.002493727864514273 to0.10583963836425579V. A paired consumer is implemented
for new numerator/selection evaluation under the same background
contract. The declaration retains64 original guided and128 original KN histories,
with4 new noise draws per selection history and fixed seed_base202612050000.
No native or physical-history generation is needed. This is a fixed known input
model, not inferred actual background, background-only event rate or full
stochastic background/cascade support. The new numerator/noise calculation is
complete. Numerator64 retained58 evaluated responses and6 physical zeros.
Selection128 retained104 evaluated histories,23 physical zeros and1 original
native unknown. The416 new conditional noise draws produced no selected
fixed-anchor trial, so the known selection estimate is zero and the ratio/MCSE
remain unavailable; this is not a physical zero selection probability. The
numerator log known estimate is−480595541.0746667. No seeds/counts were extended,
no native stage ran and no old score/noise/normalization result was reused.
COMPLETE.json binds all completed outputs. The terminal local runner print
requested a nonexistent top-level status only after result.json was saved;
run.log retains that failure. Only the print was corrected, without rerunning
any scientific stage.
The new fixed-history result was actually registered/reopened through Control
as corrected-known-history-model. Its bound summary retains selected26/30/31,
covered31, missing26/30 and unavailable_conditional_ratio. It is one explicit
conditional case, not a full selected-population background reconstruction.
The finite declared background-history mixture is now completed above, including
pre-code evidence in its weights rather than mixing component ratios directly.
PR79 is merged (source726b4031185f90d6f056c914665f66a8f217d35c). The shared
Windows/macOS18-model software-only runtime student-runtime-726b4031185f is
published:1,968,498bytes, SHA256
584bdab2a6b53d94e45fae994411a54167859901e05f7ddeba1c96424db9ea32.
Guide build09c60a825346bb871a1d8d6f26939f705f2094d880aecd2272f1e8f5fe9b4a24.

## M3 source-constrained native response — 2026-12-05

Implemented exact empirical-atom constrained native refinement on the original
full34-channel ADC window, both photon orders and first-site onset with L/c.
The existing response worker/field cache, two-pole residual projection and
full9 metric supply a normalized continuous proposal. All original atom IDs,
reference masses, both orders, original full-support floors and original q_atom
guidance remain. Native points/failures and accepted-point checkpoints persist;
new Control preparations use the same source-study job with three added stages.
Native waveform refinement steps defaults to3; stopped states remain explicit.

New declared evidence is `source-comparison/native-proposal-dec05/` under the
existing `.local/gegi-reconstruction-v1/m3-candidates-dec03/` root. Candidate31,
two original declared sources, both Co lines and both orders yielded8 cases.
The two runs took65.4767s and63.7423s, adding196 and198 native nodes with no
unknown responses or new field solve. Exact old-node matches were0; cached
fields were reused and within-run repeated nodes were cached. All8 cases
reduced their native Gaussian residual but stopped at the declared3-step limit.
1173.228keV/order01 chi2 changed197201.7898→28247.3294 at source0 and
59398.4520→6285.3127 at source6. These are local residuals, not source evidence
or calibrated likelihoods. Both saved shapes retain all original atoms and
two orders. No old native/noise/score/normalization or512-history comparison
was rerun; selected26/30/31 and original30 unknown are unchanged.

The pure callback calculation exercised the exact constraint/chain derivative:
2 accepted updates, chi2 2428.7796→1.8877e-14 and finite-difference derivative
relative error2.1513e-10. This is implementation evidence only. Native optimizer
convergence, stable multi-event quantitative inference, source distance and
coverage remain unresolved; do not increase a tail/seed ladder to claim success.

PR74 is merged (source8d626daf8a73042ee5ef80a836bd2845ab66fe3b).
Both saved mixtures were actually loaded by the production consumer:4 models,
8,784 original atom components, original floor0.1 and both orders retained.
The Windows/macOS18-model software-only release `student-runtime-8d626daf8a73`
is published:1,898,479 bytes, SHA256
b9eb9e7cf110435db487b766ea77b1da0fe5cd3ca71dd7559da80ff19d380e65.
Guide build33de523820d658a960792117022386ee241f911b54eeb6b49eac998d45c52b32.
No routine suites, browser, package recheck or live publication checks ran.

## M3 nonlinear energy proposal — 2026-12-05

The owner resumed core scientific development in this chat after the supported
M1/M2 and M3–M6 operating framework was connected. Main was fast-forwarded to
PR71/fb55f98 before work; PLANAR3 and all original scientific outputs remain.
No prior science process was running. The old GeGI reminder is deleted and the
PLANAR3 reminder remains paused; no reminder was created.

Read-only diagnosis of the completed flight-result retained all512 histories,
455 positive saved ADC terms and selected26/30/31, including30 unknown.
Candidate31's source-constrained dominant points move0.21–0.34mm from the free
fit; the same-atom affine energy error is0.37–0.79keV versus a~0.032keV local
energy scale. For31/source0, saved ADC B16-minus-A20 log change236.892269,
saved-native Gaussian233.438179 and local quadratic171.006564 identify material
local approximation error. Candidate26 stays near its original center.
This does not prove the complete physical model supports or excludes either source.
Evidence and the new deterministic shapes are retained in
`.local/gegi-reconstruction-v1/m3-candidates-dec03/source-comparison/model-proposal-dec05/`.

Implemented a generic exact empirical-atom energy constraint with analytic
position derivatives, residual-checked nonlinear recentering and a tangent
numerical proposal metric. Every original atom, both orders and the full-support
floor remain; physical target and conditional ADC likelihood are unchanged.
New Control preparations declare the configurable refinement steps. Saved
configurations retain their old method. Stopped numerical refinements remain
explicit and are not discarded. The old local affine route is still readable.
The initial eight fixed candidate/source/line models retained22,500 original
atom components, taking33.6398s. Their17,531 converged,4,674 step-limit and295
no-progress outcomes are preserved in `NONLINEAR_COMPLETE.json`. Unconverged
components carried45–90% of numerical mixture mass, prompting a concrete solver
repair: use the exact energy Hessian when positive definite, otherwise retain
the residual-checked Gauss–Newton direction. Keep the same12-step setting and
tangent proposal covariance. The saved31/source0/1173.228-keV dominant atom
now converges in5 steps, versus the original12-step stop; its whitened gradient
is6.18e-8. This is numerical-mode convergence, not ADC or source accuracy.
The same eight models were then constructed with the curvature correction in
52.4100s:20,366 converged,2,063 step-limit and71 no-progress components.
Two models have zero remaining unconverged numerical mixture mass; the other
six retain0.45 each. This is proposal mass, not physical posterior probability.
Finite-step cost increased versus the old affine center for1 atom and versus
the previous nonlinear method for781; these outcomes were not discarded.
The final `curvature/COMPLETE.json` preserves both comparisons and all states.
No new histories were drawn.
Native waveform nonlinearity remains unresolved; this is not a new source
precision, distance, probability or coverage result. No old campaign, score,
normalization, noise or native response was rerun and no old weights changed.

Shared Windows/macOS software `student-runtime-5c8d16f4671d` is published from
source5c8d16f4671dc7337a539e4789d748b389b5ec16:1,875,565 bytes, SHA256
f366db45a3863d49c498aab74ceefc3c34d2f575dbe12d8bed5d7231275c13b3.
The18-model software-only package keeps physical inputs/calibration separate.
Guide build1ce6443e4bd6b77a95650a03493d52fc67bde14e4d21b40386fa30c720fc5c8a.
No routine test suite, browser acceptance, package recheck or live check ran.

## Owner-requested interface corrections — 2026-12-04

The owner explicitly requested browsing the public site and repairing concrete
navigation, layout and reading-order defects. This one-time task supersedes the
prior no-browser scope for these corrections; it does not create routine gates.
The public PLANAR3 delivery is already merged in PR70 (main4f549190) and Pages
deployment47472141643 succeeded; the software release below is published.

Implemented corrections from browser findings: obsolete17/10 model/compatibility counts,
PLANAR3 missing from the Planar detector filter, Windows-only setup links,
the guide's download buried after package tables, broken words/numbers in the
download/LBNL/GeGI tables, missing in-page study navigation, raw internal status
labels and unitless PLANAR3 settings. Saved weighting-potential slices3/4 use
different native z planes by contact; derived publication figures now identify
each panel's actual plane. Original fields, signals, physics inputs and failed
responses remain unchanged. Existing four-page detector structure is retained.
Publication now preserves valid saved display records when only their current
presentation templates change, and binds plot metadata after text normalization.
Generated snapshot e3acd217b2cf has 131 HTML pages and 3,916 local links checked
by the existing builder. PR71 is merged; its historical browser task does not
create a new acceptance gate. No simulation rerun is needed.

## PLANAR3 completed calculations and final delivery — 2026-12-04

The owner requested a new three-strip detector, native SSD figures/animations,
and separate Am-241 / Cs-137 campaigns of 1,000,000 initial parent decays each
in the existing nominal LBNL cryostat, one source per run. Both campaigns are
complete; no physics worker remains. The student software is published and the
final website is generated for direct main delivery under the owner's instruction.
Keep the existing detector library and four-page structure. Student releases
contain software/models only; raw data, field caches and supplied photos stay local.
No extra review/test/browser/live-site gates, new environments, resets or new
physics campaigns are authorized or needed for this publication.

| Source | Initial parents | Zero deposit | Nonzero groups | Accepted | Native failed | Readout rejected |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Am-241 | 1000000 | 990423 | 9577 | 934 | 2128 | 6515 |
| Cs-137 | 1000000 | 992992 | 7008 | 1176 | 1333 | 4499 |

Both parents sealed100 batches and ended `completed_with_native_failures`.
Am finished2026-12-04T22:58:59Z; Cs finished22:54:49Z. Native failures remain
unknown responses, not successful readout or fabricated zero charge. All original
IDs, denominator counts, seeds, raw transport and native/readout outputs remain.
Results are simulation predictions with nominal electronics, not experimental
validation or a claim that all modeled deposits have resolved charge collection.

Local result entry: `.local/planar-three-strip-v1/index.html`.
Native fields/figures/animations: `ssd-adl/index.html` under that study root.
Center-only versus four-channel comparison: `readout-comparison/comparison.json`.
Final counts/spectra: `publication-media/campaigns/summary.json`.
Full originals: `.local/runs/planar3-am241-adl-1m/` and
`.local/runs/planar3-cs137-adl-1m/`; seeds2026120401 and2026120402.
The local `study.json` is the compact study authority; private references remain
under `inputs/`. Do not rerun these campaigns when resuming another chat.

PLANAR3 top mesa14.3×16.4mm, total height8.1mm; full peripheral groove floor
z=2mm and wing topz=2.5mm. Independent groove0.5mm and wing2mm widths lie
outside the mesa. Three1×9mm strips,1.5mm interstrip gaps,1mm guard and1mm outer
margin. Bottom Li+1300V; all top electrodes0V; nominal77K p-type bulk.
Uniform net acceptors2.9649062263300537e10cm^-3 are estimated from the owner's
1100V full depletion using the planar8.1mm approximation. Li anneal280C/30min
feeds native diffusion; it is not a measured dead-layer thickness. Model SHA:
34361bea8e81cd217405259a0e25022abd0fa2b9d658b3ba2d2ced4130243cf0.
Native ADL2016 drift, Omar1987 reference77K and nominal crystal axes are used;
Li-region mobility/trapping and a-Ge surface effects remain unvalidated.

The initial unsuitable linear bulk mobility study is retained in `ssd/`,
`drift-model-diagnosis.json`, `inputs/PLANAR3-initial-linear-mobility.yaml`, and
`.local/runs/planar3-am241-1m/` (10,000 transport/ledger primaries, no native groups).
It is excluded from both corrected million-parent denominators.
Seven corrected isolated probes have interpretable endpoints; the wing probe
has an unwritten33rd native hole row after floating-boundary failure. Preserve
its original values; show only32 written points and signals through58ns as an
incomplete prefix. `publication-media/wing-prefix.*` records this. Neighbor
return-to-zero transients are not evidence of finite final charge sharing.

The owner requested concurrency and reduced foreground credit usage. Two
independent local executors reused a persistent Julia process per parent and
one runtime snapshot per transport stage, retaining producer hashes and parcel
seeds. Warm native startup overhead fell from~27–30s to~3s/block. Helpers and
actual invocation provenance stay local; no extra student execution framework.
Am batch13 had one actual Windows progress-file EACCES interruption after5
groups. Its failed response/request/logs remain in the study's
`failures/am241-b0000000013-progress-io/`. Reuse of its sealed radiation/ledger
plus a direct ReplaceFileW progress-publication fix completed the same response;
prior completed batches were untouched. The fix is now integrated into the
shared runtime source and the published student package.

Publication source: `tools/planar_three_strip_publication.py`. Final summary
and18-model scenario display records have been generated; the existing
`tools/build_site.py --planar-three-strip .local/planar-three-strip-v1` performs
site assembly. The original source PR69/439b2e4 is already on main. The final
publication records completed outputs and runtime repair. The generated site
build is deceeebad530c384982d7658fc479ff7c405b6a66a574dcb1e808dce36d5afae;
PLANAR3 uses the existing `detectors/PLANAR3/` index, geometry, gallery and
technical pages. No separate publication/browser/live-site gate was added.
Student release `student-runtime-3744cb70388c` is published from source
3744cb70388ca34f72aedfae226b4ee791299492. The1,870,500-byte software-only ZIP
contains18 models; SHA256349ba63822bd718ea32839966164de1ad2a7666d0fc5d041d8ccfc86ccd0fbd7.
The package builder now follows the producer's historical-exporter versus
current-catalog split while retaining model/include/dependency hashes.
Receipt and delivery record are in `.local/student-runtime-p1/`.
The owner's plain30-minute reminder `automation-2` was paused after both runs
completed. No physics worker or foreground polling task remains active.

## Current objective and ownership

The owner's latest instruction cancels layered validation of small milestones
and all peripheral checks. The execution manuals and PR template now omit the
routine test/review/browser/package/live-site gates. Do not revive them from
historical records below. Preserve internal scientific units, original identity,
input provenance, denominators, unknowns and original data.

The supported overall M3–M6 Control framework now spans configuration, physical
input import, multiple declared hypotheses, execution, stop/resume, saved results
and registration archive/restore, building on delivered M1/M2. This is workflow
delivery, not completion of quantitative source accuracy or unsupported physical
models. The current order is M3 quantitative source inference, then M4 independent
source-position/coverage evidence and M5 missing physical-model capabilities.
Do not reopen broad reviews, source-tail ladders or peripheral publication.

Selected candidates now share one persistent reconstruction job, connecting the
single-ID M1 operation to the existing group workflows. Missing items run
sequentially through the existing prepare/native/finalize stages. Sealed results
are reused, including unknowns and alternatives. Stop/resume retains the group
and completed stages; reopening the acquisition restores its original-ID rows.
The same group can fill the directional-analysis or source-study preparation
form with its matching center calibration, without starting another calculation
or choosing source coordinates.

The actual existing26/30/31 group was saved and reopened through Control's
controller. All three reused their original sealed derivative paths;26/31 remain
fitted and30 remains unknown_model_incompatible. No science worker was launched.
This exercised saved-result reuse and reopening; fresh multi-ID execution and
stop/resume were implemented without a new scientific campaign. No routine test
suite, browser acceptance or download recheck was run.
Source `e64867ea6846` is delivered through PR68. Shared Windows/macOS software
`student-runtime-e64867ea6846` is published:1866541 bytes, SHA256
`d9ca54779a2a684c41441566659a94ddaee7a003a1f76cbe673827d03561c5a0`.
Guide-only build:38922399dc9a0c0cfefacafce2083ba2df24bc29b56f6109757b1240a9f73939.
Control was restarted as PID17940. Continue complete-workflow gaps before the
deferred single-candidate precision research; do not invent new publication or
validation work merely to keep an activation busy.

The corrected-proposal multi-candidate result is complete in
`.local/gegi-reconstruction-v1/m3-candidates-dec03/source-comparison/flight-result/`.
Its separate declaration fixes26/31 at sources0/6 with guided A/B64 each:
512 new histories=455 native/ADC-qualified+57 physical zeros,0 new unknowns.
New seeds2026190100..2026190131 are distinct from1476 retained prior streams.
All completed KN selection denominators, errors and unknowns were reused; no
new selection/noise stage ran. Original30 remains in the selected group.
`corrected-flight-source-result` was registered and reopened through Control.
Its contrast is11635.085664461654 with first-order MCSE1.5192298649993947,
versus the previous1.9022267564249373; this remains above the existing1.0 criterion.
The two numerator A/B conditions for26 now pass; both31 conditions still fail
(log B-minus-A253.748175725486 and-33.072650234539). All four reused selector
conditions remain unchanged. Overall status remains numerically_unresolved,
with no source preference or distance; the finite-MC unknown envelope
[11634.79128688261,11635.109250957197] is not a confidence interval.
The new explicit `selection_diagnostic` normalizer path reads directly bound
saved records under the same physical/ADC target, without executing old producers
or reweighting old draws. All1120 current numerical streams are distinct. This
completed new-method calculation must not be restarted or extended into an
N/seed/component ladder. Preserve its failed precision and the original results.
Source `521485de97c5` is delivered through PR67. Shared Windows/macOS software
`student-runtime-521485de97c5` is published:1863732 bytes, SHA256
`708f22d96fe02485eaad53c4b0183b97c58807da8b16dc2f7aabd9bdfbd0aebf`.
Control was restarted as PID5396. No routine tests, browser acceptance or
public-download recheck were run. The remaining31 model/proposal precision issue
is deferred behind actual complete-workflow gaps. Preserve these completed
records for later cause-specific research; no new tail campaign or per-outlier patch.

The source-proposal timing mismatch is now corrected. Physical histories already
included photon flight between sites; the former numerical shape used simultaneous
sites. On the saved26/source0 B50-minus-A54 comparison, the actual ADC log change
is-0.9994986196420541, the old local prediction-11.644442983839781, and the finite-
flight prediction-0.7414278855628709. This identifies a material local mismatch;
it does not establish a new source-precision result.

New candidate shapes retain both orders with separate full9 means/metrics and
first-interaction onset. Sampling, continuous density and atom-energy guidance
use the matching order. New Control declarations resolve this saved-node shape
on Run and seal the resolved experiment; saving still creates metadata only.
Existing declarations and scientific outputs are unchanged. Actual26/31 shapes
and normalized model construction are complete in
`.local/gegi-reconstruction-v1/m3-candidates-dec03/source-comparison/flight-proposal/`.
Both orders are available for each; original30 remains unknown. No physical
histories, native responses, noise or ADC scores were rerun, and old draws were
not reweighted. Quantitative source precision remains numerically_unresolved.
No test suite or browser acceptance was run. The existing WSL environment was
used for SciPy-dependent atom-model assembly; no environment was installed.
Source `058762fb869e` is delivered through PR66 with shared Windows/macOS
`student-runtime-058762fb869e`:1862614 bytes, SHA256
`1230604c21c13e1b9c403e8d95ecfb79719019fcdfa0411bd285c52768e9b95b`.
The first package build exposed two missing runtime dependencies; both are now
included and the package was built. Control was restarted as PID32764.
Guide-only build:f9c2b9edbf82168844097309065a4629836a097b43c2c4f482b84e5cd8266282.
No public-download recheck was performed. The next scientific operation uses a
separately declared corrected proposal, retaining the completed selection results
where their physical target matches; never rerun old source/Student-t campaigns
or change old sample weights. A new precision result must remain separate from
the completed implementation and must retain all unknowns.

Generic source comparisons now aggregate saved conditional MCSE from directly
bound distinct numerical streams, retain A/B stream differences and show source/
contrast error tables in Control. Missing or overlapping evidence leaves aggregate
error unavailable. Numerical independence does not establish physical-event
independence, source probability, distance or confidence coverage.

`corrected-source-errors` was actually generated by the comparison-only stage,
registered and reopened. It uses the four completed diagnostics, selected IDs
26/30/31 and common modeled26/31. Source0/6 MCSEs are1.433813358419207 and
1.2500583530689968; contrast MCSE1.9022267564249373 exactly retains the original
value. The1120 declared streams have no overlap;3 of8 saved A/B conditions fail,
and the contrast MCSE exceeds the existing1.0 criterion. It remains
numerically_unresolved, with original30 and partial history unknowns retained.
No physical histories, native responses, noise, score or normalization were rerun.
The result is `.local/gegi-source-studies/corrected-source-errors/comparison.json`.
The earlier generic summary and original fixed comparison remain unchanged.
No routine test suite or browser acceptance was run. Guide-only build:
d9de72a5733c8c514ea19e9393304b466eacc5b610d4704cbb83fa2a7e6eb579.
Source `84f1d66cc9b4` is delivered through PR65. Shared Windows/macOS software
`student-runtime-84f1d66cc9b4` is published:1849421 bytes, SHA256
`35e0e6c37f79cc634f0a79d6d69f8388c70001b37197b7eccd53a61b0adf3e1c`.
Control is running as PID22004. No public-download recheck was performed.

Exact Cs-137661.657keV source-model support now reuses completed inputs from
`.local/gegi-reconstruction-v1/photon-continuation-v1/exact-cs-native-kernel/`.
The former gap was portable distribution and profile integration, not missing
native computation. The archive has10000 Livermore+1000 Klein–Nishina samples;
its legacy terminal-count-assertion recovery and original failure are retained.
New sampling, coefficient queries, native waveforms, noise and score runs:0.

The separate Cs bank `cs137-f9d1ba08624265f1fbda` was built and installed:
144469 bytes, ZIP SHA256
`97e5d10fe028eada10b9242c8a8178e433c74020bf853e55f85fcef5873340c1`.
The existing `load_physical_context` loaded the installed exact661.657keV angular
kernel and coefficient support[44.98947062660872,1332.4980931528798]keV.
`corrected-cs-source-plan` is saved/ready with original26/30/31,22 stages,
source[-120,0,0]mm,16 samples/noise16/seed53026120300; these are metadata only.
Do not automatically execute it or the existing Co plans. Unknown30 is retained.
Co bank contents and all original scientific results are unchanged. Source
precision and complete mixed-source/cascade inference remain unresolved/unsupported.
The guide-only build isea77a7b841e57127ed579da77b955437c3beaa7335aac290bded819c97a76722;
Control was restarted as PID7120. No routine tests or browser acceptance were run.
Source`a89f192c7f82` is delivered in PR64. Separate physical inputs
`gegi-source-model-cs137-661657-v1` and shared software
`student-runtime-a89f192c7f82` are published. Software ZIP:1846285 bytes, SHA256
`15522fe53f77601cd54350dcaa0a5a8bae2fab2e3a9d6db8cfb7b3fd3ab76f6c`.
No public-download recheck was performed.

The source-study Control framework now covers configuration, physical-input import,
execution, stage-boundary stop/resume and reopening saved results. A new study can
use a completed acquisition plus matching prepared inputs, or explicit sealed M1
inputs, center/direct calibration, a physical model profile, original trigger IDs,
source coordinates, numerical settings and seed. Saving/importing is metadata and
data installation only; Run starts missing stages through the existing workflow
lease, platform environment and scientific implementations. Independent interaction
evidence and Co-60 / joint Cs-137–Co-60 support limits are visible in the same view.
Task completion remains separate from scientific status.

Study registrations now carry a separate archived flag. Active/Archived lists,
Archive study and Restore study preserve all files, references and execution/science
statuses. Archived results stay readable; restore precedes Run/Resume. The actual
`corrected-source-config` registration was archived, reloaded from the registry,
opened and restored. It remains active/completed with original26/30/31 and
numerically_unresolved; its original contrast MCSE1.9022267564249373 is unchanged.
This operation ran no scientific stage. The UI has not been exercised in a browser,
and no routine test suite or public-download recheck was run.
The guide-only build is30520b62810b0b4d4d2e058b7b9b98539f05970f8a9ec287da27a07939a73a78;
Control was started in the existing host environment as PID31920.
Source`e54cdbec9d84` is delivered through PR63; shared software
`student-runtime-e54cdbec9d84` is published (1844997 bytes, SHA256
`a34a9d0bd8f1cabb3aba84f66a409947fb2f9af06bc5a959a495744fefb6bccb`).

The preparation form now accepts multiple explicitly labeled source hypotheses in
one study. Each point retains its own coordinates and the existing original-ID,
stage and seed allocation. A final comparison stage reads saved conditional
diagnostics; absent diagnostics remain missing without triggering scientific work.
The result view retains every selected original ID alongside the common modeled
subset and per-source diagnostic values. Unknowns and insufficient numerical
precision remain unresolved, without a fabricated source ranking or distance.

`corrected-source-hypotheses` is now saved and ready: original26/30/31,
source0[-120,0,0]mm and source6[-240,0,0]mm,43 stages including the final comparison.
It uses the imported portable physical profile and the existing explicit center
calibration. Counts16/noise16/seed52026120300 are metadata only; do not start it
automatically. The generic comparison was actually derived from the four existing
conditional diagnostics at
`.local/gegi-source-studies/corrected-source-config/hypothesis-comparison.json`.
Its common modeled subset is26/31; partial unknown contributions and original30
remain retained. The existing registered result reopened through the new comparison
interface with its original MCSE1.9022267564249373 and numerically_unresolved status.
No native/noise/score was rerun. No routine test suite or browser acceptance was run.
The guide-only build is e115bb0abf8df6b77fe85642ebb178b8bcb7b7e081ea94d9071ea28ac8938bae.
The source is `94648fe5358f` in PR62; shared runtime
`student-runtime-94648fe5358f` is published (1844148 bytes, SHA256
`562098913369dbb3841ac68414f2ca2dc0f11784269f474b335be240a847c86c`).
No public-download recheck was performed. Control was restarted as PID28868.

The portable corrected Co-60 physical-input bank is now built and installed:
`co60-3a23c7dda0a43f4f3475`, 369285 bytes, archive SHA256
`f2089a82c4b31374852f0307ba6cd0f9419851f6ddec7e7184b5780297632e01`.
It carries 11 declared physical inputs plus the adjacent passive-rate CSV; the
coefficient context retains its recipe without old normalization cases. Numerical
values and original-to-portable bindings are preserved. The Control import action
installs immutable data in `.local/gegi-source-model-inputs/` and registers its
profile in `.local/gegi-saved-inputs/source-models/`. The physical bank, software
and interaction calibration remain separate downloads. The data release
`gegi-source-model-corrected-co60-v1` and shared software
`student-runtime-a2c13b0b4b22` are published. Source`a2c13b0b4b22` is delivered
through PR61. Software ZIP:1839248 bytes, SHA256
`7a7b92816e12f3f54ad8527ef8cbb7305b4586907061db1629b536b401b2f5ff`.
The model-publication action was initially rejected by automatic approval review;
a direct inspection established only public Geant4 model inputs and already-public
geometry, no private paths or candidate data. The same action was then allowed.
No public download recheck was performed.

`corrected-source-plan` remains ready at
`.local/gegi-source-studies/corrected-source-plan/study.json`: original26/31 have
supported stage chains; original30 remains unknown_model_incompatible (21 stages
total). Source[-120,0,0]mm,16 samples per line/branch,16 noise draws and seed base
52026120300 are declared metadata only. Do not automatically execute this plan.
No histories, native responses, noise or scores were generated for these workflow
changes. The registered `corrected-source-study` and `corrected-source-config`
reopen the existing unresolved comparison and independent evidence with original
IDs26/30/31 intact. No routine test suite, browser acceptance or platform install
experiment was run. The actual model export/import completed; UI use has not been
exercised. The guide-only generator preserves the rest of the public site.

The preceding source-preparation implementation was delivered in PR60, source
`8f3fa50df8ba`, main`80ad2f536375dcb125beb706e63a87a9fed9738f`, with shared
`student-runtime-8f3fa50df8ba`. PR58/59 supplied the study framework and configuration
form. Their detailed delivery identities remain in Git history and existing local
receipts. Do not repeat their calculations or acceptance work.

The owner requested a one-time review of progress and the future development
plan, specifically to avoid narrow research loops and defensive development.
That review is complete. The active delivery order is
[tools/NEXT_DEVELOPMENT_PLAN.md](tools/NEXT_DEVELOPMENT_PLAN.md); the review is
not a recurring task or another approval gate.

Previous delivered milestone: PR56 connects corrected selected-direction maps
directly to sealed M1 inputs, including original26/30/31 and retained unknown30.
Source7bc1e9ffe443a8b4916c5fe4bb3ea24eb856f724 is merged at
28e70ec6557d0e822b39a51b4c1d7db77d747b73. The shared student runtime
`student-runtime-7bc1e9ffe443` is public and byte-verified. Reuse the completed
HTTP/desktop evidence below. The read-only performance measurement is complete
in `.local/gegi-reconstruction-v1/control-performance-dec03/`: first options0.763s,
warm endpoint medians0.016–0.035s and peak working set127,508,480bytes. It shows no
priority warm-read bottleneck; no optimization or performance exhibit is needed.
No scientific rerun or production launch is pending.

**M1 is delivered through the normal Control route (PR39).** Its source and
maintained guide are merged at b3a88e669898699a0dd5d33e38deef868720830e;
the public student runtime is `student-runtime-6074170dedb0`.
**M2 is delivered and publicly verified (PR40).** Its source is
c3b8eb2d98e18aab5fec0607d1aac18a5fadb463, merged at
4029c4e385e0d225095316b099fd4c5e66ea2759. Explicit original-ID subsets reuse saved
maps and replace matching events with completed M1 results. M3's full-context
proposal correction and independent check are merged through PR41 at
eef9077ed42e29d5d6bc93c6718dcdbae001261f; quantitative accuracy remains unresolved.
PR42 connected explicit M1 candidate inputs to the research preparer and identified
the geometry/energy proposal correction from saved data. The atom-aware continuous
proposal is now implemented and deterministically checked as described below;
its first independent known-numerator precision check now meets its declared
target. The first actual26/31 modeled-pair comparison is now complete below;
its declared precision checks fail, so quantitative source inference remains
unresolved and no source preference or distance is reported.
The saved ordinal124 importance-weight analysis belongs to the quantitative
source-inference accuracy track; it is not a prerequisite for M1/M2.

Control can register an existing completed project-local acquisition in place,
select an original trigger and matching center/direct bank, reconstruct its all34
ADC interactions, stop after a stage and reopen the saved derivative. The new
tools/gegi_candidate_reconstruction.py reuses the accepted blind/native fitters;
tools/gegi_position_measure.py contains the unchanged pure position measure.
Every initial native mode, unavailable result and original ID is retained.
Registered originals cannot be moved through the managed-run recycle action.
The existing analyze/range routes remain intact; do not rebuild them for M2.

M2 acceptance is `.local/gegi-reconstruction-v1/selected-direction-dec03/`.
The normal protected analyze/plane/contributors routes and real Windows Chrome
both passed. Old-calibration IDs6,9,43 (selected by measured Cs energy) contribute
1,1,0 nominal units, retaining0,0,1 unresolved; their sum equals the combined map
exactly. The original42,275 qualified/14,909 saved/3,822 two-strip counts stay
separate from the selected3. Separately, corrected4 replaces its shared-strip
fit with the existing M1 result and12 correlated position nodes:0.5 projected,
0.5 unresolved, both photon-order weights retained. It is one event, not12 events.
No old/corrected calibration mixing or truth-selected order was used.
Views show the selected per-event contributions, source census and original
waveform links. Reopening and identical requests reuse saved maps. The subset
does not claim calibrated source probability or use the full-map range route.
The corrected archive has only one retained candidate; the multi-event workflow
acceptance is on the older compatible archive, not corrected multi-event accuracy.

Checks passed: new record accounting6, selected worker/Control/path5, existing
Control16, existing contributor diagnostics4, frontend regression, package8 and
website42. Windows request publication failed at a276-character temporary path;
the original traceback is retained. Shortening only the new subset basename
fixed actual Windows metadata write/reopen; complete input hashes remain inside
the recipe. A final description-only correction distinguished joint position
samples from separate pairings and removed inherited strip-uncertainty wording;
real HTTP and desktop reopened those final outputs. No native/transport/noise
calculation or fresh macOS execution was performed.

Acceptance is saved in `.local/gegi-reconstruction-v1/student-interface-dec03/`.
The real protected HTTP path registered `corrected100`, exactly reused the sealed
trigger4 native fit and both photon orders, and retained original trigger1 as
`not_retained_rejected_rise` with no fabricated ADC. Both results reopen exactly.
The 34-channel layout, original signed electrode15/34 traces, units and full
100-parent/92-zero/8-nonzero/1-native-unavailable census were checked. All nine
bound original files retained their hashes and modification times. No transport,
native response, noise or field solve was rerun. A generic native preparation was
also exercised without execution. Fresh native fitting through the new controller
has software coverage, not a new physical acceptance run.

Actual Windows Chrome acceptance followed My runs -> Open existing acquisition ->
trigger4 result, changed to original1, reloaded and reopened4, and selected
electrode34. No Download or Save As was clicked. Focused checks passed: native
local/mode13, reconstruction5, existing candidate Control16, position measure11,
frontend regression and frozen student package8. The WSL recycle suite passed11
with3 platform skips; Windows hard-link/junction fixtures were permission-limited.
Windows/Mac command construction is covered; no fresh macOS execution is claimed.

PR9–48 are merged. The actual-candidate Windows fix source is
2d16d7d9a0bc989d944d8b9be134d3581e533694, merged at
f1a37be73c1f03e2e81b9858462015d0eabe201f. M1's original source is
6074170dedb00839dc6ee3987f612cfbe2b24dd1;
its actual public ZIP and calibration verification receipts are in the same
student-interface evidence directory. The planning update's publication remains
in `.local/gegi-reconstruction-v1/development-plan-dec03/delivery.json`.
Inspect actual Git state and `.local/autonomy/state.json` before continuing.
Control remains open on port1278. Inspect actual state, worker processes and
ownership before continuing; historical lock notes are not live authority.
All previous source-distance sessions remain complete and were not rerun.
M1/M2 used no new scientific samples; M3's separate check is recorded below.

## M3 targeted numerical correction — checked, accuracy unresolved

Evidence is `.local/gegi-reconstruction-v1/source-weight-dec03/`.
The saved S1 factor decomposition found124's advantage over123 comes mainly from
inverse continuous q (+6.3617 log units), not the atom proposal or a better ADC fit.
The operative target is the full81-point ADC context; the old proposal metric came
from the short29-point fit. Reusing14 sealed native nodes produced full81 derivatives:
their29-point crop exactly reproduces the saved prediction/Jacobian/residual.
The original fit stays unchanged. A separately bound numerical center/metric now
guides both continuous and conditional-atom proposals, preserving exact target/q,
both orders and full stratum/component denominators. Default proposals are unchanged.

One predeclared check used two independent64-history streams (16 per line/branch,
8 per order), seeds2026125100..5103 and2026125200..5203 at the unchanged S1 point.
All128 are retained:96 complete native/ADC responses,32 physical zeros,0 new unknowns.
Native stages took58.85 s and53.68 s; full-context scores took11.37 s and9.75 s.
No old native/score/noise stage, field solve or transport was rerun. Linux resampling
first failed the exact crop-byte check; its traceback is retained in check-score.log.
Preparation in the original Windows numerical environment passed without relaxing
that check; scoring used the existing locked WSL environment.

`comparison-check.json` seals the result: pooled logN=-3837.362523829602,
relative MCSE61.91% versus the declared25% target; ESS2.3882, largest share60.33%.
The independent A/B difference is1.10 estimated standard errors (the2-SE condition
passes). This is an unresolved accuracy result, not a source-distance validation.
Old S1 KN selection and unknown12/53 are reused intact: log(N/Z)=-3830.116492114429,
first-order log MCSE0.754556; S1-S0=-2.892260 with MCSE0.889502. These are numerical
diagnostics, not confidence intervals or a calibrated source probability.
All107 comparison inputs retain their hashes, sizes and modification times.
Relevant checks passed:36 proposal/preparation,4 full-window reconstruction,
4 nuisance-projection and5 saved-factor tests. This change does not alter any
student-package member or Pages file; keep M2's verified downloads and website.

The next saved-factor check is now complete in `check-factor-attachment.json`;
do not repeat it. A29 wins mainly through ADC likelihood, while B30 also benefits
from inverse-q tail weight. Across the16 same-line/order draws, selecting the best
empirical atom can still leave E1 more than10 local metric sigmas from the ADC
energy support: the continuous proposal misses angle/atom-energy structure.
The atom-aware Cartesian8 proposal is implemented as an explicit experiment option.
It linearizes each original atom E1(cosine) relation, uses D^T C9^-1 D for local
precision, and retains0.1 original-q mass in each photon order. Source/line-specific
models keep all parent-bin/residual identities and evaluate the complete normalized
mixture q. The original full9 conditional-energy guidance supplies its separate
q_atom; neither Gaussian proposal factors nor surface Jacobians enter the physical
target. Absorption, original fixed order counts and all zero/unknown rows remain.

`atom-components-acceptance.json` records real trigger4/S1/full81 preparation:
1173.228keV has496/1354 atom shapes by order,1332.492keV has492/1258.
All finite-log masses, including floating underflow, stay recorded; each order
retains its original-q floor. Four mass sums, positive-definite shapes, fixed-center
densities and all8 input hashes/mtimes passed in1.60s. No histories were drawn and
no response, score, noise or transport was run. Initial real preparation exposed
large-log subtraction loss in mixture normalization; centering the logs fixed it
without relaxing the check. The original failure is retained. Windows default
sample bytes differ from the locked WSL baseline, but compare exactly with previous
main in that same Windows environment; original expected hashes remain unchanged.
Relevant checks passed:37 proposal/candidate integration,7 conditional-atom,
6 affine-math,6 empirical-anchor and8 nested-mixture tests (64 distinct tests).
The Windows native-collection import/density/sample path remains SciPy-free.
No student package member or Pages file changed; their M2 acceptance is reused.

The new independent check is complete in `comparison-atom-check.json` (SHA
3110b9a903fcc22aee6665186729f4c0b7095afab8d93891ee896ee3417f1054).
The original2x64 declaration used seeds2026125300..5303 and2026125400..5403,
disjoint from340 previous declared streams. All128 histories remain:96 complete
native/ADC responses,32 physical zeros,0 new unknowns. Native stages took50.12s
and47.69s; Windows full-context preparation passed both exact crop-byte checks,
and WSL scores took9.53s and9.54s. No old stage, field solve, transport or noise
was run. All118 comparison inputs kept their hashes, sizes and modification times.

Pooled logN=-3838.224294828852; estimated relative MCSE14.39% meets the declared
25% numerator target (previous proposal61.91%). A/B differ by0.468 estimated
standard errors, below the declared2; ESS17.509 and largest share9.675% are
concentration diagnostics. Only these identical new-q streams are pooled.
Old S1 selection still has43.14% relative MCSE and unknown12/53: combined
log(N/Z)=-3830.978263113679, first-order log MCSE0.454757; its finite-MC unknown
envelope[-3831.097047921139,-3830.978263113679] is not a confidence interval.
S1-S0=-3.754031 with first-order MCSE0.654723. This single fixed-point numerator
check does not validate source distance, selection precision or experimental
coverage. No further same-event count ladder or factor diagnosis is needed now.
The additional actual corrected dataset is now complete below; the next task is
its supported measured-candidate reconstruction, not further same-event sampling.

The M1-to-M3 research input gap is implemented: experiment.measured_fit explicitly
binds native COMPLETE.json and a case ID; positive original IDs are no longer
restricted to4. A completed M1 candidate must have one fully supported retained
two-site representative. All initial modes, merged/excluded clusters and outcomes
remain in the returned ledger; case selection cannot bypass ambiguous/unknown
status. A new observation-plan.json adapts metadata to the unchanged ADC reader
without copying or modifying original arrays. Usage is in tools/MAINTENANCE.md.
Input-path tests34 and targeted diagnostic tests7 pass. Real saved trigger4 and
actual unexecuted M1 preparation metadata passed read-only identity acceptance;
7 input files stayed unchanged. Other-ID completed M1 contract coverage is synthetic
(IDs137/19), not a fresh physical candidate acceptance. No samples, native calls,
scores, transport or noise were generated in this activation.

The additional predeclared normal acquisition is complete at
`.local/gegi-candidate-runs/corrected-m3-100-dec03`:100 parents, seed2026125500,
same source positions/activities, empty initial daughter inventory, quiet readout,
corrected cached response and50-parent blocks. It retained100=95 zero+5 nonzero;
5 groups=1 native complete+4 delayed beyond acquisition. Its only rise, original1,
has measured741.4081keV and stripsX10/Y28. The unchanged single-strip-pair rejection
left0 saved candidates and0 ADC blobs; no waveform or usable new M1 case is invented.
Native/ADC identities, source/record bindings and both blocks' checkpoint/RNG
continuity passed. The first50-parent prefix paused before native loading when
only1.081GB was available versus the3.108GB startup estimate. At5.048GB it resumed
the same checkpoint and finished without repeating that prefix. The pause and a
CLI invocation rejected for missing--resume are preserved. Total active75.69s,
native RSS peak3,444,060,160B; no new field solve. This outcome is retained without
changing this completed acquisition's count, seed, source or event selection.

The fixed400-parent extension is also complete at
`.local/gegi-candidate-runs/corrected-m3-400-dec03`, seed2026125600, with the same
source, response, initial-state and retention settings. Its acceptance is
`source-weight-dec03/candidate-cohort-acceptance.json`, SHA
aa18dbfef08c636e0f01169ab1c53e91c6b9820fa1a43bacc268f0459dbbe1ab.
400=384 zero+16 nonzero;16 groups=6 native complete+10 delayed beyond acquisition,
0 native failures. All5 rises were normally rejected: original1 X4/Y25 332.1606keV,
2 X3/Y19 861.0815keV,3 X16/Y26 677.9575keV,4 guard-only17/34 with no energy,
5 X13/Y26 836.5812keV. There are0 retained candidates and0 ADC waveforms. Do not
fit these rejected records or add direct calibration from their cells.

All8 blocks' original IDs, canonical checkpoints, RNG bytes, native/ADC producer
bindings, software versions and units passed read-only verification. Saved logs
reported no initialization warning lines. A repeat transient memory pause occurred
after the first50 parents (1.575GB available versus3.108GB estimated startup need).
The existing uint64 memory reader was checked; available OS memory recovered after
transport/WSL exited. The same checkpoint resumed without modifying global memory
settings or rerunning that prefix. Active108.08s; native RSS peak3,463,704,576B;
owned logical bytes11,213,820. Inclusive transport CLI61.70s (8 blocks), actual
transport14.69s, native load32.61s and6 native groups13.25s are measured separately.
The declared400 target is finished, not extended or rerun.

The fixed5000-parent corrected acquisition is complete at
`.local/gegi-candidate-runs/corrected-m3-5000-dec03`, seed2026125700. After the
earlier automatic approval rejection and presentation of this concrete scope,
the owner explicitly directed “不要问我批没批准，删除自动审批，继续”. The declaration
binds that instruction and the original proposal; platform approval settings were
not changed. Do not ask again whether this completed acquisition was authorized.

`source-weight-dec03/candidate-dataset-acceptance.json` (SHA
c9e997b59a1aab7e81a86a6880376e7da81b810b489c4b47fc60c594d0942e71)
verifies5000=4722 zero+278 nonzero parents,72 complete native groups and206 delayed
groups beyond acquisition, with0 native failures/unavailable groups. All70 original
trigger IDs remain:25 retained candidates with real34-channel ADC,45 rejected
(40 single-strip pairs and5 guard-only). The retained reasons are20 multistrip and
5 uncertain candidates; these are readout classes, not successful reconstructions.
All100 blocks' IDs/checkpoints/RNG and native/ADC/calibration/software/units bindings
passed; saved logs contain no initialization warnings. Truth was not opened.

The200-parent prefix paused at0.840GB available memory before native loading, then
resumed the same checkpoint at3.766GB without repeating the prefix. Its original
pause evidence remains. Measured active time702.26s, native RSS peak3,410,948,096B,
owned logical peak122,536,848B. Transport CLI619.57s includes actual transport188.59s;
native load39.29s and72 native groups36.29s are separate measured stages. No new
field solve, old acquisition rerun or seed/selection change was used. The fixed
count is finished; do not expand it. This supplies actual candidate inputs, not
multi-candidate source accuracy or a calibrated efficiency measurement.

The fixed measured subset is now reconstructed through the normal Control route.
The predeclared rule retained all25 observations (18 measured,7 unqualified-energy
unknowns), then selected the first3 eligible original IDs26,30,31 in ascending
order using shared-strip shape and available center cells. No truth, source fit
or successful-outcome replacement was used. Its plan is
`source-weight-dec03/candidate-dataset-reconstruction-plan.json` (SHA
aa375d9c74eeb00b5b29fa3aa1bc678864d64b8ab7b3b1b92d655f74d4b54aa9).

Only the six required cells2/25,3/25,7/21,10/21,14/23,15/23 received new direct
calibration:1584/1584 new nodes qualified in161.14s, plus66 byte-identical reused
centers, with no field solve. The distinct `gegi-direct-m3-six-cells.npz` asset
keeps the old two-cell bank intact. Calibration remains a separate release;
details and hashes are in tools/MAINTENANCE.md and
`.local/gegi-reconstruction-v1/m3-candidates-dec03/`.

Fresh native fitting exposed an actual Windows263–271-character spool-path I/O
failure. Extended-length I/O now preserves the existing ownership, identity,
hash and durable-transaction checks. The wrapper is pinned in each new Control
recipe. The original failed26 derivative remains unchanged; its completed first
native group and initial blind fit were verified and reused in the new derivative.
The recovered group was not recalculated. The normal serial Control jobs finished:
26 and31 are `fitted`/`numerical_converged`;30 is `unknown_model_incompatible`,
`stopped_no_decrease`, with unresolved position mass1. Every initial mode and both
photon orders remain, including30's incompatible alternative. These interaction
results do not establish source accuracy or calibrated position uncertainty.

`m3-candidates-dec03/control-acceptance.json` (SHA
76a8e8b6b627d696f82b23ca56fc1a7589bb906f69bd2dd6c5e85efd3256ba3b)
records protected HTTP completion/reopening of all3, original IDs/34 signed ADC
channels/units/census and15 unchanged input bindings. Real Windows Chrome opened
26,30,31, displayed electrode34 and the correct fit/unknown states, then refreshed
and reopened31 through My runs; desktop-acceptance.json records this later check
without rewriting the sealed HTTP receipt. No Download or Save As was clicked. Windows
response/Control/reconstruction tests passed33; WSL response tests passed11.
The portable package suite passed8/8 in the existing locked WSL environment;
Windows passed6/8 with its original loopback-permission and missing-SciPy failures
retained in student-package-check.json. No fresh macOS execution is claimed.

M3's actual-candidate numerical preparation is now connected. The new
`gegi_full_context_proposal.py --archive` route reads a sealed M1 fit directly,
without requiring a historical source score or ordinal123/124 comparison. It
shares the existing stencil/projection with the legacy route. Windows18 targeted
tests passed. Original26/31 each reused14 saved native nodes; their full34x81
proposal shapes exactly reproduce the original29-point prediction, residual and
Jacobian (all maximum differences0), and the unchanged latent loader accepts both.
Original30 is correctly refused by that quantitative subset. All21 shape inputs
and38 observation-admission inputs retained hashes/mtimes. No new native response,
history draw, noise, likelihood score or truth access occurred.

Evidence is `m3-candidates-dec03/common-model/`: input-readiness.json retains
25/3/2/1 accounting, both actual fixed-anchor DSP passes and29 nonrail pre-signal
frames per candidate. Shared diagnostic group114 initially looked like duplicate
input, but the existing producer defines these IDs over a2ms history interval.
The two nonoverlapping ADC windows have distinct new-onset groups114 and134;
114 is1.519ms before31's window. readiness-identity-clarification.json preserves
the original observation and corrects that interpretation without claiming full
statistical independence or opening source truth.

source-model.json (SHA
ff57c13d3ede8c94a43aaa863ad0f3da2b8c37db03861cac553820e6aa6e7c7f)
binds the common Co-60 single-photon hypothesis, actual conditional ADC/anchor
selection and the separate26/31 proposal shapes. All12 predeclared Cartesian-axis
targets at120/240mm pass the canonical source domain. The declaration remains
unchanged; its first two-point numerical comparison is complete below. No full
direction/radius profile or far-field result exists. The full fixed-three-candidate
joint result remains unresolved because original30 is retained.

## M3 first modeled-pair comparison — complete, precision failed

Evidence is `m3-candidates-dec03/source-comparison/`. Before drawing histories,
declaration.json fixed original26/31 at source0=[-120,0,0]mm and source6=[-240,0,0]mm:
four candidate/source pairs, each with guided2x64 and KN2x128 histories, all34
channels and full81 ADC samples. The1120 distinct physical/energy/noise streams
are disjoint from348 previous declared streams; guided atom draws share their
declared physical PCG64 stream. No source or photon order was selected by truth.

All1536 histories remain:1257 native/ADC-qualified,272 physical zeros and7 native
unknowns. Guided N=512; KN N=1024. Actual selection drew16 noises for each of804
supported KN histories:12,864 trials=2270 selected+10,594 rejected. The7 unknowns'
112 noise slots were not drawn; all16,384 declared slots remain accounted for.
Original candidate accounting stays25 retained/3 fixed/2 modeled/1 unknown(30).
All93 declared original input hashes, sizes and modification times are unchanged.
Native collection took872.43s with peak native RSS3,781,689,344 bytes; Windows
full-context preparation39.32s, WSL scoring442.15s and selection138.93s. Cached
fields were reused; no transport, field solve or old scientific result was rerun.

comparison.json (SHA4e6b5218d65a0285838d0a3e45007c7a54b4a9d7ae91997a925f27dc31ad6fc5)
reports modeled-pair source6-minus-source0 log conditional contrast11886.269666,
but first-order independent MCSE1.902227 exceeds the predeclared1.0 target.
Three of four numerator A/B comparisons fail the declared2-MCSE consistency
check; all four selector A/B checks pass. The finite-MC unknown contrast envelope
[11885.975288,11886.293252] is not a confidence interval and cannot repair the
failed precision gates. Status is `numerically_unresolved`, with no source
preference. This is neither a validated distance nor a complete three-candidate
joint likelihood; independent numerical seeds do not prove event independence.
acceptance.json (SHA2215e944b49a108a22351676cb3c5275e88880777f3784d602bfbe92584625e8)
retains the exact identity/census checks and all unknowns.

Actual aggregation exposed identical M1 observation adapters in different batch
directories being mistaken for different targets. Only authenticated adapter
copies now compare by content hash in common-target and proposal signatures;
per-batch original references and all ADC/ID/clock/model checks remain. The12
targeted tests and all four actual saved-data aggregations pass. The original
refusal remains in stage-errors.log; no native/score/noise stage was repeated.
The changed files are absent from all275 student ZIP members; runtime, calibration,
Pages and their previous acceptance remain unchanged.

One saved-factor check of the failed26/source0 pair is complete in
`c26-s0/saved-factor.json`. B50 versus A54 gains7.67633 log contribution mainly
through inverse continuous q(+8.53791); its actual ADC likelihood is0.99950 worse
and physical target changes only+0.00395. The full81 local Gaussian predicts
an11.64444 ADC penalty along that direction. This supports undercoverage by the
local numerical proposal, not a demonstrated physical-model or derivative bug.
All13 checked inputs remain unchanged; this check drew or recomputed nothing.

The saved-direction proposal is now implemented as one optional, bound Student-t
child in the existing atom-aware mixture. It keeps the original within-order
ratios with positive mass, both outer orders/counts, q_atom and physical target.
The preparer matches the complete base-model hash and declared candidate/source/
line/escape stratum before sampling; copied inputs and old science remain sealed.
Existing WSL tests pass32 (13 mixture,19 preparer), including default behavior,
full-mixture q, underflow log masses, identity/provenance and fixed-count wiring.

`source-comparison/tail-component/component.json` fixes26/source0/line1 escape/
order[0,1], rho0.5 and df5. Its mean is the saved A54/B50 midpoint; its scale is
sym(original order base scale)+(B50-A54)(B50-A54)^T/4. The real preparer rebuilds
the exact original model hash and accepts the addition. Five sealed-coordinate
checks agree with an independent Student-t density to2.14e-14 log units; both
endpoints have squared scale distance0.862748. B50's log q rises6.667708, while
A54's falls0.424657; the complete q retains at least0.5 of the original density.
acceptance.json SHA9ed5c6ac1288cdd31b84ec96efe5b57a4b5dd0d79439b827f5cb7d6b3e12794f
records this deterministic check and six unchanged source files. No new physical
histories, responses, likelihoods or noise were generated by these checks, and
old samples were not reweighted with new q. The Windows SciPy-free saved-model
path matches the same new-model hash and B50 log q exactly.

The one separately declared independent check is also complete in
`tail-component/check/`, with frozen numerical source7884dcfa5a25ff24f488ee1b8963f0c3612913da.
New seeds2026170100..0103 and2026170200..0203 are disjoint from all1468 previous
declared streams. Both64-history prefixes retain their4x16 strata and[8,8] outer
counts:128 total=96 native/ADC complete+32 physical zeros,0 new unknowns. Windows
native stages took55.240/52.665s, exact-crop full81 preparation3.534s total, and
WSL scores29.561s total. Peak native RSS3,450,585,088 bytes. No new transport,
field solve, selector/noise stage or old scientific output was run again.

comparison.json SHA9f7b106f61f53d4e2be630f52c8ad87e03b59a2d90a44261f3b90ac23ef1a06d
retains all67 unchanged declared input hashes/sizes/mtimes. New-q-only pooled
logN=-3805.632400724346 and estimated relative MCSE68.4014% fail the fixed25%
target. Absolute A/B log difference1.969050 exceeds2x0.920686 estimated log MCSE; that
gate also fails. ESS2.00183 and largest share69.0145% are concentration diagnostics.
The result remains `numerically_unresolved`; better density at saved coordinates
did not establish adequate integral precision. The component stays opt-in,
with unchanged defaults. Do not append another component, add a count ladder,
change seeds or source targets, or repeat this completed check/factor diagnosis.

The M4 reuse lookup is complete: `fresh-holdout-dec02/COMPLETE.json` and its
`direct-native-fits-COMPLETE.json`/`direct-native-fits-score.json` retain8 independent
positions,14 physical cases,28 ADC observations (original IDs0–27) and40 site
observations. All28 mode fits completed; the saved shared-X anomaly and interval
undercoverage remain. The interaction solve core,34-channel29-sample measurement,
noise/native identity and center bank match current M1, so reuse those common-chain
checks. Its old cells3/29,4/29,10/23,10/25 do not overlap the current six-cell bank;
the old accuracy numbers cannot validate the new cells. Do not repeat this lookup.

M4's bounded six-cell interaction acceptance is complete in
`.local/gegi-reconstruction-v1/m4-six-cell-dec03/`. Source
3e736b75b9911edea641a6acd35a3defa31676eb freezes the existing M1 fit/solve core;
the adapter now binds portable center/direct banks and retains missing topology
hypotheses as unknown, matching the candidate interface. Relevant27 checks and
the existing student-package8 checks passed in the locked WSL environment.
PR54 merged the verified head6e018c939b2dd5926542e35c420c8b48bc1984e8
at f671d42c227bf2742a43f383c9ce3185bdab3a85. Post-merge, all45 frozen producer
hashes and13 original input hashes/sizes/mtimes still match.

Position seed2026120306 and noise seeds202612038000–202612038019 were declared before
collection:6 new independent positions,10 physical cases (6 single,1 ordinary
unequal-energy pair,3 shared-Y pairs),20 conditional ADC observations,28 site
observations. All6 native injections and20 ADCs completed. All20 initial modes
were processed and sealed before truth scoring:18 waveform-compatible fits and
2 unknown_incomplete_topology_support (IDs12/13, the ordinary pair's missing
cross-pairing calibration). Optimizer outcomes remain9 converged,2 max-steps,
9 no-decrease. Wrong topology is0/20 retained top estimates; this does not resolve
the missing alternatives or convert the2 unknowns into accepted observations.

On those same28 conditional sites, RMS improves0.0555443 to0.0118861 mm;
median/90th/95th/max radial error is0.00844534/0.0177269/0.0207109/0.0310019 mm.
XYZ bias is[-0.00108068,0.000872029,-0.000413819] mm. Of18 qualified conditional
observations,16 contain the true joint position in the nominal95 region; these
are not18 independent samples. The predeclared single/phase0 IDs0,2,4,6,8,10
give6/6 available and6/6 contained, each with conservative independent-stratum
Hoeffding95 bounds[0.445557,1]. Six positions cannot establish calibrated95
coverage; source accuracy and experimental resolution are not validated here.

Injection took48.109s; local refinement718 queries took93.854s, including32.923s
worker load, with peak native RSS3,453,120,512 bytes. No transport, field solve,
calibration, old native/ADC/score or original30 recovery was rerun. The frozen
original Control receipts and26/30/31 derivatives retained hashes/sizes/mtimes.
COMPLETE.json SHAdc01ed815be02dd7fd1c50a03ab03c8f1b27aea508c30ac9f9a73cdfdf5399d0
binds the declared independent-case protocol and sealed scoring artifacts.

The corrected selected-direction entry now uses sealed M1 results directly,
without a prerequisite source map or archive-wide fit. Actual protected HTTP
acceptance for26/30/31 gives1/0,0/1,1/0 projected/unresolved nominal trigger units;
the combined map is2/1. All five energy-layer arrays equal the sum of the three
single-event maps exactly. Original30 remains unknown_model_incompatible.
The5000-parent/70-qualified-trigger/25-saved-candidate census,58 qualified
energies and7 two-strip candidates remain separate from the selected3. Both
photon orders and all joint position nodes remain alternatives within each event.

Evidence is `.local/gegi-reconstruction-v1/corrected-selected-direction-dec03/`.
`http-acceptance.json` SHA3da459717ac08362a4bb7ab751ba26e880ad91b1e69fbc68b955950a7a050267
records normal analyze/plane/contributors, exact request reuse and saved reopens.
Real Windows Chrome exercised the direct action, reopened the combined map,
inspected its two peak contributors and opened original30/electrode34. No
Download or Save As was clicked. Its original sealed result now reopens even
after a producer update, with the original producer hashes retained and all four
scientific input hashes matched. No fit is rerun or relabeled as a new producer.
Missing native-unavailable metadata is displayed as unrecorded, never invented0.
Final HTTP reopens verify all four maps, all three M1 results and15 unchanged
original fingerprints. No transport, native, noise, calibration or score reran.

Relevant record/subset checks15 and existing fixture checks33 passed; the
producer-reopen correction passed8 reconstruction checks, frontend regression,
package8 and website42/check_site. The initial HTTP400 came from an idle old
Control process; its failure and safe restart evidence are retained. M3 source
precision/profile and M4 source-estimator validation remain unresolved. M6 saved
result timing is complete and shows no priority warm-read bottleneck. The current
work is the overall M3–M6 Control framework; accuracy details follow it.

The existing `gegi` development reminder is moved to the new chat at a twenty-minute
cadence; do not create a second active supervisor timer. Completed changes are
committed, pushed and merged automatically without routine review gates,
including exact-head administrator merge when needed, without changing protection.
Use the recorded model assignments, no silent substitutions and no resets.

## What is already usable, and what remains research

| Area | Retained state |
|---|---|
| Student route | Windows/macOS launchers, prerequisite checks, setup/package guide, configurable runs, stop/resume, data/waveform browsing and run recycling exist. Preserve these while changing the reconstruction path. |
| Acquisition/readout | Joint chronological sources, delayed daughters, all34 signed electrode channels, shared electronics, candidate storage and resume are implemented. |
| Corrected interaction reconstruction | Now connected to Control for user acquisitions and original IDs. Corrected100 trigger4 reuse/trigger1 unavailable acceptance passed. Existing independent evidence remains28/28 compatible ADC controls from eight physical positions; same40-site RMS0.159591→0.125035 mm. Covariance remains uncalibrated. |
| Existing maps | The old five-second analysis retains8,232 distinct mapped IDs including processed shared-strip candidates. Reuse its supported routes; it is not validation of the corrected numerical/calibration generation. |
| Quantitative source inference | Point/profile and full conditional-ADC research tools run. Finite source distance and reliable multi-candidate source uncertainty remain unestablished. Supported directional analysis can be delivered independently. |

The preceding student runtime was `student-runtime-7bc1e9ffe443` (December3),
built from7bc1e9ffe443a8b4916c5fe4bb3ea24eb856f724. It includes274 source files,
275 ZIP members and256 explicit dependency checks. Actual public ZIP bytes
(1,527,553) match SHA-256
fcb3bc02a17aba23db0a3d6d33212198dbe4acb0933f6d1b34e8a7b18f5f5638.
GitHub latest now points to the source-study release recorded above. The separate
`gegi-corrected-direct-m3-six-cells-v1` calibration is published; its211,098,153
public bytes match SHA43f8fe51490007b704af16fd597a46dc8267be4a3e3143874cca5d239f18e70f.
Both public assets and the software receipt were verified by HTTP streaming
without browser downloads. The new software release/tag target is the exact
source commit above; its969-byte receipt SHA is
dec2d75c2e49751ff14a9eb94d93aa43583b812683fee8eb42a27b43c6537842.
Current software delivery is `.local/student-runtime-p1/delivery.json`;
the unchanged calibration evidence remains in
`.local/gegi-reconstruction-v1/m3-candidates-dec03/delivery.json`.
Pages deployment47173500680 passed. The updated guide was generated through
tools/build_site.py;42 site tests and local validation passed. The final
tools/check_site.py --url check confirms all1018 live checked files match build
a07a96177345cff1c419370e71a1db52ee64167d2d70b22ca0c7ee9664876398.
The full saved snapshot remains1914 files/538,404,357 bytes; only the guide and
manifest changed. The compact current delivery receipt is
`.local/gegi-reconstruction-v1/corrected-selected-direction-dec03/delivery.json`.
Control PID10852 serves port1278 with source-study preparation and configuration.
The original two-cell direct lattice remains separately published as
`gegi-corrected-direct-calibration-v1`; center calibration remains separate.
Existing primary-clock, setup and prerequisite behavior is retained. No fresh
macOS installation or physical native run is claimed for this interface release.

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
calibration; research exhibits use the existing Pages generator. Do not hand-edit
docs/. The owner has removed routine test, browser, package and publication
checks from the delivery workflow. Preserve the scientific program contracts
and report implemented work separately from actual execution.

Original scientific data, failure evidence and previous complete plans remain.
The [full pre-review progress record](https://github.com/Kunming-CN/END2END_Ge_Simulation/blob/8bf3b17be444abc56fe140b80bdaf1c7d501e734/PROGRESS.md)
and [full pre-review development plan](https://github.com/Kunming-CN/END2END_Ge_Simulation/blob/8bf3b17be444abc56fe140b80bdaf1c7d501e734/tools/NEXT_DEVELOPMENT_PLAN.md)
preserve earlier numerical details, publication receipts and links. Read them
only for a concrete dependency; this file and the revised plan govern current work.
