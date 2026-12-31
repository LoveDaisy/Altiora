"""Compact tables, generated exclusively from retained numeric evidence."""
import argparse,csv,json
from pathlib import Path

def table(path,rows):
    with path.open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def main(out):
    out=Path(out);r=json.loads((out/'results.json').read_text());i=json.loads((out/'independent.json').read_text())
    table(out/'key-directions.csv',[dict(station=key,relative_offset_deg=q['offset_deg'],**q['horizon'],scene_upper_deg=q['scene']['upper_deg'],scene_representative_distance_m=q['scene']['representative_distance_m'],first_hit_at_9deg_m=q['first_hits']['9']['distance_m'] if q['first_hits']['9'] else '',first_hit_at_10deg_m=q['first_hits']['10']['distance_m'] if q['first_hits']['10'] else '') for key,ds in r['directions'].items() for q in ds])
    rows=[]
    for c in i['common_targets']:
        p=r['targets'][c['target']];a=c['sphere'];b=c['WGS84'];s=r['stations'][c['station']]
        rows.append(dict(endpoint_sensitive=c['endpoint_sensitive'],station=c['station'],target=c['target'],lon=p['lon'],lat=p['lat'],height_m=p['height_m'],azimuth_deg=a['azimuth_deg'],relative_offset_deg=a['azimuth_deg']-s['azimuth_deg'],target_angle_deg=a['target_angle_deg'],distance_m=a['distance_m'],visible_sphere=a['visible'],visible_WGS84=b['visible'],sphere_min_clearance_m=a['min_clearance_m'],sphere_control_distance_m=a['control_distance_m'],sphere_first_negative_sample_m=a['first_negative_sample_m'],sphere_interior30_clearance_m=a['interior30_clearance_m'],WGS84_min_clearance_m=b['min_clearance_m']))
    table(out/'common-targets.csv',rows)
    table(out/'evolution.csv',[dict(fraction=q['fraction'],along_segment_m=q['fraction']*r['separation_m'],lon=q['lon'],lat=q['lat'],ground_m=q['ground_m'],eye_absolute_m=q['eye_absolute_m'],heading_deg=q['azimuth_deg'],relative10_angle_deg=q['relative10']['angle_deg'],relative10_control_m=q['relative10']['distance_m'],fixed284_angle_deg=q['fixed_A10']['angle_deg'],fixed284_control_m=q['fixed_A10']['distance_m'],fixed284_high_eye_angle_deg=q['fixed_B_height']['angle_deg'],fixed284_low_eye_valid=q['fixed_A_height_valid'],fixed284_low_eye_angle_deg=q['fixed_A_height']['angle_deg'] if q['fixed_A_height'] else '') for q in r['evolution']])
    md=['# 可回读数表（自动导出）','', '所有方位从真北顺时针；相对角为各站朝7354.9m代理端点后的偏角。数位仅供重算核对。', '', '| 相对角 | A绝对方位 | A天际线° / 距眼km | B绝对方位 | B天际线° / 距眼km |','|---:|---:|---:|---:|---:|']
    for a,b in zip(r['directions']['max_line'],r['directions']['max_stencil']):
        x,y=a['horizon'],b['horizon'];md.append(f"| {a['offset_deg']:+g}° | {x['azimuth_deg']:.3f}° | {x['angle_deg']:.3f} / {x['distance_m']/1000:.3f} | {y['azimuth_deg']:.3f}° | {y['angle_deg']:.3f} / {y['distance_m']/1000:.3f} |")
    md+=['','| 共同地理目标（固定坐标） | 经度E / 纬度N | 模型高程m | A通视 / B通视 |','|---|---|---:|---|']
    for name,p in r['targets'].items():
        cs=[next(c for c in i['common_targets'] if c['station']==key and c['target']==name)['sphere']['visible'] for key in r['stations']]
        md.append(f"| {name}{'（端点敏感）' if r['target_roles'].get(name) else ''} | {p['lon']:.8f} / {p['lat']:.8f} | {p['height_m']:.2f} | {'是' if cs[0] else '否'} / {'是' if cs[1] else '否'} |")
    md+=['','| A→B有限插值距离m | 自身地面m | 自身朝向+10°天际线° | 控制距离m | 固定284.16734°天际线° |','|---:|---:|---:|---:|---:|']
    for q in r['evolution']:md.append(f"| {q['fraction']*r['separation_m']:.2f} | {q['ground_m']:.2f} | {q['relative10']['angle_deg']:.3f} | {q['relative10']['distance_m']:.1f} | {q['fixed_A10']['angle_deg']:.3f} |")
    (out/'READOUTS.md').write_text('\n'.join(md)+'\n')
    print('exported key-directions/common-targets/evolution CSV and READOUTS.md')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);a=p.parse_args();main(a.out)
