"""Generate spectrum views from saved histogram files; original reports stay unchanged."""
from __future__ import annotations
import hashlib
import html
import json
import math
import posixpath
import re
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from spectrum_plot import panel, assets, require, validate_spec
import spectrum_plot
from viewer_navigation import ROUTES as VIEWER_ROUTES
ROOT=Path(__file__).resolve().parents[1]
ROUTES={'examples/cs137-1m/report.html':'spectra/million-truth.html',
        'examples/cs137-1m-response/report.html':'spectra/million-response.html',
        'examples/cs137-10k/comparison.html':'spectra/cs137-10k.html',
        'examples/pipeline.html':'spectra/pipeline.html'}
GENERATORS=('tools/spectrum_display.py','tools/spectrum_plot.py','tools/spectrum_controls.js','tools/viewer_navigation.py','tools/viewer_navigation.js','tools/ring_site.py','tools/site_restructure.py','tools/site_routes.py','tools/teaching_examples.py','tools/teaching_examples.html','tools/focused_plots.js','tools/result_web_delivery.py')
TRUSTED_PREVIOUS_MANIFESTS=frozenset({
 # Exact Git HEAD/installed spectrum receipt before PLANAR3 library integration.
 'ee858dc7271c626df0d0a97e31756aac332319e37c8527647131520d978c011e',
 # Exact 8d7c76e snapshot before the five-second GeGI results route.
 'fc67b81ade832f55f2ddf847e01db91f5ec15c141e67a201c046ea7c675c19d5',
 # Exact 5135738 Git receipt before case/archive reading routes changed.
 'a6f6ba6657fc22a667ddc9030019c1e39ede6aaa8d49706cd6a6f62dc0286e0f',
 # Exact c8d4d13 published manifest, checked against Git before student-page changes.
 '060d1ccfa2323b478667baacae700eaacd4e51a7bcab0bde0807b39251456839',
 # Validated local architecture build 65f0e01b, before browser-found fixes.
 '4be6c683787660b6238b226cd8ee914b27261d90645b88325752eb6bb1976d07',
    # Checked saved spectra from the published site before the reader-page redesign.
    '5a9e3568dcbdc568dd74da2b646b2b5bf914f267d4611657240aa2a284cb679b',
    # Exact validated 5b05f590 display before the macOS homepage wording.
    'd5c0843eeb8ec25582c32e3c15f92fbf892efa7cdba354aaea9b9a52199767c3',
    # Exact 4391574 published display before shared viewer navigation changes.
    '9fe651dff2fb607bbe5001c86df0e08211d11adf7d15db026c1957ca9b45542a',
    # Exact completed f4422554 UI stage before approved public payload retirement.
    # Scientific origins stay independently hash-checked below.
    '4ff2441d5f7c6d166d0bc0104b8cd4ea2ab87c7979131d73378d77d916d6590f',
    # Exact 18d6b44 installed/Git snapshot before results/catalog curation.
    # Only its display source binding is historical; every origin stays checked.
    'd7105a3f50cbf150fce520f6075d38f31ccf29efca53850ef0207d92cd93f0ce',
    # Exact 5dfd5fa public/HEAD manifest before the homepage layout refresh;
    # all eleven source pins match that Git snapshot; saved origins stay exact.
    '0b3981c063e7426c5f4fd4a28085964dcd55bc1af3b097425a6c9c1298bd06e6',
    # Exact 376bd39 public/HEAD manifest before event-preserving spectrum links;
    # all eleven generator hashes match that Git snapshot, with origins intact.
    'cbeeee6c95b8c5b8825cd40e15911d076ab845b1c23cc0ebad069454ce722023',
    # Exact checked Git/public snapshot before selected-case spectrum views.
    # Matched to HEAD bytes; saved numerical/source bindings remain mandatory.
    '57f2ca5e1cb8a6e4711e7930670b02a3509f56e0e7e94eafd58f8f77b1f8b12b',
    # Exact 47685df Git/public bytes before the conditional GeGI hub schema.
    '434e98c77f685e7b13cc047a9a9a16696e906962cdd35ccd6988e081abd5978e',
    # Exact bfcb3bb published manifest, byte-matched to installed docs and Git
    # before the GeGI 1M navigation change; all saved input checks remain strict.
    '1577dcb84ad3905fef1ee166abe22ace408acabf78234bc79bdd10ea4615d9af',
    # Exact published59f9d008c4ae Git manifest before the optional campaign route.
    '946b5c71657183f51251a0436d5c42d941bc60fd6e870556293cdfc5df3fb877',
    # Exact cb52f02 Git bytes, before adding dedicated GeGI assembly navigation.
    '937099d8f86014f5c45bd2749fea35a8eb9364832bd3105ac12aced259e70765',
    # Exact accepted0cf58d3 display before restoring both campaign previews.
    '6e6d196150c26650c0b26f209fa2d11aa15f311ead00138785fd45a06c781a7c',
    # Exact accepted 5c21a3e snapshot before the curated teaching update.
    '7451548d76b74a898807739551b7367a6621ae75c818f3d790efde8eb735e255',
    '122e6ee7f6e303decb97181b7a8f4054b9a51f3381c3f9fb30c86f647a471370',
    # Authenticated local 76a8596f stage before browser-found navigation fixes;
    # an intermediate build, not a claim of accepted public publication.
    '36ba63613061e1354d73e6716b528d2cd089eaccea2dd7f090e5633be50326e9',
    # Exact accepted 6db59a35 display before Co60/source download updates.
    '9ff3931b15ad180663874c3482fbfce746fbe3d194bb8bb66fb84b9bcc912259'})

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
LOADED_GENERATORS={rel:sha(ROOT/rel) for rel in GENERATORS}
require(LOADED_GENERATORS['tools/spectrum_plot.py']==spectrum_plot.SOURCE_SHA256,
        'Spectrum renderer source changed after import')

