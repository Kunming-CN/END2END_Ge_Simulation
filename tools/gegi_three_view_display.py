"""Public summary of the sealed GeGI range and activity comparisons, without raw observations."""
import csv
from pathlib import Path

PAGE = Path('results/gegi-three-view/index.html')
TITLE = 'GeGI three-view source reconstruction'
POSITIONS = {None: 'Zero Co', (-80, 0, 80): 'Left far', (-40, 0, 40): 'Left near',
             (80, 0, 80): 'Right far', (40, 0, 40): 'Right near'}

# Published aggregates only. Clock rows are committed, pending, settled ms, state.
# Fit rows are Co position (mm), Cs and Co activity (Bq), max residual (counts), status.
CASES = (
    dict(title='Cs-137 and Co-60', observation='f7488fac', scores='937312c0',
         cs=200000, co=32000, position=(-80.0, 0, 80.0),
         clocks=[(41, 0, 5.32944, 'open'), (12, 3, 1.21792, 'open'), (6, 0, 6.766757, 'completed')],
         fits=[
             (None, 166495.589177, 0.0, 7.429431658, 'interior'),
             ((-80, 0, 80), 159695.780937, 48355.181537, 8.693960481, 'boundary'),
             ((-40, 0, 40), 167230.305311, 25911.17884, 17.57784529, 'boundary'),
             ((80, 0, 80), 159695.780937, 30618.20443, 9.351757329, 'boundary'),
             ((40, 0, 40), 161719.727055, 33047.596951, 18.138661976, 'boundary'),
         ]),
    dict(title='Cs-137 only', observation='0bea074e', scores='a0d4fc88',
         cs=200000, co=0, position=None,
         clocks=[(13, 0, 1.32818, 'open'), (5, 0, 3.35476, 'open'), (5, 0, 6.766757, 'completed')],
         fits=[
             (None, 214306.086755, 0.0, 2.515266316, 'interior'),
             ((-80, 0, 80), 180594.202929, 17250.820027, 2.930660825, 'boundary'),
             ((-40, 0, 40), 160037.754285, 43179.915503, 1.923741263, 'boundary'),
             ((80, 0, 80), 171290.434472, 21335.543783, 5.247478779, 'boundary'),
             ((40, 0, 40), 165969.043731, 29392.670755, 1.780514798, 'boundary'),
         ]),
)

STYLE = """
.three-view{font-variant-numeric:tabular-nums}
.three-view .reader-intro{max-width:920px}
.three-view .stage{font-size:14px;letter-spacing:.06em;color:#086d76;font-weight:700;margin:0 0 6px}
.three-view h2{line-height:1.22;margin:0 0 12px}
.three-view h3{line-height:1.25;margin:0 0 8px}
.three-view p{max-width:88ch;margin:8px 0 12px}
.three-view .setup{display:grid;grid-template-columns:1fr 1.14fr;align-items:center;gap:24px}
.three-view figure{margin:0}
.three-view svg{display:block;width:100%;height:auto;background:#f3f8fa;border-radius:9px}
.three-view figcaption,.three-view .muted{font-size:.925rem;color:#455d6d}
.three-view figcaption{margin:8px 0 0}
.three-view .grid{gap:18px;margin:20px 0}
.three-view .trial{border:1px solid #cfdee4;border-radius:9px;padding:16px;min-width:0}
.three-view .trial p{font-size:.94rem}
.three-view table{font-size:.94rem;line-height:1.32}
.three-view thead{background:#eff4f7}
.three-view td,.three-view th{padding:10px 8px}
.three-view .fits td,.three-view .fits thead th:not(:first-child){text-align:right}
.three-view .fits td{white-space:nowrap}
.three-view .fits th[scope=row]{font-weight:500}
.three-view .bar{display:block;background:#e6edf2;height:5px;margin-top:4px;border-radius:3px}
.three-view .bar span{display:block;background:#27678d;height:100%;border-radius:3px}
.three-view .configured{background:#e4f5f0}
.three-view .configured th[scope=row]{font-weight:700;color:#05625f;border-left:3px solid #087b79}
.three-view .limits{padding:14px 18px;background:#fff5e4;border-left:4px solid #b66c13}
.three-view .limits p{margin:0;max-width:none}
.three-view .scroll{overflow:auto}
.three-view .range th{overflow-wrap:normal}
.three-view .range th:first-child{width:14%}
.three-view .range th:nth-child(2){width:19%}
.three-view .range td:nth-child(2){white-space:nowrap}
.three-view .clocks{min-width:510px}
@media(max-width:960px){.three-view .setup,.three-view .grid{grid-template-columns:1fr}.three-view figure{max-width:580px}}
@media(max-width:680px){
.three-view .range thead{position:absolute;width:1px;height:1px;clip-path:inset(50%);overflow:hidden}
.three-view .range,.three-view .range tbody{display:block}
.three-view .range tr{display:grid;grid-template-columns:1fr auto;border-top:1px solid #d7e0e7;padding:12px 0}
.three-view .range tr>*{width:auto!important;border:0;padding:2px 0}
.three-view .range td:nth-child(2)::before{content:"Simulated ";color:#455d6d}
.three-view .range td:last-child{grid-column:1/-1;padding-top:6px}}
@media(max-width:550px){.three-view .panel{padding:14px}.three-view .trial{padding:10px}
.three-view th,.three-view td{padding:8px 4px}.three-view .fits{font-size:.82rem}
.three-view .range{font-size:.94rem}}
@media(max-width:370px){.three-view .trial{padding:10px 0;border:none}.three-view .fits{font-size:.77rem}}
"""

