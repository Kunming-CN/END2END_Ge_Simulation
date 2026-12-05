"""Export the existing library to a public, static site. No physics is rerun."""
import json, os, re, shutil, stat, sys, time
from html import escape
from html.parser import HTMLParser
import hashlib
from pathlib import Path
from urllib.parse import unquote, urlsplit
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_site import MANIFEST, validate
from pipeline_demo import validate_export as validate_pipeline_export
from lithium_report import validate_bundle as validate_lithium_bundle
from export_models import MODELS, ORIGINAL_HASHES, download_files, read_distribution
from render_contacts import (STYLE, SURFACE_NOTE, CATEGORY_NOTE, canonical_catalog,
                             contacts, contact_label, verify_applied_style)

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / 'Additional_Simulations' / 'Visualization_3D'
DESTINATION = ROOT / 'docs'
OUT = ROOT / '.local' / 'site-build'
ALLOWED = {'.html', '.png', '.jpg', '.svg', '.mp4', '.webm', '.csv', '.json', '.md'}
class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.links = []
    def handle_starttag(self, tag, attrs):
        for key, val in attrs:
            if key in ('href', 'src', 'poster') and val:
                u = urlsplit(val)
                if not u.scheme and not u.netloc and u.path:
                    self.links.append(unquote(u.path))
def scrub(s):
    # Public metadata preserves scientific values/hashes, not local machine paths.
    s = s.replace(str(ROOT).replace('\\', '\\\\'), '[project]')
    s = s.replace(str(ROOT), '[project]').replace(ROOT.as_posix(), '[project]')
    return re.sub(r'C:[\\/]+Users[^\n<>"`]*', '[external local input]', s)
def contact_legend(item):
    """Text labels keep the geometry color key usable without color perception."""
    rows = []
    for contact in contacts(item):
        style = STYLE['contact_%02d.vtp' % contact['id']]
        color = ','.join(str(round(value * 255)) for value in style['rgb'])
        swatch = f'<span aria-hidden="true" style="display:inline-block;width:1em;height:1em;background:rgb({color});border:1px solid #354354;margin-right:.4em"></span>'
        rows.append(f'<li>{swatch}{escape(style["color"])} — {escape(contact_label(contact))}</li>')
    detail = f'<p><a href="runs/20260922_suite_v3/01_geometry.png">Open full-size geometry (original scale)</a>. Small point contacts may be difficult to distinguish in thumbnails; use the full-size view and contact labels.</p>'
    return ('<section id="contact-legend"><h2>Geometry contact key</h2><ul>'
            + ''.join(rows) + '</ul><p>Grey-blue: translucent germanium bulk. '
            + CATEGORY_NOTE + ' Names and voltages come from the original model catalog.</p><p>'
            + SURFACE_NOTE + ' The original display-only scale of 1.001 and translation '
            'are retained to reduce coplanar flicker. This key applies to the geometry '
            'illustration; field and signal views retain their own legends.</p>' + detail + '</section>')


def adapt(s, rel, catalog=None):
    s = re.sub(r'<section id="gegi-supplement-link">.*?</section>', '', s, flags=re.S)
    s = re.sub(r'<details><summary>Find this folder in Windows</summary>.*?</details>', '', s, flags=re.S)
    s = re.sub(r'<section><h2>Open (?:any event|an event in ParaView)</h2>.*?</section>', '', s, flags=re.S)
    s = re.sub(r'<p>[^<]*(?:<[^>]+>[^<]*)*?</p>', lambda m: '<p>Desktop ParaView controls are available in the local project; this website shows exported results.</p>' if '.cmd' in m[0] else m[0], s)
    s = s.replace(' interactive events', ' event examples')
    s = s.replace('Interactive event library', 'Saved event examples')
    s = s.replace('href="README.md"', 'href="guide.html"')
    s = s.replace('rotatable geometry', 'exported geometry views')
    s = s.replace('Rotate the detector in ParaView', 'Desktop 3D scene preview')
    s = s.replace('</style>', '#copy{display:none!important}</style>', 1)
    if rel == Path('index.html'):
        note = '<section><h2>Simulation results online</h2><p>Browse 17 detector models, field images, drift movies and pulse comparisons. GeGI also has an interactive, time-resolved strip display. These are precomputed SSD results, not a live solver.</p><a class="button" href="detectors/GeGI_3D/strip_explorer.html">GeGI strip explorer</a><a class="button" href="detectors/GeGI_3D/supplement.html">GeGI supplementary study</a><a class="button" href="https://github.com/Kunming-CN/END2END_Ge_Simulation">Code and project progress</a><a class="button" href="https://github.com/Kunming-CN/END2END_Ge_Simulation/blob/main/simulation/README.md">Run the CPU quickstart</a></section>'
        s = s.replace('<main>', '<main>' + note, 1)
    elif rel == Path('detectors/GeGI_3D/index.html'):
        note = '<section><h2>GeGI supplementary study</h2><p>Earlier notebook results: electric fields, weighting potentials, charge/current, collection maps, charge sharing, depth and temperature studies. This is a separate saved study; its settings must not be assumed identical to every event below.</p><a class="button" href="supplement.html">Open supplementary results</a><a class="button" href="octagon_geometry.png">Octagon geometry illustration</a></section>'
        s = s.replace('<main>', '<main>' + note, 1)
    if rel == Path('index.html'):
        note = '<section><h2>Original SSD models</h2><p><a href="downloads/all-models.zip">Download all 17 original models with includes (ZIP)</a> | <a href="models/README.md">Model distribution guide</a></p><p>Geometry and semiconductor configurations; no numerical field caches or CAD/STL files.</p></section>'
        s = s.replace('<main>', '<main>' + note, 1)
        key = '<section><h2>Two-contact geometry colors</h2><p>Contact 1: orange-red; contact 2: cyan-blue; bulk: translucent grey-blue. Colors identify contact IDs, not doping signs. Contact surfaces do not show physical Li diffusion-layer thickness. GeGI retains its separate channel scheme.</p><p><a href="detectors/AK02/index.html#contact-legend">See the contact key and exact model voltages</a></p></section>'
        s = s.replace('<main>', '<main>' + key, 1)
    if len(rel.parts) == 3 and rel.parts[0] == 'detectors' and rel.name == 'index.html':
        detector = rel.parts[1]
        if detector not in ORIGINAL_HASHES:
            raise ValueError('Unknown detector model: ' + detector)
        note = f'<section><h2>Original SSD model configuration</h2><p><a href="../../models/{detector}.yaml">Exact original YAML</a> | <a href="../../downloads/{detector}.zip">Model ZIP with required includes and metadata</a> | <a href="../../models/catalog.json">Provenance and assumptions</a></p><p>Use the ZIP to keep required include paths intact. These are geometry and semiconductor inputs, not CAD/STL files or numerical field caches. Candidate and reference limitations remain unchanged.</p></section>'
        s = s.replace('<main>', '<main>' + note, 1)
        if detector != 'GeGI_3D':
            catalog = canonical_catalog() if catalog is None else catalog
            s = s.replace('<main>', '<main>' + contact_legend(catalog[detector]), 1)
    if rel == Path('index.html'):
        flow = '<section id="pipeline-example"><h2>From a photon to an ADC result</h2><p>Explore the complete AK02/SAP22 engineering example: energy deposits, electrode charge, current, preamplifier, analog shaping and peak ADC. Every primary and unresolved charge flag remains visible.</p><a class="button" href="examples/pipeline.html">Open the end-to-end example</a><p>Small precomputed sample; synthetic electronics, not a calibrated experimental prediction.</p></section>'
        s = s.replace('<main>', '<main>' + flow, 1)
    elif rel in (Path('detectors/AK02/index.html'), Path('detectors/SAP22/index.html')):
        flow = '<section><h2>Radiation-to-readout example</h2><p><a href="../../examples/pipeline.html">Inspect deposits, charge, preamp, shaping and peak ADC event by event</a>. The engineering example is separate from this earlier saved gallery; original temperatures and settings are retained.</p></section>'
        s = s.replace('<main>', '<main>' + flow, 1)
    if rel == Path("index.html"):
        s = s.replace("<main>", '<main><section><h2>Lithium-region diagnostics</h2><p><a href="lithium/lithium.html">Inspect native diffusion, endpoint signals and grid sensitivity</a>. These diagnostic curves are not calibrated Li collection efficiency; the transition remains grid-sensitive.</p></section>', 1)
    elif rel in (Path("detectors/AK02/index.html"), Path("detectors/SAP22/index.html")):
        s = s.replace("<main>", '<main><section><h2>Charge collection diagnostics</h2><p><a href="../../lithium/lithium.html">Compare geometric contacts, remaining induced signal and Li diffusion</a>.</p></section>', 1)
    if rel == Path("index.html"):
        s = s.replace("<main>", '<main><section><h2>Native lithium response through electronics</h2><p><a href="examples/native-li/comparison.html">Compare four original events with native SSD diffusion, preamp, shaping and ADC</a>. Provisional selected-event demonstration; failed accuracy gates and readout restrictions remain visible.</p></section>', 1)
    return scrub(s)