def require_frozen_sources():
    require(LOADED_GENERATORS=={rel:sha(ROOT/rel) for rel in GENERATORS},
            'Spectrum sources changed after import; restart export with frozen sources')
def read(path): return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def digest(value): return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def write_if_changed(path,text):
    data=text.encode('utf-8'); path=Path(path)
    if not path.exists() or path.read_bytes()!=data:
        path.parent.mkdir(parents=True,exist_ok=True); path.write_bytes(data)

def series(hist,label,color):
    return {'label':label,'color':color,'counts':hist['counts'],'total':hist['total'],
            'underflow':hist['underflow'],'overflow':hist['overflow'],'exact_zero':hist.get('exact_zero',0)}

def specification(key,title,edges,rows,view,xlabel='Energy (keV)',note=''):
    return validate_spec({'key':key,'title':title,'edges':edges,'series':rows,'view':view,
                          'xlabel':xlabel,'note':note})

def response_specs(site):
    data=read(site/'examples/cs137-1m-response/histograms.json'); result=[]
    for model in ('AK02','SAP22'):
        h=data[model]['deposited_truth']; n=len(h['counts'])
        other=data[model]['reconstructed_accepted']
        require(all(h[k]==other[k] for k in ('lower_keV','upper_keV','width_keV')) and len(other['counts'])==n,'Overlay histogram edge definitions differ')
        edges=[h['lower_keV']+i*h['width_keV'] for i in range(n+1)]
        rows=[series(h,'Geant4 deposited-energy truth','#406090'),
              series(data[model]['reconstructed_accepted'],'Accepted peak-ADC reconstructed energy','#b05040')]
        for lo,hi in ((0,750),(620,680)):
            result.append(specification(f'response-{model}-{lo}',f'{model}: {lo}-{hi} keV',edges,rows,[lo,hi],
                note='1 keV bins [lower, upper). Raw pulse-group counts from 1,000,000 initial decays/model. Native failures and electronics rejects are not inserted into the accepted spectrum.'))
    return result

def truth_specs(site):
    data=read(site/'examples/cs137-1m/histograms.json'); result=[]
    for model in ('AK02','SAP22'):
        for pop,label in (('per_initial_decay','per initial decay'),('per_isolated_group','per isolated group')):
            h=data[model][pop]
            result.append(specification(f'truth-{model}-{pop}',f'{model}: deposition {label}',h['edges_keV'],
                [series(h,'Geant4 deposition truth','#116a92')],[h['edges_keV'][0],h['edges_keV'][-1]],
                xlabel='Ge deposition truth Edep (keV)',note='1 keV bins [lower, upper); exact-zero energy is a separate category. Counts are not normalized per decay.'))
    return result

STAGES=(('deposited_per_decay','Deposited energy / initial decay (includes zeros)'),
        ('deposited_per_group','Deposited energy / all groups (includes native failures)'),
        ('native_terminal_charge','Native signed terminal charge / successful native group'),
        ('analog_shaped_equivalent','Analog shaped peak / successful native group'),
        ('accepted_peak_ADC','Accepted peak-ADC energy / pulse'))

def sparse_stage(data,stage):
    require(data['width_keV']==5,'Unexpected sparse histogram width')
    edges=list(range(-1000,4001,5)); counts=[0]*1000; under=over=0; occupied=[]; seen=set()
    for row in data['bins']:
        if row['stage']!=stage: continue
        i=row['bin']; require(type(i) is int and i not in seen,'Duplicate or invalid sparse bin'); seen.add(i)
        count=row['count']; require(type(count) is int and count>0,'Invalid sparse count')
        if i==-1:
            require(row['lower_keV'] is None and row['upper_keV']==-1000,'Invalid underflow'); under=count
        elif i==1000:
            require(row['lower_keV']==4000 and row['upper_keV'] is None,'Invalid overflow'); over=count
        else:
            require(0<=i<1000 and row['lower_keV']==edges[i] and row['upper_keV']==edges[i+1],'Sparse edges disagree with bin ID')
            counts[i]=count; occupied.append(i)
    hist={'counts':counts,'underflow':under,'overflow':over,'total':sum(counts)+under+over}
    lo=min([0]+[edges[i] for i in occupied]); hi=max([10]+[edges[i+1] for i in occupied])
    return edges,hist,[lo,hi]

def tenk_specs(site):
    result=[]
    from ring_site import ring_manifest, RING_MODELS, RING_FOLDER
    models=('AK02','SAP22') + (RING_MODELS if ring_manifest(site) else ())
    for model in models:
        base=RING_FOLDER if model in RING_MODELS else 'examples/cs137-10k'
        data=read(site/f'{base}/{model}/response/histograms.json')
        for stage,label in STAGES:
            edges,hist,view=sparse_stage(data,stage)
            result.append(specification(f'tenk-{model}-{stage}',f'{model}: {label}',edges,
                [series(hist,label,'#17334b')],view,xlabel='Energy / equivalent energy (keV)',
                note='5 keV bins [lower, upper). Raw counts with stage-specific populations; deposited-per-decay includes zero-energy decays. Negative equivalent-energy bins remain negative on x.'
                + (' KM raw native charge stays negative; the electronics uses fixed -1 wiring and independent negative-injection calibration.' if model=='KMRC01_candidate' else '')))
    return result

