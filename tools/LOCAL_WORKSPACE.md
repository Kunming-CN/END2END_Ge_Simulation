# Local workspace organization

Double-click `Open_Workspace.cmd` to refresh and open `.local/workspace/index.html`.
It links to saved results, current runs, models, code, references and diagnostics.
Earlier cleanup records remain in `.local/autonomy/cleanup.json`.

## Stable locations

- `models/`, `scenarios/`, `simulation/`, `transport/`, `tools/`: maintained source,
  canonical models and explicit run definitions. Do not rearrange them casually.
- `docs/`: generated public website. Change its generators, not generated pages.
- `Additional_Simulations/` and `2D_GeGI detector Simulation/`: original workspaces
  retained at their current paths because saved references may depend on them.
- `.local/cs137-1m/` and `.local/cs137-1m-native/`: permanent science, not cache.
- `.local/ring-cs137-v1/`: completed ring pilots and 10K transport/native/readout
  science, including original signed signals and failures; permanent.
- `.local/ring-publication-v1/`: full saved export, lossless web derivative and
  retained failed attempts; preserve their receipts, hashes and original bytes.
  Preserve original archives, compact records, inputs, fields and checkpoints.
- `.local/runs/`: ordinary launcher runs. Opening a result is not a resume action.
- `.local/psd-features/<configurationSHA>/bundle` and
  `.local/waveform-acquisition/<configurationSHA>/bundle`: advanced saved-data
  derivatives. The unusable zero-selected-group demos were explicitly removed;
  missing bundles should show unavailable, not trigger another export or simulation.
  Future product outputs follow the planned nonzero-record storage contract with
  count/denominator/identity provenance. Original runs and unique scientific failure
  evidence remain unchanged; a working derivative is not detector-physics validation.
- `.local/reference-docs/`: private documents, including `presentations/`.
- Other `.local/` folders contain development records, publications and diagnostics.
  The workspace index links to the original paths. It does not back up files.

## What stays primary, archived or regenerable

The dashboard leads with direct final response and deposition reports. Its
navigation groups are manually maintained categories, not live worker status.
The historical evidence section is collapsed by default; original paths remain
visible through the inventory and links.

| Class | Exact examples | Treatment |
|---|---|---|
| Permanent science and inputs | `.local/cs137-1m/`, `.local/cs137-1m-native/`, `.local/peak-native-delivery/`, `.local/transport/LBNL/` | Keep original bytes, identities, raw archives, caches and checkpoints |
| Current final derivatives | `.local/native-final-analysis-v3/`, `.local/native-final-report-v2/` | Promote their final results; retain provenance |
| Historical science evidence | `.local/native-final-analysis-v1/`, `-v2/`, `.local/native-final-report-v1/`, unique physical failures | Archive in navigation only; do not relocate hash/path-bound science |
| Disposable development files | Duplicate software archives, browser fixtures and synthetic scratch | Remove only identified copies outside scientific records |
| Regenerable index | `.local/workspace/index.html`, `.local/workspace/inventory.json` | Rebuild with `Open_Workspace.cmd`; these are not scientific records |
| Unclassified or browser scratch | Other `.local/` entries | Inspect dependencies and unique evidence before any cleanup; no deletion by age/name |
