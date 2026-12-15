"""Search metadata for maintained landing pages; never touch saved science bundles."""
import hashlib
import json
import re
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET
import site_routes as routes

SITE_URL = 'https://kunming-cn.github.io/END2END_Ge_Simulation/'
PROJECT_NAME = 'GeSignal'
PROJECT_TITLE = 'GeSignal — HPGe Radiation-to-Readout Simulation'
SITEMAP = 'sitemap.xml'
# Public ownership proof supplied by the owner's Search Console property.
# Retain after verification; it is neither a credential nor a tracking script.
GOOGLE_VERIFICATION = 'wFWyU8uT-Mpj18hGTUOsVugVXg5AlW6TDcfRP2r--RE'
SOFTWARE_LICENSE = Path(__file__).resolve().parents[1] / 'LICENSE'
LEGACY_WITHOUT_SUPPORT = {'186b9008a790683486598e48e6b86ede2b1d9119008c191cc5fed32c955f6afc'}
# Exact deployed predecessor used an implicit head. Search Console rejected it;
# allow only this hash-bound snapshot while the publisher stages the repair.
LEGACY_IMPLICIT_HEAD = {'c257d2f120d5d446664f049af057f085baa2e389fe9b45ba19466bc7d794a858'}
NS = 'http://www.sitemaps.org/schemas/sitemap/0.9'
# Exactly the published snapshot before the navigation milestone. This is an
# admission for checked rollback/staging, never a generic old sitemap allowance.
NAVIGATION_PREDECESSOR = 'c42925be9072fd25c20229539d4351cd5c39aa043c46f1bd27f5c65bcfe6e404'
LANDINGS = {
    'index.html': 'Saved HPGe detector engineering simulations: Geant4/remage radiation deposits, SSD charge transport and electronics readout. Browse results or choose a local workflow.',
    'guide.html': 'Windows and macOS setup for supported local HPGe simulation workflows. Browse saved results or run new radiation, charge and readout simulations.',
    'learn/index.html': 'Follow radiation deposits through SSD electron and hole transport, preamplifier, shaping and peak ADC. Saved engineering examples retain units and limitations.',
    'detectors/index.html': 'Explore saved HPGe detector models, contacts and original configurations. Viewing a model does not establish LBNL execution support or experimental validation.',
    'assemblies/index.html': 'Compare the LBNL modular cryostat and dedicated GeGI cryostat, supported detector configurations, assembly geometry and explicit engineering assumptions.',
    'assemblies/gegi/index.html': 'Inspect the dedicated GeGI cryostat with the exact GeGI_3D detector: measured front layers, nominal side and rear dimensions, materials, coordinate conventions and compatibility limits.',
    'results/index.html': 'Explore saved HPGe studies of source reconstruction, detector readout, Cs-137 spectra and independent activity tests.',
    'results/gegi-three-view/index.html': 'Compare three-view GeGI source geometry, four independent distance tests and two blind Cs-137 and Co-60 activity studies with incomplete readouts.',
    'results/cs137-1m/index.html': 'Saved AK02 and SAP22 Cs137 engineering results, with one million initial decays per detector. No measured-spectrum fit or calibrated charge-collection claim.',
    'results/cs137-10k/index.html': 'Saved four-case Cs137 10K engineering results: AK02, SAP22, GeRC02 Li50min and KMRC01 candidate. Events, spectra, charge/readout and complete ledgers retain every initial decay.',
    'methods/index.html': 'HPGe simulation methods, original model provenance and numerical, calibration and experimental limitations of the saved engineering results.',
    'scenarios/lbnl-cs137/index.html': 'Nominal LBNL cryostat with shared Cs137, Am241, Ba133 and Co60 local workflows, compatible detector choices and saved batch analysis. Legacy AK02/SAP22 CLI support and model viewing are separate.',
}

# Exact saved snapshots must validate before normal restructuring. Each may
# retain only its recorded old descriptions while its content digest matches.
HISTORICAL_DESCRIPTIONS = {
    # Exact saved snapshot before the macOS setup guide was added.
    '5e2a7cdf9dc0fd029c76ae1520cf789113c77265d5a45e99163807eaf9dbf457': {
        'guide.html': 'Windows setup and supported local HPGe simulation workflows. Saved browsing, new radiation runs and private-input engineering examples have separate requirements.',
    },
    # Exact accepted 6db59a35 snapshot before the fourth source was admitted.
    'c51891201950c5e25ce2d2b26760e8f093a0c1f252c5c485e2f879f2bf85800a': {
        'scenarios/lbnl-cs137/index.html': 'Nominal LBNL cryostat with shared Cs137, Am241 and Ba133 local workflows, compatible detector choices and saved batch analysis. Legacy AK02/SAP22 CLI support and model viewing are separate.',
    },
    '7b51300b9a439f311c33b75219758b07fb73e27ad6dbe9ff6ebb5fd300521ca3': {
        'results/cs137-10k/index.html': 'Earlier saved AK02 and SAP22 10k Cs137 engineering campaign, including event and response viewers. This is separate from the current million-decay campaign.',
        'scenarios/lbnl-cs137/index.html': 'Nominal LBNL Cs137 scenario and AK02/SAP22 execution boundaries, source assumptions and detector selection. Additional models require independent integration.',
    },
    '01dfa893e13a2b64652eb2ef86b2b24b4fe91e8a9b7a50b1156c183a75d0f85b': {
        'scenarios/lbnl-cs137/index.html': 'Nominal LBNL scenario with four Control configurations: AK02, SAP22, GeRC02 Li50min and KMRC01 candidate. Legacy AK02/SAP22 CLI support and model viewing are separate.',
    },
}


