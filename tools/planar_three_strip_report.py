"""Render declared geometry or saved native PLANAR3 SSD data; never solve physics."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
from pathlib import Path

os.environ.setdefault('MPLCONFIGDIR', str(Path(__file__).resolve().parents[1]/'.local/planar-three-strip-v1/matplotlib'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import animation
from matplotlib.patches import Rectangle
import numpy as np

COLORS = {1: '#3577b8', 2: '#d06e20', 3: '#328a67', 4: '#8261a8', 5: '#59636e'}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def boxes(geometry):
    if 'box' in geometry:
        yield geometry['box']
    else:
        for part in geometry['union']:
            yield from boxes(part)


def top_pattern(ax, geometry, *, labels=True):
    xmin, xmax, ymin, ymax, *_ = geometry['top_face_bounds_mm']
    if 'semiconductor_geometry' in geometry:
        for box in sorted(boxes(geometry['semiconductor_geometry']), key=lambda b: b['origin'][2]+b['widths'][2]/2):
            width, length, height = box['widths']; x, y, z = box['origin']
            ax.add_patch(Rectangle((x-width/2, y-length/2), width, length,
                                   facecolor='#d2d7d7' if z+height/2>2.01 else '#f6f7f5',
                                   edgecolor='#a2acb0', linewidth=.8))
    ax.add_patch(Rectangle((xmin, ymin), xmax-xmin, ymax-ymin,
                           facecolor='#ecede9', edgecolor='#303c44', linewidth=1.5))
    for contact in geometry['top_contacts']:
        for box in boxes(contact['geometry']):
            width, length, _ = box['widths']
            x, y, _ = box['origin']
            ax.add_patch(Rectangle((x-width/2, y-length/2), width, length,
                                   facecolor=COLORS[contact['id']], edgecolor='white', linewidth=.5))
        if labels and contact['id'] <= 3:
            box = next(boxes(contact['geometry']))
            ax.text(*box['origin'][:2], f"{contact['id']}", ha='center', va='center',
                    color='white', weight='bold', fontsize=13)
    if labels:
        ax.text(0, ymax-1.5, 'GR 4', color='white', ha='center', va='center', weight='bold')
    bounds = geometry.get('bounds_mm', geometry['top_face_bounds_mm'])
    ax.set(xlabel='x across strips (mm)', ylabel='y along strips (mm)',
           xlim=(bounds[0]-1.8, bounds[1]+1.8), ylim=(bounds[2]-1.8, bounds[3]+1.8), aspect='equal')
    ax.spines[['top', 'right']].set_visible(False)


def geometry_preview(geometry, output):
    output.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7.5, 8.2), constrained_layout=True)
    top_pattern(ax, geometry)
    xmin, xmax, ymin, ymax, _, _ = geometry['top_face_bounds_mm']
    ax.annotate('', (xmin, ymin-.75), (xmax, ymin-.75),
                arrowprops=dict(arrowstyle='<->', color='#303c44'))
    ax.text(0, ymin-1.05, f'{xmax-xmin:g} mm', ha='center', va='top')
    ax.annotate('', (xmax+.75, ymin), (xmax+.75, ymax),
                arrowprops=dict(arrowstyle='<->', color='#303c44'))
    ax.text(xmax+1.05, 0, f'{ymax-ymin:g} mm', rotation=90, ha='left', va='center')
    d = geometry['derived_dimensions_mm']
    ax.set_title('PLANAR3 · declared top electrode pattern\n'
                 f'Strip pitch {d["strip_pitch"]:g} mm · side gap to GR {d["guard_to_strip_side_gap"]:g} mm', pad=14)
    for extension in ('png', 'svg'):
        fig.savefig(output/f'geometry-top.{extension}', dpi=165, facecolor='white')
    plt.close(fig)
    if 'semiconductor_geometry' in geometry:
        fig, axes = plt.subplots(2, 1, figsize=(11, 9), constrained_layout=True)
        for horizontal, ax in enumerate(axes):
            fixed = 1-horizontal
            for box in boxes(geometry['semiconductor_geometry']):
                widths, origin = box['widths'], box['origin']
                if origin[fixed]-widths[fixed]/2 <= 0 <= origin[fixed]+widths[fixed]/2:
                    ax.add_patch(Rectangle((origin[horizontal]-widths[horizontal]/2, origin[2]-widths[2]/2),
                                          widths[horizontal], widths[2], facecolor='#dfe5e5', edgecolor='#7e8e94'))
            for contact in geometry['top_contacts']+[{'id': 5, 'geometry': geometry['bottom_contact_geometry']}]:
                for box in boxes(contact['geometry']):
                    widths, origin = box['widths'], box['origin']
                    if origin[fixed]-widths[fixed]/2 <= 0 <= origin[fixed]+widths[fixed]/2:
                        ax.plot([origin[horizontal]-widths[horizontal]/2, origin[horizontal]+widths[horizontal]/2],
                                [origin[2], origin[2]], lw=4, color=COLORS[contact['id']])
            bounds = geometry['bounds_mm']
            ax.set(xlabel=f'{"xy"[horizontal]} (mm)', ylabel='z (mm)',
                   xlim=(bounds[horizontal*2]-1,bounds[horizontal*2+1]+1), ylim=(-.7,9), aspect='equal',
                   title=f'Nominal {"xy"[horizontal]}-z center section · {"yx"[horizontal]} = 0 mm')
            ax.axhline(2, color='#8a969a', lw=.7, ls=':')
            ax.axhline(2.5, color='#8a969a', lw=.7, ls=':')
        fig.suptitle('Groove floor z = 2 mm · perimeter wing top z = 2.5 mm · central top z = 8.1 mm')
        fig.savefig(output/'geometry-sections.png', dpi=165, facecolor='white');plt.close(fig)
    text = '''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PLANAR3 geometry</title><style>body{font:16px/1.6 system-ui;max-width:900px;margin:auto;padding:24px;color:#183348}img{max-width:100%}table{border-collapse:collapse}td,th{padding:7px 16px;border-bottom:1px solid #ccd}</style>
<h1>三条带平面锗探测器：已知顶面结构</h1>
<p>蓝、橙、绿为左／中／右条带（ID 1／2／3），紫色为保护环 GR（ID 4）。原点位于顶面中心的投影；x 横跨条带，y 沿条带，z 从晶体底面向上。</p>
<img src="geometry-top.png" alt="Declared top electrode geometry">
<p><a href="geometry-top.svg">矢量图</a> · <a href="geometry.json">原始几何记录</a></p>'''
    text += '<table><tr><th>尺寸</th><th>mm</th></tr>'
    for label, value in [('顶面 x 宽', xmax-xmin), ('顶面 y 长', ymax-ymin),
                         ('条带中心间距', d['strip_pitch']), ('外条带至 GR 的 x 间隙', d['guard_to_strip_side_gap']),
                         ('条带端点至 GR 的 y 间隙', d['guard_to_strip_end_gap'])]:
        text += f'<tr><td>{label}</td><td>{value:g}</td></tr>'
    text += '</table>'
    if 'semiconductor_geometry' in geometry:
        text += '<h2>名义晶体截面</h2><img src="geometry-sections.png" alt="Nominal crystal center sections"><p>名义底板到 z=2 mm；全周翼上表面 z=2.5 mm；翼宽 2 mm；中心塔与翼之间的槽宽 0.5 mm。底部锂电极为 ID 5。</p>'
        text += '<details><summary>模型输入与近似</summary><ul>'+''.join('<li>'+html.escape(x)+'</li>' for x in geometry.get('model_assumptions', []))+'</ul></details>'
    else:
        text += '<p>底部翼与沟槽的截面关系尚待明确。</p>'
    text += '<p>这些是几何图；没有生成电势、电场、漂移轨迹或信号，也没有从加工工艺推算实测锂层厚度。</p>'
    (output/'index.html').write_text(text, encoding='utf-8')


def heatmap(ax, field, title, *, cmap='viridis', clim=None):
    values = np.asarray(field['values'], dtype=float)
    values = np.ma.array(values, mask=~np.asarray(field['inside_semiconductor'], dtype=bool))
    image = ax.pcolormesh(field['horizontal_mm'], field['vertical_mm'], values, shading='nearest', cmap=cmap)
    if clim:
        image.set_clim(*clim)
    ax.set(title=title, xlabel=f'{field["horizontal_axis"]} (mm)', ylabel=f'{field["vertical_axis"]} (mm)', aspect='equal')
    return image


def field_figures(maps, output):
    paths = []
    for plane in maps['slices']:
        fields = plane['fields']
        p = fields['potential_V']
        suffix = f'{p["fixed_axis"]}={p["actual_position_mm"]:.4g} mm'
        fig, axes = plt.subplots(2, 2, figsize=(12, 9), constrained_layout=True)
        for ax, key, title, cmap in zip(axes.flat,
                ('potential_V', 'field_magnitude_V_per_cm', 'net_impurity_cm3', 'undepleted_native_flag'),
                ('Electric potential · V', 'Electric field magnitude · V/cm', 'Net impurity · cm⁻³', 'Native undepleted flag · 0/1'),
                ('viridis', 'magma', 'coolwarm', 'cividis')):
            image = heatmap(ax, fields[key], title, cmap=cmap, clim=(0, 1) if key.endswith('flag') else None)
            fig.colorbar(image, ax=ax, shrink=.8)
        fig.suptitle(f'Native SSD grid slice · {suffix}\nRequested {p["requested_position_mm"]:.4g} mm; nearest stored grid plane')
        filename = f'fields-slice-{plane["slice_id"]}.png'
        fig.savefig(output/filename, dpi=145, facecolor='white'); plt.close(fig)
        paths.append(filename)
        fig, axes = plt.subplots(1, 5, figsize=(20, 6), constrained_layout=True)
        for cid, ax in enumerate(axes, 1):
            image = heatmap(ax, fields[f'weighting_{cid}'], f'Contact {cid}', clim=(0, 1))
            fig.colorbar(image, ax=ax, shrink=.65)
        fig.suptitle(f'Native weighting potentials · {suffix} · dimensionless')
        filename = f'weighting-slice-{plane["slice_id"]}.png'
        fig.savefig(output/filename, dpi=135, facecolor='white'); plt.close(fig)
        paths.append(filename)
    return paths


def case_figures(case, geometry, output):
    slug = re.sub(r'[^A-Za-z0-9_-]+', '-', str(case['id'])).strip('-') or 'deposit'
    prefix = f'case-{slug}'
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
    top_pattern(axes[0, 0], geometry, labels=False)
    for path in case['paths']:
        xyz = np.asarray(path['xyz_mm'])
        color = '#206db1' if path['species'] == 'electron' else '#c54635'
        axes[0, 0].plot(xyz[:, 0], xyz[:, 1], color=color, lw=2, label=path['species'])
        axes[0, 1].plot(xyz[:, 0], xyz[:, 2], color=color, lw=2, label=path['species'])
    axes[0, 0].set_title('Actual drift · top projection')
    axes[0, 0].legend(frameon=False)
    axes[0, 1].set(title='Actual drift · x-z projection', xlabel='x (mm)', ylabel='z (mm)', aspect='equal')
    for c in case['channels']:
        color = COLORS[c['contact_id']]
        axes[1, 0].plot(c['time_ns'], c['signed_charge_fC'], color=color, label=f'{c["contact_id"]} {c["name"]}')
        middle = (np.asarray(c['current_interval_start_ns']) + c['current_interval_end_ns'])/2
        axes[1, 1].plot(middle, c['current_nA'], color=color)
    axes[1, 0].set(title='All five signed induced charges', xlabel='Time (ns)', ylabel='Q (fC)')
    axes[1, 1].set(title='Signed interval currents · ΔQ/Δt', xlabel='Time (ns)', ylabel='I (nA)')
    axes[1, 0].legend(frameon=False, fontsize=8)
    for ax in axes.flat:
        ax.grid(alpha=.15)
    fig.suptitle(f'Deposit {case["id"]} · {case["deposited_energy_keV"]:g} keV at {case["position_mm"]} mm')
    filename = prefix+'-signals.png'
    fig.savefig(output/filename, dpi=150, facecolor='white'); plt.close(fig)

    # Every marker and trace is indexed against saved native physical timestamps.
    # Frame thinning affects playback only; full samples remain in study.json.
    fig, (drift_ax, signal_ax) = plt.subplots(1, 2, figsize=(12, 5.5), constrained_layout=True)
    paths = []
    for p in case['paths']:
        xyz = np.asarray(p['xyz_mm']); color = '#206db1' if p['species']=='electron' else '#c54635'
        drift_ax.plot(xyz[:, 0], xyz[:, 2], color=color, alpha=.2, lw=1)
        line, = drift_ax.plot([], [], color=color, lw=2, label=p['species'])
        marker, = drift_ax.plot([], [], 'o', color=color, ms=6)
        paths.append((p, xyz, line, marker))
    drift_ax.set(xlabel='x (mm)', ylabel='z (mm)', title='Native carrier drift · x-z', aspect='equal')
    drift_ax.legend(frameon=False)
    traces = []
    for c in case['channels']:
        signal_ax.plot(c['time_ns'], c['signed_charge_fC'], color=COLORS[c['contact_id']], alpha=.16)
        line, = signal_ax.plot([], [], color=COLORS[c['contact_id']], lw=2, label=str(c['contact_id']))
        traces.append((c, line))
    signal_ax.set(xlabel='Physical time (ns)', ylabel='Signed Q (fC)', title='All five electrode signals')
    signal_ax.legend(title='Contact', ncol=5, frameon=False)
    end = max(c['time_ns'][-1] for c in case['channels'])
    clock = fig.suptitle('')
    frame_times = np.linspace(0, end, 100)

    def update(t):
        for p, xyz, line, marker in paths:
            n = max(1, int(np.searchsorted(p['time_ns'], t, side='right')))
            line.set_data(xyz[:n, 0], xyz[:n, 2])
            marker.set_data([xyz[n-1, 0]], [xyz[n-1, 2]])
        for c, line in traces:
            n = max(1, int(np.searchsorted(c['time_ns'], t, side='right')))
            line.set_data(c['time_ns'][:n], c['signed_charge_fC'][:n])
        clock.set_text(f'Deposit {case["id"]} · t = {t:.1f} ns')

    movie = animation.FuncAnimation(fig, update, frames=frame_times, interval=60, blit=False)
    gif = prefix+'-drift.gif'
    movie.save(output/gif, writer=animation.PillowWriter(fps=16), dpi=95)
    plt.close(fig)
    return [filename, gif]


def report(study):
    study = study.resolve()
    data = read(study/'study.json'); geometry = read(study/'geometry.json')
    output = study/'figures'; output.mkdir(exist_ok=True)
    images = field_figures(read(study/'field-maps.json'), output)
    for case in data['cases']:
        images.extend(case_figures(case, geometry, output))
    text = '''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PLANAR3 native SSD study</title><style>body{font:16px/1.6 system-ui;max-width:1250px;margin:auto;padding:24px;color:#183348}img{max-width:100%}table{border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid #ccd}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>
<h1>PLANAR3 · native SSD fields, drift and signed signals</h1>'''
    text += f'<p>Saved calculation status: <strong>{html.escape(data["status"])}</strong>. All five electrode signals are retained, including zero-final-charge transients. Center-only readout uses contact 2; four-channel readout uses 1–4, with the same declared DC electrostatics.</p>'
    text += '<p><a href="study.json">Full native sampled records and endpoints</a> · <a href="field-maps.json">Native grid maps</a> · <a href="resolved-model.json">Resolved physical model</a> · <a href="request.json">Original declaration</a></p>'
    text += '<h2>Declared inputs and approximations</h2><pre>'+html.escape(json.dumps(read(study/'request.json'), ensure_ascii=False, indent=2))+'</pre>'
    text += '<p>'+' '.join(html.escape(x) for x in data['assumptions'])+'</p>'
    text += '<p>'+' '.join(html.escape(x) for x in data.get('physical_model_assumptions', []))+'</p>'
    text += '<h2>Carrier endpoints</h2><table><tr><th>Deposit</th><th>Carrier</th><th>Endpoint mm</th><th>Contacts</th><th>Status</th></tr>'
    for case in data['cases']:
        for endpoint in case['endpoints']:
            text += '<tr>'+''.join(f'<td>{html.escape(str(v))}</td>' for v in
                (case['id'], endpoint['species'], endpoint['position_mm'], endpoint['contact_ids'], endpoint['status']))+'</tr>'
    text += '</table><h2>Saved-data figures and animations</h2>'
    for image in images:
        text += f'<figure><figcaption>{html.escape(image)}</figcaption><a href="figures/{image}"><img src="figures/{image}" loading="lazy"></a></figure>'
    (study/'index.html').write_text(text, encoding='utf-8')
    receipt = {'source_study_sha256': hashlib.sha256((study/'study.json').read_bytes()).hexdigest(),
               'rendering': 'Saved native data only; no SSD solve or radiation generation',
               'matplotlib_version': matplotlib.__version__, 'figures': images}
    (output/'render.json').write_text(json.dumps(receipt, indent=2)+'\n', encoding='utf-8')
    print(study/'index.html')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--study', type=Path)
    choice.add_argument('--geometry', type=Path, help='Saved geometry_description JSON; no physical computation')
    parser.add_argument('--output', type=Path, help='Geometry preview destination (defaults to geometry JSON parent)')
    args = parser.parse_args()
    if args.geometry:
        destination = args.output or args.geometry.parent
        geometry = read(args.geometry)
        if args.geometry.resolve() != (destination/'geometry.json').resolve():
            destination.mkdir(parents=True, exist_ok=True)
            (destination/'geometry.json').write_bytes(args.geometry.read_bytes())
        geometry_preview(geometry, destination)
        print(destination/'index.html')
    else:
        report(args.study)
