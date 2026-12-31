"""Deterministic diagnostic figures from locked results and read-only scene buffers."""
import argparse,csv,gzip,hashlib,json,struct
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
COLORS=['#a05e36','#bda26b','#59836b','#557e9d','#786c94']

def scene(key):
    path=ROOT/'public/namcha'/f'{key}.bin.gz'
    lock=json.loads((HERE/'inputs.json').read_text())
    if hashlib.sha256(path.read_bytes()).hexdigest()!=lock['scene_files'][str(path.relative_to(ROOT))]:raise ValueError('scene hash mismatch')
    raw=gzip.decompress(path.read_bytes())
    _,cols,n,low,high,q=struct.unpack_from('<4sIIfff',raw);base=24+(cols+1)*4
    idx=np.frombuffer(raw,'<u4',cols+1,24);top=np.frombuffer(raw,'<u2',n,base)
    d=np.frombuffer(raw,'<u2',n,base+2*n);h=np.frombuffer(raw,'<u2',n,base+4*n);li=np.frombuffer(raw,'u1',n,base+6*n)
    angles=np.linspace(-2.5,32.5,701);rgb=np.ones((len(angles),cols,3))*np.array([.83,.88,.89]);depth=np.full((len(angles),cols),np.nan)
    snow=np.clip((h.astype(float)-4700)/1500,0,1);shade=.35+.8*li/255;fog=np.minimum(.7,(d.astype(float)/52000)**.8*.68)
    basecol=np.stack([76+snow*142,91+snow*130,83+snow*139],axis=1)
    colors=(basecol*shade[:,None]*(1-fog[:,None])+np.array([199,214,219])*fog[:,None])/255
    for c in range(cols):
        bottom=low
        for j in range(idx[c],idx[c+1]):
            upper=low+q*top[j];use=(angles>=bottom)&(angles<=upper);rgb[use,c]=np.clip(colors[j],0,1);depth[use,c]=d[j];bottom=upper
    return rgb,depth

