# Inspect a saved local run without starting calculations

From the repository root in Windows PowerShell:

```powershell
.\Run.cmd status
.\Run.cmd inspect -Name RUN_NAME
.\Run.cmd inspect -Name RUN_NAME -Json
.\Run.cmd resume -Name RUN_NAME -DryRun
```

`inspect` checks supported small LBNL campaigns using PowerShell file reads only.
It does not import Julia, invoke WSL, install dependencies, create a run lock,
write a report, regenerate plots or start/resume any calculation. JSON mode emits
one object on stdout; wrapper diagnostics use stderr. Opening results is separate:
`open` may regenerate the local presentation index, but does not calculate physics.

This inspection is deliberately conservative. Success means a terminal saved run
passed the supported file/configuration checks; it is not permission to execute,
a runtime-readiness check or evidence of experimental accuracy. Missing, partial,
held/inaccessible-lock, source-incompatible and unstable states are reported as
blockers. An absent phase is not evidence of a successfully completed calculation.

A source mismatch can legitimately block reuse of an old completed campaign.
It does not require rerunning that campaign or editing its receipts. Original
results remain available for reading. Actual resume still acquires its own lock
and revalidates inputs; finer interrupted-stage recovery is separate future work.

## Reading inspection results

`terminal_compatible` means the completed run has compatible artifacts, settings
and source versions. A source mismatch can leave some checks incomplete. The
native seed is the expected seed for the saved settings. The JSON detector list
is an array even when a run contains one model.
