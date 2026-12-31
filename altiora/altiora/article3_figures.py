"""Four warm-paper, 300 DPI settlement figures, using the delivered scan only."""
import json
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon
from altiora.viz import apply_editorial_style,PAPER_BG
from altiora.settlements import CACHE,fetch

FIGURES={
 'fig01_global_settlement_scan.png':'把眼位放回人类居住的地方',
 'fig02_population_regions.png':'山墙之下，住着多少人？',
 'fig03_pareto_dimensions.png':'高、陡、宽：不同的山景各有所长',
 'fig04_skyline_archetypes.png':'四种聚落，四种抬头的方式',
 'fig05_abyss_vs_wall.png':'面前是山墙，脚下是可见的谷地',
 'fig06_valley_floor_vs_abyss_skyline.png':'抬头与俯视，用同一把角度尺'}
COLORS=['#246983','#AD633D','#677D48','#735F8B','#B68936','#4E8181','#977267','#557BAC','#8B5671','#76864D']


def load(out):
    return json.loads((out/'settlement_scan_regions.json').read_text()),json.loads((out/'pareto_frontier_glo30.json').read_text()),json.loads((out/'discovery_candidates.json').read_text())


def frame(title,subtitle,size=(13,8)):
    apply_editorial_style();fig=plt.figure(figsize=size,facecolor=PAPER_BG)
    fig.text(.07,.95,title,fontsize=23,weight='bold',va='top');fig.text(.07,.89,subtitle,fontsize=10.8,color='#525860',va='top')
    return fig


def save(fig,out,name,note):
    fig.text(.07,.04,note,fontsize=9,color='#525860',va='bottom',linespacing=1.6)
    fig.savefig(out/name,dpi=300,facecolor=PAPER_BG);plt.close(fig)


