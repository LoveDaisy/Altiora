"""Rebuild all compact evidence; output must be outside the delivery directory.

Usage: python research/hidden-valley/reproduce.py --out /absolute/path
"""
import argparse
import csv
import json
import platform
import time
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from shapely.geometry import box
from geometry import load, deform, section, coordinates, camera, R, EXPECTED_SHA, CAMERA
from probe import coverage
from render import raster, shade, ray_first


def minimum(x, p):
    a = p[:-1]+[0,R,0]
    v = np.diff(p, axis=0)
    t = np.clip(-np.sum(a*v,axis=1)/np.sum(v*v,axis=1),0,1)
    h = np.linalg.norm(a+t[:,None]*v,axis=1)-R
    i = np.argmin(h)
    return float(h[i]), float(x[i]+t[i]*(x[i+1]-x[i]))


def area_below_line(x, y, eye, peak_y, distance):
    gap = eye+(peak_y-eye)*x/distance-y
    area = 0.
    for i in range(len(x)-1):
        a, b, dx = gap[i], gap[i+1], x[i+1]-x[i]
        if min(a,b)>=0:
            area += (a+b)*dx/2
        elif max(a,b)>0:
            area += max(a,b)**2*dx/(2*abs(a-b))
    return area


def main(out):
    started = time.monotonic()
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(Path(__file__).with_name('cases.json').read_text())
    assert manifest['sourceSha256'] == EXPECTED_SHA
    assert manifest['camera'] == CAMERA, 'Camera is locked; do not silently relabel a different camera'
    g = load()
    configs = manifest['cases']
    states = {'baseline': (g['base'],np.zeros(len(g['h'])))}
    states.update({name:deform(g,spec) for name,spec in configs.items()})
    profiles = {name:section(g,p) for name,(p,_) in states.items()}
    bx,bp = profiles['baseline']
    base_min, valley_d = minimum(bx,bp)
    results = dict(sourceSha256=EXPECTED_SHA,
                   camera=dict(manifest['camera'], ground=g['ground'],eye=g['eye'],
                               peak=g['peak'].tolist(),horizontalDistance=g['distance'],
                               azimuth=float((np.degrees(np.arctan2(g['peak'][0],-g['peak'][2]))+360)%360)),
                   fixedOriginalValleyDistance=valley_d,cases={}, certificates={}, raster={}, independentRays={})
    baseline_horizon = None
    sample_x = np.unique(np.concatenate([x for x,_ in profiles.values()]))
    csv_rows = {'distance_m':sample_x}
    for name,(vertices,dh) in states.items():
        x,p = profiles[name]
        hmin,dmin = minimum(x,p)
        y = np.interp(sample_x,x,p[:,1])
        horizon = np.maximum.accumulate((y-g['eye'])/np.maximum(sample_x,1e-7))
        if baseline_horizon is None:
            baseline_horizon = horizon
        fixed_pos = np.array([np.interp(valley_d,x,p[:,j]) for j in range(3)])
        changed = dh != 0
        touched = np.any(changed[g['tri']],axis=1)
        d,s = coordinates(g,vertices)
        # Local horizontal area integral of vertex height increments, signed.
        e1 = (g['base'][g['tri'][:,1]]-g['base'][g['tri'][:,0]])[:,[0,2]]
        e2 = (g['base'][g['tri'][:,2]]-g['base'][g['tri'][:,0]])[:,[0,2]]
        horizontal_area = np.abs(e1[:,0]*e2[:,1]-e1[:,1]*e2[:,0])/2
        record = dict(minimumHeight=hmin,minimumDistance=dmin,peakValleyRelief=6636-hmin,
                      fixedValleyHeight=float(np.linalg.norm(fixed_pos+[0,R,0])-R),
                      areaBelowEyeSummitLine=area_below_line(x,p[:,1],g['eye'],g['peak'][1],g['distance']),
                      maxSectionHorizonChangeDegrees=float(np.max(np.abs(np.degrees(np.arctan(horizon))-np.degrees(np.arctan(baseline_horizon))))),
                      changedVertices=int(changed.sum()),touchedTriangles=int(touched.sum()),
                      actualChangedVertices=int(np.any(vertices!=g['base'],axis=1).sum()),
                      maxAbsVertexHeightChange=float(abs(dh).max()),
                      signedHorizontalVolume=float(np.sum(horizontal_area*dh[g['tri']].mean(axis=1))),
                      peakVertexUnchanged=bool(np.array_equal(vertices[g['meta']['summit']['row']*g['meta']['width']+g['meta']['summit']['col']],g['peak'])))
        if changed.any():
            record['changedVertexBoundsLonLat']=[float(g['lon'][changed].min()),float(g['lat'][changed].min()),float(g['lon'][changed].max()),float(g['lat'][changed].max())]
            record['supportAlongRange']=[float(d[np.unique(g['tri'][touched])].min()),float(d[np.unique(g['tri'][touched])].max())]
        results['cases'][name]=record
        csv_rows[name+'_y_m']=y

    cert,target,curtain = coverage(g,states['hidden_dig'][0],states['hidden_raise'][0],support_mask=states['hidden_dig'][1]!=0)
    # All support has |side/along|<0.13, comfortably within horizontal FOV;
    # these horizontal box bounds contain the entire support at every height.
    cert['inFrameSweptAngularArea']=float(target.intersection(box(-1,np.tan(np.deg2rad(-17)),1,np.tan(np.deg2rad(21)))).area)
    results['certificates']['hidden_sweep']=cert
    failed,_,_ = coverage(g,states['hidden_dig'][0],states['raise_718'][0],support_mask=states['hidden_dig'][1]!=0)
    results['certificates']['raise_718_not_certified']=failed
    assert cert['paddedCoverage'] and cert['foregroundMaxAlong'] < cert['supportMinAlong']
    # Independent ray algorithm: deterministic interior points in changed faces,
    # tests both endpoints and the original hidden surface without viewport crop.
    changed = states['hidden_dig'][1]!=0
    support = g['tri'][np.any(changed[g['tri']],axis=1)]
    chosen = support[np.linspace(0,len(support)-1,24,dtype=int)]
    bd,_ = coordinates(g,g['base'])
    foreground = g['tri'][(bd[g['tri']].min(axis=1)>1)&(bd[g['tri']].max(axis=1)<3000)]
    for name in ['baseline','hidden_raise','hidden_dig']:
        p = states[name][0]
        targets = p[chosen].mean(axis=1)
        hits,tids = ray_first(g['base'],foreground,np.array([0,g['eye'],0]),targets)
        assert np.all(hits>0) and np.all(hits<1)
        results['independentRays'][name]=dict(count=len(hits),allBlocked=True,
                                             maxFirstHitFraction=float(hits.max()),minFirstHitFraction=float(hits.min()))
    images, masks = {}, {}
    for scale in [1,2]:
        w,h = 1294*scale,230*scale
        depths,owners = {},{}
        for name,(p,dh) in states.items():
            depth,owner = raster(g,p,w,h)
            depths[name],owners[name]=depth,owner
            if scale==1:
                images[name]=shade(g,p,owner)
            delta=np.zeros_like(depth)
            finite=np.isfinite(depth)&np.isfinite(depths['baseline'])
            delta[finite]=abs(depth[finite]-depths['baseline'][finite])
            sky_changed=np.isfinite(depth)!=np.isfinite(depths['baseline'])
            touched=np.any((dh!=0)[g['tri']],axis=1)
            potential,_ = raster(g,p,w,h,g['tri'][touched]) if touched.any() else (np.full_like(depth,np.inf),None)
            rec=dict(pixels=w*h,depthChangedOver1mm=int(((delta>.001)|sky_changed).sum()),
                     maxFiniteDepthChange=float(delta.max()),triangleOwnerChanged=int((owner!=owners['baseline']).sum()),
                     isolatedChangedSupportPixels=int(np.isfinite(potential).sum()),
                     visibleChangedSupportPixels=int(touched[owner[owner>=0]].sum()) if touched.any() else 0)
            results['raster'][f'{name}_{scale}x']=rec
            if scale==1:
                masks[name]=(delta>.001)|sky_changed
            if name.startswith('hidden'):
                assert rec['depthChangedOver1mm']==0 and rec['triangleOwnerChanged']==0
        for name in ['raise_718','visible_raise','visible_718']:
            assert results['raster'][f'{name}_{scale}x']['depthChangedOver1mm']>10
        # 8 direct full-mesh rays at pixels where the translated control changes.
        if scale==1:
            name='visible_718'
            mask=np.isfinite(depths[name]) & np.isfinite(depths['baseline'])
            delta=np.zeros_like(depths[name]);delta[mask]=abs(depths[name][mask]-depths['baseline'][mask])
            rows,cols=np.where(delta>.01)
            pick=np.linspace(0,len(rows)-1,8,dtype=int)
            rows,cols=rows[pick],cols[pick]
            z=depths[name][rows,cols]
            pitch=np.deg2rad(2); focal=h/(2*np.tan(np.deg2rad(19)))
            s=-(cols+.5-w/2)*z/focal
            vertical=-(rows+.5-h/2)*z/focal
            d=z*np.cos(pitch)-vertical*np.sin(pitch)
            y=z*np.sin(pitch)+vertical*np.cos(pitch)+g['eye']
            targets=np.stack([d*g['direction'][0]+s*g['direction'][1],y,
                              d*g['direction'][1]-s*g['direction'][0]],axis=1)
            for state in ['baseline',name]:
                hits,_=ray_first(states[state][0],g['tri'],np.array([0,g['eye'],0]),targets)
                expected=depths[state][rows,cols]/z
                err=float(np.max(abs(hits-expected)*np.linalg.norm(targets-[0,g['eye'],0],axis=1)))
                assert err<.003
                results['independentRays']['control_'+state]=dict(count=8,maxDistanceDisagreementMetres=err)

    # Scientific evidence plates, not application screenshots.
    fig,axes=plt.subplots(6,1,figsize=(13,15),layout='constrained')
    for ax,(name,img) in zip(axes,images.items()):
        ax.imshow(img); ax.set_title(name+' (hypothetical)' if name!='baseline' else 'Baseline GLO-30 derived mesh')
        ax.set_axis_off()
    fig.savefig(out/'views.png',dpi=120);plt.close(fig)
    fig,axes=plt.subplots(5,3,figsize=(13,8),layout='constrained')
    for row,name in enumerate(configs):
        axes[row,0].imshow(masks[name],cmap='gray',vmin=0,vmax=1)
        axes[row,0].set_title(name+f": {masks[name].sum()} depth pixels",fontsize=9)
        axes[row,1].imshow(images['baseline'][100:230,575:720])
        axes[row,1].set_title('Baseline fixed detail (x575:720, y100:230)',fontsize=8)
        axes[row,2].imshow(images[name][100:230,575:720])
        axes[row,2].set_title('Hypothetical, same fixed detail',fontsize=8)
    for ax in axes.ravel():ax.set_axis_off()
    fig.savefig(out/'differences.png',dpi=130);plt.close(fig)
    fig,axes=plt.subplots(2,1,figsize=(12,8),layout='constrained')
    for name,(x,p) in profiles.items():
        for ax in axes:
            ax.plot(x/1000,p[:,1]/1000,label=name,lw=1.3)
    for ax in axes:
        ax.set(xlabel='Distance in camera vertical plane (km)',ylabel='Local up (km)',aspect='equal')
        ax.grid(alpha=.2)
    axes[0].plot([0,g['distance']/1000],[g['eye']/1000,g['peak'][1]/1000],'k--',label='Eye to summit direction')
    axes[0].legend(ncol=3,fontsize=8)
    axes[1].set(xlim=(3.2,4.7),ylim=(1.1,3.0))
    fig.savefig(out/'sections.png',dpi=130);plt.close(fig)
    fig,ax=plt.subplots(figsize=(10,6),layout='constrained')
    def draw(geom,color,label,alpha):
        polys=[geom] if geom.geom_type=='Polygon' else list(geom.geoms)
        for i,p in enumerate(polys):
            if p.geom_type!='Polygon':continue
            q=np.array(p.exterior.coords);ax.fill(q[:,0],q[:,1],color=color,alpha=alpha,label=label if i==0 else None)
    draw(curtain,'gray','Unchanged foreground angular coverage',.5)
    draw(target,'royalblue','Swept hidden triangle hulls (-718 .. +250 m)',.8)
    ax.axhline(np.tan(np.deg2rad(-17)),color='orange',ls='--',label='Main camera bottom edge (-17 deg)')
    ax.set(xlim=(-.17,.17),ylim=(-.58,-.20),xlabel='side / along (angular slope)',ylabel='(local up - eye) / along')
    ax.legend(fontsize=8);ax.grid(alpha=.2)
    fig.savefig(out/'coverage.png',dpi=130);plt.close(fig)
    with (out/'sections.csv').open('w') as f:
        writer=csv.writer(f,lineterminator='\n');writer.writerow(csv_rows)
        writer.writerows(zip(*[[f'{v:.8f}' for v in col] for col in csv_rows.values()]))
    results['runtimeSeconds']=time.monotonic()-started
    results['environment']=dict(python=platform.python_version(),numpy=np.__version__,matplotlib=matplotlib.__version__)
    (out/'results.json').write_text(json.dumps(results,indent=2)+'\n')
    print(json.dumps(dict(status='passed',runtimeSeconds=results['runtimeSeconds'],output=str(out))))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    assert not args.out.resolve().is_relative_to(Path(__file__).resolve().parent), 'Generate outside delivery tree, review then copy compact evidence'
    main(args.out)
