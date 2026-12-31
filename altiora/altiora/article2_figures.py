"""Four 300 DPI editorial figures; every plotted value comes from the export."""
import math
import numpy as np
import matplotlib.pyplot as plt
from altiora.viz import apply_editorial_style,_style_axes,_add_header_and_footer,PAPER_BG

BLUE='#2B6A99'; RED='#B83A2D'; GREEN='#448567'; GOLD='#C4831D'; GRAY='#8D969B'
KEYCOL={'meili_feilaisi':GOLD,'gongga_dadu':RED,'namcha_suosong':GREEN,'pokhara':BLUE}
FOOT='Copernicus DEM GLO-30 · 球形地球 R=6371 km · 标准折射 k=0.13 · 各机位与距离分区见配套数据'


def save(fig,path):
    fig.savefig(path,dpi=300,facecolor=PAPER_BG);plt.close(fig)


def charts(out,doc,mechanism):
    apply_editorial_style()
    rows=doc['viewpoints']; by={r['observer']['key']:r for r in rows}
    # 01: same named rows, two physical scales; ranks explicitly computed.
    ordered=sorted(rows,key=lambda r:r['relief_m'],reverse=True)
    ranks={r['observer']['key']:i+1 for i,r in enumerate(sorted(rows,key=lambda r:r['angle_reduced_height_m'],reverse=True))}
    fig,axes=plt.subplots(1,2,figsize=(12,10),gridspec_kw={'width_ratios':[1,1]})
    fig.subplots_adjust(left=.28,right=.96,bottom=.17,top=.80,wspace=.23)
    y=np.arange(len(rows))
    for ax,field,title in zip(axes,['relief_m','angle_reduced_height_m'],['峰顶与眼位的高差 H','仰角修正高差 H sin θ']):
        _style_axes(ax)
        colors=[KEYCOL.get(r['observer']['key'],GRAY) for r in ordered]
        vals=[r[field] for r in ordered]
        ax.barh(y,vals,color=colors,height=.62,zorder=3)
        ax.set_ylim(len(rows)-.3,-.7);ax.set_yticks(y)
        if ax is axes[0]:ax.set_yticklabels([r['observer']['name_zh'] for r in ordered],fontsize=9.2)
        else:ax.set_yticklabels([])
        ax.set_title(title,loc='left',fontsize=13,pad=16);ax.set_xlabel('米')
        ax.set_xlim(0,max(vals)*1.27)
        for i,(r,val) in enumerate(zip(ordered,vals)):
            label=f'{val:,.0f}'
            if ax is axes[1] and r['observer']['key'] in KEYCOL:label+=f"  第{ranks[r['observer']['key']]}"
            ax.text(val+max(vals)*.025,i,label,va='center',fontsize=8.3,color=colors[i])
    m,g,s=[by[k] for k in ['meili_feilaisi','gongga_dadu','namcha_suosong']]
    _add_header_and_footer(fig,'从高差到仰角：贡嘎退后，索松向前',
        '18 个经典参考眼位 · 同一行对应同一座山景；右图彩色数字附本组名次',FOOT,left=.07,top_title=.96,top_sub=.91)
    fig.text(.07,.09,f"大渡河：{g['summit_angle_deg']:.1f}°，修正后 {g['angle_reduced_height_m']:.0f} m   /   索松：{s['summit_angle_deg']:.1f}°，修正后 {s['angle_reduced_height_m']:.0f} m",fontsize=11,color=GREEN)
    fig.text(.07,.055,f"但飞来寺仍只有 {m['angle_reduced_height_m']:.0f} m：一个峰顶的高差与仰角，还没有量到左右展开的梅里山墙。",fontsize=11,color=GOLD)
    save(fig,out/'fig01_angle_reduced_height.png')
    # 02: physical profile plus close-up; all states same endpoints / LOS.
    pp=mechanism['profiles']; p=pp['real']; x=np.array(p['distance_m'])/1000
    fig,ax=plt.subplots(figsize=(12,7.5));fig.subplots_adjust(left=.09,right=.95,bottom=.16,top=.78)
    _style_axes(ax)
    z=np.array(p['apparent_terrain_m']);eye=p['observer_eye_m']
    near=x<=4.5
    slope=np.max((z[1:][near[1:]]-eye)/(x[1:][near[1:]]*1000))
    shadow=eye+slope*x*1000
    ax.fill_between(x,1500,z,color='#C7BC9E',alpha=.5)
    ax.plot(x,z,color='#655E50',lw=1.5,label='真实地形')
    ax.plot(x,p['sightline_m'],color=BLUE,lw=1.6,label='眼位 → 主峰视线')
    ax.plot(x,shadow,color=GRAY,ls='--',lw=1.2,label='原前坡遮挡线')
    fill_z=np.array(pp['hidden_fill']['apparent_terrain_m'])
    fill_slope=np.max((fill_z[1:][near[1:]]-eye)/(x[1:][near[1:]]*1000))
    fill_shadow=eye+fill_slope*x*1000
    ax.plot(x,fill_shadow,color=GREEN,ls=':',lw=1.2,label='半填后的前坡遮挡线')
    for k,col,label in [('hidden_fill',GREEN,'谷地约半填（谷底 +718 m）'),('hidden_dig',GOLD,'谷底挖深 718 m')]:
        a=np.array(pp[k]['apparent_terrain_m']);sel=abs(a-z)>.1
        ax.plot(x[sel],a[sel],color=col,lw=2,label=label)
    ax.set(xlim=(0,x[-1]),ylim=(1000,7400),xlabel='距眼位的距离 / km',ylabel='相对眼位切平面的高度 / m')
    ax.scatter([0,x[-1]],[eye,z[-1]],s=28,color=BLUE,zorder=5)
    ax.annotate('飞来寺',xy=(0,eye),xytext=(.5,eye+420),fontsize=11)
    ax.annotate('卡瓦格博方向',xy=(x[-1],z[-1]),xytext=(x[-1]-4.5,z[-1]+450),arrowprops=dict(arrowstyle='-',color=GRAY),fontsize=11)
    ax.annotate('澜沧江深谷\n藏在前坡背后',xy=(3.952,z[np.argmin(abs(x-3.952))]),xytext=(6.7,2300),arrowprops=dict(arrowstyle='->',color=GRAY),fontsize=11)
    ax.legend(loc='upper left',fontsize=9,frameon=False,ncol=2)
    inset=ax.inset_axes([.54,.08,.40,.31]);_style_axes(inset)
    sel=(x>=2.8)&(x<=4.6)
    for k,col in [('real','#655E50'),('hidden_fill',GREEN),('hidden_dig',GOLD)]:inset.plot(x[sel],np.array(pp[k]['apparent_terrain_m'])[sel],color=col,lw=1.4)
    inset.plot(x[sel],shadow[sel],color=GRAY,ls='--');inset.plot(x[sel],fill_shadow[sel],color=GREEN,ls=':');inset.plot(x[sel],np.array(p['sightline_m'])[sel],color=BLUE)
    inset.set_title('谷底放大：半填仍在对应前坡背后',fontsize=9,loc='left');inset.tick_params(labelsize=8)
    _add_header_and_footer(fig,'深谷确实存在，却未必进入眼前的山景',
        '飞来寺 → 卡瓦格博 · 同一眼位、同一峰顶；谷底挖填没有改变眼平线上方的山墙',
        FOOT+'\n谷地向眼位地面高程整体填高约一半，中心 +718 m；深挖与 8 km 抬坡为局部对照。',left=.07,top_title=.96,top_sub=.90)
    save(fig,out/'fig02_meili_valley_profile.png')
    # 03: equal angular axes, separated foreground / target band; no snow inference.
    fig,axes=plt.subplots(4,1,figsize=(12,11),sharex=True,sharey=True)
    fig.subplots_adjust(left=.09,right=.94,bottom=.13,top=.82,hspace=.55)
    for ax,k in zip(axes,['meili_feilaisi','namcha_suosong','pokhara','gongga_dadu']):
        r=by[k];sky=r['skyline'];xx=np.array(sky['offset_deg']);fg=np.array(sky['foreground_deg']);top=np.array(sky['target_deg']);lower=np.maximum(fg,0.)
        _style_axes(ax)
        ax.fill_between(xx,-5,fg,color='#C7BC9E',alpha=.65)
        ax.plot(xx,top,color=BLUE,lw=1.,ls='--',alpha=.5)
        ax.fill_between(xx,lower,top,where=top>lower,color=BLUE,alpha=.65)
        ax.plot(xx,np.maximum(fg,top),color='#3C4950',lw=1.)
        w=r['wall'];ax.set_title(r['observer']['name_zh'],loc='left',fontsize=12,pad=9)
        ax.text(.99,1.08,f"露出总宽 {w['visible_width_deg']:.1f}°  ·  中心连续 {w['center_connected_width_deg']:.1f}°  ·  面积 {w['angular_area_deg2']:.0f} 平方度",transform=ax.transAxes,ha='right',fontsize=9,color=BLUE)
        ax.set(ylim=(-3,28),xlim=(-50,50),ylabel='仰角 / °')
        ax.axvline(0,lw=.7,color=GRAY,ls=':')
    axes[-1].set_xlabel('相对主峰方向的方位角 / °（各图相同角度尺度）')
    _add_header_and_footer(fig,'山墙的另一维：左右展开，还是只留一道窄窗？',
        '100° 窗口内：蓝色为前景上方的远山，沙色为前景；浅虚线为被挡的远山轮廓',
        FOOT+'\n只统计眼平线上方；距离带与地理山体不完全重合，不以蓝色面积识别积雪。',left=.07,top_title=.96,top_sub=.91)
    save(fig,out/'fig03_wall_width_profiles.png')
    # 04: numbered paired scatter avoids annotation collisions; adjacent index is full key.
    fig,axes=plt.subplots(1,2,figsize=(12,8));fig.subplots_adjust(left=.08,right=.96,bottom=.42,top=.78,wspace=.32)
    points=[[],[]]
    for i,r in enumerate(rows,1):
        color=KEYCOL.get(r['observer']['key'],GRAY)
        for j,(ax,xx,yy) in enumerate([(axes[0],r['relief_m']/1000,r['summit_angle_deg']),
                         (axes[1],r['wall']['visible_width_deg'],r['wall']['angular_area_deg2'])]):
            ax.scatter(xx,yy,s=42,color=color,alpha=.9,zorder=3,edgecolors=PAPER_BG,linewidth=.8)
            points[j].append((xx,yy,i,color))
    for ax in axes:_style_axes(ax);ax.margins(.13)
    axes[0].set(xlabel='高差 H / km',ylabel='峰顶仰角 / °',title='高，并不等于近')
    axes[1].set(xlabel='100° 窗口内可见山墙总宽 / °',ylabel='窗口内可见角面积 / 平方度',title='宽，也未必铺满视野')
    fig.canvas.draw()
    for ax,pts in zip(axes,points):
        # Greedy placement in physical page coordinates, with leaders to the
        # unchanged data points. Close points never share a printed number.
        occupied=[];scale=fig.dpi/72.
        xy=ax.transData.transform([(p[0],p[1]) for p in pts])
        for idx in sorted(range(len(pts)),key=lambda i:(pts[i][3]==GRAY,pts[i][2])):
            xx,yy,number,color=pts[idx];anchor=xy[idx]
            width=(10 if number<10 else 15)*scale;height=12*scale
            candidates=[(dx,dy) for radius in (10,18,28,40) for dx,dy in [(radius,radius),(radius,-radius),(-radius,radius),(-radius,-radius),(0,radius),(0,-radius),(radius,0),(-radius,0)]]
            choice=None
            for dx,dy in candidates:
                cx,cy=anchor+np.array([dx,dy])*scale
                box=(cx-width/2,cy-height/2,cx+width/2,cy+height/2)
                overlaps=any(box[0]<b[2] and box[2]>b[0] and box[1]<b[3] and box[3]>b[1] for b in occupied)
                point_hit=any(box[0]-4*scale<q[0]<box[2]+4*scale and box[1]-4*scale<q[1]<box[3]+4*scale for q in xy)
                inside=(ax.bbox.x0<box[0] and box[2]<ax.bbox.x1 and ax.bbox.y0<box[1] and box[3]<ax.bbox.y1)
                if not overlaps and not point_hit and inside:choice=(dx,dy,box);break
            if choice is None:raise ValueError('Cannot place all viewpoint labels without overlap')
            dx,dy,box=choice;occupied.append(box)
            ax.annotate(str(number),xy=(xx,yy),xytext=(dx,dy),textcoords='offset points',
                ha='center',va='center',fontsize=8,color=color,zorder=5,
                bbox=dict(fc=PAPER_BG,ec='none',pad=.15),
                arrowprops=dict(arrowstyle='-',lw=.55,color=color,shrinkA=2,shrinkB=3))
    for i,r in enumerate(rows):
        col=i//6;row=i%6
        fig.text(.08+col*.305,.335-row*.033,f"{i+1:02d}  {r['observer']['name_zh']}",fontsize=9,color=KEYCOL.get(r['observer']['key'],'#525860'))
    fig.text(.08,.09,'近处陡壁、宽阔雪山群、远方高天际线、窄窗巨峰，各自突出不同维度。',fontsize=11)
    fig.text(.08,.055,'这是一组条件明确的山景剖面，没有加权总分；“更壮观”留给观看者。',fontsize=11,color=BLUE)
    _add_header_and_footer(fig,'没有一座山景，包揽所有方向的第一',
        '18 个参考眼位的多维投影 · 编号在两幅图中一一对应',FOOT,left=.07,top_title=.96,top_sub=.90)
    save(fig,out/'fig04_multidim_pareto.png')