def landing_descriptions(site):
    site = Path(site)
    canonical_layout = (site / 'canonical-views.json').is_file()
    descriptions = {}
    for path in routes.FIXED:
        record = routes.page_record(path)
        selected = (record['role'] in {'home', 'hub', 'guide', 'dataset', 'assembly'}
                    or record['role'] == 'method' and record['owner'] == 'site_restructure')
        if canonical_layout:
            selected = (selected or record['role'] == 'study' or path in routes.CANONICAL_VIEWS.values()
                        or path == 'results/gegi-campaign/index.html') and path not in routes.CANONICAL_VIEWS
        if selected:
            # Selection belongs to the route registry; descriptions describe
            # those existing content pages without adding wrapper entrances.
            descriptions[path] = LANDINGS.get(path, record['title'] + '. Saved study evidence, original identities, data and methods.')
    for model in routes.CASE_MODELS:
        path = routes.case_result_path(model)
        record = routes.page_record(path)
        if record['role'] != 'case' or record['owner'] != 'ring_site':
            raise ValueError('Discovery case route has no maintained report owner')
        label = 'GeRC02 Li50min' if model == 'GeRC02' else 'KMRC01 candidate' if model == 'KMRC01_candidate' else model
        descriptions[path] = (f'{label} saved 10K Cs137 engineering case: directly readable charge, '
                              'readout, calibration settings and retained data. No measured-spectrum '
                              'fit or calibrated charge-collection claim.')
    catalog = site / 'models/catalog.json'
    if catalog.is_file():
        for item in json.loads(catalog.read_text(encoding='utf-8'))['detectors']:
            ident = item['id']
            if not re.fullmatch(r'[A-Za-z0-9_-]+', ident):
                raise ValueError('Unsafe discovery detector ID')
            path = f'detectors/{ident}/index.html'
            if routes.page_record(path)['role'] != 'detector':
                raise ValueError('Discovery catalog route is not a detector overview')
            descriptions[path] = (
                f'{ident} HPGe model: saved geometry, contact information, field and response galleries, '
                'original configuration and provenance. Model viewing is not experimental validation.')
    return {path: description for path, description in sorted(descriptions.items())
            if (site / path).is_file()}


def canonical(path):
    return SITE_URL + ('' if path == 'index.html' else path)


def sitemap_bytes(paths):
    rows = ''.join(f'  <url><loc>{escape(canonical(path))}</loc></url>\n' for path in sorted(paths))
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="{NS}">\n'
            + rows + '</urlset>\n').encode('utf-8')


def write_landing_metadata(site, path, description):
    page = site / path
    html = page.read_text(encoding='utf-8')
    page.write_text(landing_metadata_html(html, path, description), encoding='utf-8', newline='\n')


def landing_metadata_html(html, path, description):
    """One deterministic metadata transform shared with canonical view generation."""
    # These pages are maintained sources, not hash-bound result presentations.
    html = re.sub(r'<meta\s+name="description"[^>]*>', '', html)
    html = re.sub(r'<link\s+rel="canonical"[^>]*>', '', html)
    html = re.sub(r'<meta\s+name="google-site-verification"[^>]*>', '', html)
    html = html.replace('END2END Ge Simulation', 'GeSignal · HPGe detector simulation')
    if not re.search(r'<head(?:\s[^>]*)?>', html, re.I):
        html, opened = re.subn(r'(<html(?:\s[^>]*)?>)', r'\1<head>', html, count=1, flags=re.I)
        html, closed = re.subn(r'(<body(?:\s[^>]*)?>)', r'</head>\1', html, count=1, flags=re.I)
        if opened != 1 or closed != 1:
            raise ValueError('Maintained discovery page cannot form an explicit head')
    if path == 'index.html':
        html = re.sub(r'<title>.*?</title>', '<title>' + escape(PROJECT_TITLE) + '</title>', html, count=1)
    tags = (f'<meta name="description" content="{escape(description, quote=True)}">'
            f'<link rel="canonical" href="{canonical(path)}">')
    if path == 'index.html':
        tags += f'<meta name="google-site-verification" content="{GOOGLE_VERIFICATION}">'
    if '<title>' not in html:
        raise ValueError(f'Maintained discovery page has no title: {path}')
    html = html.replace('<title>', tags + '<title>', 1)
    return html