def pipeline_specs(site):
    data=read(site/'examples/data.json'); result=[]
    for m in data['models']:
        truth=[e['deposited_energy_keV'] for e in m['events']]
        reco=[e['reconstructed_energy_keV'] for e in m['events'] if e['accepted']]
        require(all(type(v) in (int,float) and math.isfinite(v) and v>=0 for v in truth+reco),'Unsupported saved pipeline energy')
        upper=max([data['settings']['energy_keV']]+truth+reco)*1.04 or 1; n=24
        def counts(values):
            a=[0]*n
            for v in values: a[max(0,min(n-1,math.floor(v/upper*n)))]+=1
            return a
        rows=[]
        for values,label,color in ((truth,'Edep - all primaries','#007e83'),(reco,'Erec - accepted only','#bd6b17')):
            rows.append({'counts':counts(values),'label':label,'color':color,'total':len(values),'underflow':0,'overflow':0,'exact_zero':0})
        s=specification('pipeline-energy',m['model_id']+': deposited vs reconstructed energy',
            [i*upper/n for i in range(n+1)],rows,[0,upper],note='Original 24-bin display rule retained. Truth includes zero-deposit primaries; reconstructed energy contains accepted events only. Low-statistics engineering example, not measured resolution.')
        s['model_id']=m['model_id'];result.append(s)
    return result

def rewrite_links(text,source_page,destination_page):
    def replace(match,preserve_original=False):
        url=html.unescape(match.group(2)); parts=urlsplit(url)
        if parts.scheme or parts.netloc or not parts.path or parts.path.startswith('/'):
            return match.group(0)
        target=posixpath.normpath(posixpath.join(posixpath.dirname(source_page),parts.path))
        if not preserve_original:
            # The 200-primary bare-gamma archive is a separate study from the
            # current six Cs137 10K examples, so it has no same-study alias.
            if target != 'examples/pipeline.html':
                target=ROUTES.get(target,target)
            target=VIEWER_ROUTES.get(target,target)
        relative=posixpath.relpath(target,posixpath.dirname(destination_page) or '.')
        value=urlunsplit(('', '',relative,parts.query,parts.fragment))
        return match.group(1)+html.escape(value,quote=True)+match.group(3)
    def opening_tag(match):
        tag=match.group(0)
        # Read attribute names with quoted values as complete tokens. A marker
        # inside a class/title value is not an archive instruction.
        names=re.findall(r'\s([^\s=<>/]+)(?:\s*=\s*(?:"[^"]*"|\'[^\']*\'|[^\s>]+))?',tag)
        archive=bool(re.match(r'<a\b',tag,re.I)) and 'data-original-report' in {name.lower() for name in names}
        return re.sub(r'(href=["\'])([^"\']*)(["\'])',lambda href:replace(href,archive),tag)
    # Marked archives still need path rebasing when their report is displayed in
    # another folder; only substitution of the scientific record is bypassed.
    return re.sub(r'<[A-Za-z](?:[^<\'">]|"[^"]*"|\'[^\']*\')*>',opening_tag,text)

def replace_plots(text,specs,figures=False):
    expression=r'<figure>.*?</figure>' if figures else r'<svg\b[^>]*>.*?</svg>'
    matches=list(re.finditer(expression,text,re.S)); require(len(matches)==len(specs),'Unexpected original spectrum plot inventory')
    for match,spec in reversed(list(zip(matches,specs))):
        text=text[:match.start()]+panel(spec)+text[match.end():]
    return text

def add_at_end(text,content):
    index=text.rfind('</body>')
    if index<0: index=text.rfind('</html>')
    return text[:index]+content+text[index:] if index>=0 else text+content

def pipeline_page(text,specs):
    legacy=r'<div class="legend"><span id="truth-legend">[^<]*</span><span id="rec-legend">[^<]*</span></div>'
    require(len(re.findall(legacy,text))==1,'Original pipeline legend changed')
    text=re.sub(legacy,'',text,count=1)
    original=r'<svg id="histogram"[^>]*></svg>'
    require(len(re.findall(original,text))==1,'Original pipeline histogram missing')
    data={s['model_id']:s for s in specs}
    payload=json.dumps(data,ensure_ascii=True,separators=(',',':'),allow_nan=False).replace('<','\\u003c')
    replacement=panel(specs[0])+'<script id="pipeline-spectrum-specs" type="application/json">'+payload+'</script>'
    text=re.sub(original,lambda _:replacement,text,count=1)
    start=text.index('    const a=bins(truth),b=bins(rec),svg=$("histogram")')
    end=text.index('    put("truth-legend"',start)
    end=text.index('\n',end)+1  # Remove the duplicate legacy legend updates too.
    new='''    const a=bins(truth),b=bins(rec);
    const display=JSON.parse($("pipeline-spectrum-specs").textContent)[m.model_id];
    if(max!==display.view[1] || a.some((v,i)=>v!==display.series[0].counts[i]) || b.some((v,i)=>v!==display.series[1].counts[i]))throw Error("Saved pipeline spectrum bins differ");
    window.SpectrumUI.update("pipeline-energy",display);
'''
    text=text[:start]+new+text[end:]
    needle='<script>\n"use strict";'
    require(text.count(needle)==1,'Original pipeline script anchor changed')
    return text.replace(needle,assets()+needle,1)