GEOMETRY = """<figure>
<svg viewBox="0 0 600 385" role="img" aria-labelledby="setup-title setup-description" xmlns="http://www.w3.org/2000/svg">
<title id="setup-title">Three detector positions and two source directions in the x–z plane</title>
<desc id="setup-description">In millimetres, A is at (0, 0), B minus at (−120, 120) and B plus at (120, 120).
The two source segments run from x = ±40 at z = 40 to x = ±80 at z = 80. Cesium is at the left near point.</desc>
<g stroke="#c9dbe3" stroke-width="1.3">
<path d="M72 60H552 M72 140H552 M72 220H552 M72 300H552 M72 60V300 M152 60V300 M232 60V300 M312 60V300 M392 60V300 M472 60V300 M552 60V300"/>
</g>
<g font-size="18" fill="#455d6d" text-anchor="middle">
<text x="36" y="29">z (mm)</text><text x="30" y="67">120</text><text x="30" y="147">80</text>
<text x="30" y="227">40</text><text x="30" y="306">0</text>
<text x="72" y="336">−120</text><text x="152" y="336">−80</text><text x="232" y="336">−40</text>
<text x="312" y="336">0</text><text x="392" y="336">40</text><text x="472" y="336">80</text>
<text x="552" y="336">120</text><text x="312" y="370">x (mm)</text></g>
<path d="M232 220L312 300L392 220" fill="none" stroke="#668393" stroke-width="2.5" stroke-dasharray="7 6"/>
<path d="M152 140L232 220 M392 220L472 140" stroke="#087b79" stroke-width="7"/>
<g fill="#087b79" stroke="white" stroke-width="2">
<circle cx="152" cy="140" r="10"/><circle cx="232" cy="220" r="10"/>
<circle cx="392" cy="220" r="10"/><circle cx="472" cy="140" r="10"/></g>
<circle cx="232" cy="220" r="16" stroke="#b66c13" stroke-width="4" fill="none"/>
<g fill="#173c5c"><path d="M56 50h32v20H56z M536 50h32v20h-32z M296 290h32v20h-32z"/>
<path d="M62 75h20l-10 12z M542 75h20l-10 12z M302 285h20l-10-12z"/></g>
<g fill="#173c5c" font-size="20" font-weight="650">
<text x="99" y="51">B−</text><text x="523" y="51" text-anchor="end">B+</text><text x="337" y="289">A</text></g>
<g fill="#065d61" font-size="19" font-weight="600">
<text x="152" y="117" text-anchor="middle">Left far</text><text x="472" y="117" text-anchor="middle">Right far</text>
<text x="204" y="217" text-anchor="end">Left near</text><text x="414" y="217">Right near</text>
<text x="204" y="243" text-anchor="end" fill="#8b510b">Cs-137</text></g>
</svg>
<figcaption>Detector centres (blue) and candidate source segments (teal), all at y = 0. The orange ring marks the fixed Cs-137 position in the activity study. Blue triangles mark each detector’s local +z direction. Symbols are schematic.</figcaption>
</figure>"""

