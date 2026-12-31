"""Scientific figures from actual DSM samples; not photos or a photorealistic renderer."""
from pathlib import Path
import csv
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource
import matplotlib.patheffects as pe
from terrain import GEOD, ANCHOR, angle

plt.rcParams.update({'font.family':'DejaVu Sans', 'font.size':10, 'axes.spines.top':False,
                     'axes.spines.right':False,'svg.fonttype':'none'})
COLORS = ['#b04425','#007c91','#7756a7','#657342']
CREDIT = 'Computed DSM view · Copernicus GLO-30 / DLR / Airbus / EU / ESA · full notices in SOURCES.md'


def save(fig, path):
    fig.text(.01, .01, CREDIT, fontsize=7, color='#555555')
    fig.savefig(path, dpi=160, bbox_inches='tight', metadata={'Creator':'Altiora Gongga reproducible probe'})
    plt.close(fig)


def profiles(cases, arrays, out):
    fig, axes = plt.subplots(len(cases),2,figsize=(13,3.0*len(cases)), squeeze=False)
    for case, arr, color, axrow in zip(cases,arrays,COLORS,axes):
        x = arr['s']/1000
        ax, a = axrow
        ax.fill_between(x, arr['z'], 0, color='#c4c0aa')
        ax.plot(x,arr['z'],color='#665f45',lw=.8,label='DSM surface')
        ax.plot(x,arr['los_z'],color=color,lw=1.4,label='Summit ray, k=0.13')
        ax.scatter([case['control_distance_m']/1000],[case['control_ground_m']],c=color,s=25,zorder=5)
        ax.set(xlabel='Geodesic distance from observer (km)',ylabel='Height above model geoid (m)',
               xlim=(0,case['distance_m']/1000),ylim=(500,8000),
               title=f"{case['id']} · ground {case['ground_m']:.0f} m · drop {case['height_difference_m']:.0f} m")
        ax.legend(fontsize=8,loc='upper left')
        if case['control_distance_m'] < 3000:
            zoom=ax.inset_axes([.58,.08,.39,.37])
            end=max(200,case['control_distance_m']*2)
            keep=arr['s']<=end
            zoom.plot(arr['s'][keep],arr['z'][keep],c='#665f45',lw=.8)
            zoom.plot(arr['s'][keep],arr['los_z'][keep],c=color,lw=1)
            zoom.set_xlim(0,end)
            zoom.tick_params(labelsize=6)
            zoom.set_title('Near observer · distance (m)',fontsize=7)
        # Angular profile is the directly relevant ruler for perceived exposure.
        a.plot(x[1:],arr['elevation'][1:],c='#75674e',lw=.9,label='Terrain elevation angle')
        a.axhline(case['summit_elevation_deg'],c=color,lw=1.3,label='Adopted summit')
        a.axvspan(case['distance_m']/1000-5,case['distance_m']/1000,color='#b9dce3',alpha=.6,label='5 km target disk')
        a.scatter([case['control_distance_m']/1000],[case['control_elevation_deg']],c=color,s=25,zorder=5)
        a.set(xlabel='Geodesic distance from observer (km)',ylabel='Elevation (degrees)',
              xlim=ax.get_xlim(),ylim=(0,12),
              title=f"{case['id']} · foreground margin {case['foreground_margin_deg']*60:+.2f} arcmin")
        a.legend(fontsize=8,loc='lower right')
        a.grid(alpha=.15)
    fig.suptitle('Gongga: full sightline and angular clearance · profile axes use different scales',fontsize=14,y=1.005)
    fig.tight_layout()
    save(fig,out/'profiles.png')


