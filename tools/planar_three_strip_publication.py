"""Fit completed PLANAR3 results into the existing detector library.

--prepare creates local video/geometry derivatives only. Publication is invoked
through build_site.py --planar-three-strip after both parent campaigns finish.
"""
from __future__ import annotations

import argparse
import hashlib
from html import escape
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
MODEL = 'PLANAR3'
CAMPAIGNS = (('Am-241', 'planar3-am241-adl-1m', 'am241_point_decay_v1'),
             ('Cs-137', 'planar3-cs137-adl-1m', 'cs137_point_decay_v1'))
MOVIES = ('center_bulk', 'interstrip_bulk')
COLORS = {1: [0.21, .47, .72], 2: [.82, .43, .13], 3: [.20, .54, .40],
          4: [.51, .38, .66], 5: [.35, .39, .43]}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def encoded(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)+'\n').encode()


def write(path, value):
    Path(path).write_bytes(encoded(value))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def catalog_item():
    return next(x for x in read(ROOT/'models/catalog.json')['detectors'] if x['id'] == MODEL)


def prepare_presentation_records(source):
    """Stage updated display records locally; do not change running inputs."""
    from catalog_workflow import catalog_capabilities
    source = Path(source).resolve(); output = source/'publication-media'; output.mkdir(exist_ok=True)
    catalog = read(ROOT/'models/catalog.json')['detectors']
    registry = read(ROOT/'scenarios/detector-capabilities.json')
    present = {x['model_id'] for x in registry['detectors']}
    for item in catalog:
        if item['id'] not in present:
            registry['detectors'].append({'model_id': item['id'], 'model_sha256': item['model_sha256'],
                'contact_count': len(item['contacts']), 'geometry_view': 'saved_surface_viewer',
                'geometry_adapter': None, 'lbnl_execution_implemented': False, 'readout_contacts': [],
                'positive_uninstrumented_launcher': 'not_validated', 'cold_machine_reproduction': 'not_validated',
                'reason_unavailable': 'The common catalog Control/CLI adapter supplies execution for this exact model in the unchanged nominal cryostat; the legacy scenario adapter fields remain separate.'})
    write(output/'detector-capabilities.json', registry)
    capabilities = catalog_capabilities(ROOT)  # Existing pure local model/cavity route; no worker.
    presentation = read(ROOT/'scenarios/catalog-presentation.json')
    presented = {item['model_id'] for item in presentation['models']}
    for item in catalog:
        if item['id'] not in presented:
            presentation['models'].append({'model_id': item['id'], 'model_sha256': item['model_sha256'],
                **{key: capabilities[item['id']][key] for key in ('available', 'block_code', 'reason')}})
    next(row for row in presentation['models'] if row['model_id'] == MODEL)['geometry_class'] = 'Planar detector'
    presentation['authority_sha256']['models/catalog.json'] = sha(ROOT/'models/catalog.json')
    presentation['authority_sha256']['scenarios/detector-capabilities.json'] = sha(output/'detector-capabilities.json')
    (output/'catalog-presentation.json').write_text(json.dumps(presentation,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Prepared local display records; install in scenarios only after both campaigns finish')


NATIVE_GEOMETRY_EXPORT = r'''
using SolidStateDetectors, JSON, SHA
const SSD=SolidStateDetectors
const CSG=SSD.ConstructiveSolidGeometry
model,out=ARGS
sim=SSD.Simulation{Float64}(model)
mkpath(out)
function export_mesh(path,geometry)
    points=Vector{Float64}[];faces=Vector{Int}[]
    for surface in CSG.surfaces(geometry)
        native=CSG.mesh(surface,40);offset=length(points)
        append!(points,[[1000native.x[i],1000native.y[i],1000native.z[i]] for i in eachindex(native.x)])
        append!(faces,[offset .+ face .- 1 for face in native.connections])
    end
    open(path,"w") do io
        println(io,"<VTKFile type=\"PolyData\" version=\"0.1\" byte_order=\"LittleEndian\"><PolyData>")
        println(io,"<Piece NumberOfPoints=\"$(length(points))\" NumberOfPolys=\"$(length(faces))\">")
        println(io,"<Points><DataArray type=\"Float64\" NumberOfComponents=\"3\" format=\"ascii\">")
        for point in points;println(io,join(point,' '));end
        println(io,"</DataArray></Points><Polys><DataArray type=\"Int64\" Name=\"connectivity\" format=\"ascii\">")
        for face in faces;println(io,join(face,' '));end
        println(io,"</DataArray><DataArray type=\"Int64\" Name=\"offsets\" format=\"ascii\">")
        println(io,join(cumsum(length.(faces)),' '))
        println(io,"</DataArray></Polys></Piece></PolyData></VTKFile>")
    end
end
export_mesh(joinpath(out,"crystal.vtp"),sim.detector.semiconductor.geometry)
for c in sim.detector.contacts
    export_mesh(joinpath(out,"contact_"*lpad(string(c.id),2,'0')*".vtp"),c.geometry)
end
metadata=Dict("model_sha256"=>bytes2hex(sha256(read(model))),"ssd_version"=>string(pkgversion(SSD)),
    "julia_version"=>string(VERSION),"method"=>"native CSG.surfaces and CSG.mesh; no field solve",
    "note"=>"Native primitive surface meshes retain shared internal faces of the crystal union.")
open(joinpath(out,"native-export.json"),"w") do io;JSON.print(io,metadata,2);println(io);end
println("Exported native PLANAR3 geometry only")
'''


def prepare(source, julia, ffmpeg):
    """Generate only small local derivatives from the corrected saved study."""
    from export_ssd_geometry import read_poly, bounds
    from geometry_catalog import mesh_names, validate_layers
    source = Path(source).resolve(); study = source/'ssd-adl'
    data = read(study/'study.json'); item = catalog_item()
    require(data['status'] == 'completed' and data['declared_model_file_sha256'] == item['model_sha256'],
            'Use the completed corrected ADL study matching the canonical PLANAR3 model')
    output = source/'publication-media'; output.mkdir(exist_ok=True)
    script = output/'export-native-geometry.jl'
    script.write_text(NATIVE_GEOMETRY_EXPORT, encoding='utf-8')
    native = output/'native'
    if not (native/'native-export.json').is_file():
        subprocess.run([str(julia), '--startup-file=no', '--compiled-modules=existing', '--project=simulation',
                        str(script), str(ROOT/'models'/item['model']), str(native)], cwd=ROOT, check=True)
    metadata = read(native/'native-export.json')
    require(metadata['model_sha256'] == item['model_sha256'], 'Saved native geometry uses another model')
    layers = []
    for name in mesh_names(item):
        points, faces = read_poly(native/name)
        contact = None if name == 'crystal.vtp' else next(c for c in item['contacts'] if c['id'] == int(name[8:10]))
        cid = None if contact is None else contact['id']
        layers.append({'id': 'crystal' if cid is None else f'contact:{cid}',
            'label': 'Germanium crystal' if cid is None else f'Contact {cid}: {contact["name"]} ({contact["potential_V"]:g} V)',
            'role': 'semiconductor' if cid is None else 'contact',
            'contact': None if cid is None else {k: contact[k] for k in ('id', 'name', 'potential_V')},
            'vertices_mm': points, 'faces': faces,
            'display_transform': {'scale': [1, 1, 1], 'translation_mm': [0, 0, 0], 'orientation_deg': [0, 0, 0],
                                  'origin_mm': [0, 0, 0], 'kind': 'display_only_antiflicker'},
            'style': {'rgb': [.63, .71, .74] if cid is None else COLORS[cid],
                      'opacity': .20 if cid is None else .95, 'color_name': 'crystal' if cid is None else f'contact {cid}'},
            'source': {'file': name, 'sha256': sha(native/name), 'points': len(points), 'faces': len(faces)}})
    payload = {'schema_version': 1, 'scene_kind': 'ssd_detector_geometry', 'model_id': MODEL,
        'model_sha256': item['model_sha256'], 'physical_length_unit': 'mm',
        'coordinate_frame': 'SSD model Cartesian coordinates', 'layers': layers, 'bounds_mm': bounds(layers),
        'default_view': {'rotation_rad': [-.45, .65], 'zoom': 1.0}, 'source_run': 'planar-three-strip-v1',
        'source_state_sha256': sha(native/'native-export.json'), 'display_policy': 'native_CSG_surface_mesh_identity',
        'browser_camera_policy': 'Fixed browser default',
        'display_note': 'Native SSD CSG surfaces; physical coordinates and identity display transforms. '
                        'Shared internal primitive faces may remain; these are not separate material interfaces.'}
    asset = hashlib.sha256(encoded(payload)).hexdigest()
    scene = {**payload, 'scene_id': asset}
    destination = output/'geometry-export'/MODEL/asset; destination.mkdir(parents=True, exist_ok=True)
    write(destination/'scene.json', scene)
    manifest = {'schema_version': 1, 'kind': 'ssd_geometry_browser_asset', 'model_id': MODEL,
        'asset_id': asset, 'asset_id_basis': 'sha256 canonical scene payload before scene_id insertion',
        'scene_sha256': sha(destination/'scene.json'), 'scene_bytes': (destination/'scene.json').stat().st_size,
        'model_sha256': item['model_sha256'], 'source_state_sha256': sha(native/'native-export.json'),
        'source_mesh_sha256': {name: sha(native/name) for name in mesh_names(item)},
        'exporter_sha256': sha(__file__), 'native_exporter_sha256': sha(script),
        'julia_version': metadata['julia_version'], 'ssd_version': metadata['ssd_version'],
        'physics_recomputed': False, 'mesh_regenerated': True, 'catalog_helper_sha256': sha(ROOT/'tools/geometry_catalog.py')}
    validate_layers(scene, manifest)
    write(destination/'manifest.json', manifest)
    write(output/'geometry-export/export.json', {'schema_version': 1, 'kind': 'ssd_geometry_export',
          'models': [{'model': MODEL, 'asset_id': asset}], 'source': 'Native SSD CSG geometry only; no physical solve'})
    videos = {}
    for ident in MOVIES:
        original = study/'figures'/f'case-{ident}-drift.gif'; movie = output/f'case-{ident}-drift.mp4'
        if not movie.is_file():
            subprocess.run([str(ffmpeg), '-nostdin', '-v', 'error', '-i', str(original), '-an',
                            '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2', '-c:v', 'libx264', '-crf', '20',
                            '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(movie)], check=True)
        videos[ident] = {'source_gif_sha256': sha(original), 'mp4_sha256': sha(movie)}
    write(output/'media.json', {'model_id': MODEL, 'model_sha256': item['model_sha256'],
          'source_study_sha256': sha(study/'study.json'), 'videos': videos, 'geometry_asset_id': asset,
          'producer_sha256': sha(__file__)})
    prepare_presentation_records(source)
    print(output)


def campaign_summary(label, name, source_id, target):
    directory = ROOT/'.local/runs'/name
    parent = read(directory/'run.json')
    require(parent['status'] in ('completed', 'completed_with_native_failures'),
            f'{label} parent campaign is still {parent["status"]}')
    result = read(directory/'results/results.json'); plan = read(directory/'resolved-config.json')
    selection = plan['resolved']['selection']; counts = result['counts']
    require(result['status'] == 'complete' and result['completed_primary_count'] == selection['primary_count'] == 1_000_000
            and counts['initial_primaries'] == 1_000_000 and selection['detector'] == MODEL and selection['source'] == source_id,
            f'{label} million-parent campaign is not complete')
    require(result['configuration_sha256'] == plan['configuration_sha256'], 'Campaign result belongs to another configuration')
    histogram = read(directory/'results/histograms.json')
    require(sha(directory/'results/histograms.json') == result['artifacts']['histograms.json'], 'Final merged histogram changed')
    histogram_file = f'{name}-histograms.json'; shutil.copyfile(directory/'results/histograms.json', target/histogram_file)
    return {'label': label, 'run_id': name, 'source_id': source_id, 'counts': counts,
            'seed': selection['seed'], 'configuration_sha256': result['configuration_sha256'],
            'batch_receipt_chain_sha256': result['batch_receipt_chain_sha256'],
            'completed_batch_count': result['completed_batch_count'], 'histogram_file': histogram_file,
            'histogram_sha256': sha(target/histogram_file), 'result_sha256': sha(directory/'results/results.json'),
            'model_sha256': plan['resolved']['model_contract']['model_sha256'],
            'source_position_global_mm': plan['resolved']['source_position_global_mm'],
            'readout_contact_id': plan['resolved']['model_contract']['readout_contact_id'],
            'electronics': selection['electronics']}


def spectrum_figure(campaigns, target):
    import os
    os.environ.setdefault('MPLCONFIGDIR', str(ROOT/'.local/planar-three-strip-v1/matplotlib'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6), constrained_layout=True)
    for ax, campaign in zip(axes, campaigns):
        histogram = read(target/campaign['histogram_file'])
        for stage, label, color in (('deposited_per_decay', 'Deposited per parent', '#506779'),
                                    ('native_terminal_charge', 'Center-strip signed charge', '#cc7822'),
                                    ('accepted_peak_ADC', 'Accepted peak ADC', '#227aa1')):
            rows = sorted((x for x in histogram['bins'] if x['stage'] == stage and x['lower_keV'] is not None
                           and x['upper_keV'] is not None), key=lambda x: x['bin'])
            if rows:
                sparse = {x['bin']: x['count'] for x in rows}
                indices = list(range(rows[0]['bin'], rows[-1]['bin']+1))
                ax.stairs([sparse.get(i, 0)/campaign['counts']['initial_primaries'] for i in indices],
                          [-1000+5*i for i in indices]+[-1000+5*(indices[-1]+1)], label=label, color=color, lw=1.7)
        ax.set(title=f'{campaign["label"]} · 1,000,000 parent decays', xlabel='Energy / charge equivalent (keV)',
               ylabel='Counts per initial parent per 5 keV bin', xlim=(-20, 90 if campaign['label'] == 'Am-241' else 750), yscale='log')
        ax.grid(alpha=.15); ax.legend(frameon=False, fontsize=8)
    fig.savefig(target/'source-spectra.png', dpi=155, facecolor='white'); plt.close(fig)


def prepare_weighting_figures(source):
    """Correct publication plane titles using only the saved native grid arrays."""
    from planar_three_strip_report import heatmap
    import matplotlib.pyplot as plt
    source = Path(source).resolve(); study = source/'ssd-adl'; target = source/'publication-media'
    target.mkdir(exist_ok=True)
    maps = read(study/'field-maps.json')
    records = {}
    for section in maps['slices']:
        if section['slice_id'] not in (3, 4):
            continue
        fig, axes = plt.subplots(1, 5, figsize=(20, 6), constrained_layout=True)
        coordinates = []
        for cid, ax in enumerate(axes, 1):
            field = section['fields'][f'weighting_{cid}']
            position = field['actual_position_mm']; axis = field['fixed_axis']
            image = heatmap(ax, field, f'Contact {cid} · {axis} = {position:g} mm', clim=(0, 1))
            fig.colorbar(image, ax=ax, shrink=.65)
            coordinates.append({'contact_id': cid, 'fixed_axis': axis, 'actual_position_mm': position})
        field = section['fields']['weighting_1']
        fig.suptitle('Native weighting potentials · dimensionless\n'
                     f'{field["horizontal_axis"]}–{field["vertical_axis"]} planes; requested '
                     f'{field["fixed_axis"]} = {field["requested_position_mm"]:g} mm. Each panel uses its own saved native plane.')
        name = f'weighting-slice-{section["slice_id"]}.png'
        fig.savefig(target/name, dpi=135, facecolor='white'); plt.close(fig)
        records[name] = {'sha256': sha(target/name), 'native_planes': coordinates}
    write(target/'weighting-figures.json', {'source_field_maps_sha256': sha(study/'field-maps.json'),
          'method': 'Saved native weighting arrays and masks; corrected per-contact titles only; no field solve',
          'producer_sha256': sha(__file__), 'figures': records})
    print(target/'weighting-figures.json')


def prepare_wing_prefix(source):
    """Display the diagnosed written prefix; preserve the defective raw outputs."""
    import os
    os.environ.setdefault('MPLCONFIGDIR', str(ROOT/'.local/planar-three-strip-v1/matplotlib'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    source = Path(source).resolve(); study = source/'ssd-adl'; target = source/'publication-media'
    target.mkdir(exist_ok=True)
    raw = read(study/'study.json'); case = next(c for c in raw['cases'] if c['id'] == 'wing')
    comparison = read(source/'readout-comparison/comparison.json')
    require(comparison['source']['study_sha256'] == sha(study/'study.json'), 'Readout comparison belongs to another SSD study')
    hole = next(p for p in case['paths'] if p['species'] == 'hole')
    # Cause-specific display correction: the native floating-boundary failure
    # retained an unwritten final point. No completion endpoint is reconstructed.
    cutoff = hole['time_ns'][-2]
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
    for p in case['paths']:
        xyz = np.asarray(p['xyz_mm'][:-1] if p['species'] == 'hole' else p['xyz_mm'])
        color = '#206db1' if p['species'] == 'electron' else '#c54635'
        axes[0, 0].plot(xyz[:, 0], xyz[:, 1], color=color, label=p['species'])
        axes[0, 1].plot(xyz[:, 0], xyz[:, 2], color=color, label=p['species'])
        axes[0, 1].plot(xyz[-1, 0], xyz[-1, 2], 'o', color=color, mfc='none')
    axes[0, 0].set(title='Written native path prefix · x-y', xlabel='x (mm)', ylabel='y (mm)')
    axes[0, 1].set(title='Written native path prefix · x-z', xlabel='x (mm)', ylabel='z (mm)')
    last_signal_time = 0
    for c in case['channels']:
        times = np.asarray(c['time_ns']); valid = times <= cutoff
        end = np.asarray(c['current_interval_end_ns']); valid_current = end <= cutoff
        middle = (np.asarray(c['current_interval_start_ns'])+end)/2
        color = COLORS[c['contact_id']]
        axes[1, 0].plot(times[valid], np.asarray(c['signed_charge_fC'])[valid], color=color, label=str(c['contact_id']))
        axes[1, 1].plot(middle[valid_current], np.asarray(c['current_nA'])[valid_current], color=color)
        last_signal_time = max(last_signal_time, float(times[valid][-1]))
    axes[1, 0].set(title='Signed charge before the unwritten step', xlabel='Time (ns)', ylabel='Q (fC)')
    axes[1, 1].set(title='Current intervals ending before the unwritten step', xlabel='Time (ns)', ylabel='I (nA)')
    axes[0, 1].legend(frameon=False); axes[1, 0].legend(title='Contact', ncol=5, frameon=False)
    for ax in axes.flat:
        ax.grid(alpha=.15)
    fig.suptitle(f'wing · unknown_endpoint\nHole prefix ends at {cutoff:g} ns; signal samples shown through {last_signal_time:g} ns. Final collection is unknown.')
    fig.savefig(target/'wing-prefix.png', dpi=150, facecolor='white'); plt.close(fig)
    write(target/'wing-prefix.json', {'original_case_id': 'wing', 'interpretation_status': 'unknown_endpoint',
        'source_study_sha256': sha(study/'study.json'), 'excluded_unwritten_hole_point_1based': len(hole['xyz_mm']),
        'diagnosis_sha256': sha(source/'readout-comparison/comparison.json'),
        'diagnosis_record': 'cases[id=wing].endpoint_evidence',
        'last_written_hole_time_ns': cutoff, 'last_written_hole_xyz_mm': hole['xyz_mm'][-2],
        'last_displayed_signal_time_ns': last_signal_time, 'completed_endpoint': None,
        'raw_final_fractions_uninterpreted': {str(c['contact_id']): c['final_signed_fraction'] for c in case['channels']},
        'producer_sha256': sha(__file__), 'raw_files_modified': False})
    body = (study/'index.html').read_text(encoding='utf-8')
    body = re.sub(r'<aside id="wing-endpoint-status">.*?</aside>', '', body, flags=re.S)
    note = '<aside id="wing-endpoint-status"><strong>wing: unknown_endpoint.</strong> Native hole sample 33 was not written after a floating-boundary failure. The display retains the first 32 path points and signal samples through 58 ns; final collection and later waveforms are unknown. Original raw records, plots and animation remain preserved.</aside>'
    body = body.replace('</h1>', '</h1>'+note, 1)
    body = body.replace('figures/case-wing-signals.png', '../publication-media/wing-prefix.png')
    body = body.replace('<figcaption>case-wing-signals.png</figcaption>', '<figcaption>wing · written prefix only · unknown_endpoint</figcaption>')
    body = re.sub(r'(<tr><td>wing</td><td>hole</td>.*?<td>)(contact)(</td></tr>)',
                  r'\1unknown_endpoint (raw native label: contact; unwritten row)\3', body, flags=re.S)
    body = re.sub(r'<figure><figcaption>case-wing-drift.gif</figcaption>.*?</figure>',
                  '<p>wing animation omitted from physical display because its final native point is unwritten. The original remains in figures/case-wing-drift.gif.</p>', body, flags=re.S)
    body = re.sub(r'<section id="readout-comparison">.*?</section>', '', body, flags=re.S)
    comparison_html = '<section id="readout-comparison"><h2>Center-strip and four-channel observation</h2><p>Same eight saved probes; seven interpretable final collections and one unknown wing endpoint. Returning neighbor transients do not establish collected-charge sharing.</p><a href="../readout-comparison/comparison.png"><img src="../readout-comparison/comparison.png" alt="Center-only versus four-channel saved-probe comparison" loading="lazy"></a></section>'
    body = body.replace('<h2>Carrier endpoints</h2>', comparison_html+'<h2>Carrier endpoints</h2>', 1)
    (study/'index.html').write_text(body, encoding='utf-8')
    print(target/'wing-prefix.png')


def prepare_final_summary(source):
    """Derive final local spectra only after both parent runs are terminal."""
    source = Path(source).resolve(); target = source/'publication-media/campaigns'
    # Establish both terminal states before writing a combined final presentation.
    for label, name, _ in CAMPAIGNS:
        status = read(ROOT/'.local/runs'/name/'run.json')['status']
        require(status in ('completed', 'completed_with_native_failures'), f'{label} parent is still {status}')
    target.mkdir(parents=True, exist_ok=True)
    campaigns = [campaign_summary(*c, target) for c in CAMPAIGNS]
    require(all(c['model_sha256'] == catalog_item()['model_sha256'] for c in campaigns),
            'Campaigns use a different PLANAR3 model')
    spectrum_figure(campaigns, target)
    write(target/'summary.json', {'model_id': MODEL, 'model_sha256': catalog_item()['model_sha256'],
          'scope': 'Two independent source campaigns; each retains its own million-parent denominator',
          'campaigns': campaigns})
    local_index(source)
    print(target/'summary.json')


def local_index(source):
    """One result entry point, replacing the earlier geometry-only entry."""
    summary = read(source/'publication-media/campaigns/summary.json')
    comparison = source/'readout-comparison/comparison.png'
    text = '<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>三条带锗探测器结果</title><style>body{font:17px/1.65 system-ui;max-width:1050px;margin:auto;padding:24px;color:#173047}img{max-width:100%}a{color:#075e9b}table{border-collapse:collapse}td,th{padding:10px;border-bottom:1px solid #ccd}</style><h1>三条带平面锗探测器</h1><p>名义 77 K；底部锂电极 +1300 V；三条带与保护环 0 V。</p><p><a href="geometry-top.png">顶面电极</a> · <a href="geometry-sections.png">晶体截面</a> · <a href="ssd-adl/index.html">电场、权重势、8 个注入位置及动画</a></p>'
    if comparison.is_file():
        text += '<h2>单中心条与四通道信号</h2><p><a href="readout-comparison/comparison.png">放大比较图</a> · <a href="readout-comparison/comparison.json">完整原始数值与解释状态</a></p><img src="readout-comparison/comparison.png" alt="中心条与四通道比较"><p>相邻通道的返零瞬态不代表已证明的电荷共享；wing 的异常端点保留为 unknown_endpoint，不能解释为物理失收。</p>'
    text += '<h2>两组独立的一百万初始母核计算</h2><table><tr><th>核素</th><th>母核总数</th><th>零沉积</th><th>接受脉冲</th><th>原生失败组</th><th>结果</th></tr>'
    for c in summary['campaigns']:
        counts = c['counts']
        text += '<tr>'+''.join('<td>'+escape(str(v))+'</td>' for v in (c['label'], counts['initial_primaries'], counts['zero_deposit_primaries'], counts['accepted'], counts['native_failed_groups']))+'<td><a href="../runs/'+c['run_id']+'/results/index.html">实际保存结果</a></td></tr>'
    text += '</table><p>两种源各有独立分母；零沉积、原生失败和读出拒绝均保留，逐事件原始数据留在各运行目录。</p><img src="publication-media/campaigns/source-spectra.png" alt="两种源的最终沉积与读出谱"><p><a href="publication-media/campaigns/summary.json">统计、种子和来源摘要</a></p></html>'
    (source/'index.html').write_text(text, encoding='utf-8')


def assemble(source, site):
    """Import the two completed campaigns and corrected SSD display assets only."""
    from export_models import download_files, read_distribution
    from ssd_geometry_publication import assemble as assemble_geometry
    from site_restructure import write_page
    source = Path(source).resolve(); site = Path(site)
    study = source/'ssd-adl'; data = read(study/'study.json'); media = read(source/'publication-media/media.json')
    item = catalog_item()
    require(data['status'] == 'completed' and data['declared_model_file_sha256'] == media['model_sha256'] == item['model_sha256'],
            'Corrected SSD study and publication media must match the canonical PLANAR3 model')
    require(media['source_study_sha256'] == sha(study/'study.json'), 'Saved SSD display source changed')
    folder = site/'detectors'/MODEL; assets = folder/'assets'; assets.mkdir(parents=True, exist_ok=True)
    final = read(source/'publication-media/campaigns/summary.json'); campaigns = final['campaigns']
    require(final['model_sha256'] == item['model_sha256'], 'Final source display belongs to another model')
    for campaign in campaigns:
        origin = source/'publication-media/campaigns'/campaign['histogram_file']
        require(sha(origin) == campaign['histogram_sha256'], 'Saved final histogram display changed')
        shutil.copyfile(origin, assets/campaign['histogram_file'])
    shutil.copyfile(source/'publication-media/campaigns/source-spectra.png', assets/'source-spectra.png')
    for name in ('geometry-top.png', 'geometry-sections.png'):
        shutil.copyfile(source/name, assets/name)
    figures = read(study/'figures/render.json')['figures']
    prepare_weighting_figures(source)
    for name in figures:
        if name.endswith('.png') and name != 'case-wing-signals.png':
            origin = source/'publication-media'/name if name in ('weighting-slice-3.png', 'weighting-slice-4.png') else study/'figures'/name
            shutil.copyfile(origin, assets/name)
    shutil.copyfile(source/'publication-media/wing-prefix.png', assets/'wing-prefix.png')
    for ident in MOVIES:
        name = f'case-{ident}-drift.mp4'
        require(sha(source/'publication-media'/name) == media['videos'][ident]['mp4_sha256'], 'Saved publication video changed')
        shutil.copyfile(source/'publication-media'/name, assets/name)
    comparison = read(source/'readout-comparison/comparison.json')
    shutil.copyfile(source/'readout-comparison/comparison.png', assets/'readout-comparison.png')
    interpretation = {c['id']: c['interpretation_status'] for c in comparison['cases']}
    field_maps = read(study/'field-maps.json')
    plane_keys = ('horizontal_axis', 'vertical_axis', 'fixed_axis', 'requested_position_mm', 'actual_position_mm')
    field_slices = {str(section['slice_id']): {name: {key: field[key] for key in plane_keys}
        for name, field in section['fields'].items()} for section in field_maps['slices']}
    public = {'schema_version': 1, 'model_id': MODEL, 'model_sha256': item['model_sha256'],
        'scope': 'Eight isolated SSD point-deposit examples and two independent million-parent source campaigns',
        'source_study_sha256': sha(study/'study.json'), 'producer_sha256': data['source_code_sha256'],
        'numerics': data['numerics'], 'assumptions': data['physical_model_assumptions']+data['assumptions'],
        'physical_model_assumptions': data['physical_model_assumptions'], 'isolated_probe_assumptions': data['assumptions'],
        'field_slices': field_slices, 'weighting_figure_provenance': read(source/'publication-media/weighting-figures.json'),
        'campaigns': campaigns, 'figures': ['wing-prefix.png' if n == 'case-wing-signals.png' else n for n in figures if n.endswith('.png')],
        'movies': list(MOVIES), 'readout_comparison_sha256': sha(source/'readout-comparison/comparison.json'),
        'readout_comparison_summary': comparison['summary'],
        'cases': [{**{k: c[k] for k in ('id', 'position_mm', 'deposited_energy_keV', 'endpoints')},
                   'interpretation_status': interpretation[c['id']],
                   'display_figure': 'wing-prefix.png' if c['id'] == 'wing' else 'case-'+c['id']+'-signals.png'} for c in data['cases']]}
    write(folder/'publication.json', public)
    # The new stage receives the current 18-model distribution, while predecessor
    # snapshots are interpreted using their own fixed-hash model distributions.
    for name, content in download_files(read_distribution(ROOT/'models')).items():
        destination = site/name; destination.parent.mkdir(parents=True, exist_ok=True); destination.write_bytes(content)
    render_pages(site, item, write_page)
    assemble_geometry(source/'publication-media/geometry-export', site)
    return public


def render_pages(site, item, write_page):
    folder = Path(site)/'detectors'/MODEL; data = read(folder/'publication.json')
    def hero(title, lead):
        return '<section class="hero"><p class="muted">PLANAR3 · three-strip planar detector</p><h1>'+title+'</h1><p>'+lead+'</p></section>'
    def figure(name, caption, image_style='width:100%;height:auto'):
        return '<figure class="panel"><a href="assets/'+name+'"><img loading="lazy" style="'+image_style+'" src="assets/'+name+'" alt="'+escape(caption, quote=True)+'"></a><figcaption>'+escape(caption)+'</figcaption></figure>'
    nav = '<section id="featured-detector-navigation" class="panel"><h2>View this detector</h2><div class="grid"><article id="ssd-interactive-geometry"><h3><a href="geometry.html">Geometry</a></h3><p>Rotate the saved native SSD crystal and five electrode surfaces.</p></article><article><h3><a href="gallery.html">Fields &amp; signals</a></h3><p>Electric field, weighting potentials, eight point-deposit examples and carrier animations.</p></article><article id="contact-legend"><h3><a href="technical.html">Parameters &amp; files</a></h3><p>Nominal inputs, model assumptions, counts and source provenance.</p></article></div></section>'
    counts = '<table><thead><tr><th scope="col">Accounting</th>'+''.join('<th scope="col">'+escape(c['label'])+'</th>' for c in data['campaigns'])+'</tr></thead><tbody>'
    for label, key in (('Initial parent decays', 'initial_primaries'), ('Zero-deposit parents', 'zero_deposit_primaries'),
                       ('Nonzero-deposit parents', 'nonzero_primaries'), ('Accepted ADC groups', 'accepted'),
                       ('Native-failed groups · response unknown', 'native_failed_groups'), ('Readout-rejected groups', 'readout_rejected')):
        counts += '<tr><th scope="row">'+label+'</th>'+''.join('<td>'+format(c['counts'][key], ',')+'</td>' for c in data['campaigns'])+'</tr>'
    counts += '</tbody></table>'
    overview = hero('Three-strip planar detector', '14.3 × 16.4 mm top mesa; 8.1 mm total crystal height. Three strips and a guard ring face a bottom Li contact. Nominal 77 K, +1300 V bottom bias and 0 V top electrodes.')+nav
    overview += figure('geometry-top.png', 'Nominal electrode pattern and surrounding machined wing; open the image for full size.', 'width:100%;height:420px;object-fit:contain')
    overview += '<section class="panel"><h2>Two independent source campaigns</h2><p>Am-241 and Cs-137 were each run as 1,000,000 initial parent decays in the existing nominal LBNL cryostat. These spectra use center strip 2; the isolated examples retain all five signed electrode signals. Deposition truth and accepted peak ADC have distinct counts. Full initial counts include zero-deposit parents and failed or rejected responses.</p>'+counts+'</section>'
    overview += figure('source-spectra.png', 'Each source uses its own 1,000,000-parent denominator; original 5 keV bins are retained.')
    overview += '<p><a href="technical.html">Model assumptions, complete counts and saved histogram files</a> · <a href="../../assemblies/lbnl/index.html">LBNL assembly</a></p>'
    write_page(folder/'index.html', 'PLANAR3 · Detector overview', overview, 2)
    gallery = hero('Fields, drift and signed signals', 'Eight isolated 59.54 keV point deposits show how position affects native SSD carrier motion and electrode signals. These probes are separate from the million-parent source spectra.')
    gallery += '<nav class="panel" aria-label="On this page" style="display:flex;gap:16px;flex-wrap:wrap"><a href="#readout-comparison">Center versus four channels</a><a href="#saved-carrier-drift">Carrier animations</a><a href="#saved-signed-signals">All eight positions</a><a href="#saved-field-weighting">Fields and weighting potentials</a></nav>'
    gallery += figure('case-center_bulk-signals.png', 'Central bulk point: actual electron/hole paths and five signed Q/I channels')
    gallery += '<section class="panel" id="readout-comparison"><h2>Center-only and four-channel observation</h2><p>The same fields and drift paths support either observation scheme. Four-channel readout observes strips 1–3 and guard 4 at virtual ground; bottom contact 5 is retained as a diagnostic channel. Seven probes end on one top electrode each. Returning neighbor transients do not demonstrate collected-charge sharing. The wing endpoint is incomplete, so its final charge is unknown.</p></section>'
    gallery += figure('readout-comparison.png', 'Same saved probes: center-strip observation versus all three strips and guard ring')
    gallery += '<section class="panel" id="saved-carrier-drift"><h2>Carrier motion at physical time</h2><div class="grid">'
    for ident in MOVIES:
        gallery += '<article><h3>'+escape(ident.replace('_', ' '))+'</h3><video controls preload="metadata" style="width:100%" poster="assets/case-'+ident+'-signals.png"><source src="assets/case-'+ident+'-drift.mp4" type="video/mp4"></video></article>'
    gallery += '</div></section>'
    gallery += '<details class="panel" id="saved-signed-signals"><summary>All eight positions and carrier endpoints</summary>'
    probe_names = {'center_bulk': 'Central bulk', 'right_strip_bulk': 'Below the right strip', 'interstrip_bulk': 'Between strips',
                   'guard_bulk': 'Below the guard ring', 'outer_margin': 'Unmetalized outer margin',
                   'near_lithium': 'Near the Li contact', 'wing': 'Peripheral wing', 'strip_end': 'Beyond a strip end'}
    state_labels = {'interpretable_saved_probe': 'Electrode endpoints available',
                    'unknown_native_terminal_row': 'Endpoint incomplete · final charge unknown'}
    for case in data['cases']:
        xyz = ', '.join(format(v, 'g') for v in case['position_mm'])
        gallery += '<h3>'+probe_names[case['id']]+'</h3><p>(x, y, z) = ('+xyz+') mm. <strong>'+state_labels[case['interpretation_status']]+'</strong>.</p>'
        if case['id'] != 'center_bulk':
            caption = probe_names[case['id']]+(' · written path and signal prefix; final endpoint unknown' if case['id'] == 'wing' else ' · native carrier trajectories and signed signals')
            gallery += figure(case['display_figure'], caption)
        if case['id'] == 'wing':
            gallery += '<p>The final hole row was unwritten. Only the 32 written path points and signal samples through 58 ns are shown; no completed hole endpoint or final collection is inferred.</p>'
        else:
            gallery += '<p>'+escape('; '.join(e['species'].capitalize()+' → electrode '+', '.join(map(str,e['contact_ids'])) for e in case['endpoints']))+'</p>'
    gallery += '</details><h2 id="saved-field-weighting">Field and weighting-potential sections</h2><p>Coordinates below are the actual saved native planes. Weighting potentials can use a different nearest plane for each contact.</p>'
    for sid, fields in data['field_slices'].items():
        field = fields['potential_V']
        plane = field['horizontal_axis']+'–'+field['vertical_axis']+' section at '+field['fixed_axis']+' = '+format(field['actual_position_mm'], 'g')+' mm'
        gallery += figure('fields-slice-'+sid+'.png', 'Electric potential, electric-field magnitude, net impurity and native depletion flag · '+plane+'.')
        coordinates = '; '.join('contact '+str(cid)+': '+fields[f'weighting_{cid}']['fixed_axis']+' = '+format(fields[f'weighting_{cid}']['actual_position_mm'], 'g')+' mm' for cid in range(1,6))
        gallery += figure('weighting-slice-'+sid+'.png', 'Dimensionless weighting potentials · '+field['horizontal_axis']+'–'+field['vertical_axis']+' sections. '+coordinates+'.')
    gallery += '<p><a href="technical.html">Numerical settings and model scope</a> · <a href="publication.json">Original probe IDs, raw endpoint flags and source records</a></p>'
    write_page(folder/'gallery.html', 'PLANAR3 · Fields and signals', gallery, 2)
    contacts = '<table><tr><th>ID</th><th>Contact</th><th>Potential V</th></tr>'+''.join('<tr><td>'+str(c['id'])+'</td><td>'+escape(c['name'])+'</td><td>'+str(c['potential_V'])+'</td></tr>' for c in item['contacts'])+'</table>'
    numerical = '<table><thead><tr><th>Numerical setting</th><th>Value</th><th>Unit</th></tr></thead><tbody>'
    for label, key, unit in (('Reference readout contact', 'contact', 'electrode ID'), ('Nominal drift time step', 'dt', 'ns'),
                            ('Minimum refinement spacing', 'min_grid', 'mm'), ('Initial maximum grid spacing', 'max_grid', 'mm'),
                            ('Carrier path sample budget', 'max_steps', 'samples'), ('Potential iteration budget per refinement', 'max_iterations', 'iterations'),
                            ('Solver thread limit', 'threads', 'threads')):
        numerical += '<tr><td>'+label+'</td><td>'+format(data['numerics'][key], 'g')+'</td><td>'+unit+'</td></tr>'
    numerical += '</tbody></table>'
    technical = hero('Parameters and files', 'Nominal model inputs, native SSD numerical settings and the saved source-campaign accounting.')
    technical += '<section class="panel"><h2>Model inputs and downloads</h2><p><a href="../../models/PLANAR3.yaml">Exact nominal model YAML</a> · <a href="../../downloads/PLANAR3.zip">Model ZIP</a> · <a href="../../models/catalog.json">Catalog, hashes and provenance</a></p>'+contacts+'</section>'
    technical += '<section class="panel"><h2>Isolated SSD probe settings</h2>'+numerical+'<p><a href="publication.json">Original numerical JSON and probe records</a></p></section>'
    technical += '<section class="panel"><h2>Million-parent campaigns: counts and readout</h2><p>These two campaigns include native charge transport and nominal electronics with peak ADC. They use center strip 2 and retain separate initial-parent denominators. Native-failed groups have unknown responses; accepted ADC counts do not include them.</p>'+counts+'<p><a href="publication.json">All counts, electronics settings, seeds and source hashes</a></p><ul>'
    for c in data['campaigns']:
        technical += '<li>'+escape(c['label'])+': <a href="assets/'+c['histogram_file']+'">Original merged stage bins and denominators</a>; seed '+str(c['seed'])+'.</li>'
    technical += '</ul><p>Raw transport data, native field caches, full per-event records and supplied photographs remain local. Unknown/failed responses retain their original accounting.</p></section>'
    technical += '<details class="panel"><summary>Physical model assumptions</summary><ul>'+''.join('<li>'+escape(a)+'</li>' for a in dict.fromkeys(data['physical_model_assumptions']))+'</ul></details>'
    technical += '<details class="panel"><summary>Scope of the eight isolated SSD probes</summary><p>The following statements apply to the isolated point-deposit examples, not to the two source campaigns with electronics.</p><ul>'+''.join('<li>'+escape(a)+'</li>' for a in dict.fromkeys(data['isolated_probe_assumptions']))+'</ul></details>'
    write_page(folder/'technical.html', 'PLANAR3 · Parameters and files', technical, 2)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--prepare', type=Path)
    action.add_argument('--prepare-presentation', type=Path, help='Stage display metadata only; no simulations or public build')
    action.add_argument('--summarize', type=Path, help='Make final local spectra and result entry only after both parent runs finish')
    action.add_argument('--wing-prefix', type=Path, help='Display the diagnosed written wing prefix; retain all raw outputs')
    action.add_argument('--redraw-weighting', type=Path, help='Correct two publication figure titles from saved native arrays only')
    parser.add_argument('--julia', type=Path)
    parser.add_argument('--ffmpeg', type=Path)
    args = parser.parse_args()
    if args.redraw_weighting:
        prepare_weighting_figures(args.redraw_weighting)
    elif args.wing_prefix:
        prepare_wing_prefix(args.wing_prefix)
    elif args.summarize:
        prepare_final_summary(args.summarize)
    elif args.prepare_presentation:
        prepare_presentation_records(args.prepare_presentation)
    else:
        if args.julia is None or args.ffmpeg is None:
            parser.error('--prepare requires --julia and --ffmpeg')
        prepare(args.prepare, args.julia, args.ffmpeg)
