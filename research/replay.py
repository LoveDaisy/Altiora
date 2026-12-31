"""Read-only, bounded offline audit. Python stdlib + Node; never fetches or caches.

Numerical audits of retained tables are distinct from raw-terrain recomputation.
Historical manifests remain authoritative; source/doc drift is informational.
"""
import argparse
from collections import Counter
import csv
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def require(condition, label):
    if not condition:
        raise ValueError(label)


def close(actual, expected, tolerance=1e-7, label='numeric mismatch'):
    require(math.isfinite(actual) and math.isfinite(expected) and abs(actual-expected) <= tolerance,
            f'{label}: {actual} != {expected} (tolerance {tolerance})')


def read(path):
    def unique(pairs):
        result = {}
        for key,value in pairs:
            require(key not in result,f'{path}: duplicate JSON member {key}')
            result[key] = value
        return result
    return json.loads(path.read_text(),object_pairs_hook=unique)


def table(path):
    op = gzip.open if path.suffix == '.gz' else open
    with op(path, 'rt', newline='') as stream:
        return list(csv.DictReader(stream))


def run_json(args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=45,
                            env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
    require(result.returncode == 0, f'{args[0:2]}: exit {result.returncode}\n{result.stderr}\n{result.stdout}')
    return json.loads(result.stdout)


def historical(root, directory):
    """Check scientific artifacts, retain full manifest; do not freeze old source."""
    folder = root/'research'/directory
    manifest = read(folder/'evidence-manifest.json')
    checked = 0
    drift = []
    for name, record in manifest['files'].items():
        expected = record['sha256'] if isinstance(record, dict) else record
        if name.startswith('evidence/') or name == 'cases.json':
            # Event CSV precision/manifest is maintained by the saddle Goal.
            # Consume the current manifest, never embed its old digest here.
            actual = hashlib.sha256((folder/name).read_bytes()).hexdigest()
            require(actual == expected, f'{directory}/{name}: historical SHA256 mismatch')
            checked += 1
        else:
            path = folder/name
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                drift.append(name)
    return dict(manifest=f'research/{directory}/evidence-manifest.json',
                artifacts_checked=checked, source_or_doc_drift=drift)


def meili(root):
    meta = read(root/'public/data/meili.json')
    close(len((root/'public/data/meili.u16').read_bytes()), meta['width']*meta['height']*2, 0, 'grid bytes')
    require(hashlib.sha256((root/'public/data/meili.u16').read_bytes()).hexdigest() == meta['sha256'], 'meili grid SHA256')
    r = run_json(['node', str(HERE/'replay-meili.mjs'), str(root)])
    close(r['valley_m'], 3952.2961415, 1e-5, 'original valley distance')
    close(r['valley_height_m'], 1997.36115534, 1e-5, 'original valley height')
    close(r['peak']['clearance_deg'], -.0238886415674191, 1e-9, 'peak obstruction')
    require(not r['peak']['visible'], 'direction marker cannot imply a visible summit')
    require([v['visible'] for v in r['fills']] == [False, False, False, True, True], 'fill visibility vector')
    critical = r['fills'][3]
    require(critical['rounding_sensitive'] and [a['visible'] for a in critical['alternatives']] == [False, True],
            '99.96% separate / fused arithmetic must disagree')
    close(r['fills'][2]['hit_m'], 2174.251899, .002, '99% first hit')
    close(r['fills'][2]['blocker_m'], 2539.929, .002, '99% limiting fold')
    wgs = run_json([sys.executable, str(root/'scripts/independent_geometry.py')])
    close(wgs['elevation_deg'], r['summit_elevation_deg'], .03, 'independent WGS84 vs spherical elevation')
    return dict(application_recalculation=r, independent_wgs84=wgs,
                limit='Same delivered DSM; no raw DEM, EGM2008 conversion or GPU/browser replay.')


def hidden(root):
    history = historical(root, 'hidden-valley')
    folder = root/'research/hidden-valley/evidence'
    report = read(folder/'results.json')
    rows = table(folder/'sections.csv')
    x = [float(r['distance_m']) for r in rows]
    require(all(b > a for a,b in zip(x,x[1:])), 'hidden section order')
    eye = report['camera']['eye']
    distance = report['camera']['horizontalDistance']
    peak_y = report['camera']['peak'][1]
    areas = {}
    # Independent trapezoids split where the eye-to-summit chord crosses a segment.
    for name, case in report['cases'].items():
        gaps = [eye+(peak_y-eye)*d/distance-float(row[name+'_y_m']) for d,row in zip(x,rows)]
        area = 0.
        for a,b,u,v in zip(x,x[1:],gaps,gaps[1:]):
            if u >= 0 and v >= 0:
                area += (b-a)*(u+v)/2
            elif max(u,v) > 0:
                area += (b-a)*max(u,v)**2/(2*abs(u-v))
        close(area, case['areaBelowEyeSummitLine'], .01, name+' section area m2')
        close(case['minimumHeight']+case['peakValleyRelief'], 6636, 1e-7, name+' relief identity')
        areas[name] = area/1e6
    for scale in ['1x','2x']:
        for name in ['hidden_raise','hidden_dig']:
            r = report['raster'][name+'_'+scale]
            require(r['depthChangedOver1mm'] == 0 and r['maxFiniteDepthChange'] == 0, name+' retained depth equality')
        for name in ['raise_718','visible_raise','visible_718']:
            require(report['raster'][name+'_'+scale]['depthChangedOver1mm'] > 0, name+' negative control must be visible')
    cert = report['certificates']['hidden_sweep']
    require(cert['paddedCoverage'] and cert['uncoveredAngularArea'] == 0 and
            cert['supportMinAlong'] > cert['foregroundMaxAlong'], 'retained foreground coverage certificate')
    return dict(history=history, independently_integrated_area_km2=areas,
                hidden_dig_relief_gain_m=report['cases']['hidden_dig']['peakValleyRelief']-report['cases']['baseline']['peakValleyRelief'],
                limit='Depth counts and swept-coverage certificate audited as historical evidence, not rerendered.')


def intervals(record):
    spans = record['intervalsDegrees']
    require(all(-30 <= a < b <= 30 for a,b in spans), 'invalid interval')
    require(all(a[1] < b[0] for a,b in zip(spans, spans[1:])), 'intervals overlap')
    centre = [(a,b) for a,b in spans if a <= 0 <= b]
    require(len(centre) == 1, 'one component must contain centre')
    close(sum(b-a for a,b in spans), record['totalDegrees'], label='total angular width')
    close(centre[0][1]-centre[0][0], record['connectedDegrees'], label='connected angular width')


def crossings(data, level):
    return [a+(level-v)*(b-a)/(w-v) for (a,v),(b,w) in zip(data,data[1:]) if (v>=level) != (w>=level)]


def station_sequence(actual, expected, tolerance, label):
    require(len(actual)==len(expected),f'{label} station coverage: {len(actual)} rows, expected {len(expected)}')
    for index,(a,b) in enumerate(zip(actual,expected)):
        close(a,b,tolerance,f'{label} station coverage at {index}')


def namcha_stations(distance, bottleneck):
    # compute.py:ray(step=1) then export indices 0, every tenth, endpoint,
    # and the minimum-clearance interior station. No terrain/search needed.
    full = [.25,.5,*range(1,math.ceil(distance-1e-5)),distance]
    index = min(range(len(full)-1),key=lambda i:abs(full[i]-bottleneck))
    close(full[index],bottleneck,1e-7,'Namcha bottleneck must be on full interior station grid')
    indices = sorted({0,*range(0,len(full),10),len(full)-1,index})
    return [full[i] for i in indices]


def strictly_clear(margin):
    # Gongga METHOD.md/search.py require positive clearance; tangency is excluded.
    return margin > 0


def saddle(root):
    history = historical(root, 'wall-width')
    folder = root/'research/wall-width/evidence'
    report = read(folder/'saddle-results.json')
    local = table(folder/'saddle-local-cuts.csv')
    for name, case in report['cases'].items():
        data = [(float(r['azimuth_deg']),float(r['elevation_deg'])) for r in local if r['case'] == name]
        require(all(a[0] < b[0] for a,b in zip(data,data[1:])), name+' cut order')
        for level, record in zip(case['levels'], case['saddle']['local0001DegreeCutCrossings']):
            intervals(level['analytic'])
            close(level['q']*report['centreElevationDegrees'], level['elevationDegrees'], label='q times centre')
            got = crossings(data, level['elevationDegrees'])
            want = record['analyticCrossingsDegrees']
            require(len(got) == len(want), name+' crossing count')
            for a,b in zip(got,want):close(a,b,1e-6,name+' independent local crossing')
            endpoints = [v for span in level['analytic']['intervalsDegrees'] for v in span]
            require(all(any(abs(a-b)<1e-6 for b in endpoints) for a in got),name+' gap roots must delimit analytic intervals')
        before, after = case['interactiveLevels']
        for level in case['interactiveLevels']:intervals(level['analytic'])
        close(before['analytic']['connectedDegrees']-after['analytic']['connectedDegrees'],
              case['definitionExcludedDegrees']+case['belowHighWithinFormerCentreDegrees'], label=name+' excluded width partition')
    wall = report['cases']['wall']['levels'][0]
    spans = wall['analytic']['intervalsDegrees']
    gap = spans[1][0]-spans[0][1]
    close(gap,.001348752536,1e-9,'wall q=.870 actual gap')
    require(wall['sampling']['fine005']['connectedDegrees']-wall['analytic']['connectedDegrees'] > 19,
            'fine sampling must exhibit false connection')
    real = report['cases']['real']['levels']
    close(real[0]['analytic']['connectedDegrees']-real[1]['analytic']['connectedDegrees'],7.53004053,1e-6,'real saddle loss')
    return dict(history=history, wall_gap_deg=gap, wall_connected_deg=wall['analytic']['connectedDegrees'],
                sampled_connected_deg=wall['sampling']['fine005']['connectedDegrees'],
                limit='Local cut roots and interval algebra recomputed; full mesh edge union/rendering remain historical.')


def gongga(root):
    folder = root/'research/gongga'
    report = read(folder/'results.json')
    ids = [case['id'] for case in report['cases']]
    require(len(ids)==4 and set(ids)=={'A','B','C','D'}, 'Gongga requires A/B/C/D exactly once')
    target = report['target']['height_m']
    answers = {}
    radius = 6371008.8/(1-.13)
    for case in report['cases']:
        name = case['id']
        rows = table(folder/f'profiles/{name}.csv.gz')
        d = [float(r['distance_m']) for r in rows]
        segments = math.ceil(case['distance_m']/5)
        station_sequence(d,[case['distance_m']*i/segments for i in range(segments+1)],1e-7,name)
        close(case['actual_step_m'],case['distance_m']/segments,1e-8,name+' 5m profile step')
        close(d[-1],case['distance_m'],1e-6,name+' distance')
        require(all(b > a for a,b in zip(d,d[1:])), name+' profile order')
        close(target-case['ground_m'],case['height_difference_m'],label=name+' target-ground')
        angles = []
        for row in rows[1:-1]:
            distance, h = float(row['distance_m']), float(row['terrain_m'])
            angle = math.degrees(math.atan2((radius+h)*math.cos(distance/radius)-(radius+case['ground_m']+case['eye_m']),
                                           (radius+h)*math.sin(distance/radius)))
            close(angle,float(row['terrain_elevation_deg']),1e-7,f'{name} terrain angle at {distance}m')
            angles.append((distance,angle))
        strict = case['summit_elevation_deg']-max(a for d,a in angles)
        fg = case['summit_elevation_deg']-max(a for d,a in angles if d < case['distance_m']-5000)
        close(strict,case['strict_margin_deg'],label=name+' strict margin')
        close(fg,case['foreground_margin_deg'],label=name+' foreground margin')
        require(case['ecef']['any_blocked'] == (case['geometric']['strict_margin_deg'] < 0), name+' historical ECEF agreement')
        answers[name] = dict(point_visible=strictly_clear(strict),foreground_arcmin=fg*60)
    require(not answers['B']['point_visible'], 'Gongga B point target must be blocked')
    a = report['cases'][0]
    require(a['id']=='A' and a['dem_target']['foreground_margin_deg'] > 0 and
            a['dem_target']['strict_margin_deg'] < 0 and a['dem_target_ecef']['any_blocked'],
            'positive foreground window does not imply DSM summit visibility')
    close(answers['A']['foreground_arcmin'],13.9056933,1e-5,'A small angular window')
    # Original search identities and eligibility, not a survivor-count proxy.
    with gzip.open(folder/'search.csv.gz','rb') as stream:
        require(hashlib.sha256(stream.read()).hexdigest()==read(folder/'run.json')['search_file_sha256'],
                'Gongga historical coarse search SHA256')
    coarse = table(folder/'search.csv.gz')
    def key(row):return tuple(float(row[k]) for k in ['east_m','north_m'])
    grid = {(east,north) for east in range(-10000,10001,200) for north in range(-10000,10001,200)
            if east*east+north*north<=10000**2}
    require(len(coarse)==len(grid) and {key(r) for r in coarse}==grid,'Gongga coarse grid coverage/duplicates')
    valid = []
    for row in coarse:
        eligible = 800<=float(row['ground_m'])<=1800 and 45000<=float(row['distance_m'])<=60000
        require(row['evaluated']==str(eligible),'Gongga coarse eligibility')
        if eligible:valid.append(row)
    near = [r for r in valid if abs(float(r['height_difference_m'])-6200)<=100]
    visible = [r for r in near if strictly_clear(float(r['strict_margin_deg']))]
    small = [r for r in visible if 0<float(r['foreground_margin_deg'])<=.25]
    expected = {key(r):r for r in small}
    require(len(expected)==len(small)==18,'Gongga coarse candidate coverage')
    refined = table(folder/'refined-candidates.csv')
    require(len(refined)==len(expected) and {key(r) for r in refined}==expected.keys(),
            'Gongga refined coverage/duplicates')
    for row in refined:
        source = expected[key(row)]
        for field,tolerance in [('lon',1e-10),('lat',1e-10),('ground_m',1e-6),('distance_m',1e-6),
                                ('eye_m',1e-12),('height_difference_m',1e-6),('summit_elevation_deg',1e-9)]:
            close(float(row[field]),float(source[field]),tolerance,'Gongga refined identity '+field)
        close(float(row['coarse_foreground_margin_deg']),float(source['foreground_margin_deg']),1e-9,
              'Gongga refined identity coarse angle')
    survivors = [r for r in refined if strictly_clear(float(r['strict_margin_deg'])) and 0<float(r['foreground_margin_deg'])<=.25]
    summary = read(folder/'search-summary.json')
    for records,name in [(coarse,'grid_points'),(valid,'evaluated'),(near,'near_6200'),
                         (visible,'near_6200_visible'),(small,'near_6200_small')]:
        require(len(records)==summary[name],'Gongga search summary '+name)
    require(len(refined)==18 and len(survivors)==summary['refined_survivors']==13, 'coarse false positives: 18 -> 13')
    return dict(recalculated_profile_angles=answers,paired_refined_candidates=len(expected),refined_survivors=len(survivors),
                limit='Retained 5m profiles only; ECEF and search are historical, no raw 2D DSM rerun or record claim.')


def members(records, names, label):
    keys = [r['name'] for r in records]
    require(len(keys)==len(set(keys)) and set(keys)==set(names),label+' members/duplicates')
    return {r['name']:r for r in records}


def namcha_anchors(root):
    # Independent endpoint audit predates the four scenario tables.
    audit = read(root/'research/namcha/results/endpoint_audit.json')
    points = members(audit['named_points'],['geonames','wikipedia','native_surface_max'],'endpoint audit')
    native = audit['native_search_maxima'][0]
    for key in ['lon','lat']:
        close(native[key],points['native_surface_max'][key],1e-10,'native audit '+key)
    return audit, points, native


def sphere(a, b):
    for point in [a,b]:
        require(math.isfinite(point['lon']) and -180<=point['lon']<=180 and
                math.isfinite(point['lat']) and -90<=point['lat']<=90,'invalid geographic position')
    p,q = math.radians(a['lat']),math.radians(b['lat'])
    dl = math.radians(b['lon']-a['lon'])
    h = math.sin((q-p)/2)**2+math.cos(p)*math.cos(q)*math.sin(dl/2)**2
    return 2*6371008.8*math.asin(math.sqrt(min(1,max(0,h))))


def namcha(root):
    folder = root/'research/namcha'
    answers = {}
    count = 0
    audit, anchors, native = namcha_anchors(root)
    # Delivered case coverage: compute.py's fixed comparisons and two jump pairs.
    jumps = {'native':[6,2],'geonames7782':[8,7],'wiki7782':[8,38],'native7782':[2,3]}

    def pair_candidate(actual, expected, label):
        for field, tolerance in [('drop_m',1e-7),('distance_m',1e-5),('lon',1e-10),('lat',1e-10)]:
            close(actual[field],expected[field],tolerance,label=label+' '+field)

    for scenario, rel in [('native','results'),('geonames7782','scenarios/geonames7782'),
                          ('wiki7782','scenarios/wiki7782'),('native7782','scenarios/native7782')]:
        base = folder/rel
        summit = read(base/'manifest.json')['summit']
        anchor = anchors[{'native':'native_surface_max','native7782':'native_surface_max',
                          'geonames7782':'geonames','wiki7782':'wikipedia'}[scenario]]
        require(summit['endpoint_scenario']==scenario,scenario+' endpoint identity')
        for key in ['lon','lat']:close(summit[key],anchor[key],1e-10,scenario+' endpoint '+key)
        height = native['height_m'] if scenario=='native' else audit['nominal_height_m']
        close(summit['height_m'],height,1e-7,scenario+' endpoint height')
        cases = read(base/'cases.json')
        independent = read(base/'independent.json')
        require({'max_line','max_stencil'} <= cases.keys(), scenario+' required maximum cases')
        expected = {'max_line','max_stencil','west_8_12km','east_32_34km','terrain_low_40km'}
        expected |= {f'jump_{i}_{side}' for i in jumps[scenario] for side in ['before','after']}
        if scenario=='native':expected.add('legacy_false')
        require(set(cases)==expected and set(independent)==expected,scenario+' case coverage')

        def located(record, label):
            close(record['distance_m'],sphere(summit,record),3e-5,scenario+'/'+label+' spherical distance')

        stable = cases['max_stencil']
        require(stable['stencil_pass'] and len(stable['stencil_trials'])==9 and
                all(t['visible'] for t in stable['stencil_trials']),scenario+' max_stencil needs nine passing trials')
        radius = 6371008.8
        for name, case in cases.items():
            located(case,name)
            close(case['drop_m'],height-case['ground_m'],label=scenario+'/'+name+' relief')
            require([t['peak_delta_m'] for t in case['target_height_sensitivity']]==[-20,20,7782-height],
                    name+' target-height trial coverage')
            for trial in case['target_height_sensitivity']:
                located(trial,name+' target-height trial')
                for key in ['lon','lat']:close(trial[key],case[key],1e-10,name+' target-height position')
                close(trial['drop_m'],height+trial['peak_delta_m']-trial['ground_m'],label=scenario+'/'+name+' perturbed relief')
            rows = table(base/(name+'_profile.csv'))
            d = [float(r['from_peak_m']) for r in rows]
            station_sequence(d,namcha_stations(case['distance_m'],case['bottleneck_from_peak_m']),
                             .00051,scenario+'/'+name)
            require(all(b > a for a,b in zip(d,d[1:])),scenario+'/'+name+' profile order')
            close(d[-1],case['distance_m'],.0011,name+' endpoint')
            angle = case['distance_m']/radius
            eye_radius = radius+case['ground_m']+2
            ray_slope = (eye_radius*math.cos(angle)-(radius+height))/(eye_radius*math.sin(angle))
            for row in rows:
                theta = float(row['from_peak_m'])/radius
                surface = radius+float(row['terrain_m'])
                clearance = ray_slope*surface*math.sin(theta)-surface*math.cos(theta)+radius+height
                # CSV rounds distance/height to .001 m and clearance to 1e-6 m.
                close(clearance,float(row['los_clearance_m']),.0015,scenario+'/'+name+' per-station spherical clearance')
            interior = [r for r in rows if float(r['from_peak_m']) < case['distance_m']-1e-5]
            clearance = min(float(r['los_clearance_m']) for r in interior)
            close(clearance,case['min_clearance_m'],1e-6,name+' retained min clearance')
            bottleneck = next(r for r in interior if abs(float(r['from_peak_m'])-case['bottleneck_from_peak_m'])<=.00051)
            close(float(bottleneck['los_clearance_m']),case['min_clearance_m'],1e-6,name+' bottleneck value/location')
            require((clearance>=-1e-6)==case['visible'], name+' visible vs clearance')
            primary, other = case['stencil_trials'], independent[name]['stencil_trials']
            require(independent[name]['visible']==case['visible'] and
                    independent[name]['visible']==(independent[name]['min_clearance_m']>=-1e-6),
                    name+' historical ECEF classification')
            require(len(primary)==len(other),name+' stencil length')
            require(1<=len(primary)<=9 and (not case['stencil_pass'] or len(primary)==9),name+' trial coverage')
            for i,(p,q) in enumerate(zip(primary,other)):
                located(p,name+' trial')
                close(sphere(case,p),0 if i==0 else 30,1e-5,name+' trial offset distance')
                bearing = [None,*range(0,360,45)][i]
                if i:
                    lat,lon,az = map(math.radians,[case['lat'],case['lon'],bearing])
                    arc = 30/6371008.8
                    phi = math.asin(math.sin(lat)*math.cos(arc)+math.cos(lat)*math.sin(arc)*math.cos(az))
                    lam = lon+math.atan2(math.sin(az)*math.sin(arc)*math.cos(lat),math.cos(arc)-math.sin(lat)*math.sin(phi))
                    close(p['lat'],math.degrees(phi),1e-10,name+' trial offset latitude')
                    close(p['lon'],math.degrees(lam),1e-10,name+' trial offset longitude')
                require(p['offset_bearing_deg']==q['offset_bearing_deg']==bearing and q['trial_index']==i,
                        name+' stencil direction/order')
                close(p['lon'],q['lon'],1e-10,name+' trial longitude')
                close(p['lat'],q['lat'],1e-10,name+' trial latitude')
                require(p['visible']==q['visible']==q['primary_visible'],name+' stencil visibility vector')
                require(p['visible']==(p['min_clearance_m']>=-1e-6) and q['visible']==(q['min_clearance_m']>=-1e-6),
                        name+' stencil clearance signs')
                count += 1
                require(p['visible'] or i==len(primary)-1,name+' trial stops at first failure')
            require(case['stencil_pass']==all(p['visible'] for p in primary),name+' stencil aggregate')
        curves = read(base/'curves.json')
        require(len(curves)==39,scenario+' 1-40km bands')
        best = {}
        for index, band in enumerate(curves):
            require(band['band_start_km']==index+1 and band['band_end_km']==index+2,scenario+' band sequence')
            for key in ['line','stencil','radius_line','radius_stencil']:
                candidate = band[key]
                located(candidate,key)
                close(candidate['drop_m'],height-candidate['ground_m'],label=scenario+'/'+key+' sampled relief')
                distance = candidate['distance_m']
                low = 1000 if key.startswith('radius_') else band['band_start_km']*1000
                high = band['band_end_km']*1000
                # First band includes 1km; later disjoint bands exclude left edge.
                inside = low-1e-5<=distance<=high+1e-5
                if not key.startswith('radius_') and index>0:
                    inside = inside and distance>low+1e-5
                require(candidate['visible'] and inside,scenario+'/'+key+' distance domain')
            for kind in ['line','stencil']:
                candidate = band[kind]
                # Match compute.py's strict improvement and first-winner tie rule.
                if kind not in best or candidate['drop_m']>best[kind]['drop_m']:
                    best[kind] = candidate
                pair_candidate(band['radius_'+kind],best[kind],f'{scenario}/{kind} cumulative')
        for kind in ['line','stencil']:
            pair_candidate(best[kind],cases['max_'+kind],f'{scenario}/{kind} sampled maximum')
        for jump in jumps[scenario]:
            for side,index in [('before',jump-2),('after',jump-1)]:
                pair_candidate(cases[f'jump_{jump}_{side}'],curves[index]['line'],f'{scenario}/jump_{jump}_{side} identity')
        answers[scenario] = dict(sampled_line_max_m=best['line']['drop_m'],distance_km=best['line']['distance_m']/1000,
                                sampled_stencil_max_m=best['stencil']['drop_m'],stencil_distance_km=best['stencil']['distance_m']/1000)
    close(answers['native']['sampled_line_max_m'],5993.564907,1e-5,'native sampled relief')
    native = read(folder/'results/cases.json')['max_line']
    require(native['visible'] and not native['stencil_pass'], 'single ray must not imply stable eye neighbourhood')
    trials = native['stencil_trials']
    require(len(trials)==2 and trials[0]['offset_bearing_deg'] is None and trials[0]['visible'] and
            trials[1]['offset_bearing_deg']==0 and not trials[1]['visible'],
            'native max_line centre clear / north blocked')
    return dict(scenarios=answers,paired_stencil_trials=count,
                limit='Sampled extrema of four endpoint assumptions, never an actual mountain/world record; raw terrain not rerun.')


def masks(root):
    # Existing independent Decimal/support/ECEF audit, no raster libraries or cache.
    audit = run_json([sys.executable,str(HERE/'terrain-sources/verify.py'),'--root',str(root),
                  '--evidence',str(root/'research/terrain-sources/evidence')])
    points = {p['id']:p for p in read(root/'research/terrain-sources/evidence/points.json')['points']}
    for name, flm, edm in [('gongga_A_eye',[5,7],[2]),('gongga_A_control',[7],[2]),
                           ('meili_valley',[1,5],[2,10]),('meili_summit',[7],[2])]:
        require(points[name]['support']['classes']==dict(FLM=flm,EDM=edm),name+' source classes')
    folder = root/'research/namcha/results'
    runs, evidence = read(folder/'source_mask_runs.json'), read(folder/'followup.json')
    _, anchors, _ = namcha_anchors(root)
    required = {'geonames','wikipedia','peakwiki','glo_max'}
    names = [p['name'] for p in evidence['named_points']]
    require(len(names)==len(set(names)) and required<=set(names)<=required|{'aw_max'},'mask named-point coverage/duplicates')
    positions = dict(anchors, glo_max=anchors['native_surface_max'],
                     peakwiki=dict(lon=95.05955,lat=29.6341), # followup.py / ENDPOINTS.md
                     aw_max=evidence['aw3d30']['local_maximum'])
    bounds = [95.035,29.615,95.085,29.660] # ENDPOINTS.md fixed closed window
    require(evidence['bounds_west_south_east_north']==bounds,'mask fixed bounds')
    geometry = evidence['glo30']['metadata']
    require(geometry['crs']=='EPSG:4326','mask geographic CRS')
    for kind in ['FLM','EDM']:
        require(all(evidence['glo_masks'][kind]['metadata'][k]==geometry[k]
                    for k in ['crs','transform','shape']),'mask source grid identity')
    dx,_,x0,_,dy,y0 = geometry['transform']
    close(dx,1/3600,1e-15,'mask grid dx');close(dy,-1/3600,1e-15,'mask grid dy')
    first = [bounds[0],bounds[3]]
    for value, origin, step in zip(first,[x0+dx/2,y0+dy/2],[dx,dy]):
        close((value-origin)/step,round((value-origin)/step),1e-7,'mask source centre alignment')
    require(runs['shape']==[163,181] and runs['run_fields']==['start_col','length','FLM','EDM'],'mask grid shape/fields')
    for a,b in zip(runs['first_center'],first):close(a,b,1e-12,'mask grid origin')
    for a,b in zip(runs['spacing'],[dx,dy]):close(a,b,1e-15,'mask grid spacing')
    window = evidence['closed_centre_windows']['glo']
    require(window['shape']==runs['shape'],'mask closed window shape')
    row0 = round((first[1]-(y0+dy/2))/dy)
    col0 = round((first[0]-(x0+dx/2))/dx)
    require(window['source_rows_inclusive']==[row0,row0+162] and
            window['source_cols_inclusive']==[col0,col0+180] and
            0<=row0<=row0+162<geometry['shape'][0] and 0<=col0<=col0+180<geometry['shape'][1],
            'mask source index bounds/location')
    for a,b in zip(window['first_center'],first):close(a,b,1e-12,'mask closed window origin')
    for a,b in zip(window['last_center'],[bounds[2],bounds[1]]):close(a,b,1e-12,'mask closed window end')
    rows, cols = runs['shape']
    require(len(runs['rows'])==rows,'mask row count')
    counts = {k:Counter() for k in ['FLM','EDM']}
    grid = []
    for row in runs['rows']:
        end = 0
        cells = []
        for start,length,flm,edm in row:
            require(all(isinstance(v,int) for v in [start,length,flm,edm]) and start==end and
                    length>0 and start+length<=cols,'mask run coverage')
            cells.extend([(flm,edm)]*length)
            counts['FLM'][str(flm)] += length
            counts['EDM'][str(edm)] += length
            end += length
        require(end==cols,'mask column count')
        grid.append(cells)
    require({k:dict(v) for k,v in counts.items()}==evidence['glo_mask_window_counts'],'mask histogram')
    historical = read(root/'research/namcha/verification.json')['pre_review_verification']['independent_window']['windows']
    require(historical['glo']['shape']==[rows,cols] and
            all(dict(counts[k])==historical[k] for k in ['FLM','EDM']),'mask historical window identity')
    lon0,lat0 = runs['first_center']
    dx,dy = runs['spacing']
    for point in evidence['named_points']:
        for key in ['lon','lat']:close(point[key],positions[point['name']][key],1e-10,point['name']+' mask position '+key)
        x,y = (point['lon']-lon0)/dx,(point['lat']-lat0)/dy
        x = round(x) if abs(x-round(x))<1e-7 else x
        y = round(y) if abs(y-round(y))<1e-7 else y
        c,r = math.floor(x),math.floor(y)
        u,v = x-c,y-r
        support = []
        for dr in [0,1]:
            for dc in [0,1]:
                if (v if dr else 1-v)*(u if dc else 1-u)>0:
                    require(0<=r+dr<rows and 0<=c+dc<cols,point['name']+' mask support index bounds')
                    support.append(grid[r+dr][c+dc])
        want = {k:sorted({p[i] for p in support}) for i,k in enumerate(['FLM','EDM'])}
        require(want==point['glo_support_masks'],point['name']+' mask support')
        if point['name']!='aw_max':require(want==dict(FLM=[3],EDM=[2]),point['name']+' ASTER fill')
    return dict(terrain_support_audit=audit,namcha_mask_shape=[rows,cols],namcha_counts={k:dict(v) for k,v in counts.items()},
                limit='Retained source cells/RLE only, not fresh raw masks, error estimates or independent source ancestry.')


CHECKS = dict(meili=meili,hidden=hidden,saddle=saddle,gongga=gongga,namcha=namcha,masks=masks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT,help='read-only checkout to inspect')
    parser.add_argument('--only',choices=list(CHECKS),action='append',help='repeat for selected checks')
    args = parser.parse_args()
    start = time.monotonic()
    results = {}
    for name in args.only or CHECKS:
        begin = time.monotonic()
        try:
            detail = CHECKS[name](args.root.resolve())
            results[name] = dict(status='passed',detail=detail)
        except Exception as error:
            results[name] = dict(status='failed',error=f'{type(error).__name__}: {error}')
        results[name]['seconds'] = round(time.monotonic()-begin,3)
    passed = all(r['status']=='passed' for r in results.values())
    try:
        node = subprocess.run(['node','--version'],capture_output=True,text=True,timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        node = 'unavailable'
    print(json.dumps(dict(status='passed' if passed else 'failed',root=str(args.root.resolve()),
        environment=dict(python=sys.version.split()[0],node=node,platform=platform.platform()),
        seconds=round(time.monotonic()-start,3),checks=results),indent=2,ensure_ascii=False,allow_nan=False))
    return 0 if passed else 1


if __name__=='__main__':
    sys.exit(main())
