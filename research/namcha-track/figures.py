"""Small same-FOV views decoded from actual independently recomputed buffers."""
import argparse
import gzip
import json
from pathlib import Path
import struct
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[2]


def pixels(path):
    raw=gzip.decompress(path.read_bytes());_,cols,n,low,high,q=struct.unpack_from('<4sIIfff',raw)
    idx=np.frombuffer(raw,'<u4',cols+1,24);o=24+4*(cols+1)
    tops=np.frombuffer(raw,'<u2',n,o);d=np.frombuffer(raw,'<u2',n,o+2*n)
    z=np.frombuffer(raw,'<u2',n,o+4*n);light=np.frombuffer(raw,'u1',n,o+6*n)
    snow=np.clip((z.astype(float)-4700)/1500,0,1)
    base=np.stack([76+snow*142,91+snow*130,83+snow*139],axis=1)
    shade=.35+.8*light/255;fog=np.minimum(.7,(d/52000)**.8*.68)
    rgb=np.rint(base*shade[:,None]*(1-fog[:,None])+np.array([199,214,219])*fog[:,None]).astype('u1')
    elevations=np.linspace(32.5,-2.5,701);bins=(elevations-low)/q
    im=np.empty((len(elevations),cols,3),dtype='u1');im[:]=[220,230,231]
    for c in range(cols):
        a,b=idx[c:c+2];js=np.searchsorted(tops[a:b],bins,side='left');use=js<b-a
        im[use,c]=rgb[a+js[use]]
    # Pixel centres are at [-30,30] and [32.5,-2.5], not at image edges.
    return im,[-30.025,30.025,-2.525,32.525]


def run(data,out):
    r=json.loads((data/'track.json').read_text());out.mkdir(parents=True,exist_ok=True)
    view=[r['stations'][i] for i in [0,5,6,12]]+[r['controls'][0]]
    fig,axes=plt.subplots(3,2,figsize=(12,11),layout='constrained')
    for ax,s in zip(axes.flat,view):
        url=s['surface']['url'];path=ROOT/'public'/url.lstrip('/') if s['surface']['reused'] else data/Path(url).name
        im,extent=pixels(path);ax.imshow(im,extent=extent,aspect='equal',interpolation='nearest')
        ax.axvline(10,color='#a73632',lw=.7,alpha=.8)
        for name,marker,color in [('near_front_A10','D','#f6aa2c'),('far_front_B10','x','#cc2929')]:
            p=s['points'][name];ax.scatter([p['relative_deg']],[p['elevation_deg']],marker=marker,c=color,s=36)
        ax.set(xlim=(-30,30),ylim=(-2.5,32.5),xlabel='relative azimuth (deg)',ylabel='elevation (deg)',
            title=f"{s['id']}  A+{s['distance_from_A_m']:.2f} m  eye {s['eye_absolute_m']:.2f} m\n+10 skyline {s['relative10']['distance_m']/1000:.3f} km; fixed far visible {s['points']['far_front_B10']['los']['visible']}")
    ax=axes.flat[-1];ax.axis('off')
    ax.text(0,1,'Same 60 x 35 degree view; no image morphing.\nOrange diamond: fixed near_front_A10\nRed cross: fixed far_front_B10 (direction even if hidden)\nRed vertical: each station heading +10 deg\n\nDSM depiction / schematic light, snow and fog.\nLOS and refined skyline are separate calculations.\nRaised A is a hypothetical control, not a track station.\nNo claim about access or walking.\n\nProduced using Copernicus WorldDEM-30\nDLR / Airbus, provided by EU and ESA.',va='top',fontsize=11,linespacing=1.7)
    fig.savefig(out/'same-fov.png',dpi=115);plt.close(fig)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args();run(a.data,a.out)