READERS={'spectra/million-truth.html':truth_specs,'spectra/million-response.html':response_specs,
         'spectra/cs137-10k.html':tenk_specs,'spectra/pipeline.html':pipeline_specs}
DATA_SOURCES=('examples/cs137-1m/histograms.json','examples/cs137-1m-response/histograms.json',
              'examples/cs137-10k/AK02/response/histograms.json','examples/cs137-10k/SAP22/response/histograms.json','examples/data.json')
RECEIPTS=('examples/cs137-1m/publication.json','examples/cs137-1m-response/publication.json','examples/cs137-10k/publication.json')

def source_inventory(site, *, legacy_teaching=True):
    from ring_site import source_files
    reports=tuple(path for path,target in ROUTES.items()
                  if legacy_teaching or target!='spectra/pipeline.html')
    data=tuple(path for path in DATA_SOURCES if legacy_teaching or path!='examples/data.json')
    return reports+data+RECEIPTS+source_files(site)

def case_context(rows,page):
    from ring_site import CASE_VARIANTS
    from site_routes import case_result_path, event_view_path, spectrum_path, relative_url
    return {row['model']:{'study':'cs137-10k','model':row['model'],'variant':CASE_VARIANTS[row['model']],'label':row['label'],
        'result':relative_url(case_result_path(row['model']),page),
        'files':relative_url(case_result_path(row['model'])+'#data-files',page),
        'events':relative_url(event_view_path(row['model']),page),
        'spectrum':relative_url(spectrum_path(row['model']),page)} for row in rows}

def spectrum_focus(rows,page,context=None,prefix='tenk'):
    payload=json.dumps(context or case_context(rows,page),ensure_ascii=True,separators=(',',':')).replace('<','\\u003c')
    return ('<style>[data-spectrum-model][hidden]{display:none!important}.spectrum-selection{margin:18px 0}#spectrum-case{font:inherit;max-width:100%;padding:8px}</style>'
        '<div class="spectrum-selection"><label>Detector case <select id="spectrum-case" data-prefix="'+prefix+'">'
        +''.join('<option value="'+html.escape(row['model'],quote=True)+'">'+html.escape(row['label'])+'</option>' for row in rows)
        +'<option value="compare">Compare all '+str(len(rows))+' detector cases</option></select></label>'
        '<p id="spectrum-focus" role="status" aria-live="polite">Selected case: '+html.escape(rows[0]['label'])+'.</p>'
        + ('<p id="spectrum-return-context" hidden><a id="spectrum-return-event"></a> · <a id="spectrum-return-3d">This event in 3D</a></p>' if prefix=='tenk' else '') + '</div>'
        '<noscript><p>JavaScript enables detector selection. All saved detector cases are listed below.</p></noscript>'
        '<script id="spectrum-case-context" type="application/json">'+payload+'</script>')

def four_detector_spectra(site,specs):
    from ring_site import cases
    from site_routes import page_navigation, case_result_path, relative_url
    from result_web_delivery import ledger_archive_html
    rows=cases(site)
    require(len(rows)==4 and len(specs)==len(rows)*len(STAGES),'Four-detector spectrum inventory differs')
    body=('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
          '<title>Four-detector Cs137 10K spectra · GeSignal</title>'
          '<style>body{font:16px/1.5 system-ui;color:#173047;background:#f6f8fa;margin:0}main{max-width:1120px;margin:auto;padding:20px}'
          'h1,h2{overflow-wrap:anywhere}details{margin:12px 0;padding:12px;border:1px solid #d7e0e7;border-radius:8px;background:white}'
          'summary{cursor:pointer;font-weight:600}a{color:#075e9b}a:focus-visible,summary:focus-visible{outline:3px solid #f8ad30}'
          'section{margin:28px 0}figure{max-width:100%}select{font:inherit;padding:8px;max-width:100%}.error{color:#a12720}</style></head><body><main>'
          +page_navigation('spectra/cs137-10k.html',dataset='tenk')+'<h1>Cs137 · 10K stage spectra</h1>'
          '<p>10,000 initial Cs137 decays per detector, including zero-Ge events. Each stage has its own counted population; '
          'native failures remain unknown and electronics rejects are excluded from accepted ADC energy. '
          'Raw counts, 5 keV bins, default Log with optional Linear. No simulations run here.</p>'
          +spectrum_focus(rows,'spectra/cs137-10k.html'))
    for i,row in enumerate(rows):
        c=row['counts'];base='../'+row['base'];model=row['model']
        body+=('<section id="tenk-'+model+'" data-spectrum-model="'+model+'"><h2>'+html.escape(row['label'])+'</h2><p>'+html.escape(row['note'])+'</p><p>'
               + f'{c["zero_deposit_primaries"]:,} zero-Ge decays; {c["groups"]:,} groups; {c["accepted"]:,} accepted; '
               + f'{c["native_failed_groups"]:,} native failures; {c["readout_rejected"]:,} electronics rejects.</p><p>'
               + f'<a data-spectrum-case-link="result" data-case-model="{model}" data-base-href="{relative_url(case_result_path(model),"spectra/cs137-10k.html")}" href="{relative_url(case_result_path(model),"spectra/cs137-10k.html")}">Charge and readout</a> · <a href="{base}/response/histograms.json">Exact bins</a> · '
               + ledger_archive_html(f'{base}/response/ledgers.zip','spectra/cs137-10k.html')+'</p>')
        for (stage,label),spec in zip(STAGES,specs[i*len(STAGES):(i+1)*len(STAGES)],strict=True):
            if stage in ('deposited_per_group','accepted_peak_ADC'):
                body+='<div class="main-spectrum"><h3>'+html.escape(label)+'</h3>'+panel(spec)+'</div>'
            else:
                body+='<details><summary>'+html.escape(label)+'</summary>'+panel(spec)+'</details>'
        body+='</section>'
    return (body+'<p>Nominal source/mounting, isolated electronics windows and synthetic injection calibration. '
            'No calibrated Li CCE, physical energy resolution or measured-spectrum fit is claimed.</p>'
            '<details><summary>Display provenance and original report</summary><p><a href="manifest.json">Display provenance</a> · '
            '<a data-original-report href="../examples/cs137-10k/comparison.html">Original AK02/SAP22 report (archive)</a></p></details>'
            +assets()+'</main></body></html>\n')

