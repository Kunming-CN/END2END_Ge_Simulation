# Native charge, readout and recovery

`Run.cmd native-readout -Name NAME` generates new native charge for original AK02
IDs 0, 2594, 3950 by default, then runs the existing fixed-injection calibration and noiseless
readout functions. This deliberately selected engineering cohort contains three
primaries, one true zero, two nonzero groups and 91 original deposition rows.
It is not a spectrum/efficiency measurement or calibrated Li CCE result.

`-Detector SAP22` explicitly selects the second checked nominal LBNL detector
and defaults to original IDs 0, 207, 263: three primaries, one true zero, two
groups and 33 complete Ge deposition rows (29 positive and four zero-energy).
Each invocation processes one detector. Use `-Detector AK02` or omit the option
for the default AK02 cohort.

```powershell
.\Run.cmd native-readout -Name example -DryRun
.\Run.cmd native-readout -Name example -StopAfterGroups 1
.\Run.cmd native-readout -Name example -Resume -DryRun
.\Run.cmd native-readout -Name example -Resume
.\Run.cmd native-readout -Name selected -PrimaryIds "0,176,457" -DryRun
.\Run.cmd native-readout -Name selected -PrimaryIds "0,176,457"
.\Run.cmd native-readout -Name selected -Resume
.\Run.cmd native-readout -Name sap-example -Detector SAP22 -DryRun
.\Run.cmd native-readout -Name sap-example -Detector SAP22
.\Run.cmd native-readout -Name sap-selected -Detector SAP22 -PrimaryIds "263,0,207" -DryRun
.\Run.cmd native-readout -Name sap-example -Resume
```

Optional `-PrimaryIds` accepts one quoted CSV of canonical decimal IDs from the
selected detector's checked `cs137-1m` transport contract/cache. It preserves request
order, original identities, seeds, deposition clocks and every raw row, including
zeros. Select up to 8 distinct primaries, 4 pulse groups and 100 complete raw rows,
with at least one nonzero group. The 0/176/457 example has one true zero, two
groups and 61 raw rows, including four zero-energy rows.

The immutable manifest binds the effective selection. Resume verifies its INITIAL
binding, rebuilds the plan from the original checked inputs and validates saved
stages. Any explicitly supplied Detector or PrimaryIds on Resume refuses, including
an identical value. Resume obtains the model from the witnessed saved manifest.
Omission on a new run retains the default cohort and default-mode restrictions;
only the native-readout Julia adapter opts into selected events, with independent
identity, namespace, correspondence and resource checks before cache loading.
The ordinary native charge-only Julia entry remains AK02-only.

One output root is `.local/native-readout-integration-v1/implementation/outputs/NAME`.
Names use 1..24 letters/digits/underscores/hyphens and must fit the Windows path
bound. Existing names require Resume. StopAfterGroups counts newly committed
**electronics** groups (1..2); native charge completes first. Original charge-only
and saved-charge replay modes retain their defaults.

The fixed native settings, source/cache/model bytes, full original primary/row
ledger and frozen `simulation/native_readout_profile.json` are pinned separately.
No profile/physics overrides are accepted by this entry. Calibration uses the
existing synthetic injection, never event truth. Signed charge/current/voltage,
negative segments, native step/endpoint flags and rejected energy nulls survive.
The analog grid is not a waveform-digitizing acquisition. Partial collection and
step caps remain visible; electronics acceptance does not establish collection.

Explicit detector plans independently pin the existing batch configuration,
catalog, prepared geometry, transport contract, model and cached fields. SAP22
retains the original +700 V and contact 1; AK02 retains +500 V and contact 1.
Both use the existing explicit nominal 77 K cache override from original 78 K
model snapshots. SAP22's relative drift include resolves through its unique
canonical catalog hash record and retains its independently frozen bytes.
Rehashing modified local metadata cannot adopt a different model, cache, contact,
temperature or include. Python and the integration-only Julia gate check detector
identity before deserialization/native work; cached bias/temperature, geometry and
field fingerprints are checked again before charge generation.

Charge, calibration and electronics each use existing immutable COMMIT receipts
and separate witnesses. Mandatory progress records bind the manifest and expected
and completed identity lists/counts for every stage. Lost/corrupt reported commits,
missing progress, changed source/cache/runtime, and independently rehashed config
changes refuse before numerical work. Valid commits newer than progress remain
reusable. Complete requires all three stages and the whole primary/zero ledger.
Completed resume and dry-run are read-only and never resolve/probe/start Julia.

Native `charge.json` and exact signed scalar/CSV adapter are co-committed in
`charge/KEY`; `charge/KEY/signals.csv` retains every native sample/group. The
earlier AK02 host cohort had 5,002 samples/group; sample counts depend on the
selected native event and are not forced to this count for SAP22.
Complete scalar records and bounded display traces are in `electronics/KEY`:
the earlier accepted AK02 host run saved 600 display points/group from 50,000 internal analog
samples/group. Independent calibration is in `calibration/DETECTOR`, and the final primary ledger in
`worker/DETECTOR/scalars.jsonl`. Truth deposits remain separate from reconstructed
energy. The fixed entry stops on native failures and retains attempts and logs.
Uncommitted data and missing completion records block automatic reuse. SAP22
event 8413 remains unresolved in its original configuration.

AK02 and SAP22 results, including failed attempts and their original source pins,
remain in `.local/native-readout-integration-v1/`, `.local/m5-close-v1/` and
`.local/m7-sap22-v1/`.
