"""Above/below eye-level comparisons for the fixed primary mountain-wall sector."""
import json
import numpy as np
import matplotlib.pyplot as plt
from altiora.article3_figures import frame,save,FIGURES

LABELS={6534731:'萨莫拉科',3169851:'普雷圣迪迪耶',2661209:'沙拉',1849876:'富山',
        6559506:'克朗蒙大拿',1271631:'甘托克',6941691:'奇特雷',1283546:'查里科特',1183614:'卡里马巴德',
        'feilaisi-calibration':'飞来寺 → 梅里（校准）'}


def figures(out):
    doc=json.loads((out/'abyss_wall_glo30.json').read_text());rows=doc['settlements'];byid={r['settlement']['geonameid']:r for r in rows}
    name='fig05_abyss_vs_wall.png'
    fig=frame(FIGURES[name],f"{len(rows)-1} 处聚落 + 飞来寺参照 · 同一 80° 主山墙扇区 · 山墙角域与可见下方落差分开读",size=(14,9))
    ax=fig.add_axes([.08,.23,.60,.57])
    cloud=ax.scatter([r['wall']['angular_area_deg2'] for r in rows],
        [r['same_sector_valley_drop_m'] for r in rows],
        c=[r['same_sector_mean_plunge_deg'] for r in rows],cmap='YlOrBr',vmin=0,vmax=30,
        s=33,edgecolors='#8C8377',linewidth=.4,alpha=.8)
    cb=fig.colorbar(cloud,cax=fig.add_axes([.08,.15,.28,.017]),orientation='horizontal');cb.set_label('全扇区平均可见俯角（°）',fontsize=9)
    selected=list(LABELS)
    for i,k in enumerate(selected):
        r=byid[k];ref=isinstance(k,str);x=r['wall']['angular_area_deg2'];y=r['same_sector_valley_drop_m']
        ax.scatter([x],[y],s=200 if ref else 70,marker='*' if ref else 's' if i<4 else 'o',facecolors='#B83A2D' if ref else 'none',edgecolors='#B83A2D' if ref else '#285B6A',linewidth=1.3,zorder=4)
        # Number labels only; the aligned key carries long names without collisions.
        ax.annotate(str(i+1),(x,y),xytext=((i%3-1)*12,10+(i%2)*7),textcoords='offset points',fontsize=8,color='#B83A2D' if ref else '#285B6A',bbox=dict(facecolor='#FAF8F3',alpha=.8,edgecolor='none',pad=.3))
        fig.text(.73,.79-i*.055,f"{i+1}  {LABELS[k]}",fontsize=10,color='#B83A2D' if ref else '#285B6A')
        fig.text(.75,.768-i*.055,f"{y:.0f} m   /   平均俯角 {r['same_sector_mean_plunge_deg']:.1f}°",fontsize=8,color='#525860')
    ax.set(xlabel='真正露出的山墙角面积（平方度）',ylabel='同方向可见地形最大落差（米）');ax.set_ylim(bottom=-50);ax.grid(alpha=.3)
    save(fig,out,name,'方框：谷底／平原参照；圆圈：半山候选；红星：第二篇飞来寺校准，不计第三篇新发现。\n落差仅来自逐射线未被近坡遮住、且位于可见山墙之前的负仰角样本；隐藏谷底不计入。不是审美总分。')
    name='fig06_valley_floor_vs_abyss_skyline.png'
    fig=frame(FIGURES[name],'同一角度尺：眼平线上方看山墙，下方看真正可见的地形俯角；灰色近坡仍参与遮挡',size=(15,10))
    keys=[6534731,3169851,6559506,1271631,1183614,'feilaisi-calibration']
    for i,k in enumerate(keys):
        r=byid[k];s=r['skyline'];x=np.array(s['offset_deg']);f=np.maximum(s['foreground_deg'],0);t=np.maximum(s['target_deg'],0);p=np.array(s['visible_plunge_deg'])
        ax=fig.add_axes([.07+i%3*.31,.54-i//3*.33,.25,.24])
        ax.fill_between(x,0,f,color='#CBC5B8');ax.fill_between(x,f,np.maximum(t,f),color='#39778A',alpha=.9)
        ax.fill_between(x,0,-p,color='#B47B42',alpha=.8);ax.axhline(0,color='#5F5A52',lw=.8)
        ax.set(xlim=(-40,40),ylim=(-45,45),xticks=[-40,0,40],yticks=[-40,-20,0,20,40],xlabel='相对主方向（°）',ylabel='仰角 / 俯角（°）')
        ax.set_title(LABELS[k],loc='left',fontsize=11,color='#B83A2D' if isinstance(k,str) else '#1E2226');ax.grid(alpha=.25)
        ax.text(.02,.96,f"下方可见落差 {r['same_sector_valley_drop_m']:.0f} m",va='top',transform=ax.transAxes,fontsize=8)
    save(fig,out,name,'蓝：3—100 km 山墙高于近坡及眼平线的部分；棕：与山墙共射线、100 m 以外可见负仰角的包络。\n上下严格同角度比例；下方包络不是谷底剖面或空气空隙，30 m DSM 也不含建筑、植被和天气核验。')