def activity_table(case):
    rows = []
    for point, cs, co, residual, _ in case['fits']:
        attr = ' class="configured"' if point == case['position'] else ''
        rows.append(f'<tr{attr}><th scope="row">{POSITIONS[point]}</th>'
                    f'<td>{cs/1000:.3f}</td><td>{co/1000:.3f}</td>'
                    f'<td>{residual:.3f}<span class="bar" aria-hidden="true">'
                    f'<span style="width:{residual/20:.3%}"></span></span></td></tr>')
    configured = next(fit for fit in case['fits'] if fit[0] == case['position'])
    def error(label, fitted, simulated):
        value = f"{(fitted - simulated) / 1000:+.3f}".replace('-', '−')
        return f"{label} {value} kBq"

    errors = error('Cs-137', configured[1], case['cs'])
    setup = f"Cs-137 {case['cs']/1000:g} kBq"
    if case['position'] is not None:
        setup += f" · Co-60 {case['co']/1000:g} kBq at {POSITIONS[case['position']].lower()}"
        errors += ' · ' + error('Co-60', configured[2], case['co'])
    else:
        setup += ' · Co-60 absent'
    return f"""<article class="trial"><h3>{case['title']}</h3><p>{setup}</p>
<table class="fits" aria-label="Five activity fits for {case['title']}">
<thead><tr><th scope="col">Co model</th><th scope="col">Cs-137<br>kBq</th>
<th scope="col">Co-60<br>kBq</th><th scope="col">Residual<br>counts</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
<p><strong>Errors at the simulated configuration</strong><br>{errors}</p></article>"""


def clock_rows():
    for case in CASES:
        for pose, (total, pending, stop, state) in zip(('A', 'B−', 'B+'), case['clocks'], strict=True):
            yield (f"<tr><th scope=\"row\">{case['title']} · {pose}</th><td>{state.capitalize()}</td>"
                   f"<td>{stop:.5f}</td><td>{total}</td><td>{pending}</td><td>{total-pending}</td></tr>")


