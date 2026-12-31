"""Data-derived figures; no photographs or generated landscapes."""
import argparse
import csv
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from terrain import Terrain,forward,R,image_extent

plt.rcParams.update({'font.size':9,'figure.dpi':130,'savefig.dpi':150})
NOTICE='Derived GLO-30 DSM · conditional endpoint; see README · model coordinates, no access claim'


def render(cache,out):
    out=Path(out);figdir=out.parent/'figures';figdir.mkdir(exist_ok=True)
    cs=json.loads((out/'curves.json').read_text());cases=json.loads((out/'cases.json').read_text());t=Terrain(cache)
    t.summit=json.loads((out/'manifest.json').read_text())['summit']
    x=np.array([c['band_end_km'] for c in cs])
    fig,ax=plt.subplots(figsize=(9,4.8))
    for key,label,color in [('line','Single line, 2m eye','#ba452c'),('stencil','9 positions, 30m / 1m eye','#287e9b')]:
        y=[np.nan if c[key] is None else c[key]['drop_m'] for c in cs]
        r=[np.nan if c['radius_'+key] is None else c['radius_'+key]['drop_m'] for c in cs]
        ax.plot(x-.5,y,'.-',label=label+'; 1km bands',color=color,lw=1)
        ax.step(x,r,where='post',ls='--',color=color,label=label+'; radius envelope')
    ax.plot(x-.5,[c['terrain_only_drop_m'] for c in cs],color='#777',lw=.9,label='Terrain drop, visibility ignored')
    ax.scatter([33],[6300],marker='x',s=65,color='black',label='Old text: ~33km / ~6300m')
    ax.set(xlabel='Surface great-circle distance (km); band points at band centre',ylabel='DSM summit minus observer ground (m)',title='Namcha region: conditional DSM envelopes, 1–40km ('+t.summit['endpoint_scenario']+')')
    ax.grid(alpha=.2);ax.legend(fontsize=7,loc='lower right');fig.text(.01,.01,NOTICE,fontsize=6);fig.tight_layout(rect=[0,.03,1,1]);fig.savefig(figdir/'curves.png');plt.close(fig)
    # Map from the very same native data, with 10km range rings.
    fig,ax=plt.subplots(figsize=(8,7))
    step=5;a=t.a[::step,::step]
    extent=image_extent(t.lon0,t.lat0,t.dx*step,t.dy*step,a.shape)
    im=ax.imshow(a,extent=extent,origin='upper',cmap='terrain',vmin=500,vmax=8000,interpolation='nearest',aspect=1/np.cos(np.deg2rad(t.summit['lat'])))
    fig.colorbar(im,ax=ax,label='DSM height (m, EGM2008)',shrink=.65)
    for d in [10000,20000,30000,40000]:
        lo,la=forward(t.summit['lon'],t.summit['lat'],np.arange(361),d)
        ax.plot(lo,la,'k--',lw=.5,alpha=.5)
    labels={'max_line':'L/E','max_stencil':'S','west_8_12km':'W','terrain_low_40km':'V','legacy_false':'F'}
    for key,label in labels.items():
        if key not in cases:continue
        c=cases[key];ax.plot([t.summit['lon'],c['lon']],[t.summit['lat'],c['lat']],lw=.7,color='black')
        ax.plot(c['lon'],c['lat'],'o',ms=4,color='#b52f32')
        xy=(20,-18) if key=='max_stencil' else ((20,16) if key=='max_line' else (4,4))
        ax.annotate(label,(c['lon'],c['lat']),xytext=xy,textcoords='offset points',weight='bold',arrowprops={'arrowstyle':'-','lw':.6})
    ax.plot(t.summit['lon'],t.summit['lat'],'k^',ms=6)
    ax.set(xlabel='Longitude (WGS84)',ylabel='Latitude (WGS84)',title='Computed eye positions, not verified viewpoints\nL line max / S stencil max / W west / E east / V low valley / F false if 500m omitted')
    fig.text(.01,.01,NOTICE,fontsize=6);fig.tight_layout(rect=[0,.03,1,1]);fig.savefig(figdir/'map.png');plt.close(fig)
    for key,c in cases.items():
        p=np.genfromtxt(out/(key+'_profile.csv'),delimiter=',',names=True)
        obs=c['ground_m']+2;D=c['distance_m'];x=p['from_peak_m']
        # Profile is observer -> target; common effective radial height with curvature bulge.
        corrected=p['terrain_m']+x*(D-x)/(2*R)
        los= t.summit['height_m']+(obs-t.summit['height_m'])*x/D
        fig,axs=plt.subplots(2,1,figsize=(9,5),gridspec_kw={'height_ratios':[2,1]})
        axs[0].plot((D-x)/1000,corrected,color='#65513c',lw=1,label='DSM + curvature bulge')
        axs[0].plot((D-x)/1000,los,color='#c63b30',lw=1,label='Eye-to-peak LOS')
        axs[0].scatter([0,D/1000],[obs,t.summit['height_m']],s=16,color='black')
        axs[0].set(ylabel='Height (m)',title=f'{key}: {c["lon"]:.6f} E, {c["lat"]:.6f} N; drop {c["drop_m"]:.1f}m; visible={c["visible"]}');axs[0].legend(fontsize=7)
        axs[1].plot((D-x)/1000,p['los_clearance_m'],color='#287e9b',lw=.8);axs[1].axhline(0,color='black',lw=.6)
        axs[1].set(xlabel='Distance from observer towards peak (km)',ylabel='LOS clearance (m)')
        axs[1].grid(alpha=.2);fig.text(.01,.01,NOTICE+' · profile height axis exaggerated',fontsize=6)
        fig.tight_layout(rect=[0,.03,1,1]);fig.savefig(figdir/(key+'_profile.png'));plt.close(fig)
    # Actual eye origin, unexaggerated angular coordinates; skyline-only diagnostic.
    for key in ['max_line','max_stencil','terrain_low_40km','legacy_false','west_8_12km']:
        if key not in cases:continue
        c=cases[key];lo,la=c['lon'],c['lat'];eye=c['ground_m']+2
        p1,p2=np.deg2rad([la,t.summit['lat']]);dl=np.deg2rad(t.summit['lon']-lo)
        az=np.rad2deg(np.arctan2(np.sin(dl)*np.cos(p2),np.cos(p1)*np.sin(p2)-np.sin(p1)*np.cos(p2)*np.cos(dl)))
        offsets=np.linspace(-25,25,251);tops=[]
        d=np.unique(np.r_[.5,1.,2.,5.,10.,np.arange(20,min(40000,c['distance_m']*1.15),20),c['distance_m']])
        for off in offsets:
            ll,pp=forward(lo,la,az+off,d);h=t.sample(ll,pp)
            elev=np.rad2deg(np.arctan2((R+h)*np.cos(d/R)-(R+eye),(R+h)*np.sin(d/R)))
            tops.append(float(elev.max()))
        D=c['distance_m'];H=t.summit['height_m']
        peak=np.rad2deg(np.arctan2((R+H)*np.cos(D/R)-(R+eye),(R+H)*np.sin(D/R)))
        fig,ax=plt.subplots(figsize=(9,4));bottom=min(-5,min(tops)-2)
        ax.fill_between(offsets,bottom,tops,color='#797d73',alpha=.75,label='DSM skyline along each sampled azimuth')
        ax.plot(0,peak,'r+',ms=11,label=f'Target ({peak:.2f}°), LOS visible={c["visible"]}')
        ax.set(xlabel='Bearing offset from target (degrees)',ylabel='Elevation angle (degrees)',xlim=(-25,25),ylim=(bottom,max(max(tops),peak)+3),title=f'{key}: eye at DSM + 2m; angular skyline, no vertical exaggeration')
        ax.set_aspect('equal',adjustable='box');ax.legend(fontsize=7,loc='lower right')
        fig.text(.01,.01,NOTICE+' · 0.2° azimuth / 20m range sampling',fontsize=6)
        fig.tight_layout(rect=[0,.03,1,1]);fig.savefig(figdir/(key+'_eye.png'));plt.close(fig)
    if 'legacy_false' in cases:
        fig,ax=plt.subplots(figsize=(8,3.8))
        for key in ['max_line','legacy_false']:
            p=np.genfromtxt(out/(key+'_profile.csv'),delimiter=',',names=True)
            mask=p['from_peak_m']<=100
            ax.plot(p['from_peak_m'][mask],p['los_clearance_m'][mask],'.-',label=key)
        ax.axhline(0,color='black',lw=.7);ax.set(xlabel='Distance from target (m)',ylabel='LOS minus DSM (m)',title='Near-peak ground retained: the omitted 500m contains a blocker')
        ax.set_xlim(0,35);ax.set_ylim(-1,5)
        ax.legend();ax.grid(alpha=.2);fig.text(.01,.01,NOTICE,fontsize=6);fig.tight_layout(rect=[0,.03,1,1]);fig.savefig(figdir/'near_peak_clearance.png');plt.close(fig)
    from compute import ray
    fig,ax=plt.subplots(figsize=(8,3.8))
    with open(out/'stability_samples.csv','w',newline='') as f:
        writer=csv.writer(f,lineterminator='\n')
        writer.writerow(['case','from_observer_m','terrain_m','los_clearance_m'])
        for key in ['max_line','max_stencil']:
            c=cases[key]
            for off in [None,0]:
                lo,la=(c['lon'],c['lat']) if off is None else forward(c['lon'],c['lat'],0,30.)
                r,(d,h,clear)=ray(t,float(lo),float(la),eye=1.,step=1.)
                x=r['distance_m']-d;mask=(x<=400)&(x>=0)
                label=key+(' centre, 1m eye' if off is None else ' north 30m, 1m eye')
                ax.plot(x[mask],clear[mask],label=label,lw=1)
                for j in np.flatnonzero(mask)[::5]:writer.writerow([label,f'{x[j]:.3f}',f'{h[j]:.3f}',f'{clear[j]:.6f}'])
    ax.axhline(0,color='black',lw=.6);ax.set(xlabel='Distance from eye towards target (m)',ylabel='LOS minus DSM (m)',title='Move the eye: a near-observer ridge breaks the single-line maximum')
    ax.legend(fontsize=7);ax.grid(alpha=.2);fig.text(.01,.01,NOTICE,fontsize=6);fig.tight_layout(rect=[0,.03,1,1]);fig.savefig(figdir/'observer_stability.png');plt.close(fig)
    print('rendered',len(list(figdir.glob('*.png'))),'figures')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True);p.add_argument('--out',required=True)
    a=p.parse_args();render(a.cache,a.out)