def main(out):
    out=Path(out);r=json.loads((out/'results.json').read_text());ind=json.loads((out/'independent.json').read_text());rows=list(csv.DictReader(open(out/'horizons.csv')))
    data={k:[q for q in rows if q['station']==k] for k in r['stations']}
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'savefig.dpi':150})
    fig,axs=plt.subplots(2,1,figsize=(12,14),layout='constrained')
    for label,(key,s),ax in zip(['A','B'],r['stations'].items(),axs):
        im,dep=scene(key);ax.imshow(im,extent=[-30.025,30.025,-2.525,32.525],origin='lower',aspect='equal')
        q=data[key];ax.plot([float(x['offset_deg']) for x in q],[float(x['angle_deg']) for x in q],color='#a13c31',lw=.65,label='Refined native DSM horizon')
        ax.axvline(10,color='white',lw=1,ls='--');ax.plot(0,s['target_angle_deg'],'o',mfc='none',mec='#223c34',ms=7)
        target=next(c for c in ind['common_targets'] if c['station']==key and c['target']=='far_front_B10')['sphere']
        ax.plot(target['azimuth_deg']-s['azimuth_deg'],target['target_angle_deg'],'x',color='#c33551',ms=9,mew=2)
        near=next(c for c in ind['common_targets'] if c['station']==key and c['target']=='near_front_A10')['sphere']
        ax.plot(near['azimuth_deg']-s['azimuth_deg'],near['target_angle_deg'],'D',mfc='none',mec='#eab178',ms=7,mew=1.5)
        h=r['directions'][key][5]['horizon'];ax.annotate(f"+10 deg: {h['angle_deg']:.3f} deg / {h['distance_m']/1000:.3f} km",(10,h['angle_deg']),xytext=(12,26),arrowprops={'arrowstyle':'-','lw':.7},bbox={'facecolor':'white','alpha':.85,'edgecolor':'none'})
        ax.set(xlim=(-30,30),ylim=(-2.5,32.5),xticks=np.arange(-30,31,5),yticks=np.arange(0,31,5),ylabel='Elevation (deg)',xlabel='Relative azimuth (deg; right is clockwise)',title=f"{label} / {key} | heading {s['azimuth_deg']:.3f} deg | eye {s['eye_absolute_m']:.2f} m")
        ax.grid(alpha=.2)
    fig.suptitle('Same angular frame as /namcha.html: center elevation 15 deg, horizontal +/-30 deg\nCircle = proxy, red x = SAME far_front_B10, orange diamond = SAME near_front_A10; red line = refined horizon\nDiagnostic DSM depiction; snow, haze and light are schematic',fontsize=12)
    fig.savefig(out/'same-angle.png');plt.close(fig)
    fig,axs=plt.subplots(2,1,figsize=(12,14),layout='constrained')
    for label,(key,s),ax in zip(['A','B'],r['stations'].items(),axs):
        _,dep=scene(key);bins=np.digitize(dep,[1000,5000,15000,22000]);val=np.ma.masked_where(np.isnan(dep),bins)
        cmap=ListedColormap(COLORS);cmap.set_bad('#d3e1e3');ax.imshow(val,extent=[-30.025,30.025,-2.525,32.525],origin='lower',aspect='equal',cmap=cmap,vmin=0,vmax=4)
        ax.set(xlim=(-30,30),ylim=(-2.5,32.5),xticks=np.arange(-30,31,5),yticks=np.arange(0,31,5),ylabel='Elevation (deg)',xlabel='Relative azimuth (deg)',title=f'{label} / {key}: depth of interval representative (NOT exact pixel ray hit)');ax.grid(alpha=.2)
        ax.axvline(10,color='white',ls='--',lw=1)
    from matplotlib.patches import Patch
    axs[1].legend(handles=[Patch(color=c,label=l) for c,l in zip(COLORS,['<1 km','1-5 km','5-15 km','15-22 km','22-45 km'])],loc='upper left',ncol=5)
    fig.suptitle('Depth diagnostic of existing scene buffers, identical angle scales\nRight-side near surface retreats downward; multiple distant slopes become visible',fontsize=12)
    fig.savefig(out/'depth-angle.png',bbox_inches='tight');plt.close(fig)
    fig,axs=plt.subplots(3,1,figsize=(11,11),layout='constrained')
    for key,c in zip(r['stations'],['#a05e36','#557e9d']):
        q=data[key];x=np.array([float(v['offset_deg']) for v in q]);a=np.array([float(v['angle_deg']) for v in q]);d=np.array([float(v['distance_m'])/1000 for v in q]);axs[0].plot(x,a,label=key,color=c);axs[1].semilogy(x,d,label=key,color=c)
    axs[0].set(ylabel='Horizon elevation (deg)',xlim=(-30,30));axs[1].set(ylabel='Horizon control distance (km)',xlabel='Relative azimuth (deg)',xlim=(-30,30));axs[0].legend()
    ev=r['evolution'];x=[e['fraction']*r['separation_m'] for e in ev]
    for field,label,c in [('relative10','Own heading +10 deg','#a05e36'),('fixed_A10','Fixed 284.16734 deg','#557e9d'),('fixed_B_height','Fixed bearing, eye 1378.56m','#59836b')]:
        axs[2].plot(x,[e[field]['angle_deg'] for e in ev],'o-',label=label,color=c,ms=4)
    axs[2].set(xlabel='Distance along A to B (m; finite probes, not a surveyed path)',ylabel='Horizon elevation (deg)',ylim=(9.8,15.2));axs[2].legend()
    for ax in axs:ax.grid(alpha=.25)
    fig.suptitle('Native bilinear DSM, sphere R=6371008.8m, no refraction\n.1 deg angular grid; refined radial controls. Lines connect finite probes only.')
    fig.savefig(out/'controls.png');plt.close(fig)
    prof=list(csv.DictReader(open(out/'profiles10.csv')));fig,axs=plt.subplots(1,2,figsize=(12,4.7),layout='constrained')
    for ax in axs:
        for key,c in zip(r['stations'],['#a05e36','#557e9d']):
            q=[v for v in prof if v['station']==key];ax.plot([float(v['distance_m']) for v in q],[float(v['angle_deg']) for v in q],label=key,color=c,lw=1)
        ax.axhline(10,color='gray',ls='--',lw=.7);ax.grid(alpha=.25);ax.set(ylabel='Surface elevation from eye (deg)',xlabel='Distance along own heading +10 deg (m)')
    axs[0].set(xlim=(0,400),ylim=(-20,18),title='Near slope controls A horizon');axs[1].set(xlim=(5000,35000),ylim=(0,18),title='Distant slopes control B horizon');axs[1].legend()
    fig.suptitle('Skyline = maximum angle; a lower sight ray hits the FIRST crossing\nAt +10 deg / 10 deg elevation: A first hit ~130m, B first hit ~25.28km')
    fig.savefig(out/'ray10.png');plt.close(fig)
    A=r['stations']['max_line'];B=r['stations']['max_stencil']
    def local(p):return ((p['lon']-A['lon'])*111195*np.cos(np.deg2rad(A['lat'])),(p['lat']-A['lat'])*111195)
    fig,axs=plt.subplots(1,2,figsize=(12,5.5),layout='constrained')
    ax=axs[0]
    for name,p,c in [('A',A,'#a05e36'),('B',B,'#557e9d'),('near_front_A10',r['targets']['near_front_A10'],'#a05e36')]:
        x,y=local(p);ax.plot(x,y,'o',color=c);ax.annotate(name,(x,y),xytext=(-235,90) if name=='near_front_A10' else (5,8),textcoords='data' if name=='near_front_A10' else 'offset points',arrowprops={'arrowstyle':'-','lw':.5} if name=='near_front_A10' else None)
    for s in [A,B]:
        x,y=local(s);xx,yy=local(r['targets']['near_front_A10']);ax.plot([x,xx],[y,yy],color='gray',lw=.8)
        xx,yy=local(r['targets']['far_front_B10']);f=240/np.hypot(xx-x,yy-y);ax.plot([x,x+(xx-x)*f],[y,y+(yy-y)*f],'--',lw=.8,color='#786c94')
    z=r['support_masks']['near_front_A10'];rr=z['FLM']['rows'];cc=z['FLM']['cols']
    for j,row in enumerate(rr):
        for k,col in enumerate(cc):
            x,y=local(dict(lon=95+col/3600,lat=30-row/3600));ax.plot(x,y,'s',ms=4,color='#59836b');ax.annotate(f"{z['DEM']['values'][j][k]:.1f}m",(x,y),xytext=(-4,4) if k==0 else (4,4),ha='right' if k==0 else 'left',textcoords='offset points',fontsize=8)
    ax.set(xlim=(-280,100),ylim=(-120,130),title='Near slope and its four GLO support cells',xlabel='Local east from A (m)',ylabel='Local north from A (m)');ax.set_aspect('equal');ax.grid(alpha=.2)
    ax=axs[1]
    for name,p,c in [('A/B',A,'#a05e36'),('proxy',r['targets']['proxy_endpoint'],'#223c34'),('far_front_B10',r['targets']['far_front_B10'],'#786c94'),*[(f"slope{off}",r['targets'][f'max_stencil_slope{off}'],'#59836b') for off in [5,10,15,20]]]:
        x,y=local(p);ax.plot(x/1000,y/1000,'o',color=c);ax.annotate(name,(x/1000,y/1000),xytext=(3,-13) if name=='far_front_B10' else (3,6),textcoords='offset points',fontsize=8)
        if name!='A/B':ax.plot([0,x/1000],[0,y/1000],color=c,lw=.6,alpha=.5)
    ax.set(xlabel='Local east from A (km)',ylabel='Local north from A (km)',title='Distinct distant slopes, not all the main summit');ax.set_aspect('equal');ax.grid(alpha=.2)
    fig.suptitle('Geographic point identities; local tangent map approximation, north up\nNative GLO support spacing about 27 x 31m; ray calculations use spherical geodesics')
    fig.savefig(out/'point-map.png');plt.close(fig)
    print('figures: same-angle, depth-angle, controls, ray10, point-map')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',required=True);a=p.parse_args();main(a.out)
