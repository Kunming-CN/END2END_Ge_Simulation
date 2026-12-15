# Saved-spectrum display

The current spectrum pages use step histograms, default true logarithmic count
axes, and per-chart Log / Linear controls. This is presentation only: no radiation,
field solving, carrier transport, electronics processing, fitting or smearing runs.

## Current pages and unchanged originals

| Current display | Original source report |
|---|---|
| `docs/spectra/million-truth.html` | `docs/examples/cs137-1m/report.html` |
| `docs/spectra/million-response.html` | `docs/examples/cs137-1m-response/report.html` |
| `docs/spectra/cs137-10k.html` | `docs/examples/cs137-10k/comparison.html` |
| `docs/spectra/pipeline.html` | Six selected saved signals from the four current Cs137 10K cases |

Current homepage/result/detector routes and local workspace links use these new
views. Original reports remain available as explicitly linked archived displays;
their file hashes, numerical downloads, publication receipts and source generators
are unchanged. Old incoming links can still open those unchanged originals.

There are four truth plots, four response overlays, twenty 10k stage spectra and two
million-overview response previews (AK02 and SAP22). The current exact two-model
seal rejects removal of either preview, including rehashed edits. The teaching
route shows six illustrative Cs137 signals;
it is not a spectrum or the complete event population. `teaching_examples.py` and
`teaching_examples.html` read pinned, completed scalar/trace/truth ledgers and full
native charge CSVs, and retain exact identities, signs, units, deposit rows and flags.
The older two-detector gamma report stays in `examples/pipeline.html` as an archive. Time
waveforms, current/preamp/shaper traces, field views and depth diagnostics are not
energy spectra and are not changed. The inspected gallery/supplement captions
contain no further count-versus-energy distributions; no spectrum was invented
from selected waveform examples or repeated numerical variants.

## Exact display semantics

Counts remain raw integer counts per existing bin. Horizontal segments span true
bin edges, not interpolated centres. Log zero-count bins break the path; no
pseudocount is added. Positive runs have vertical boundary edges clipped to the
0.5 display floor, so an isolated narrow bin retains visible sides. The floor is
not a count, and count one remains above it. Linear mode restores zero segments.
The y ceiling includes headroom even for an exact power-of-ten peak.

All energy traces are solid. Independent, keyboard-accessible checkboxes select
the available series, all initially selected. Truth is consistently blue and
accepted peak-ADC energy red; other stages retain distinct colors and their own
labels. Both overlaid populations can be inspected alone. Scale changes and
pipeline model/event changes preserve selection; hiding every series displays an
explicit message. Axis bounds remain fixed across series toggles for comparison.
Without JavaScript the static log chart shows all available series and explains
why its controls are disabled. Responsive endpoints use inward-facing labels.

Presentation aliases standardize the truth/reconstructed labels and colors
without changing the sealed input specs. Original bin arrays, labels and colors
in those input specs remain available for provenance; displayed labels are
`Geant4 deposited-energy truth` and `Accepted peak-ADC reconstructed energy`.

The truth histogram keeps exact-zero events in its separate category; this is
not the same as a bin containing zero events. Negative equivalent energy remains
negative on x. Underflow/overflow, population totals and bins outside a zoom view
remain distinct. Existing 1-keV and 5-keV bins are unchanged. The archived gamma pipeline retains its original 24-bin rule and complete
event/waveform payload. Selected teaching signals preserve the recorded independent
injection calibration and fixed wiring; changing the example cannot retune gain.
Analog plots show only the 600 originally retained samples, without restoring
missing values. The preamp model and saved traces are unchanged.

## Updating the display

Edit `spectrum_plot.py` (static rendering), `spectrum_controls.js` (matching browser
controls), and `spectrum_display.py` (explicit readers and publication adapter).
`build_site.py --restructure` builds these views from the validated saved snapshot,
then updates current navigation. Do not run the original scientific report makers
or hand-edit generated HTML to change chart styling.

`docs/spectra/manifest.json` records input hashes, generator versions, display
settings and generated files. Keep renderer and control sources unchanged
while exporting. A display update uses saved results.