def display_navigation(text,original,destination):
    """Replace known presentation blocks, retaining scientific prose and files."""
    extra=''
    if destination.startswith('spectra/million-'):
        matches=list(re.finditer(r'<nav>.*?</nav>',text,re.S))
        require(len(matches)==1,'Original million-report navigation changed')
        old=matches[0].group(0)
        text=text[:matches[0].start()]+text[matches[0].end():]
        if destination=='spectra/million-truth.html':
            files=re.findall(r'<a href="([^\"]+)">([^<]+)</a>',old)
            files=[(path,label) for path,label in files if not path.startswith('../')]
            require(len(files)==5,'Original truth file navigation changed')
            extra+='<section id="data-files"><h2>Data and settings</h2><p>'+ ' · '.join(
                '<a href="'+path+'">'+label+'</a>' for path,label in files)+'</p></section>'
            link='<p><a href="../cs137-1m-response/report.html">Open the full 1M-per-detector Geant4 → SSD → synthetic peak-ADC comparison</a></p>'
            require(text.count(link)==1,'Original truth response link changed')
            text=text.replace(link,'',1)
        # These inherited examples belong to a separate saved campaign. They
        # never enter the 1M local-view menu.
        extra+='<section id="other-datasets"><h2>Related study · Cs137 10K</h2><p>Switch to the earlier, independent Cs137 10K study: '
        extra+='<a href="../cs137-10k/comparison.html">10K stage spectra</a> · '
        extra+='<a href="../../viewers/events.html?model=AK02&amp;view=positive">10K radiation events (AK02 initially)</a>. '
        extra+='These event records are not from the million-decay campaign.</p></section>'
    elif destination=='spectra/pipeline.html':
        # The saved teaching reader already has the previous display header.
        old=r'<div style="padding:12px 24px;background:#fff;color:#173047"><a href="../index.html">GeSignal home</a><nav aria-label="Primary".*?</nav></div>'
        text,n=re.subn(old,'',text,count=1,flags=re.S)
        require(n==1,'Original teaching header changed')
        context=r'<section class="dataset-context" aria-label="Saved dataset"[^>]*>.*?</section>'
        text,n=re.subn(context,'',text,count=1,flags=re.S)
        require(n==1,'Original teaching dataset navigation changed')
        text,n=re.subn(r'<a href="(?:../index.html|../results/index.html#teaching)">← (?:Detector library|Teaching dataset)</a>','',text,count=1)
        require(n==1,'Original teaching return navigation changed')
    else:
        from site_routes import case_result_path, relative_url
        for section_id in ('saved-g4-geometry','saved-ge-hit-overlay','million-deposition'):
            expression=r'(<section id="'+section_id+r'"[^>]*>)(.*?)(</section>)'
            found=re.search(expression,text,re.S)
            require(found is not None,'Original 10K presentation section changed: '+section_id)
            body=found.group(2)
            if section_id=='saved-g4-geometry':
                body,n=re.subn(r'<a href="../cs137-10k-geometry/geometry.html">[^<]+</a> \| ','',body,count=1)
            else:
                body,n=re.subn(r'<p><a href="[^\"]+">[^<]+</a></p>','',body,count=1)
            require(n==1,'Original 10K presentation link changed: '+section_id)
            text=text[:found.start(2)]+body+text[found.end(2):]
        for model in ('AK02','SAP22'):
            old='href="'+model+'/response/summary.html"'
            require(text.count(old)==1,'Original 10K response entry changed')
            text=text.replace(old,'href="'+relative_url(case_result_path(model),original)+'"',1)
    return add_at_end(text,extra) if extra else text

def compact_source_tables(text):
    """Shorten only displayed source-energy text; retain exact rows and originals."""
    def table(match):
        original=match.group(0)
        if 'Actual source family keV' not in original: return original
        def row(found):
            value=html.unescape(found.group(2))
            try: number=float(value)
            except ValueError: return found.group(0)
            require(math.isfinite(number),'Invalid source-family energy')
            return found.group(1)+'<span title="'+html.escape(value,quote=True)+'">'+format(number,'.6g')+'</span>'+found.group(3)
        concise=re.sub(r'(<tr><td>)([^<]+)(</td>)',row,original)
        return ('<details class="source-families"><summary>Source-family classification counts</summary>'
                '<p>Source-family energies are shown to six significant digits. Every saved row and count is retained; '
                'nearby displayed energies can belong to distinct saved rows.</p>'+concise+
                '<details class="source-precision"><summary>Full-precision source energies and original counts</summary>'+original+'</details></details>')
    return re.sub(r'<table\b[^>]*>.*?</table>',table,text,flags=re.S)