class NotebookCleaner(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False); self.out = []; self.stack = []; self.skip = 0
    def handle_starttag(self, tag, attrs):
        classes = dict(attrs).get('class', '')
        omit = tag == 'div' and ('jp-CodeMirrorEditor' in classes or 'jp-InputPrompt' in classes or 'jp-OutputPrompt' in classes)
        if tag == 'div':
            self.stack.append(omit)
            if omit: self.skip += 1
        if not self.skip: self.out.append(self.get_starttag_text())
    def handle_endtag(self, tag):
        if not self.skip: self.out.append('</' + tag + '>')
        if tag == 'div' and self.stack:
            if self.stack.pop(): self.skip -= 1
    def handle_data(self, data):
        if not self.skip: self.out.append(data)
    def handle_entityref(self, name):
        if not self.skip: self.out.append('&' + name + ';')
    def handle_charref(self, name):
        if not self.skip: self.out.append('&#' + name + ';')
def native_example_files():
    """Publish completed native-SDK output only; never run calculations here."""
    directory = ROOT / '.local' / 'native-li-example'
    report = json.loads((directory / 'report.json').read_text(encoding='utf-8'))
    if report['status'] != 'completed_provisional_native_example' or report['selected_event_ids'] != [0, 2, 41, 78]:
        raise ValueError('Native example incomplete or selection changed')
    if len(report['cases']) != 14 or report['source_primary_count'] != 100:
        raise ValueError('Native example case census mismatch')
    if report['unprocessed_event_ids'] != [i for i in range(100) if i not in (0, 2, 41, 78)]:
        raise ValueError('Native example omitted-event record mismatch')
    expected_sources = {'run.jl', 'replay.jl', 'readout.jl', 'native_li_example.jl', 'test_native_li_example.jl', 'readout_demo.json'}
    if set(report['source_code_sha256']) != expected_sources:
        raise ValueError('Native example source inventory mismatch')
    for name, expected in report['source_code_sha256'].items():
        if Path(name).name != name or hashlib.sha256((ROOT / 'simulation' / name).read_bytes()).hexdigest() != expected:
            raise ValueError('Native example source changed: ' + name)
    names = ('comparison.html', 'report.json', 'summary.csv', 'signals.csv')
    for name in names:
        f = directory / name
        if f.is_symlink() or not f.is_file():
            raise ValueError('Unsafe/missing native example output: ' + name)
        if name != 'report.json' and hashlib.sha256(f.read_bytes()).hexdigest() != report['artifacts'][name]:
            raise ValueError('Native example output changed: ' + name)
    return directory, names


