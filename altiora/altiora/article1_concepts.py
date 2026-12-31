"""Original prominence explanation and source-locked world prominence comparison."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from altiora.viz import (apply_editorial_style, _add_header_and_footer, _style_axes,
    _halo, PAPER_BG, INK_PRIMARY, INK_SECONDARY, ACCENT_RED)


def plot_prominence_diagram(path: Path) -> None:
    apply_editorial_style()
    fig = plt.figure(figsize=(11.6, 6.7))
    ax = fig.add_axes([.045, .18, .51, .63])
    side = fig.add_axes([.65, .23, .31, .49])
    x = np.linspace(-6, 6, 700)
    y = np.linspace(-4, 4, 420)
    xx, yy = np.meshgrid(x,y)
    def surface(x, y):
        return 500+2700*np.exp(-((x+2.5)/1.85)**2-(y/1.8)**2)+3900*np.exp(-((x-2.5)/2.0)**2-(y/2.1)**2)
    zz = surface(xx,yy)
    profile = surface(x,0)
    left = int(np.argmax(np.where(x<0,profile,-np.inf)))
    right = int(np.argmax(np.where(x>0,profile,-np.inf)))
    saddle = left + int(np.argmin(profile[left:right+1]))
    col, top = float(profile[saddle]), float(profile[left])
    ax.contourf(xx,yy,zz,levels=np.arange(500,4501,400),cmap='YlGn',alpha=.38)
    c = ax.contour(xx,yy,zz,levels=np.arange(900,4401,400),colors='#6E876F',linewidths=.65)
    ax.clabel(c,fmt='%d',fontsize=7,colors='#6E876F')
    ax.contour(xx,yy,zz,levels=[col+20],colors=ACCENT_RED,linewidths=1.6)
    ax.plot(x, x*0, '--',color='#847C70',lw=.8)
    ax.scatter([x[left],x[right],x[saddle]],[0,0,0],s=[48,48,30],c=[ACCENT_RED,'#2B6A99',INK_PRIMARY],zorder=5)
    for label, px, py, tx, ty, color in [
        ('目标山峰',x[left],0,-3.8,2.6,ACCENT_RED),
        ('更高的山峰',x[right],0,3.8,2.7,'#2B6A99'),
        ('关键鞍部',x[saddle],0,.1,-2.5,INK_PRIMARY)]:
        ax.annotate(label,(px,py),(tx,ty),ha='center',fontsize=11,color=color,fontweight='bold',
            path_effects=_halo(),arrowprops=dict(arrowstyle='-',color=color,lw=1.1))
    ax.text(-5.8,-3.7,'俯视 · 等高线（数字为示意海拔）',fontsize=9,color=INK_SECONDARY)
    ax.set_aspect('equal');ax.set_axis_off()
    side.fill_between(x,500,profile,color='#D8DDD0')
    side.plot(x,profile,color='#6E876F',lw=1.7)
    side.axhline(col,color=ACCENT_RED,ls='--',lw=1)
    side.hlines(top,-3.9,x[left],color=ACCENT_RED,lw=.8)
    side.annotate('',(-3.9,top),(-3.9,col),arrowprops=dict(arrowstyle='<->',color=ACCENT_RED,lw=1.7))
    side.text(-4.2,(top+col)/2,'凸起度 P',ha='right',va='center',color=ACCENT_RED,fontsize=10,fontweight='bold')
    side.text(5.8,col-180,'关键鞍部高度',ha='right',va='top',fontsize=9,color=ACCENT_RED)
    side.text(-2.5,top+180,'目标峰顶',ha='center',fontsize=9,color=INK_PRIMARY)
    side.text(2.5,4500,'更高峰',ha='center',fontsize=9,color='#2B6A99')
    side.set_xlim(-6,6);side.set_ylim(350,4900);side.set_xticks([]);side.set_yticks([])
    for s in side.spines.values():s.set_visible(False)
    fig.text(.65,.17,'沿两峰连线的地形剖面',fontsize=9,color=INK_SECONDARY)
    _add_header_and_footer(fig,'地形凸起度：一座山从哪里开始独立？',
        '把海水升高：目标峰与更高山体刚刚分离时，水面经过的就是关键鞍部。',
        'P = 目标峰顶海拔 - 关键鞍部海拔 · 原创概念示意，等高线与剖面来自同一个假想地形',left=.065)
    path.parent.mkdir(parents=True,exist_ok=True)
    fig.savefig(path,dpi=300);plt.close(fig)


def plot_world_prominence(path: Path) -> None:
    apply_editorial_style()
    data=json.loads((Path(__file__).parent/'data'/'prominence.json').read_text())
    fig=plt.figure(figsize=(12.8,9.7))
    ax=fig.add_axes([.20,.115,.46,.72]); _style_axes(ax)
    rows=data['top20']
    for i,row in enumerate(rows):
        name,elev,prom=row
        color=ACCENT_RED if i<2 else '#427A94'
        ax.hlines(i,0,elev,color='#DDD8CD',lw=5,zorder=2)
        ax.hlines(i,0,prom,color=color,lw=5,zorder=3)
        ax.scatter([elev],[i],s=30,facecolors=PAPER_BG,edgecolors=INK_SECONDARY,zorder=4)
        ax.text(elev+180,i,f'{prom:,.0f} / {elev:,.0f}',va='center',fontsize=8,color=INK_SECONDARY)
    ax.set_yticks(range(20));ax.set_yticklabels([r[0] for r in rows],fontsize=9.5)
    ax.set_ylim(19.7,-.7);ax.set_xlim(0,11600);ax.set_xticks([0,3000,6000,9000])
    ax.set_xlabel('凸起度 / 海拔（m）',labelpad=12)
    ax.text(0,1.05,'实色段：凸起度　　空心端点：海拔',transform=ax.transAxes,fontsize=9,color=INK_SECONDARY)
    bx=fig.add_axes([.75,.45,.21,.34]);_style_axes(bx)
    for i,(name,elev,prom) in enumerate(data['comparison']):
        bx.hlines(i,0,elev,color='#DDD8CD',lw=7)
        bx.hlines(i,0,prom,color='#6E4C7A',lw=7)
        bx.scatter([elev],[i],s=32,facecolors=PAPER_BG,edgecolors=INK_SECONDARY,zorder=5)
        bx.text(100,i-.27,name,fontsize=10,color='#6E4C7A',fontweight='bold')
        bx.text(100,i+.27,f'{prom:,.0f} / {elev:,.0f} m',fontsize=8.5,color=INK_SECONDARY)
    bx.set_yticks([]);bx.set_ylim(2.7,-.9);bx.set_xlim(0,9200);bx.set_xticks([0,4000,8000]);bx.set_xlabel('同一把尺子（m）',fontsize=9)
    fig.text(.75,.83,'再看高原及其边缘',fontsize=12,fontweight='bold',color=INK_PRIMARY)
    fig.text(.75,.28,'K2 海拔高居世界第二，\n凸起度却排在前二十之外。\n\n峰间鞍部越高，\n从鞍部到顶峰的高度就越小。',fontsize=11,color=INK_SECONDARY,linespacing=1.8)
    _add_header_and_footer(fig,'海拔很高，凸起度未必很大',
        '左：按地形凸起度排序的世界前二十座山峰；右：K2 与青藏高原群峰的对照。',
        '数据：Wikipedia · List of mountain peaks by prominence / List of highest mountains on Earth（2026-12-30 核对）',left=.065)
    path.parent.mkdir(parents=True,exist_ok=True)
    fig.savefig(path,dpi=300);plt.close(fig)