def million_case_page(text,destination):
    """Keep the two saved runs separate and show the selected detector's plots."""
    truth=destination=='spectra/million-truth.html'
    title='Cs137 · 1,000,000 initial decays per detector · '+('deposition spectra' if truth else 'response spectra')
    text,n=re.subn(r'<title>.*?</title>','<title>'+title+'</title>',text,count=1,flags=re.S)
    require(n==1,'Million-report title changed')
    text,n=re.subn(r'<h1>.*?</h1>','<h1>'+title+'</h1>',text,count=1,flags=re.S)
    require(n==1,'Million-report heading changed')
    # The active study menu now supplies the completed response view directly.
    text=re.sub(r'<section id="million-native-response"[^>]*>.*?</section>','',text,count=1,flags=re.S)
    rows=[{'model':model,'label':model+' · 1,000,000 initial decays'} for model in ('AK02','SAP22')]
    context={row['model']:{**row,
        'truth':'million-truth.html#million-'+row['model'],
        'response':'million-response.html#million-'+row['model'],
        'files':'../results/cs137-1m/index.html#data-files'} for row in rows}
    chooser=('<p>Two independent detector runs: AK02 and SAP22 each contain 1,000,000 initial Cs137 decays. '
             'Select one run or compare both. Counts retain their initial-decay, pulse-group and accepted-response populations.</p>'
             +spectrum_focus(rows,destination,context,prefix='million'))
    end=text.index('</h1>')+len('</h1>');text=text[:end]+chooser+text[end:]
    if truth:
        starts=[text.index('<h2>'+model+'</h2>') for model in ('AK02','SAP22')]
        end=text.index('<h2>Interpretation and provenance</h2>',starts[-1])
        for model,start,stop in reversed(list(zip(('AK02','SAP22'),starts,starts[1:]+[end],strict=True))):
            text=text[:start]+'<section id="million-'+model+'" data-spectrum-model="'+model+'">'+compact_source_tables(text[start:stop])+'</section>'+text[stop:]
    else:
        first=re.search(r'<h3>AK02:[^<]*</h3>',text);second=re.search(r'<h3>SAP22:[^<]*</h3>',text)
        require(first is not None and second is not None,'Million response plot headings changed')
        end=text.index('<h2>Transport diagnostics retained</h2>',second.start())
        for model,start,stop in reversed((('AK02',first.start(),second.start()),('SAP22',second.start(),end))):
            text=text[:start]+'<section id="million-'+model+'" data-spectrum-model="'+model+'">'+text[start:stop]+'</section>'+text[stop:]
        start=text.index('<p class="note">',text.index('</h1>'));end=text.index('<h2>Spectrum comparison</h2>',start)
        text=text[:start]+'<details><summary>Counts, failures and line candidates · both detector runs</summary>'+text[start:end]+'</details>'+text[end:]
        text=re.sub(r'<p class="legend">.*?</p>','',text,count=1,flags=re.S)
    return text

def render_page(site,original,destination,specs):
    from result_web_delivery import strip_archive_links
    if destination=='spectra/cs137-10k.html':
        from ring_site import ring_manifest
        if ring_manifest(site):
            return strip_archive_links(four_detector_spectra(site,specs),destination)
    text=(site/original).read_text(encoding='utf-8')
    text=display_navigation(text,original,destination)
    if destination=='spectra/pipeline.html':
        text=pipeline_page(text,specs)
    else:
        text=replace_plots(text,specs,figures=destination=='spectra/cs137-10k.html')
        if destination=='spectra/million-truth.html':
            old='Y uses log10(1 + count).'
            require(text.count(old)==2,'Original truth caption changed')
            text=text.replace(old,'Default logarithmic count axis; use the Linear / Log buttons.')
        text=text.replace('No SSD, readout or noise has run for this campaign.','This page shows Geant4 deposition truth only. The completed native SSD/readout response is reported separately.')
        text=add_at_end(text,assets())
    text=rewrite_links(text,original,destination)
    if destination.startswith('spectra/million-'):
        text=million_case_page(text,destination)
    archive=posixpath.relpath(original,'spectra')
    note=('<aside class="spectrum-note"><strong>Updated spectrum display.</strong> Exact saved bins; default Log, optional Linear. No simulations rerun. '
          '<a data-original-report href="'+archive+'">Original report (archived presentation)</a> · <a href="manifest.json">Display provenance</a>'
          '</aside>')
    anchor=text.find('<h1')
    require(anchor>=0,'Report heading missing')
    text=text[:anchor]+note+text[anchor:]
    from site_routes import page_navigation
    kind='teaching' if destination=='spectra/pipeline.html' else 'tenk' if destination=='spectra/cs137-10k.html' else 'million'
    bar=page_navigation(destination,dataset=kind)
    if destination=='spectra/pipeline.html':
        bar=bar.replace('Selected Cs137 signals · four 10K cases','Teaching gamma · bare detectors').replace('Six signal examples','Waveforms, spectrum &amp; event ledger')
    text,n=re.subn(r'<body\b[^>]*>',lambda m:m.group(0)+bar,text,count=1)
    if not n:  # The frozen reports use a valid implicit body.
        require('</style>' in text,'Implicit spectrum body/navigation anchor')
        text=text.replace('</style>','</style>'+bar,1)
    return strip_archive_links(text,destination)