def build_export():
    verify_applied_style(ROOT)
    OUT.mkdir(exist_ok=True)
    distribution = read_distribution(MODELS)
    model_outputs = download_files(distribution)
    catalog = {item['id']: item for item in json.loads(distribution['catalog.json'])['detectors']}
    for name, data in model_outputs.items():
        target = OUT / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    supplemental = OUT / 'detectors' / 'GeGI_3D'
    supplemental.mkdir(parents=True, exist_ok=True)
    source = ROOT / '2D_GeGI detector Simulation'
    c = NotebookCleaner(); c.feed((source / 'GeGI_3D.html').read_text(encoding='utf-8'))
    nb = scrub(''.join(c.out))
    banner = '<nav style="padding:20px;background:#e8f2fc"><a href="index.html">Back to GeGI results</a> | Supplementary saved notebook; not a live simulation. Original code inputs are omitted. Parameters belong to this earlier study.</nav>'
    nb = re.sub(r'(<body[^>]*>)', r'\1' + banner, nb, count=1)
    (supplemental / 'supplement.html').write_text(nb, encoding='utf-8')
    shutil.copy2(source / 'GeGI_dimension_schematics' / 'corrected_octagon_geometry_3.png', supplemental / 'octagon_geometry.png')
    shutil.copyfile(ROOT / 'tools' / 'site_guide.html', OUT / 'guide.html')
    # Presentation-only import of a completed, internally validated offline bundle.
    pipeline_source = ROOT / '.local' / 'pipeline-showcase'
    validate_pipeline_export(pipeline_source)
    (OUT / 'examples').mkdir(exist_ok=True)
    for name in ('pipeline.html', 'data.json'):
        shutil.copyfile(pipeline_source / name, OUT / 'examples' / name)
    native_dir, native_names = native_example_files()
    (OUT / "examples" / "native-li").mkdir(exist_ok=True)
    for name in native_names:
        shutil.copyfile(native_dir / name, OUT / "examples" / "native-li" / name)
    lithium_source = ROOT / ".local" / "lithium-report"
    lithium_data = validate_lithium_bundle(lithium_source)
    lithium_files = ("lithium.html", "summary.json", "endpoint-audit.csv", "depth-scan.csv", "profiles.csv")
    if "transition_grid" in lithium_data:
        lithium_files += ("transition-profiles.csv", "transition-comparisons.csv")
    if "axis_attribution" in lithium_data:
        lithium_files += ("axes-profiles.csv", "axes-comparisons.csv")
    (OUT / "lithium").mkdir(exist_ok=True)
    for name in lithium_files:
        shutil.copyfile(lithium_source / name, OUT / "lithium" / name)
    queue, done, missing = [Path('index.html')], {Path(name) for name in model_outputs}, []
    special = {Path('guide.html'), Path('detectors/GeGI_3D/supplement.html'), Path('detectors/GeGI_3D/octagon_geometry.png')}
    special.update({Path('examples/pipeline.html'), Path('examples/data.json')})
    done.update({Path('examples/pipeline.html'), Path('examples/data.json')})
    native_paths = {Path("examples/native-li") / name for name in native_names}
    special.update(native_paths); done.update(native_paths)
    special.update(Path("lithium") / name for name in lithium_files)
    done.update(Path("lithium") / name for name in lithium_files)
    while queue:
        rel = queue.pop()
        if rel in done: continue
        done.add(rel)
        f = (LIB / rel).resolve(); dest = OUT / rel
        if rel in special: continue
        if not f.is_relative_to(LIB) or f.suffix.lower() not in ALLOWED:
            raise RuntimeError('Unapproved publication path: ' + str(rel))
        if not f.is_file(): missing.append(str(rel)); continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        if f.suffix == '.html':
            s = adapt(f.read_text(encoding='utf-8'), rel, catalog)
            dest.write_text(s, encoding='utf-8')
            parser = Links(); parser.feed(s)
            for link in parser.links:
                absolute = (dest.parent / link).resolve()
                if not absolute.is_relative_to(OUT): raise RuntimeError('Link escapes site: ' + link)
                queue.append(absolute.relative_to(OUT))
        elif f.suffix == '.json':
            def clean(v):
                if isinstance(v, dict): return {k: clean(x) for k, x in v.items()}
                if isinstance(v, list): return [clean(x) for x in v]
                return scrub(v) if isinstance(v, str) else v
            dest.write_text(json.dumps(clean(json.loads(f.read_text(encoding='utf-8'))), indent=2), encoding='utf-8')
        elif f.suffix == '.md':
            dest.write_text(scrub(f.read_text(encoding='utf-8')), encoding='utf-8')
        else:
            shutil.copy2(f, dest)
    if missing: raise RuntimeError('Missing linked files: ' + repr(missing))
    (OUT / '.nojekyll').touch()
    published = [f for f in OUT.rglob('*') if f.is_file()]
    unexpected = [str(f.relative_to(OUT)) for f in published if f.relative_to(OUT) not in done and f.name != '.nojekyll']
    if unexpected: raise RuntimeError('Stale/untracked site outputs; inspect before publication: ' + repr(unexpected))
    for f in published:
        if f.stat().st_size >= 95 * 1024**2: raise RuntimeError('File too large for normal Git: ' + str(f))
    report = {'files': len(published), 'bytes': sum(f.stat().st_size for f in published),
              'detectors': len(json.loads((LIB / 'catalog.json').read_text())['detectors']),
              'source': 'Existing precomputed library; no numerical simulation rerun',
              'excluded': ['raw caches', 'ParaView states', 'logs', 'manual PDFs', 'photographs', 'slides']}
    (ROOT / '.local' / 'site-build.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2), flush=True)


def remove_generated(folder):
    """Clean generated files, handling Drive read-only attributes, never ACLs."""
    if folder not in (OUT, ROOT / '.local' / 'site-previous') or folder.is_symlink():
        raise RuntimeError('Refusing to clean an unexpected folder')
    def readonly_retry(function, target, error):
        target = Path(target)
        if target.is_symlink() or not target.resolve().is_relative_to(folder.resolve()):
            raise error[1]
        if not isinstance(error[1], PermissionError):
            raise error[1]
        # Windows read-only attributes on our generated directory are not ACLs.
        os.chmod(target, stat.S_IREAD | stat.S_IWRITE)
        function(target)

    for attempt in range(8):
        if not folder.exists():
            return
        try:
            shutil.rmtree(folder, onerror=readonly_retry)
            return
        except PermissionError:
            if attempt == 7:
                raise
            time.sleep(0.5 * (attempt + 1))


def rename_generated(source, destination):
    """Retry temporary Drive/open-handle locks during the validated swap."""
    allowed = {OUT, DESTINATION, ROOT / '.local' / 'site-previous'}
    if source not in allowed or destination not in allowed:
        raise RuntimeError('Unexpected publication move')
    for attempt in range(12):
        try:
            source.rename(destination)
            return
        except PermissionError:
            if attempt == 11:
                raise
            time.sleep(min(0.5 * (attempt + 1), 2.0))



def build_campaign_export(campaign):
    """Add saved results to a checked snapshot; preserve historical gallery bytes."""
    from native_publication import assemble, validate_bundle
    validate(DESTINATION)
    shutil.copytree(DESTINATION, OUT)
    (OUT / MANIFEST).unlink()
    target = OUT / 'examples' / 'cs137-10k'
    if target.exists():
        validate_bundle(target)
        shutil.rmtree(target)
    assemble(campaign, target)
    for page, href in (('index.html','examples/cs137-10k/comparison.html'),
                       ('detectors/AK02/index.html','../../examples/cs137-10k/comparison.html'),
                       ('detectors/SAP22/index.html','../../examples/cs137-10k/comparison.html')):
        file = OUT/page
        text = file.read_text(encoding='utf-8')
        text = re.sub(r'<section id="native-cs137-10k">.*?</section>', '', text, flags=re.S)
        if text.count('<main>') != 1:
            raise ValueError('Unexpected saved page structure: '+page)
        section = ('<section id="native-cs137-10k"><h2>Cs137: 10,000 initial decays per detector</h2>'
                   '<p>Saved AK02/SAP22 cryostat-to-native-charge-to-peak-ADC engineering run. '
                   'All events retained; two native failures and trajectory-limit flags remain visible. '
                   'Nominal geometry and synthetic electronics, not an experimental calibration.</p>'
                   '<a class="button" href="'+href+'">Open 10k comparison, traces and complete response ledgers</a></section>')
        file.write_text(text.replace('<main>', '<main>'+section, 1), encoding='utf-8', newline='\n')

def build_geometry_export(source):
    """Overlay saved Geant4 geometry/events on the validated existing snapshot."""
    from geometry_publication import assemble, validate_bundle
    validate(DESTINATION)
    shutil.copytree(DESTINATION, OUT)
    (OUT/MANIFEST).unlink()
    target = OUT/'examples/cs137-10k-geometry'
    if target.exists():
        validate_bundle(target)
        shutil.rmtree(target)
    assemble(source, target)
    page = OUT/'examples/cs137-10k/comparison.html'
    text = page.read_text(encoding='utf-8')
    text = re.sub(r'<section id="saved-g4-geometry">.*?</section>', '', text, flags=re.S)
    if text.count('<h1>') != 1: raise ValueError('Unexpected comparison title')
    section = ('<section id="saved-g4-geometry" class="note"><h2>Actual Geant4 geometry and all saved events</h2>'
        '<p><a href="../cs137-10k-geometry/geometry.html">Open the rotatable geometry and 10,000-event selector for each detector</a> '
        '| <a href="../cs137-10k-geometry/SOURCE_GEOMETRY.md">Source placement and low-deposition check</a></p>'
        '<p>The point source is centered above the curved Al wall, not a surveyed flat axial lid. '
        'All recorded material STEP chords and track-creation vertices are available; unrecorded paths are not invented. '
        'Exact GDML and run macros are downloadable in the viewer.</p></section>')
    page.write_text(text.replace('<h1>',section+'<h1>',1),encoding='utf-8',newline='\n')
    binding = OUT/'examples/cs137-10k/publication.json'
    metadata = json.loads(binding.read_text(encoding='utf-8'))
    body = page.read_bytes()
    metadata['files']['comparison.html'] = {'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest()}
    metadata['geometry_extension'] = {'manifest_sha256':hashlib.sha256((target/'manifest.json').read_bytes()).hexdigest(),
        'original_response_records_modified':False}
    binding.write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf-8',newline='\n')

def build_hit_view_export(source):
    """Publish a new bounded overlay; preserve all historical simulation bundles."""
    from hit_view_publication import assemble, validate as validate_hits
    validate(DESTINATION)
    shutil.copytree(DESTINATION, OUT)
    (OUT/MANIFEST).unlink()
    target = OUT/'examples/cs137-10k-hits'
    if target.exists():
        validate_hits(target)
        shutil.rmtree(target)
    assemble(source, target)
    page = OUT/'examples/cs137-10k/comparison.html'
    text = page.read_text(encoding='utf-8')
    text = re.sub(r'<section id="saved-ge-hit-overlay">.*?</section>', '', text, flags=re.S)
    if text.count('<h1>') != 1: raise ValueError('Unexpected comparison title')
    section = ('<section id="saved-ge-hit-overlay" class="note"><h2>All Ge-hit events and representative candidates</h2>'
        '<p><a href="../cs137-10k-hits/hit_event_view.html">Overlay every saved Ge-hit event and inspect full-energy / Compton / partial-energy candidates</a></p>'
        '<p>All 121 AK02 and 115 SAP22 positive-Ge primaries. Categories use saved photon ancestry and declared spatial/time criteria, '
        'not calibrated PSD labels. Original all-event records and two native-response failures remain unchanged.</p></section>')
    page.write_text(text.replace('<h1>',section+'<h1>',1),encoding='utf-8',newline='\n')
    binding = OUT/'examples/cs137-10k/publication.json'
    metadata = json.loads(binding.read_text(encoding='utf-8')); body = page.read_bytes()
    metadata['files']['comparison.html'] = {'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest()}
    metadata['hit_view_extension'] = {'manifest_sha256':hashlib.sha256((target/'manifest.json').read_bytes()).hexdigest(), 'original_response_records_modified':False}
    binding.write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf-8',newline='\n')

def build_million_export(source):
    from million_publication import assemble
    validate(DESTINATION)
    shutil.copytree(DESTINATION, OUT); (OUT/MANIFEST).unlink()
    target=OUT/'examples/cs137-1m'
    if target.exists(): raise ValueError('Existing million report must be explicitly reconciled')
    assemble(source,target)
    page=OUT/'examples/cs137-10k/comparison.html'; text=page.read_text(encoding='utf-8')
    if text.count('<h1>')!=1: raise ValueError('Unexpected comparison title')
    section='<section id="million-deposition" class="note"><h2>Completed: one million decays per detector</h2><p><a href="../cs137-1m/report.html">Open 1M deposition spectra, statistics, representative records and archive audit</a></p><p>Geant4 deposition truth only, not SSD/ADC. Original 10k response results below remain unchanged.</p></section>'
    page.write_text(text.replace('<h1>',section+'<h1>',1),encoding='utf-8',newline='\n')
    binding=OUT/'examples/cs137-10k/publication.json'; metadata=json.loads(binding.read_text())
    metadata['files']['comparison.html']={'bytes':page.stat().st_size,'sha256':hashlib.sha256(page.read_bytes()).hexdigest()}
    binding.write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf-8',newline='\n')

def build_native_response_export(source):
    from native_response_publication import assemble
    validate(DESTINATION)
    shutil.copytree(DESTINATION, OUT); (OUT/MANIFEST).unlink()
    target=OUT/'examples/cs137-1m-response'
    if target.exists(): raise ValueError('Existing native-response report must be explicitly reconciled')
    assemble(source,target)
    page=OUT/'examples/cs137-1m/report.html'; text=page.read_text(encoding='utf-8')
    text=re.sub(r'<section id="million-native-response">.*?</section>', '', text, flags=re.S)
    if text.count('<h1>')!=1: raise ValueError('Unexpected million-report title')
    section=('<section id="million-native-response" class="note"><h2>Completed: native SSD and peak-ADC response</h2>'
        '<p><a href="../cs137-1m-response/report.html">Open the full 1M-per-detector Geant4 → SSD → synthetic peak-ADC comparison</a></p>'
        '<p>Engineering response with explicit numerical/input-domain failures and electronics rejects. No calibrated CCE, physical FWHM or measured-spectrum agreement is claimed.</p></section>')
    page.write_text(text.replace('<h1>',section+'<h1>',1),encoding='utf-8',newline='\n')
    binding=OUT/'examples/cs137-1m/publication.json'; metadata=json.loads(binding.read_text(encoding='utf-8'))
    metadata['files']['report.html']={'bytes':page.stat().st_size,'sha256':hashlib.sha256(page.read_bytes()).hexdigest()}
    metadata['native_response_extension']={'publication_sha256':hashlib.sha256((target/'publication.json').read_bytes()).hexdigest(),
        'original_truth_artifacts_modified':False}
    binding.write_text(json.dumps(metadata,indent=2)+'\n',encoding='utf-8',newline='\n')


def normalize_text_outputs(folder):
    # Historical receipts and all native-bundle bytes are already hash-bound.
    for output in folder.rglob('*'):
        if output.relative_to(folder).parts[:2] in (('examples', 'cs137-10k'), ('examples', 'cs137-10k-geometry'), ('examples', 'cs137-10k-hits'), ('examples', 'cs137-10k-rings'), ('examples', 'cs137-1m'), ('examples', 'cs137-1m-response'), ('examples', 'gamma-native'), ('assemblies', 'gegi'), ('results', 'gegi-campaign')):
            continue
        if output.is_file() and output.suffix in {'.html', '.json', '.md', '.svg'}:
            data = output.read_bytes()
            normalized = data.replace(b'\r\n', b'\n')
            if normalized != data: output.write_bytes(normalized)
    # Model metadata is normalized above; package those same published bytes.
    if (folder / 'models/catalog.json').is_file():
        for name, data in download_files(read_distribution(folder / 'models')).items():
            if name.startswith('downloads/'):
                (folder / name).write_bytes(data)


def build_gamma_export(source):
    """Copy a completed frozen showcase onto the checked saved site; no exporter."""
    from gamma_publication import assemble
    validate(DESTINATION)
    shutil.copytree(DESTINATION, OUT)
    (OUT / MANIFEST).unlink()
    assemble(source, OUT / 'examples' / 'gamma-native', replace=True)
    from saved_focus_pages import assemble as assemble_teaching_focus
    if (OUT/'examples/data.json').is_file():assemble_teaching_focus(OUT/'examples')


def install_geometry_delivery():
    """Install the approved lossless derivative into generated staging only."""
    import geometry_web_delivery as delivery
    target = OUT / delivery.PREFIX
    if not target.exists():
        return
    current = json.loads((target/'manifest.json').read_bytes())
    if current.get('kind') == delivery.KIND:
        return
    source = ROOT / '.local/publication-cleanup/geometry'
    delivery.directory(OUT)
    delivery.directory(target)
    delivery.validate(source, check_events=False)
    original = delivery.source_manifest((target/'manifest.json').read_bytes())
    expected = set(original['files']) | {'manifest.json'}
    if delivery.inventory(target) != expected:
        raise ValueError('Unexpected files in staged original geometry')
    retained = delivery.inventory(source)
    for name in sorted(retained):
        destination = target/name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source/name, destination)
    for name in sorted(expected-retained):
        destination = target/name
        if not destination.absolute().is_relative_to(OUT.absolute()):
            raise ValueError('Geometry removal outside generated stage')
        destination.unlink()


def build(campaign=None, geometry=None, hit_view=None, million=None, native_response=None, ssd_geometry=None, restructure=False, gamma_showcase=None, ring_results=None, gegi_results=None, gegi_plane_z_mm=None, gegi_campaign_bundle=None, gegi_digital_example=None, gegi_digital_pairing_study=None, gegi_double_pulse=None, gegi_source_exposure=None, gegi_event_energy=None, gegi_edge_position=None, gegi_pixel_map=None, gegi_fast_gate=None, gegi_readout_validation=None, gegi_pixel_depth=None, gegi_measured_plane=None, gegi_plane_priors=None, gegi_shared_clock=None, gegi_merged_components=None, gegi_weak_strips=None, gegi_plane_intersections=None, gegi_commercial_acquisition=None, gegi_reconstruction=None, planar_three_strip=None):
    """Validate in staging, then replace only the generated publication folder."""
    local = ROOT / '.local'
    local.mkdir(exist_ok=True)
    previous = local / 'site-previous'
    old = None
    def checked_predecessor():
        if gegi_campaign_bundle is not None:
            return validate(DESTINATION,allow_historical_gegi_sources=True)
        return validate(DESTINATION)
    if previous.exists():
        # Reuse this exact checked snapshot in the branch below.
        old = checked_predecessor()
        remove_generated(previous)
    if DESTINATION.is_symlink() or OUT.is_symlink():
        raise RuntimeError('Publication directories must not be symlinks.')
    if (DESTINATION / MANIFEST).exists() and old is None:
        # Protect unknown files and hand edits: fix the source instead of losing work.
        old = checked_predecessor()
    if OUT.exists():
        remove_generated(OUT)
    if any(report is not None for report in (gegi_source_exposure, gegi_event_energy, gegi_edge_position,
                                             gegi_fast_gate, gegi_plane_priors, gegi_shared_clock,
                                             gegi_merged_components, gegi_weak_strips, gegi_plane_intersections,
                                             gegi_commercial_acquisition, gegi_reconstruction)):
        from gegi_digital_display import (attach_edge_position, attach_event_energy, attach_fast_gate, attach_measured_plane,
                                          attach_pixel_depth, attach_source_exposure, render as render_gegi_digital)
        if old is None:
            raise ValueError('Publish the GeGI digital study onto a validated existing site snapshot.')
        shutil.copytree(DESTINATION, OUT)
        (OUT / MANIFEST).unlink()
        from site_canonical_views import prepare
        prepare(OUT)
        if gegi_reconstruction is not None:
            from gegi_reconstruction_display import attach
            attach(OUT, gegi_reconstruction)
        elif gegi_commercial_acquisition is not None:
            from gegi_commercial_acquisition_display import IMAGE, attach
            from gegi_commercial_dual_figure import plot
            # Render only saved spectra, maps and ADC samples into owned staging.
            # Keep the original campaign figure and all scientific inputs intact.
            plot(gegi_commercial_acquisition, OUT / IMAGE)
            attach(OUT, gegi_commercial_acquisition, figure_path=OUT / IMAGE)
        elif gegi_source_exposure is not None:
            attach_source_exposure(OUT, gegi_source_exposure)
        elif gegi_event_energy is not None:
            attach_event_energy(OUT, gegi_event_energy)
        elif gegi_edge_position is not None:
            attach_edge_position(OUT, gegi_edge_position)
        else:
            if gegi_plane_priors is not None:
                from gegi_plane_prior_display import attach
                attach(OUT, gegi_plane_priors)
            elif gegi_plane_intersections is not None:
                from gegi_plane_prior_display import attach_intersections
                attach_intersections(OUT, *gegi_plane_intersections)
            elif gegi_shared_clock is not None:
                from gegi_shared_clock_display import attach
                attach(OUT, gegi_shared_clock)
            elif gegi_merged_components is not None:
                from gegi_merged_component_display import attach
                attach(OUT, *gegi_merged_components)
            elif gegi_weak_strips is not None:
                from gegi_weak_strip_display import attach
                attach(OUT, *gegi_weak_strips)
            else:
                attach_fast_gate(OUT, *gegi_fast_gate, validation_paths=gegi_readout_validation)
            if gegi_pixel_depth is not None:
                attach_pixel_depth(OUT, gegi_pixel_depth)
            if gegi_measured_plane is not None:
                attach_measured_plane(OUT, gegi_measured_plane)
        refresh_saved_presentation(OUT, restructure=True)
        return install_snapshot(old)
    if planar_three_strip is not None:
        from planar_three_strip_publication import assemble as assemble_planar_three_strip
        shutil.copytree(DESTINATION, OUT); (OUT / MANIFEST).unlink()
        assemble_planar_three_strip(planar_three_strip, OUT)
    elif gegi_campaign_bundle is not None:
        from gegi_campaign_publication import install_bundle
        if old is None:
            checked_predecessor()
        shutil.copytree(DESTINATION,OUT);(OUT/MANIFEST).unlink()
        install_bundle(gegi_campaign_bundle,OUT)
    elif gegi_results is not None:
        from gegi_publication import assemble as assemble_gegi
        if old is None:
            validate(DESTINATION)
        shutil.copytree(DESTINATION, OUT); (OUT / MANIFEST).unlink()
        assemble_gegi(gegi_results, OUT, root=ROOT, plane_z_mm=gegi_plane_z_mm)
    elif ring_results is not None:
        from ring_publication import assemble as assemble_rings
        if old is None:
            validate(DESTINATION)
        shutil.copytree(DESTINATION, OUT); (OUT / MANIFEST).unlink()
        assemble_rings(ring_results, OUT / 'examples/cs137-10k-rings')
    elif gamma_showcase is not None:
        build_gamma_export(gamma_showcase)
    elif restructure:
        if old is None:
            validate(DESTINATION)
        shutil.copytree(DESTINATION, OUT); (OUT/MANIFEST).unlink()
    elif ssd_geometry is not None:
        from ssd_geometry_publication import assemble as assemble_ssd_geometry
        if old is None:
            validate(DESTINATION)
        shutil.copytree(DESTINATION, OUT); (OUT/MANIFEST).unlink()
        assemble_ssd_geometry(ssd_geometry, OUT)
    elif native_response is not None:
        build_native_response_export(native_response)
    elif million is not None:
        build_million_export(million)
    elif hit_view is not None:
        build_hit_view_export(hit_view)
    elif geometry is not None:
        build_geometry_export(geometry)
    elif campaign is None:
        build_export()
    else:
        build_campaign_export(campaign)
    from site_canonical_views import prepare
    prepare(OUT)
    if gegi_digital_example is not None:
        target = OUT/'results/gegi-digital'
        target.mkdir(parents=True, exist_ok=True)
        for name in ('event.json', 'signals.png'):
            shutil.copyfile(gegi_digital_example/name, target/name)
    if gegi_digital_pairing_study is not None:
        from gegi_digital_display import attach_pairing_study
        attach_pairing_study(OUT, *gegi_digital_pairing_study)
    if gegi_double_pulse is not None:
        from gegi_digital_display import attach_double_pulse
        attach_double_pulse(OUT, gegi_double_pulse)
    if gegi_pixel_map is not None:
        from gegi_digital_display import attach_dual_source_hit_map
        attach_dual_source_hit_map(OUT, gegi_pixel_map)
    refresh_saved_presentation(OUT, restructure=restructure)
    return install_snapshot(old)


def refresh_saved_presentation(site, *, restructure=True):
    """Use one presentation pass for ordinary and targeted saved-data publication."""
    full_site = (site / 'models/catalog.json').is_file()
    repair_plots = False
    if full_site:
        from site_study_retirement import apply as retire_studies
        from result_web_delivery import materialize_for_build
        retire_studies(site)
        materialize_for_build(site)
        install_geometry_delivery()
    if restructure:
        from saved_focus_pages import upgrade_displays
        upgrade_displays(site)
    from spectrum_display import assemble as assemble_spectra, ROUTES, route_current_pages
    from spectrum_display import teaching_available
    spectrum_sources_ready=all((site / p).is_file() for p,target in ROUTES.items()
                              if target != 'spectra/pipeline.html' or not teaching_available(site))
    if restructure and (site / "models" / "catalog.json").is_file() and not spectrum_sources_ready:
        raise ValueError("Current full-site spectrum sources are incomplete; preserve the previous snapshot")
    if spectrum_sources_ready:
        assemble_spectra(site)
    from viewer_navigation import assemble as assemble_readers, route_current_pages as route_readers
    from site_restructure import apply as apply_site_structure
    # Tiny failure fixtures used by publication tests intentionally omit the model catalog.
    # Real builds still require models/catalog.json in the final validator below.
    if (site / 'models' / 'catalog.json').is_file():
        # A saved native geometry derivative, never a radiation/SSD calculation.
        # Install before navigation so the assembly is a normal supported route.
        from gegi_assembly import publish as publish_gegi_assembly
        publish_gegi_assembly(site)
        apply_site_structure(site)
        from gegi_reconstruction_display import render as render_gegi_reconstruction
        render_gegi_reconstruction(site)
        from gegi_digital_display import render as render_gegi_digital
        render_gegi_digital(site)
        from ring_site import apply as apply_ring_pages
        apply_ring_pages(site)
        if (site/'detectors/GeGI_3D/runs/20260922_suite_v3/events/strip_gap_sharing/channels.csv').is_file():
            from saved_plot_repairs import patch_gallery
            gallery=site/'detectors/GeGI_3D/gallery.html'
            gallery.write_text(patch_gallery(gallery.read_text(encoding='utf-8')),encoding='utf-8',newline='\n')
            repair_plots = True
        from site_video_curation import apply as curate_videos
        video_receipt = curate_videos(site)
        if video_receipt['removed']:
            receipt_path = ROOT/'.local/publication-cleanup/videos.json'
            receipt_path.write_text(json.dumps(video_receipt, indent=2)+'\n', encoding='utf-8', newline='\n')
    if (site / "spectra" / "manifest.json").is_file():
        route_current_pages(site)
        from spectrum_display import finalize as finalize_spectra
        finalize_spectra(site)
    if full_site:
        from result_web_delivery import finalize as finalize_result_delivery
        finalize_result_delivery(site)
    assemble_readers(site)
    if (site / 'viewers/manifest.json').is_file():
        route_readers(site)
    if (site / 'models/catalog.json').is_file():
        from gegi_publication import link_current as link_gegi_results
        link_gegi_results(site)
    from gegi_campaign_publication import link_current as link_gegi_campaign
    link_gegi_campaign(site)
    if full_site:
        from site_routes import legacy_results_links
        legacy_results_links(site)
        from site_canonical_views import apply as apply_canonical_views
        apply_canonical_views(site)
        from site_discovery import assemble as assemble_discovery
        assemble_discovery(site)
    normalize_text_outputs(site)
    if repair_plots:
        # Its input manifest must bind the final normalized catalog bytes.
        from saved_plot_repairs import assemble as assemble_plot_repairs
        assemble_plot_repairs(site)


def build_guide():
    """Generate the maintained guide and its manifest entry, reusing saved assets."""
    from check_site import Links as PageLinks, resolve_reference, reference_kind
    from site_restructure import write_public_guide
    manifest_path = DESTINATION / MANIFEST
    report = json.loads(manifest_path.read_text(encoding='utf-8'))
    guide = DESTINATION / 'guide.html'
    entry = next(row for row in report['files'] if row['path'] == 'guide.html')
    previous = guide.read_bytes()
    if hashlib.sha256(previous).hexdigest() != entry['sha256']:
        raise ValueError('The generated guide has unmanaged edits; preserve them before publishing.')
    pages = {row['path'] for row in report['files'] if row['path'].endswith('.html')}
    fields = dict(page_navigation='page_navigation_checked', download='downloads_checked',
                  media='media_references_checked', metadata='metadata_references_checked',
                  other='other_references_checked')
    def reference_counts(body):
        counts = dict.fromkeys(['local_links_checked', 'resource_references_checked',
                               'fragments_checked', *fields.values()], 0)
        parser = PageLinks(); parser.feed(body.decode('utf-8-sig'))
        for reference in parser.references:
            resolved = resolve_reference('guide.html', reference['url'])
            if resolved is None:
                continue
            url = urlsplit(reference['url'])
            counts['local_links_checked'] += int(not url.scheme and not url.netloc and bool(url.path))
            counts['resource_references_checked'] += 1
            counts[fields[reference_kind(reference, resolved)]] += 1
            counts['fragments_checked'] += int(bool(resolved['fragment'].split(':~:text=', 1)[0])
                                               and resolved['path'] in pages)
        return counts
    write_public_guide(DESTINATION)
    body = guide.read_bytes()
    before, after = reference_counts(previous), reference_counts(body)
    for key in before:
        report[key] += after[key] - before[key]
    entry.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    report['total_bytes'] = sum(row['bytes'] for row in report['files'])
    report['build_id'] = hashlib.sha256(json.dumps(report['files'], sort_keys=True,
        separators=(',', ':')).encode()).hexdigest()
    manifest_path.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8', newline='\n')
    print(json.dumps(dict(generated='guide.html', build_id=report['build_id'],
                         scope='Guide generation and manifest census only; no full-site validation.')))


def install_snapshot(old):
    """Fully validate the generated stage, then use the existing atomic swap."""
    local = ROOT / '.local'
    previous = local / 'site-previous'
    report = validate(OUT, require_manifest=False, require_models=True)
    (OUT / MANIFEST).write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8', newline='\n')
    validate(OUT)
    if old and old['build_id'] == report['build_id']:
        remove_generated(OUT)
        print('Unchanged snapshot; docs/ was not rewritten.', flush=True)
    else:
        moved = DESTINATION.exists()
        if moved:
            rename_generated(DESTINATION, previous)
        try:
            rename_generated(OUT, DESTINATION)
        except Exception:
            if moved:
                rename_generated(previous, DESTINATION)
            raise
        if moved:
            remove_generated(previous)
        print('Replaced docs/ with the validated snapshot.', flush=True)
    summary = {k: v for k, v in report.items() if k != 'files'}
    (local / 'site-build.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2), flush=True)
    return summary


def finish_staged(refresh_readout=False, refresh_presentation=False):
    """Retry a saved stage; optionally refresh the retained-waveform display."""
    paths = (OUT, DESTINATION)
    linked = any(item.is_symlink() or getattr(item, 'is_junction', lambda: False)()
                 for path in paths for item in (path, *path.parents))
    if not OUT.is_dir() or linked:
        raise ValueError('A real generated stage and installed snapshot are required')
    if not (DESTINATION / MANIFEST).is_file() or (ROOT / '.local/site-previous').exists():
        raise ValueError('Inspect the installed snapshot or pending atomic swap before recovery')
    if refresh_presentation:
        from site_canonical_views import prepare, recover_discovery_metadata
        if (OUT / 'canonical-views.json').is_file():
            repairs = recover_discovery_metadata(OUT)
            if repairs:
                print(json.dumps({'recovered_discovery_metadata': repairs}), flush=True)
        prepare(OUT)
        # Repair only the precisely reversible discovery metadata from the
        # interrupted architecture export. Its original body must match the
        # campaign's existing receipt before any generator is allowed to run.
        folder=OUT/'results/gegi-campaign'
        if (folder/'publication.json').is_file():
            record=json.loads((folder/'publication.json').read_bytes())['artifacts']['index.html']
            page=folder/'index.html';raw=page.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=record['sha256']:
                restored=re.sub(r'<meta\s+name="description"[^>]*>|<link\s+rel="canonical"[^>]*>', '', raw.decode('utf-8')).encode('utf-8')
                if len(restored)!=record['bytes'] or hashlib.sha256(restored).hexdigest()!=record['sha256']:
                    raise ValueError('Staged campaign content differs beyond discovery metadata')
                page.write_bytes(restored)
        refresh_saved_presentation(OUT, restructure=True)
        return install_snapshot(validate(DESTINATION))
    if refresh_readout:
        from result_web_delivery import active as result_delivery_active
        if result_delivery_active(OUT):
            # Reuse complete delivered pages after a validator-only correction.
            # Current validation must reproduce every saved spectrum/HTML byte.
            from spectrum_display import GENERATORS, validate as validate_spectra
            from site_discovery import assemble as refresh_discovery
            path = OUT/'spectra/manifest.json'
            before = path.read_bytes()
            metadata = json.loads(before)
            metadata['generators'] = {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
                                      for name in GENERATORS}
            try:
                path.write_text(json.dumps(metadata,indent=2,allow_nan=False)+'\n',encoding='utf-8',newline='\n')
                validate_spectra(OUT,require_current_generators=True,require_home=True)
            except Exception:
                path.write_bytes(before)
                raise
            refresh_discovery(OUT)
            return install_snapshot(validate(DESTINATION))
        # The failed size-bound stage already contains every saved scientific
        # artifact. Refresh only the lossless per-trace delivery and its views.
        from ring_site import apply as refresh_readout_pages
        from spectrum_display import assemble as refresh_spectra, route_current_pages, finalize
        from site_discovery import assemble as refresh_discovery
        from gegi_assembly import publish as refresh_assembly_display
        from gegi_publication import link_current as refresh_historical_gegi
        refresh_spectra(OUT)
        refresh_readout_pages(OUT)
        refresh_assembly_display(OUT)
        refresh_historical_gegi(OUT)
        route_current_pages(OUT)
        finalize(OUT)
        refresh_discovery(OUT)
        normalize_text_outputs(OUT)
    old = validate(DESTINATION)
    return install_snapshot(old)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native-campaign', type=Path, help='Publish saved 10k results onto the validated existing snapshot; no legacy regeneration')
    parser.add_argument('--geometry-events', type=Path, help='Publish saved Geant4 geometry and all recorded events; no physics rerun')
    parser.add_argument('--hit-view', type=Path, help='Publish saved Ge-hit overlay without any simulation')
    parser.add_argument('--million-results',type=Path,help='Publish completed 1M deposition analysis only')
    parser.add_argument('--native-response',type=Path,help='Publish completed 1M native SSD/readout analysis only')
    parser.add_argument('--ssd-geometry',type=Path,help='Publish saved interactive SSD geometry assets only')
    parser.add_argument('--planar-three-strip',type=Path,help='Add completed PLANAR3 SSD and two million-parent source campaigns to the existing detector library')
    parser.add_argument('--restructure',action='store_true',help='Rebuild navigation/hub pages from the validated current snapshot only')
    parser.add_argument('--guide-only',action='store_true',help='Generate only the maintained guide and update its manifest entry')
    parser.add_argument('--gegi-digital-example',type=Path,help='Install a saved strip-readout figure and event data with --restructure')
    parser.add_argument('--gegi-digital-pairing-study',type=Path,nargs='+',metavar='REPORT',help='Add saved pairing counts with --restructure. Supply the fixed-mixture report, then the optional holdout report.')
    parser.add_argument('--gegi-double-pulse',type=Path,help='Publish a completed GeGI double-pulse scan with --restructure')
    parser.add_argument('--gegi-source-exposure',type=Path,help='Refresh only the GeGI Results panel with a completed source exposure')
    parser.add_argument('--gegi-event-energy',type=Path,help='Refresh only the GeGI Results panel with the face-summed energy comparison')
    parser.add_argument('--gegi-edge-position',type=Path,help='Refresh only the GeGI Results panel with a completed edge-position study')
    parser.add_argument('--gegi-pixel-map', type=Path, nargs=2, metavar=('REFERENCE', 'VALIDATION'),
                        help='Add the measured GeGI detector hit map with --restructure. Supply the 0.25 s and 0.05 s receipts.')
    parser.add_argument('--gegi-fast-gate', type=Path, nargs=2, metavar=('ACQUISITION', 'GATE_STUDY'),
                        help='Refresh the GeGI Results panel and guide using the saved fast-feature acquisition and gate study')
    parser.add_argument('--gegi-readout-validation', type=Path, nargs=3, metavar=('PILEUP', 'LOW_ENERGY', 'POSITION'),
                        help='Add saved readout validation summaries with --gegi-fast-gate')
    parser.add_argument('--gegi-pixel-depth', type=Path, nargs=8,
                        metavar=('ISOLATED', 'PAIRED', 'TABLE', 'ACQUISITION', 'JOINT', 'ANGLES', 'KINEMATICS', 'HOLDOUT'),
                        help='Add saved apparent-depth and conditional cone results with --gegi-fast-gate')
    parser.add_argument('--gegi-measured-plane', type=Path, nargs=2, metavar=('EXPOSURE_STUDY', 'FIGURE'),
                        help='Add cumulative measured plane backprojections and counts with --gegi-fast-gate')
    parser.add_argument('--gegi-plane-priors', type=Path, nargs=2, metavar=('PRIOR_STUDY', 'HELDOUT_SCORE'),
                        help='Publish the saved four-block plane-prior comparison, held-out scores and guide')
    parser.add_argument('--gegi-reconstruction', type=Path, metavar='EVIDENCE_DIR',
                        help='Publish the checked five-second GeGI reconstruction evidence')
    parser.add_argument('--gegi-commercial-acquisition', type=Path, metavar='CAMPAIGN_DIR',
                        help='Attach the completed 25-block simultaneous GeGI acquisition, intervals, and figure')
    parser.add_argument('--gegi-plane-intersections', type=Path, nargs='+', metavar='REPORT',
                        help='Attach IMAGE_STUDY LEAVE_TWO_OUT and optionally ANCESTRY CONE_COMPARISON')
    parser.add_argument('--gegi-shared-clock', type=Path, nargs=4,
                        metavar=('MEASURED_STUDY', 'CLOCK_REFERENCE', 'POSITIVE_CONTROL', 'MERGED_WINDOWS'),
                        help='Publish saved GeGI timing counts, pulse controls and merged-trigger examples')
    parser.add_argument('--gegi-merged-components', type=Path, nargs=3,
                        metavar=('COMPONENT_STUDY', 'MERGED_WINDOWS', 'NATIVE_CHARGE'),
                        help='Publish isolated and combined readout controls for the two saved GeGI merged triggers')
    parser.add_argument('--gegi-weak-strips', type=Path, nargs=4,
                        metavar=('ADC_STUDY', 'NATIVE_ENDPOINTS', 'RECORDED_CLOCK', 'ENDPOINT_PAIRING'),
                        help='Publish the fixed weak-strip diagnostic and matched native endpoint comparison')
    parser.add_argument('--gamma-showcase',type=Path,help='Copy a completed hash-checked saved gamma showcase; no scientific work or export')
    parser.add_argument('--ring-results',type=Path,help='Copy complete saved GeRC02/KMRC01 10K results and refresh all four current cases; no computation')
    parser.add_argument('--gegi-results',type=Path,nargs='+',help='Render one or two completed checked GeGI runs onto the saved website; no scientific work')
    parser.add_argument('--gegi-plane-z-mm',type=float,help='Explicit assumed source plane for a two-run comparison; does not infer range')
    parser.add_argument('--gegi-campaign-bundle',type=Path,help='Copy a completed compact formal GeGI campaign public bundle; no analysis or physics')
    parser.add_argument('--finish-staged',action='store_true',help='Fully validate and install an existing generated stage after a publication-only failure; no regeneration')
    parser.add_argument('--refresh-staged-readout',action='store_true',help='With --finish-staged, refresh lossless saved-waveform delivery and its source-bound displays')
    parser.add_argument('--refresh-staged-presentation',action='store_true',help='With --finish-staged, regenerate presentation from the checked saved stage without copying or rerunning science')
    args=parser.parse_args()
    if args.guide_only:
        build_guide()
        sys.exit(0)
    if args.gegi_digital_example and not args.restructure:parser.error('--gegi-digital-example requires --restructure')
    if args.gegi_digital_pairing_study and not args.restructure:parser.error('--gegi-digital-pairing-study requires --restructure')
    if args.gegi_double_pulse and not args.restructure:parser.error('--gegi-double-pulse requires --restructure')
    if args.gegi_pixel_map and not args.restructure:parser.error('--gegi-pixel-map requires --restructure')
    if args.gegi_readout_validation and not args.gegi_fast_gate:
        parser.error('--gegi-readout-validation requires --gegi-fast-gate')
    if args.gegi_pixel_depth and not args.gegi_fast_gate:
        parser.error('--gegi-pixel-depth requires --gegi-fast-gate')
    if args.gegi_measured_plane and not args.gegi_fast_gate:
        parser.error('--gegi-measured-plane requires --gegi-fast-gate')
    if args.gegi_plane_intersections and len(args.gegi_plane_intersections) not in (2, 4):
        parser.error('--gegi-plane-intersections requires IMAGE_STUDY LEAVE_TWO_OUT [ANCESTRY CONE_COMPARISON]')
    if len(args.gegi_digital_pairing_study or ()) > 2:parser.error('--gegi-digital-pairing-study accepts at most two reports')
    if args.refresh_staged_readout and not args.finish_staged:parser.error('--refresh-staged-readout requires --finish-staged')
    if args.refresh_staged_presentation and not args.finish_staged:parser.error('--refresh-staged-presentation requires --finish-staged')
    if sum(x is not None for x in (args.native_campaign,args.geometry_events,args.hit_view,args.million_results,args.native_response,args.ssd_geometry,args.gamma_showcase,args.ring_results,args.gegi_results,args.gegi_campaign_bundle,args.gegi_source_exposure,args.gegi_event_energy,args.gegi_edge_position,args.gegi_fast_gate,args.gegi_plane_priors,args.gegi_shared_clock,args.gegi_merged_components,args.gegi_weak_strips,args.gegi_plane_intersections,args.gegi_commercial_acquisition,args.gegi_reconstruction,args.planar_three_strip)) + int(args.restructure) + int(args.finish_staged)>1: parser.error('Select one publication mode')
    if args.finish_staged:
        finish_staged(refresh_readout=args.refresh_staged_readout,refresh_presentation=args.refresh_staged_presentation)
    else:
        if args.gegi_plane_z_mm is not None and args.gegi_results is None: parser.error('--gegi-plane-z-mm requires --gegi-results')
        build(args.native_campaign,args.geometry_events,args.hit_view,args.million_results,args.native_response,args.ssd_geometry,args.restructure,args.gamma_showcase,args.ring_results,args.gegi_results,args.gegi_plane_z_mm,args.gegi_campaign_bundle,args.gegi_digital_example,args.gegi_digital_pairing_study,args.gegi_double_pulse,args.gegi_source_exposure,args.gegi_event_energy,args.gegi_edge_position,args.gegi_pixel_map,gegi_fast_gate=args.gegi_fast_gate,gegi_readout_validation=args.gegi_readout_validation,gegi_pixel_depth=args.gegi_pixel_depth,gegi_measured_plane=args.gegi_measured_plane,gegi_plane_priors=args.gegi_plane_priors,gegi_shared_clock=args.gegi_shared_clock,gegi_merged_components=args.gegi_merged_components,gegi_weak_strips=args.gegi_weak_strips,gegi_plane_intersections=args.gegi_plane_intersections,gegi_commercial_acquisition=args.gegi_commercial_acquisition,gegi_reconstruction=args.gegi_reconstruction,planar_three_strip=args.planar_three_strip)