def figures(out):
    out=Path(out);b,p,c=load(out);rr=b['regions'];rows=b['settlements'];fine=p['settlements'];front=set(p['frontier_geonameids']);region={r['key']:i for i,r in enumerate(rr)}
    fig=frame(FIGURES['fig01_global_settlement_scan.png'],f"10 片山地 · {len(rows):,} 个真实聚落参考眼位 · {len(fine)} 处完成 30 米地形复算")
    ax=fig.add_axes([.07,.24,.86,.57]);land=fetch('https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_land.geojson',CACHE/'cartography/ne_110m_land.geojson')
    for f in json.loads(land.read_text())['features']:
        g=f['geometry'];polys=g['coordinates'] if g['type']=='MultiPolygon' else [g['coordinates']]
        for poly in polys:ax.add_patch(Polygon(poly[0],facecolor='#E3DFD3',edgecolor='#B8B6AD',linewidth=.35))
    for i,r in enumerate(rr):
        rrows=[x for x in rows if x['region']==r['key']]
        ax.scatter([x['lon'] for x in rrows],[x['lat'] for x in rrows],s=2,c=COLORS[i],alpha=.35,rasterized=True)
        rfin=[x for x in fine if x['settlement']['region']==r['key'] and x['settlement']['geonameid'] in front]
        ax.scatter([x['settlement']['lon'] for x in rfin],[x['settlement']['lat'] for x in rfin],s=27,facecolors='none',edgecolors='#A43226',linewidth=.8)
        fig.text(.07+(i%5)*.178,.16-(i//5)*.045,f"{i+1:02}  {r['name_zh']} · {r['settlements']:,}",fontsize=8.7,color=COLORS[i])
        for s,n,w,e in r['windows_s_n_w_e']:ax.plot([w,e,e,w,w],[s,s,n,n,s],color=COLORS[i],lw=.8)
    ax.set(xlim=(-170,180),ylim=(-59,72),xlabel='经度',ylabel='纬度');ax.grid(alpha=.3);ax.tick_params(labelsize=8)
    save(fig,out,'fig01_global_settlement_scan.png','点：90 米初筛聚落；红圈：入选精算样本中的多维前沿。框线为取样窗口，不能代表整个山系。\n聚落：GeoNames · 地形：Copernicus DEM · 海岸：Natural Earth（公共领域）。')
    fig=frame(FIGURES['fig02_population_regions.png'],'聚落中心满足：可见高差 ≥1,000 米、对应仰角 ≥5°、可见远山角宽 ≥10°')
    ax=fig.add_axes([.23,.23,.69,.56]);order=sorted(rr,key=lambda r:r['wall_condition_catalog_population']);y=np.arange(len(order));total=np.array([r['catalog_population']/1e6 for r in order]);wall=np.array([r['wall_condition_catalog_population']/1e6 for r in order])
    ax.barh(y,total,color='#DED9CC',height=.65,label='窗口内目录人口总和');ax.barh(y,wall,color='#2D7283',height=.65,label='中心眼位满足山墙条件的聚落人口总和')
    ax.set_yticks(y,[r['name_zh'] for r in order]);ax.set_xlabel('目录人口（百万人）');ax.set_xlim(0,max(total)*1.28)
    for j,r in enumerate(order):ax.text(total[j]+max(total)*.015,j,f"{r['wall_condition_settlements']:,} / {r['settlements']:,} 处",fontsize=8,va='center')
    ax.legend(loc='upper center',bbox_to_anchor=(.45,1.15),frameon=False,fontsize=9);ax.grid(axis='x',alpha=.3)
    save(fig,out,'fig02_population_regions.png','这是聚落目录的条件统计，不能换算为实际看得见山墙的居民人数。城市人口边界与视线覆盖范围不同。\n各国人口年份、目录密度和窗口面积不统一；图旁分数为满足条件的聚落数 / 已扫描聚落数。')
    fig=frame(FIGURES['fig03_pareto_dimensions.png'],'同一套 30 米地形与距离窗；空心点为常见参照地，红边点为本批样本的帕累托前沿',size=(14,8))
    axes=[fig.add_axes([.07+j*.31,.30,.26,.49]) for j in range(3)]
    for r in fine:
        s=r['settlement'];color=COLORS[region[s['region']]];classic='classic_archetype' in s['selection_reasons'];kw=dict(s=42,facecolors='none' if classic else color,edgecolors='#A43226' if s['geonameid'] in front else color,linewidth=1.1,alpha=.8)
        axes[0].scatter(r['relief_m']/1000,r['summit_angle_deg'],**kw);axes[1].scatter(r['wall']['visible_width_deg'],r['wall']['angular_area_deg2'],**kw);axes[2].scatter(r['angle_reduced_height_m']/1000,s['population'],**kw)
    axes[0].set(xlabel='可见地形样本高差（千米）',ylabel='对应仰角（°）');axes[1].set(xlabel='可见远山角宽（°）',ylabel='远山露出的角面积（平方度）');axes[2].set(xlabel='H sin θ（千米）',ylabel='聚落目录人口',yscale='log')
    byid={r['settlement']['geonameid']:r for r in fine}
    for i,d in enumerate(c['candidates']):
        r=byid[d['geonameid']]
        axes[0].annotate(str(i+1),(r['relief_m']/1000,r['summit_angle_deg']),xytext=(3,5),textcoords='offset points',fontsize=8,weight='bold',bbox=dict(facecolor=PAPER_BG,alpha=.8,edgecolor='none',pad=.4))
        fig.text(.07+(i%3)*.31,.19-(i//3)*.042,f"{i+1}  {d['label_zh']} · {r['settlement']['ascii_name']}",fontsize=9)
    for ax in axes:ax.grid(alpha=.25);ax.tick_params(labelsize=8)
    save(fig,out,'fig03_pareto_dimensions.png','前沿只对这批有限聚落及五个明确维度成立，不是世界排名，也不是审美投票。\n编号为算法筛出后继续找实拍的线索；“冷门”是编辑判断，不是目录字段。')
    fig=frame(FIGURES['fig04_skyline_archetypes.png'],'山墙看的是前坡之上真正露出的部分；横轴与纵轴在四格中保持相同尺度',size=(13,9))
    for i,a in enumerate(c['archetypes']):
        r=byid[a['geonameid']];s=r['skyline'];x=np.array(s['offset_deg']);fg=np.maximum(s['foreground_deg'],0);t=np.maximum(s['target_deg'],0);ax=fig.add_axes([.08+(i%2)*.47,.54-(i//2)*.34,.39,.24])
        ax.fill_between(x,0,fg,color='#C4BEB1',label='近坡');ax.fill_between(x,fg,np.maximum(t,fg),color='#3D7989',alpha=.8,label='露出的远山');ax.plot(x,np.maximum(t,fg),color='#285B6A',lw=1)
        ax.set(xlim=(-40,40),ylim=(0,45),xlabel='距山墙中心方向（°）',ylabel='仰角（°）');ax.set_title(a['label_zh']+' · '+r['settlement']['ascii_name'],loc='left',fontsize=12);ax.grid(alpha=.25)
        ax.text(.02,.9,f"露出角宽 {r['wall']['visible_width_deg']:.0f}° · 下方可见落差 {r['visible_valley_drop_m']:.0f} m",transform=ax.transAxes,fontsize=8)
    save(fig,out,'fig04_skyline_archetypes.png','灰：3 公里内前坡；蓝：3—100 公里距离带中高于近坡与眼平线的远山。不是雪线或山体边界识别。\n下方落差取 100 米—15 公里内、逐射线未被更近地形挡住的样本；地形模型不包含天气与日常遮挡。')

    from altiora.article3_abyss_figures import figures as abyss_figures
    abyss_figures(out)