def component_hashes(text):
    charts=re.findall(r'<svg class="spectrum-chart".*?</svg>',text,re.S)
    scripts=re.findall(r'<script id="spectrum-controls-script">(.*?)</script>',text,re.S)
    styles=re.findall(r'<style id="spectrum-style">(.*?)</style>',text,re.S)
    require(len(scripts)==len(styles)==1,'Expected one shared spectrum asset block')
    return {'charts':[hashlib.sha256(s.encode()).hexdigest() for s in charts],
            'script':hashlib.sha256(scripts[0].encode()).hexdigest(),
            'style':hashlib.sha256(styles[0].encode()).hexdigest()}

PREVIEW_PATH='results/cs137-1m/index.html'

def home_component(site,path=PREVIEW_PATH):
    """Read the study overview, including its optional older spectrum preview."""
    text=(Path(site)/path).read_text(encoding='utf-8')
    blocks=re.findall(r'<figure class="spectrum-panel".*?</figure>',text,re.S)
    require(len(blocks) in (0,1,2),'Unexpected campaign spectrum preview inventory')
    return text,''.join(blocks)

def validate_home(site,manifest,strict=False):
    # Older protected publications retain their existing homepage contract.
    if 'campaign_shell' in manifest:
        metadata=manifest['campaign_shell'];require(metadata=={'path':PREVIEW_PATH,'models':['AK02','SAP22'],
            'spectrum_views':['spectra/million-truth.html','spectra/million-response.html']},'Campaign shell identity changed')
        text,block=home_component(site,PREVIEW_PATH)
        require(not block,'Campaign overview must link to dedicated spectrum views')
        from site_routes import CANONICAL_VIEWS
        for path in metadata['spectrum_views']:
            targets = (path, CANONICAL_VIEWS.get(path, path))
            require(any(posixpath.relpath(target,posixpath.dirname(PREVIEW_PATH)) in text for target in targets),
                    'Campaign spectrum destination missing')
        return
    key='campaign_preview' if 'campaign_preview' in manifest else 'homepage'
    metadata=manifest[key];path=metadata.get('path','index.html')
    if key=='campaign_preview':require(path==PREVIEW_PATH,'Campaign spectrum preview route changed')
    text,block=home_component(site,path)
    require(component_hashes(text)==metadata['render_components'],'Campaign spectrum rendering changed')
    models=metadata.get('models')
    require(models is None or models==['AK02','SAP22'],'Campaign preview model inventory changed')
    expected=campaign_preview_specs(site) if models is not None else response_specs(Path(site))[:1]
    if strict:require(models==['AK02','SAP22'],'Current campaign preview must include both detectors')
    require(embedded_specs(block)==expected,'Campaign spectrum data differs')
    require(hashlib.sha256(block.encode()).hexdigest()==metadata['panel_sha256'],'Campaign spectrum panel changed')
    if strict: require(block==''.join(panel(spec,compact=True) for spec in expected),'Campaign spectrum differs from current renderer')

def finalize(site):
    site=Path(site);text,block=home_component(site);m=read(site/'spectra/manifest.json')
    m.pop('homepage',None)
    if block:
        m.pop('campaign_shell',None)
        m['campaign_preview']={'path':PREVIEW_PATH,'models':['AK02','SAP22'],'panel_sha256':hashlib.sha256(block.encode()).hexdigest(),'render_components':component_hashes(text)}
    else:
        m.pop('campaign_preview',None)
        m['campaign_shell']={'path':PREVIEW_PATH,'models':['AK02','SAP22'],
            'spectrum_views':['spectra/million-truth.html','spectra/million-response.html']}
    write_if_changed(site/'spectra/manifest.json',json.dumps(m,indent=2,allow_nan=False)+'\n')
    return validate(site,require_current_generators=True,require_home=True)

def teaching_available(site):
    from teaching_examples import available
    return available(Path(site))

def assemble(site):
    require_frozen_sources()
    site=Path(site)
    curated=teaching_available(site)
    reports=tuple(path for path,target in ROUTES.items()
                  if not curated or target!='spectra/pipeline.html')
    if not any((site/p).is_file() for p in reports): return None
    require(all((site/p).is_file() for p in reports),'Partial source spectrum report set')
    sources=source_inventory(site,legacy_teaching=not curated)
    origin={rel:sha(site/rel) for rel in sources}; pages={}
    for original,destination in ROUTES.items():
        if curated and destination=='spectra/pipeline.html':
            continue
        specs=READERS[destination](site)
        text=render_page(site,original,destination,specs)
        write_if_changed(site/destination,text)
        pages[destination]={'source':original,'source_sha256':origin[original],
            'sha256':sha(site/destination),'specs_sha256':digest(specs),'plot_states':len(specs),
            'render_components':component_hashes(text)}
    if curated:
        from teaching_examples import assemble as assemble_teaching
        assemble_teaching(site)
    require_frozen_sources()
    require(origin=={rel:sha(site/rel) for rel in sources},'Source reports or numeric data changed')
    manifest={'kind':'saved_spectrum_display_v1','display_revision':5 if curated else 3,'teaching_examples':curated,'default_scale':'log','histogram_style':'step',
              'zero_count_policy':'gaps on true log axes; no pseudocounts',
              'origin_files':origin,'generators':{rel:sha(ROOT/rel) for rel in GENERATORS},
              'pages':pages,'new_simulations':0,'original_reports_modified':False,
              'scope':'Current views derived from saved results. Scientific inputs remain unchanged; retired teaching archives are not inputs to the six selected signals.'}
    write_if_changed(site/'spectra/manifest.json',json.dumps(manifest,indent=2,allow_nan=False)+'\n')
    return validate(site,require_current_generators=True)