def write_study(site):
    """Use the same presentation shell as the other Results pages."""
    from site_restructure import READER_STYLE, write_page

    body = f"""<div class="reader-page three-view">
<header class="reader-intro"><p class="stage">M3–M5 · SIMULATION STUDY</p>
<h1>{TITLE}</h1>
<p>Can three views tell a weak nearby source from a stronger one farther away?
Every available distance interval covered the full search range. In two blind simulations, choosing the smallest count residual would have missed cobalt once and reported it once when it was absent.</p></header>
<section id="geometry" class="panel setup"><div><p class="stage">M3 · GEOMETRY</p>
<h2>Where could the radiation come from?</h2>
<p>The detector records from three positions. View A defines the origin. In views B− and B+, the detector moves 120 mm to either side and 120 mm along z, then rotates 180° about y.</p>
<p>Two interactions in the germanium can constrain a photon’s incoming direction to a Compton cone. The reconstruction keeps every intersection with either source segment. One trigger can have several solutions and still counts as one observation.</p>
<p>Both segments span <strong>56.57 to 113.14 mm</strong> from A. A crossing shows geometric compatibility. Several distances can fit the same trigger.</p>
</div>{GEOMETRY}</section>
<section id="range" class="panel"><p class="stage">M4 · INDEPENDENT DISTANCE TESTS</p>
<h2>How much did the measurements narrow the range?</h2>
<p>Five analyses used four independent sets of simulated signals. The three available distance intervals retained the full search range on both rays and allowed background alone. A point estimate can still be far from the simulated distance.</p>
<table class="range" aria-label="Independent source distances and reconstruction outcomes">
<thead><tr><th scope="col">Signal set</th><th scope="col">Simulated distance</th><th scope="col">Reconstruction from the saved signal</th></tr></thead>
<tbody>
<tr><th scope="row">Paired</th><td>78.14 mm</td><td>The point estimate was 90.51 mm, an error of <strong>+12.37 mm</strong>. The interval retained the full range.</td></tr>
<tr><th scope="row">Cascade</th><td>98.65 mm</td><td>The two-photon cascade analysis retained the full range.</td></tr>
<tr><th scope="row">Matched</th><td>89.29 mm</td><td>The matched background analysis retained the full range. A continuous fit on the <strong>same signal</strong> gave 78.53 mm, an error of <strong>−10.76 mm</strong>, without a distance interval.</td></tr>
<tr><th scope="row">Prediction</th><td>97.68 mm</td><td>View A ended early. The full-record prediction was unavailable.</td></tr>
</tbody></table>
<p class="muted">Signed error is fitted minus simulated distance. These different methods and shared signals do not establish a common resolution or interval coverage.</p></section>
<section id="activity" class="panel"><p class="stage">M5 · TWO BLIND ACTIVITY TESTS</p>
<h2>Can the fit distinguish cobalt from a cesium background?</h2>
<p>Each simulation started with cesium-137 in equilibrium with its daughter barium-137m. One also contained cobalt-60. The analysis used anonymous 34-channel recordings and fitted one pair of activities across the three views for each hypothesis. All five fits were saved before comparison with the source settings.</p>
<p>The highlighted row marks the <strong>simulated configuration</strong>. Activities are in kilobecquerels (kBq). The residual is the largest absolute difference between observed and predicted counts across the available views, training groups and trigger categories. All bars use the same 0–20 count scale.</p>
<div class="grid">{''.join(activity_table(c) for c in CASES)}</div>
<div class="limits"><p><strong>The smallest residual pointed to the wrong conclusion in both cases.</strong>
With cobalt present, zero Co gave 7.429 counts versus 8.694 at the simulated position.
With cobalt absent, right near gave 1.781 counts versus 2.515 for zero Co.
All eight fits with positive cobalt reached the boundary of the training data. Both zero-Co fits were inside it.</p></div>
<p>These two tests cannot establish a detection threshold, an error rate or activity precision. A second analysis of the same recording adds no independent exposure.</p>
<details><summary>Readout times and accepted triggers for each view</summary>
<p>Each view had 6.75676 ms of exposure and a 0.010 ms readout tail. Open views ended at a missing current. Only triggers with enough recorded context entered the fit. A view can be open even with no pending triggers.</p>
<div class="scroll" tabindex="0" role="region" aria-label="Readout intervals">
<table class="clocks"><thead><tr><th scope="col">Simulation and view</th><th scope="col">Readout</th>
<th scope="col">Settled time (ms)</th><th scope="col">Accepted</th><th scope="col">Pending</th><th scope="col">Used</th></tr></thead>
<tbody>{''.join(clock_rows())}</tbody></table></div>
<p>The mixed recording used 56 of 59 accepted triggers. The cesium-only recording used all 23 accepted triggers. Two initial barium currents were unresolved in the mixed case and six in the cesium-only case. Deposits from new cesium families arrived after the readout window in both cases.</p></details>
<details><summary>Saved comparisons and data sources</summary>
<p>Distance comparisons use the paired, cascade, matched, continuous and prediction score records
<code>72e27538</code>, <code>53587001</code>, <code>ccd612d0</code>, <code>0e23163f</code> and <code>71086693</code>, respectively.
The activity data file includes the observation and score identifiers for both blind simulations. Coordinates are in millimetres relative to A.</p>
<p><a href="https://github.com/Kunming-CN/END2END_Ge_Simulation/blob/bf302855e67288917c9f5a1dfd8cd3252221635a/PROGRESS.md">Read the archived study notes on GitHub</a></p></details>
<p><a href="activity-fits.csv" download>Download all 10 activity fits (CSV)</a> · <a href="../../guide.html#gegi-source-studies">Analyze a three-view observation locally</a></p>
</section></div>"""
    write_page(site / PAGE, TITLE + ' · GeSignal', body, 2, extra_style=READER_STYLE + STYLE)
    with (site / PAGE.with_name('activity-fits.csv')).open('w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['observation_id_prefix', 'score_sha256_prefix', 'simulated_cs_Bq', 'simulated_co_Bq',
                         'simulated_co_position', 'co_model', 'co_x_mm', 'co_y_mm', 'co_z_mm',
                         'fitted_cs_Bq', 'fitted_co_Bq', 'max_abs_residual_counts', 'fit_status'])
        for case in CASES:
            for point, cs, co, residual, status in case['fits']:
                writer.writerow([case['observation'], case['scores'], case['cs'], case['co'],
                                 POSITIONS[case['position']], POSITIONS[point], *(point or ('', '', '')),
                                 cs, co, residual, status])