def assemble(site):
    """Called only by the saved-data publisher after maintained pages are assembled."""
    site = Path(site)
    descriptions = landing_descriptions(site)
    for path, description in descriptions.items():
        write_landing_metadata(site, path, description)
    (site / SITEMAP).write_bytes(sitemap_bytes(descriptions))
    (site / 'LICENSE').write_bytes(SOFTWARE_LICENSE.read_bytes())


class Metadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.descriptions, self.canonicals, self.verifications = [], [], []
        self.verification_in_head = []
        self.head_closed = self.body_started = False
        self.head_open = False

    def handle_starttag(self, tag, attrs):
        if tag == 'head':
            self.head_open = True
        if tag not in {'html', 'head', 'title', 'meta', 'link', 'style', 'script',
                       'base', 'noscript', 'template'}:
            self.body_started = True
        values = dict(attrs)
        if tag == 'meta' and values.get('name') == 'description':
            self.descriptions.append(values.get('content'))
        if tag == 'link' and values.get('rel') == 'canonical':
            self.canonicals.append(values.get('href'))
        if tag == 'meta' and values.get('name') == 'google-site-verification':
            self.verifications.append(values.get('content'))
            self.verification_in_head.append(self.head_open and not self.head_closed and not self.body_started)

    def handle_endtag(self, tag):
        if tag == 'head':
            self.head_closed = True
            self.head_open = False


def snapshot_identity(site):
    """Recompute the predecessor identity for direct standalone validation."""
    entries = []
    for path in sorted(Path(site).rglob('*')):
        if path.is_file() and path.name != 'site-manifest.json':
            data = path.read_bytes()
            entries.append({'path': path.relative_to(site).as_posix(), 'bytes': len(data),
                            'sha256': hashlib.sha256(data).hexdigest()})
    entries.sort(key=lambda row: row['path'])
    encoded = json.dumps(entries, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(encoded).hexdigest()


def validate(site, snapshot_build_id=None):
    """Optional on historical snapshots; strict once the sitemap is installed."""
    site = Path(site)
    if not (site / SITEMAP).exists():
        if (site / 'models/catalog.json').is_file() or (site / 'LICENSE').is_file():
            raise ValueError('Discovery sitemap is missing from a current publication')
        return
    descriptions = landing_descriptions(site)
    manifest = site / 'site-manifest.json'
    build_id = json.loads(manifest.read_bytes()).get('build_id') if manifest.is_file() else None
    # The complete check_site census can supply the freshly recomputed digest.
    # Direct callers compute it before granting this exact old discovery layout.
    predecessor = build_id == NAVIGATION_PREDECESSOR
    if predecessor:
        identity = snapshot_build_id if snapshot_build_id is not None else snapshot_identity(site)
        predecessor = identity == NAVIGATION_PREDECESSOR
    if predecessor:
        descriptions = {path: description for path, description in descriptions.items()
                        if routes.page_record(path)['role'] != 'case'}
    historical = HISTORICAL_DESCRIPTIONS.get(build_id, {})
    if historical:
        identity = snapshot_build_id if snapshot_build_id is not None else snapshot_identity(site)
        if identity != build_id:
            historical = {}
    has_license = (site / 'LICENSE').is_file()
    if has_license and (site / 'LICENSE').read_bytes() != SOFTWARE_LICENSE.read_bytes():
        raise ValueError('Published software LICENSE differs from maintained source')
    # Full old snapshots may be validated before generation/rollback. New full
    # snapshots and small assembled fixtures must carry the ownership proof.
    legacy = not has_license and build_id in LEGACY_WITHOUT_SUPPORT
    if (site / 'models/catalog.json').is_file() and not has_license and not legacy:
        raise ValueError('Published software LICENSE is missing')
    raw = (site / SITEMAP).read_bytes()
    tree = ET.fromstring(raw)
    urls = [node.text for node in tree.findall(f'{{{NS}}}url/{{{NS}}}loc')]
    expected = [canonical(path) for path in sorted(descriptions)]
    if tree.tag != f'{{{NS}}}urlset' or urls != expected or raw != sitemap_bytes(descriptions):
        raise ValueError('Discovery sitemap differs from maintained landing URLs')
    for path, description in descriptions.items():
        parser = Metadata()
        parser.feed((site / path).read_text(encoding='utf-8'))
        accepted = ([description], [historical[path]]) if path in historical else ([description],)
        if parser.descriptions not in accepted or parser.canonicals != [canonical(path)]:
            raise ValueError(f'Discovery metadata differs: {path}')
        expected = [GOOGLE_VERIFICATION] if path == 'index.html' and has_license else []
        if parser.verifications != expected:
            raise ValueError(f'Google ownership metadata differs: {path}')
        accepted_positions = [[True] * len(expected)]
        if path == 'index.html' and build_id in LEGACY_IMPLICIT_HEAD:
            accepted_positions.append([False])
        if parser.verification_in_head not in accepted_positions:
            raise ValueError(f'Google ownership metadata is outside the head: {path}')
