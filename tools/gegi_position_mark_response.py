"""Position-specific mean responses for measured Co-60 energy and first-step contacts."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

import gegi_marked_pose_range as model
from gegi_pose_range_response import W, bind, bound, read, save
from gegi_stream_mark_range import contractions

KIND = 'gegi_position_mark_response_v1'


def inputs(cfg):
    """Preserve each parent denominator. Use only the training half at pilot positions."""
    for item in cfg['inputs']:
        bound(item)
    cal = read(cfg['calibration'])
    archive = read(cfg['archive'])
    guided = read(cfg['guided'])
    clock = read(guided['clock'])
    W.require(cal['kind']==model.KIND+'_calibration' and archive['matrix']==clock['matrix']
              ==read(read(cal['declaration'])['response'])['matrix']
              and read(archive['declaration'])['template']==read(guided['declaration'])['template'],
              'Keep the isolated readout and local detector frame fixed.')
    columns = {}
    for key,block in cal['train'].items():
        if key==archive['position']:
            n = archive['column']['n']
            samples = ((row,1/n) for ref in archive['parts'] for row in read(ref)['rows'])
            strata = 1
            source = 'archive'
        elif key in guided['banks']:
            bank = guided['banks'][key]
            n = bank['parents']
            W.require(n%2==0 and bank['position_mm']==cal['positions'][key]
                      and n==clock['co'][key]['n'], 'Keep both alternating guide strata.')
            samples = ((item['record'],item['mass']) for item in map(read,bank['records']))
            strata = 2
            source = 'guided'
        else:
            n = block['n']
            W.require(block['unknown']==0, 'Use the original resolved training halves.')
            columns[key] = dict(source='pilot',n=n,strata=1,marks=block['marks'],missing=0.,
                                weights=[1/n]*len(block['marks']),groups=[0]*len(block['marks']))
            continue
        marks,weights,groups,missing = [],[],[],[]
        for row,mass in samples:
            if row['triggered'] is None:
                missing.append(mass)
            elif row['triggered']:
                marks.append(model.mark(dict(row,key=row['mark'])))
                weights.append(mass)
                groups.append(row['id']%strata)
        W.require(len(marks)==(archive['summary']['trigger'] if strata==1 else bank['triggered'])
                  and len(missing)==(archive['column']['unknown'] if strata==1 else bank['unknown']),
                  'Use every original first trigger and unresolved parent.')
        columns[key] = dict(source=source,n=n,strata=strata,marks=marks,weights=weights,
                            groups=groups,missing=math.fsum(missing))
    return cal,columns


def moments(cal, columns):
    """Contract the original unit-norm kernel once, retaining the two guide strata."""
    marks,indices,masses = [],[],[]
    groups = {}
    for key,c in columns.items():
        start = sum(map(len,groups.values()))
        groups[key] = list(range(start,start+c['strata']))
        marks.extend(c['marks'])
        indices.extend(start+i for i in c['groups'])
        masses.extend(c['weights'])
    size = sum(map(len,groups.values()))
    weights = np.eye(size)[indices]*np.array(masses)[:,None]
    cross = contractions(marks,weights,cal['energy_scale_keV'])
    gram = weights.T@cross
    mapping = np.zeros((size,len(columns)))
    summary = {}
    for j,(key,c) in enumerate(columns.items()):
        idx = groups[key]
        mapping[idx,j] = 1.
        n = c['n']//len(idx)
        offset = cal['offsets'][key]
        mass = math.fsum(c['weights'])
        W.require(mass>0 and offset>0,'An empty measured bank cannot determine a contact distribution.')
        # Fixed-stratum variance of each weighted sum includes the silent
        # parents as zero vectors. A single decay contributes at most one vector.
        variance = shape_variance = 0.
        mean = mapping[:,j]/mass
        norm = float(mean@gram@mean)
        squared = 0.
        for h in idx:
            w = weights[:,h]
            squared += float(w@w)
            variance += (n*float(w@w)-gram[h,h])/(n-1)
            # Ratio derivative for the conditional distribution given a trigger.
            center = np.eye(size)[h]-w.sum()*mean
            diagonal = (w*w)@(1.-2.*(cross@mean)+norm)
            shape_variance += (n*diagonal-center@gram@center)/((n-1)*mass**2)
        summary[key] = dict(position_mm=cal['positions'][key],source=c['source'],parents=c['n'],
            triggers=len(c['marks']),mass=mass,missing=c['missing'],offset=offset,
            effective_triggers=mass**2/squared,response_variance=max(0.,float(variance))/offset**2,
            shape_variance=max(0.,float(shape_variance)))
    return summary,mapping.T@gram@mapping


def compare(summary, gram, anchor, target):
    a,b = summary[anchor],summary[target]
    W.require(b['source']=='guided' and a['source']!='guided' and a['position_mm'][0]*b['position_mm'][0]>0,
              'Compare independent positions on the same side only.')
    i,j = list(summary).index(anchor),list(summary).index(target)
    def change(denom,variance,missing):
        v = np.zeros(len(summary))
        v[i],v[j] = -1/a[denom],1/b[denom]
        distance = math.sqrt(max(0.,float(v@gram@v)))
        shift = missing(a)+missing(b)
        return dict(distance=distance,completion=[max(0.,distance-shift),distance+shift],
                    sampling_rms=math.sqrt(a[variance]+b[variance]))
    # All feature vectors have norm one and inner product at least 1/2.
    # Hence their diameter is at most one for missing conditional marks.
    return dict(anchor=anchor,target=target,
        response=change('offset','response_variance',lambda c:c['missing']/c['offset']),
        shape=change('mass','shape_variance',lambda c:c['missing']/(c['mass']+c['missing'])))


def run(declaration,folder):
    cfg = read(declaration)
    W.require(cfg['kind']==KIND+'_declaration' and not (folder/'COMPLETE.json').exists(),
              'Use one declared calibration with no observations.')
    cal,columns = inputs(cfg)
    summary,gram = moments(cal,columns)
    comparisons = [compare(summary,gram,*pair) for pair in cfg['pairs']]
    folder.mkdir(parents=True,exist_ok=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,status='calibration_only',declaration=declaration,
         producer=bind(Path(__file__)),columns=summary,order=list(columns),gram=gram.tolist(),
         comparisons=comparisons,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args = parser.parse_args()
    W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep measured responses local.')
    run(bind(args.declaration),args.output.resolve())
