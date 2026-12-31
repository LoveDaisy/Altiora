"""Semantic checks + exact numerical replay against committed compact evidence."""
import argparse,csv,json,math
from pathlib import Path
HERE=Path(__file__).resolve().parent

def compare(a,b,path='root'):
    if isinstance(a,dict):
        assert set(a)==set(b),(path,'keys')
        for k in a:
            if k!='seconds':compare(a[k],b[k],path+'.'+k)
    elif isinstance(a,list):
        assert len(a)==len(b),(path,'length')
        for i,(x,y) in enumerate(zip(a,b)):compare(x,y,path+f'[{i}]')
    elif isinstance(a,(int,float)) and not isinstance(a,bool):assert math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-7),(path,a,b)
    else:assert a==b,(path,a,b)

def verify(out,replay=False):
    out=Path(out);r=json.loads((out/'results.json').read_text());i=json.loads((out/'independent.json').read_text());lock=json.loads((HERE/'inputs.json').read_text())
    assert r['inputs']==[{k:x[k] for k in ['url','sha256','bytes']} for x in [*lock['sources'],*lock['masks'].values()]]
    assert 87<r['separation_m']<88 and .12<r['heading_change_deg']<.13
    for key,s in r['stations'].items():
        for field in ['lon','lat','ground_m','azimuth_deg','target_angle_deg']:assert abs(s[field]-lock['stations'][key][field])<1e-7,(key,field)
        assert abs(s['eye_absolute_m']-s['ground_m']-2)<1e-9
    A=r['directions']['max_line'][5];B=r['directions']['max_stencil'][5]
    assert A['offset_deg']==B['offset_deg']==10
    assert abs(A['horizon']['angle_deg']-14.668)<.001 and 153<A['horizon']['distance_m']<155
    assert abs(B['horizon']['angle_deg']-10.355)<.001 and 25530<B['horizon']['distance_m']<25550
    assert abs(A['scene']['upper_deg']-14.664)<.00001 and A['scene']['representative_distance_m']==154
    assert abs(B['scene']['upper_deg']-10.356)<.00001 and B['scene']['representative_distance_m']==25520
    assert 129<A['first_hits']['10']['distance_m']<132 and 25270<B['first_hits']['10']['distance_m']<25300
    assert 10700<B['first_hits']['9']['distance_m']<10730
    rows=list(csv.DictReader(open(out/'horizons.csv')));assert len(rows)==1202
    groups={k:{round(float(q['offset_deg']),1):q for q in rows if q['station']==k} for k in r['stations']}
    changed=[]
    for off,a in groups['max_line'].items():
        b=groups['max_stencil'][off]
        if float(a['distance_m'])<1000 and float(b['distance_m'])>5000:changed.append(off)
    assert changed==[round(3.4+j*.1,1) for j in range(267)]
    assert i['max_sphere_angle_error_deg']<1e-6
    assert len(i['common_targets'])==26
    assert all(q['classification_agreement'] for q in i['common_targets'] if not q['endpoint_sensitive'])
    cs={(q['station'],q['target']):q for q in i['common_targets']}
    for name in ['far_front_B10','max_stencil_slope5','max_stencil_slope10','max_stencil_slope15','max_stencil_slope20']:
        assert not cs['max_line',name]['sphere']['visible']
        assert cs['max_stencil',name]['sphere']['visible']
    assert all(cs[k,'near_front_A10']['sphere']['visible'] for k in r['stations'])
    assert all(cs[k,'proxy_endpoint']['sphere']['visible'] for k in r['stations'])
    assert not cs['max_stencil','far_B10']['sphere']['visible']
    assert cs['max_stencil','far_B10']['sphere']['terminal_min_clearance_m'] < -1e-5
    assert cs['max_stencil','far_B10']['endpoint_sensitive']
    for key in r['stations']:
        values=[x['angle_deg'] for x in r['sampling'] if x['station']==key and 'step_m' in x]
        assert max(values)-min(values)<.0001
    assert all(x['above_surface'] == (x['relative10'] is not None) == (x['fixed_A10'] is not None) for x in r['eye_height_controls'])
    for q in r['evolution']:
        assert q['fixed_A_height_valid']==(q['fixed_A_height'] is not None)
        assert abs(q['eye_absolute_m']-q['ground_m']-2)<1e-9
    for name,support in r['support_masks'].items():
        w=support['FLM']['weights'];z=support['DEM']['values']
        assert abs(sum(sum(x) for x in w)-1)<1e-12
        assert abs(sum(w[j][k]*z[j][k] for j in range(2) for k in range(2))-support['DEM']['sample_m'])<1e-8
    assert r['support_masks']['A']['FLM']['values']==[[5,5],[5,5]]
    assert r['support_masks']['B']['FLM']['values']==[[5,5],[5,5]]
    assert r['support_masks']['near_A10']['FLM']['values']==[[5,5],[5,5]]
    assert r['support_masks']['far_B10']['FLM']['values']==[[7,7],[7,7]]
    checks=['input identity','locked stations and 2m eyes','scene upper bins','first-hit versus horizon','267 paired angular samples','26 paired LOS checks; sampled endpoints flagged','independent ECEF horizon/first-hit angles','radial phase convergence','invalid underground controls excluded','native support weights and source categories']
    if replay:
        for file in ['results.json','independent.json']:compare(json.loads((HERE/'evidence'/file).read_text()),json.loads((out/file).read_text()),file)
        for file in ['horizons.csv','profiles10.csv','key-directions.csv','common-targets.csv','evolution.csv']:
            old=list(csv.DictReader(open(HERE/'evidence'/file)));new=list(csv.DictReader(open(out/file)))
            assert len(old)==len(new),file
            for j,(x,y) in enumerate(zip(old,new)):
                assert set(x)==set(y)
                for k in x:
                    try:compare(float(x[k]),float(y[k]),f'{file}[{j}].{k}')
                    except ValueError:assert x[k]==y[k],(file,j,k)
        assert (HERE/'evidence'/'READOUTS.md').read_text()==(out/'READOUTS.md').read_text()
        checks.append('committed compact evidence replay (runtime excluded)')
    return dict(passed=True,checks=checks,changed_angular_columns=len(changed),common_target_observer_pairs=len(i['common_targets']))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',default=str(HERE/'evidence'));p.add_argument('--replay',action='store_true');a=p.parse_args();print(json.dumps(verify(a.out,a.replay),indent=2))