def map_figure(dem, cases, target, search_rows, out):
    fig, axes = plt.subplots(1,2,figsize=(13,6))
    lon = np.arange(101.83,102.41,8/3600)
    lat = np.arange(29.18,29.65,8/3600)
    lo,la = np.meshgrid(lon,lat)
    z = dem.sample(lo,la)
    image = LightSource(azdeg=310,altdeg=45).shade(z,cmap=plt.get_cmap('gist_earth'),
                                                         vert_exag=1,dx=216,dy=246)
    axes[0].imshow(image,extent=[lon[0],lon[-1],lat[0],lat[-1]],origin='lower')
    axes[0].scatter(target['lon'],target['lat'],marker='*',c='#c53920',s=90,zorder=5,label='Gongga model summit')
    axes[0].scatter(*ANCHOR,marker='+',c='black',s=70,label='Heritage marker')
    for case,color in zip(cases,COLORS):
        axes[0].plot([case['lon'],target['lon']],[case['lat'],target['lat']],c=color,lw=.8)
        axes[0].scatter(case['lon'],case['lat'],c=color,s=30)
        axes[0].text(case['lon']+.003,case['lat'],case['id'],c=color,fontsize=9)
        axes[0].scatter(case['control_lon'],case['control_lat'],marker='x',c=color,s=50,zorder=6)
    axes[0].set(xlabel='Longitude (WGS84)',ylabel='Latitude (WGS84)',title='Regional DSM · crosses = controlling foreground')
    axes[0].set_aspect(1/np.cos(np.radians(29.4)))
    axes[0].legend(loc='upper right',fontsize=8)
    good = [r for r in search_rows if r['evaluated']]
    sc=axes[1].scatter([r['east_m']/1000 for r in good],[r['north_m']/1000 for r in good],
                      c=[r['foreground_margin_deg']*60 for r in good],cmap='RdBu',vmin=-30,vmax=30,s=6)
    near = [r for r in good if abs(r['height_difference_m']-6200)<=100 and r['strict_margin_deg']>0]
    axes[1].scatter([r['east_m']/1000 for r in near],[r['north_m']/1000 for r in near],
                    facecolors='none',edgecolors='black',s=18,lw=.6,label='60 m screen: 6100–6300 m + apparent LOS')
    for case,color in zip(cases,COLORS):
        az,_,d=GEOD.inv(*ANCHOR,case['lon'],case['lat'])
        x,y=d*np.sin(np.radians(az))/1000,d*np.cos(np.radians(az))/1000
        axes[1].scatter(x,y,c=color,edgecolors='white',s=65,zorder=6)
        axes[1].text(x+.18,y+.12,case['id'],color=color,fontsize=10,zorder=7)
    axes[1].scatter(0,0,c='black',marker='+',s=80)
    axes[1].add_patch(plt.Circle((0,0),10,fill=False,color='gray',lw=.7))
    axes[1].set(xlabel='East of heritage marker (km)',ylabel='North (km)',
                title='200 m grid / 60 m rays · blank = excluded',xlim=(-10.5,10.5),ylim=(-10.5,10.5))
    axes[1].set_aspect('equal')
    axes[1].legend(loc='upper right',fontsize=8)
    fig.colorbar(sc,ax=axes[1],label='Summit minus foreground (arcmin)',shrink=.7,extend='both')
    fig.tight_layout()
    save(fig,out/'map.png')


def panorama(dem,cases,target,out):
    fig,axes=plt.subplots(1,len(cases),figsize=(5*len(cases),5.8),squeeze=False)
    for case,color,ax in zip(cases,COLORS,axes[0]):
        offsets=np.linspace(-4,4,641)
        rows=[]
        distances=np.arange(30,65001,25,dtype=float)
        eye=case['ground_m']+case['eye_m']
        for offset in offsets:
            az=case['azimuth_deg']+offset
            lo,la,_=GEOD.fwd(np.full(distances.shape,case['lon']),np.full(distances.shape,case['lat']),
                             np.full(distances.shape,az),distances)
            z=dem.sample(lo,la)
            el=angle(distances,z,eye)
            _,_,td=GEOD.inv(lo,la,np.full(lo.shape,target['lon']),np.full(la.shape,target['lat']))
            ismass=td<=5000
            before = distances < distances[np.flatnonzero(ismass)[0]] if np.any(ismass) else np.ones(len(distances), dtype=bool)
            fg=float(np.max(el[before]))
            mass=float(np.max(el[ismass])) if np.any(ismass) else -90.0
            rows.append((offset,fg,mass))
        data=np.array(rows)
        # The envelopes retain occlusion; blue only occupies angles above foreground.
        ax.fill_between(offsets,0,data[:,1],color='#776d56',zorder=3,label='Other DSM terrain')
        ax.fill_between(offsets,data[:,1],data[:,2],where=data[:,2]>data[:,1],
                         color='#94cad9',zorder=4,label='Target disk above foreground')
        ax.plot(offsets,data[:,2],c='#418398',lw=.7,ls='--',zorder=5,label='Target disk, including hidden parts')
        ax.scatter([0],[case['summit_elevation_deg']],marker='+',c=color,s=65,zorder=6,
                   path_effects=[pe.withStroke(linewidth=3,foreground='white')])
        ax.text(.12,case['summit_elevation_deg']+.2,'7508.9 m target',color=color,fontsize=8,bbox=dict(facecolor='white',edgecolor='none',alpha=.85,pad=1))
        ax.set(xlim=(-4,4),ylim=(2,10),aspect='equal',xlabel='Azimuth relative to summit (degrees)',
               ylabel='Elevation (degrees)',title=f"{case['id']} · point clearance {case['exposure_arcmin']:.2f} arcmin")
        ax.grid(alpha=.15)
        ax.legend(fontsize=7,loc='lower right')
        with (out/f"panorama-{case['id']}.csv").open('w') as f:
            w=csv.writer(f);w.writerow(['azimuth_offset_deg','foreground_elevation_deg','target_disk_elevation_deg']);w.writerows(rows)
    fig.suptitle('Equal angular scales · terrain simulation, no weather/vegetation correction\nSame 8° × 8° field of view; dashed target-disk envelope may be hidden',fontsize=13)
    fig.tight_layout(rect=(0,.03,1,.9))
    save(fig,out/'panorama.png')