def embedded_specs(text):
    return [json.loads(s) for s in re.findall(r'<script type="application/json" class="spectrum-data">(.*?)</script>',text,re.S)]

def validate(site,require_current_generators=False,require_home=False):
    site=Path(site); folder=site/'spectra'; m=read(folder/'manifest.json')
    require(m['kind']=='saved_spectrum_display_v1' and m['default_scale']=='log','Unsupported spectrum display manifest')
    curated=m.get('teaching_examples',False)
    require(type(curated) is bool,'Invalid teaching display declaration')
    expected_pages=set(ROUTES.values())-({'spectra/pipeline.html'} if curated else set())
    require(set(m['pages'])==expected_pages,'Spectrum page inventory changed')
    expected_files={Path(p).name for p in ROUTES.values()}|{'manifest.json'}
    if curated:
        require(m.get('display_revision') in (4,5),'Curated teaching requires its own source binding')
        expected_files.add('teaching-examples.json')
        from teaching_examples import validate as validate_teaching
        validate_teaching(site)
    require({p.name for p in folder.iterdir()}==expected_files,'Unexpected spectrum directory contents')
    require(set(m['origin_files'])==set(source_inventory(site,legacy_teaching=m.get('display_revision')!=5)),'Incomplete origin binding')
    for rel,h in m['origin_files'].items(): require(sha(site/rel)==h,'Original spectrum source changed: '+rel)
    current={rel:sha(ROOT/rel) for rel in GENERATORS}
    same_generators=m['generators']==current
    previous=sha(folder/'manifest.json') in TRUSTED_PREVIOUS_MANIFESTS
    require(same_generators or (not require_current_generators and previous),
            'Unknown spectrum generator binding; preserve the checked saved display')
    if require_current_generators:
        require_frozen_sources()
        require(same_generators and m.get('display_revision') in (3,4,5),'Candidate generator binding mismatch')
    for destination,record in m['pages'].items():
        text=(site/destination).read_text(encoding='utf-8'); expected=READERS[destination](site)
        require(sha(site/destination)==record['sha256'],'Display HTML changed')
        if m.get('display_revision') in (2,3,4,5):
            require(component_hashes(text)==record['render_components'],'Static chart or controls changed')
        if require_current_generators or (m.get('display_revision') in (2,3,4,5) and same_generators):
            require(text==render_page(site,record['source'],destination,expected),'Rendered display differs from deterministic generator')
        require(record['specs_sha256']==digest(expected),'Spectrum reader/data mismatch')
        actual=embedded_specs(text)
        require(actual==(expected[:1] if destination=='spectra/pipeline.html' else expected),'Display bin data or labels changed')
        require(text.count('id="spectrum-controls-script"')==1 and text.count('id="spectrum-style"')==1,'Missing or duplicate spectrum controls')
        if destination=='spectra/pipeline.html':
            states=re.findall(r'<script id="pipeline-spectrum-specs" type="application/json">(.*?)</script>',text,re.S)
            require(len(states)==1 and json.loads(states[0])=={s['model_id']:s for s in expected},'Pipeline model-state data changed')
            def payload(body):
                start=body.index('<script id="pipeline-data" type="application/json">')
                return body[start:body.index('</script>',start)]
            require(payload(text)==payload((site/'examples/pipeline.html').read_text(encoding='utf-8')),'Pipeline event/waveform payload changed')
    if require_home or 'homepage' in m or 'campaign_preview' in m or 'campaign_shell' in m:
        validate_home(site,m,require_current_generators or same_generators)
    return m

def route_current_pages(site):
    site=Path(site)
    for p in site.rglob('*.html'):
        rel=p.relative_to(site).as_posix()
        if rel.startswith(('examples/','spectra/','viewers/','lithium/')): continue
        if rel.startswith('detectors/') and p.name not in ('index.html','gallery.html','technical.html'): continue
        text=p.read_text(encoding='utf-8'); updated=rewrite_links(text,rel,rel)
        if updated!=text: write_if_changed(p,updated)

def campaign_preview_specs(site):
    specs=response_specs(Path(site))[::2]
    require([spec['key'] for spec in specs]==['response-AK02-0','response-SAP22-0'],
            'Both detector broad-range response spectra are required')
    return specs

def homepage_preview(site):
    path=Path(site)/'spectra/million-response.html'
    if not path.is_file(): return None
    return ''.join(panel(spec,compact=True) for spec in campaign_preview_specs(site))+assets()

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('site',type=Path)
    parser.add_argument('--validate',action='store_true');args=parser.parse_args()
    result=validate(args.site) if args.validate else assemble(args.site)
    print(json.dumps({'status':'passed','pages':list(result['pages'])},indent=2))
