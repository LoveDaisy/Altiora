"""Small readouts derived only from the retained track, not another research copy."""
import argparse
import csv
import json
from pathlib import Path


def run(data,out):
    out.mkdir(parents=True,exist_ok=True)
    r=json.loads((data/'track.json').read_text());rows=[];points=[]
    for s in [*r['stations'],*r['controls']]:
        row={k:s[k] for k in ['id','kind','fraction','distance_from_A_m','lon','lat','ground_m','eye_m','eye_absolute_m','azimuth_deg','heading_change_from_A_deg','target_angle_deg']}
        row.update(skyline10_angle_deg=s['relative10']['angle_deg'],skyline10_distance_m=s['relative10']['distance_m'])
        for a in ['9','10']:row[f'first_hit_{a}deg_m']=s['first_hits'][a]['distance_m'] if s['first_hits'][a] else None
        rows.append(row)
        for name,p in s['points'].items():
            q={k:p[k] for k in ['relative_deg','elevation_deg','distance_m','normalized_x','normalized_y_from_36_deg','in_buffer']}
            q.update({k:p['los'][k] for k in ['visible','min_clearance_m','control_distance_m','interior30_clearance_m','terminal_min_clearance_m','sample_count']})
            points.append(dict(station=s['id'],target=name,**q))
    for filename,values in [('stations.csv',rows),('points.csv',points)]:
        with (out/filename).open('w') as f:
            w=csv.DictWriter(f,fieldnames=list(values[0]));w.writeheader();w.writerows(values)
    text=['# 自动读数：锁定DSM的有限站点','',
          '| 站 | 距A m | 绝对眼高 m | 朝向° | +10°天际线° / 控制距 m | 9° / 10°首次命中 m | 同一远坡有限通视 |',
          '|---|---:|---:|---:|---:|---:|---|']
    for s in [*r['stations'],*r['controls']]:
        hits=[f"{s['first_hits'][a]['distance_m']:.3f}" if s['first_hits'][a] else 'none' for a in ['9','10']]
        text.append(f"| {s['id']} | {s['distance_from_A_m']:.5f} | {s['eye_absolute_m']:.5f} | {s['azimuth_deg']:.6f} | {s['relative10']['angle_deg']:.6f} / {s['relative10']['distance_m']:.3f} | {' / '.join(hits)} | {s['points']['far_front_B10']['los']['visible']} |")
    far=[s['id'] for s in r['stations'] if s['points']['far_front_B10']['los']['visible']]
    distant=[s['id'] for s in r['stations'] if s['relative10']['distance_m']>5000]
    text+=['',f'远脊控制站集合（>5 km）：`{distant}`。',f'固定远坡点有限通视站集合：`{far}`。',
           f'两个集合是否逐站相同：**{far==distant}**。这里只比较这13个实际站点，没有解连续临界值。','',
           '## 切换前后与两端的完整通视诊断','',
           '| 站 / 固定点 | 相对角° / 仰角° | 全线最小径向净空 m | 该值位置距眼 m | 内缩30m净空 m | 末米最小净空 m |',
           '|---|---:|---:|---:|---:|---:|']
    for s in [r['stations'][i] for i in [0,5,6,12]]+[r['controls'][0]]:
        for name,p in s['points'].items():
            l=p['los']
            text.append(f"| {s['id']} / {name} | {p['relative_deg']:.8f} / {p['elevation_deg']:.8f} | {l['min_clearance_m']:.10g} | {l['control_distance_m']:.8f} | {l['interior30_clearance_m']:.8f} | {l['terminal_min_clearance_m']:.10g} |")
    text+=['','正净空靠近目标端会退化至零，不能当作实地余量；全线判定容差10微米。',
           '主链逐条射线纳入全程原生格线交点和目标前1m至10µm的1025个对数偏移（另加3mm）；独立链另以原始瓦片取样、ECEF球体及WGS84检查。',
           '内缩30m列仅供诊断，未参与通视布尔替代。旧的末端内缩1m角隙没有用于任何新通视结论。',
           '精度、来源、现场与有限取样边界见README；原有端点敏感旧样点继续由前轮回归入口保存，未改名为这两个目标。','']
    (out/'READOUTS.md').write_text('\n'.join(text))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args();run(a.data,a.out)
