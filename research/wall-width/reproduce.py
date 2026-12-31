"""Bounded three-case experiment. All intermediates go outside delivery tree."""
import argparse
import csv
import gzip
import hashlib
import json
import time
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from model import (HERE, config, load, weight, deform, coordinates, section,
                   horizon, ridge_mask, component, raster, shade, ray_first, camera, CAMERA)


def write_json(p, value):
    p.write_text(json.dumps(value, indent=2, allow_nan=False)+'\n')


def certify(g, p, dh):
    changed = np.any(p != g['base'], axis=1)
    affected = changed[g['tri']].any(axis=1)
    db, sb = coordinates(g, g['base'])
    da, sa = coordinates(g, p)
    faces0, faces1 = sb[g['tri']], sa[g['tri']]
    cross0 = (faces0.min(axis=1) <= 0) & (faces0.max(axis=1) >= 0)
    cross1 = (faces1.min(axis=1) <= 0) & (faces1.max(axis=1) >= 0)
    assert not np.any(affected & (cross0 | cross1))
    both = np.concatenate([faces0[affected], faces1[affected]], axis=1)
    assert np.all((both.min(axis=1)>0) | (both.max(axis=1)<0))
    assert np.array_equal(p[dh == 0], g['base'][dh == 0])
    assert np.array_equal(p[abs(g['side']) <= 700], g['base'][abs(g['side']) <= 700])
    assert np.array_equal(p[g['along'] <= 14500], g['base'][g['along'] <= 14500])
    x0, v0 = section(g, g['base'])
    x1, v1 = section(g, p)
    assert np.array_equal(x0, x1) and np.array_equal(v0, v1)
    return affected, dict(changedVertices=int(changed.sum()), affectedFaces=int(affected.sum()),
        centrePlaneFaces=int(cross0.sum()), changedCentrePlaneFaces=0,
        minAffectedSideMetres=float(np.abs(both).min()) if len(both) else None,
        centreSectionPoints=len(x0), centreSectionCoordinateMaxDeltaMetres=float(abs(v0-v1).max()),
        maxRadialChangeMetres=float(abs(dh).max()),
        protectedForegroundExact=True, protectedCentreStripExact=True,
        peakVertexExact=bool(np.array_equal(p[g['meta']['summit']['row']*g['meta']['width']+g['meta']['summit']['col']],g['peak'])))


def width_record(theta, elev, q, centre, g):
    record=component(theta,elev,q*centre)
    l,r=np.deg2rad([record['leftDegrees'],record['rightDegrees']])
    record['spanAtPeakDistanceMetres']=float(g['distance']*(np.tan(r)-np.tan(l)))
    return record


def ray_targets(g, pixels, width, height):
    f=height/(2*np.tan(np.deg2rad(CAMERA['verticalFovDegrees']/2)))
    pitch=np.deg2rad(CAMERA['pitchDegrees'])
    targets=[]
    for row,col in pixels:
        s=-(col+.5-width/2)/f
        yy=-(row+.5-height/2)/f
        d=np.cos(pitch)-yy*np.sin(pitch)
        up=np.sin(pitch)+yy*np.cos(pitch)
        targets.append([d*g['direction'][0]+s*g['direction'][1],
                        g['eye']+up,d*g['direction'][1]-s*g['direction'][0]])
    return np.array(targets)


def depth_changes(depth, owner, baseline, baseline_owner, affected):
    """Attribute every changed first-hit depth at this exact pixel grid."""
    common = np.isfinite(depth) & np.isfinite(baseline)
    change = np.isfinite(depth) != np.isfinite(baseline)
    change[common] |= abs(depth[common]-baseline[common]) > 1e-5
    source = ((owner >= 0) & affected[np.maximum(owner, 0)]) | (
        (baseline_owner >= 0) & affected[np.maximum(baseline_owner, 0)])
    assert not np.any(change & ~source), 'Changed depth has no affected first-hit face'
    return change


def main(out, reference):
    started=time.monotonic()
    out=out.resolve()
    if out == HERE or HERE in out.parents:
        raise ValueError('Outputs/intermediates must be outside delivery directory')
    out.mkdir(parents=True,exist_ok=True)
    spec=config();g=load();w=weight(g,spec['support'])
    # Main ridge identity is spatial, fixed in original sea-level coordinates;
    # never defined by changed height, snow colour or an angular threshold.
    q=spec['support'];tri=g['tri']
    ridge=ridge_mask(g,spec['support'])
    fine=spec['azimuthStepsDegrees'][-1]
    theta=np.linspace(-spec['azimuthHalfSpanDegrees'],spec['azimuthHalfSpanDegrees'],
                      round(2*spec['azimuthHalfSpanDegrees']/fine)+1)
    p0=g['base'];h0=horizon(g,p0,theta,ridge)
    centre=float(np.rad2deg(h0[0][len(theta)//2]))
    peak_elev=float(np.rad2deg(np.arctan2(g['peak'][1]-g['eye'],g['distance'])))
    width,height=spec['camera']['width'],spec['camera']['height']
    base_depth,base_owner=raster(g,p0,width,height)
    small_depth,small_owner=raster(g,p0,width//2,height//2)
    report=dict(inputSha256=spec['baselineSha256'],camera=dict(CAMERA),
                distanceSemantics='range_m / RangeMetres = horizontal eye-to-skyline distance; width endpoints interpolate adjacent azimuth samples, not slant range',
                mesh=dict(vertices=len(p0),triangles=len(tri)),
                observer=g['meta']['observer'],eyeUpMetres=float(g['eye']),
                peak=g['meta']['summit'],peakDistanceMetres=float(g['distance']),
                peakElevationDegrees=peak_elev,centreSkylineElevationDegrees=centre,
                centreOcclusionDegrees=centre-peak_elev,cases={})
    images={};diagnostics={};hs={};vertices={};verifications={}
    ray_maxerr=0.; ray_count=0
    for name,case in spec['cases'].items():
        p,dh=deform(g,case,w);vertices[name]=p
        affected,cert=certify(g,p,dh)
        assert cert['peakVertexExact']
        if reference:
            js=np.fromfile(reference/f'{name}.f32',dtype='<f4').reshape(-1,3)
            err=float(abs(js-p).max());assert err<.003
            expected=json.loads((reference/'independent-js.json').read_text())
            assert cert['changedVertices']==expected['cases'][name]['changedVertices']
            assert cert['affectedFaces']==expected['cases'][name]['affectedFaces']
            verifications[name]=dict(jsMaxVertexCoordinateErrorMetres=err)
        hh=h0 if name=='real' else horizon(g,p,theta,ridge)
        hs[name]=hh
        elev=np.rad2deg(hh[0]);assert elev[len(theta)//2]==centre
        assert np.all(np.isfinite(elev)) and np.all(hh[1]>=0)
        if name=='wall': assert np.min(elev-np.rad2deg(h0[0])) > -.0001
        if name=='narrow': assert np.max(elev-np.rad2deg(h0[0])) < .0001
        coarse_theta=theta[::2]
        coarse=horizon(g,p,coarse_theta,ridge)
        # Direct repeated cut, not just decimation of precomputed output.
        assert np.max(abs(coarse[0]-hh[0][::2]))<1e-10
        depth,owner=(base_depth,base_owner) if name=='real' else raster(g,p,width,height)
        dep2,own2=(small_depth,small_owner) if name=='real' else raster(g,p,width//2,height//2)
        images[name]=shade(g,p,owner)
        change=depth_changes(depth,owner,base_depth,base_owner,affected)
        diagnostics[name]=np.where(change[...,None],np.array([220,77,35]),images[name]*.4).astype('u1')
        changed2=depth_changes(dep2,own2,small_depth,small_owner,affected)
        entries=[]
        for rel in spec['relativeHeightThresholds']:
            wr=width_record(theta,elev,rel,centre,g)
            cr=width_record(coarse_theta,np.rad2deg(coarse[0]),rel,centre,g)
            # Ownership-sensitive measure: only actually visible main-ridge
            # skyline may connect the central interval.
            ridge_elev=np.where(ridge[np.maximum(hh[1],0)] & (hh[1]>=0),elev,-90.)
            owned=component(theta,ridge_elev,rel*centre)
            wr.update(relativeHeight=rel,thresholdElevationDegrees=rel*centre,
                      visibleRidgeOnlyWidthDegrees=owned['widthDegrees'],
                      coarseWidthDegrees=cr['widthDegrees'],samplingDeltaDegrees=abs(cr['widthDegrees']-wr['widthDegrees']))
            in_interval=(theta>=wr['leftDegrees'])&(theta<=wr['rightDegrees'])
            wr['leftEndpointRangeMetres']=float(np.interp(wr['leftDegrees'],theta,hh[2]))
            wr['rightEndpointRangeMetres']=float(np.interp(wr['rightDegrees'],theta,hh[2]))
            wr['ridgeWinnerFraction']=float(np.mean(ridge[np.maximum(hh[1][in_interval],0)])) if np.any(in_interval) else 0.
            wr['cropChecks']={}
            half_camera=float(np.rad2deg(np.arctan(width/height*np.tan(np.deg2rad(CAMERA['verticalFovDegrees']/2)))))
            wr['beyondHorizontalCameraEdges']=bool(wr['leftDegrees'] < -half_camera or wr['rightDegrees'] > half_camera)
            for half in [25.,40.,60.]:
                use=abs(theta)<=half
                wr['cropChecks'][str(half)]=component(theta[use],elev[use],rel*centre)
            assert wr['samplingDeltaDegrees'] < .02, 'Width resolution did not converge at declared thresholds'
            assert not wr['censored'], 'Full 120-degree width is censored'
            assert not wr['beyondHorizontalCameraEdges'], 'Main width falls outside fixed camera'
            entries.append(wr)
        assert np.all(np.diff([row['widthDegrees'] for row in entries])<=1e-10)
        # Independent ray/triangle vs raster at six changed pixels per state,
        # plus same fixed centre rays in all states. No skyline-cut code used.
        pix=np.argwhere(change)
        if len(pix):
            pix=pix[np.linspace(0,len(pix)-1,6,dtype=int)]
            targets=ray_targets(g,pix,width,height)
            hits,_=ray_first(p,tri,np.array([0.,g['eye'],0.]),targets)
            expected_depth=depth[pix[:,0],pix[:,1]]
            assert np.array_equal(np.isfinite(hits),np.isfinite(expected_depth))
            finite_hits=np.isfinite(hits)
            err=float(abs(hits[finite_hits]-expected_depth[finite_hits]).max()) if finite_hits.any() else 0.
            assert err<1e-5
            ray_maxerr=max(ray_maxerr,err);ray_count+=len(pix)
        centre_targets=np.array([[g['direction'][0]*20000,g['eye']+h,g['direction'][1]*20000]
                                  for h in [-4000,-1000,0,1000,3000,3500]])
        hits,tids=ray_first(p,tri,np.array([0.,g['eye'],0.]),centre_targets)
        if name=='real': centre_hits,centre_tids=hits,tids
        else:
            assert np.array_equal(hits,centre_hits) and np.array_equal(tids,centre_tids)
        ray_count+=len(hits)
        # Independent skyline audit: rays just below/above the exact cut
        # must respectively hit/miss all terrain (not only the modified set).
        audit_angles=[-45.,-20.,-10.,0.,10.,20.,45.]
        audit_targets=[]
        for az in audit_angles:
            k=int(np.argmin(abs(theta-az)))
            for offset in [-.002,.002]:
                a,b=np.deg2rad([az,elev[k]+offset])
                ss,dd=-np.sin(a),np.cos(a)
                audit_targets.append([dd*g['direction'][0]+ss*g['direction'][1],g['eye']+np.tan(b),dd*g['direction'][1]-ss*g['direction'][0]])
        audit_hits,_=ray_first(p,tri,np.array([0.,g['eye'],0.]),np.array(audit_targets))
        assert np.all(np.isfinite(audit_hits[::2])) and np.all(~np.isfinite(audit_hits[1::2]))
        ray_count+=len(audit_hits)
        # DEM boundary ownership warns against an apparent silhouette ending
        # on our finite dataset rather than an actual topographic skyline.
        rr,cc=np.divmod(tri[np.maximum(hh[1],0)],g['meta']['width'])
        boundary=(rr.min(axis=1)==0)|(rr.max(axis=1)==g['meta']['height']-1)|(cc.min(axis=1)==0)|(cc.max(axis=1)==g['meta']['width']-1)
        report['cases'][name]=dict(certificate=cert,widths=entries,
           changedDepthPixels=int(change.sum()),totalPixels=width*height,
           halfResolutionChangedDepthPixels=int(changed2.sum()),
           visibleAffectedPixels=int(np.count_nonzero((owner>=0)&affected[np.maximum(owner,0)])),
           skylineBoundaryOwnedSamples=int(boundary.sum()),
           maxSkylineElevationDegrees=float(elev.max()),maxSkylineAzimuthDegrees=float(theta[np.argmax(elev)]),
           maxSkylineRangeMetres=float(hh[2][np.argmax(elev)]),
           modifiedRadialHeightMinMetres=float((g['h']+dh)[w>0].min()),
           modifiedRadialHeightMaxMetres=float((g['h']+dh)[w>0].max()))
        print(name, 'pixels', int(change.sum()), 'widths',[(a['relativeHeight'],round(a['widthDegrees'],3),round(a['visibleRidgeOnlyWidthDegrees'],3)) for a in entries],flush=True)
    if reference:
        ref=np.array(json.loads((reference/'application-section.json').read_text()))
        sx,sp=section(g,p0)
        section_err=float(abs(np.column_stack([sx,sp])-ref).max());assert section_err<.003
        projected=camera(g,p0,width,height)
        oracle=json.loads((reference/'independent-js.json').read_text())
        assert oracle['camera']==dict(CAMERA)
        projection_err=max(float(abs(projected[row['index']]-row['screen']).max()) for row in oracle['projection'])
        assert projection_err<1e-7
    else:section_err=None
    # Mechanism tests that exercise failure/edge states in the metric itself.
    testtheta=np.arange(-2.,3.)
    assert component(testtheta,np.array([10.,0.,10.,0.,10.]),5)['widthDegrees']==1.
    assert component(testtheta,np.ones(5)*10,5)['censored']
    assert component(testtheta,np.ones(5),5)['widthDegrees']==0
    # Known bad mutation: raise one centre-plane vertex. The certificate
    # must reject it; a self-reported zero delta is not a passing mechanism.
    bad=p0.copy();bad[g['meta']['summit']['row']*g['meta']['width']+g['meta']['summit']['col'],1]+=1
    rejected=False
    try: certify(g,bad,np.zeros_like(w))
    except AssertionError: rejected=True
    assert rejected
    zero,_=deform(g,dict(mode='lower',metres=0),w)
    assert np.array_equal(zero,p0)
    check=dict(status='passed',independentApplicationComparison=verifications,
               applicationSectionMaxErrorMetres=section_err,
               independentCameraProjectionMaxError=projection_err,
               independentRayCount=ray_count,
               rayVsRasterMaxDepthErrorMetres=ray_maxerr,centreRaysExact=True,
               skylineAboveBelowIndependentRays=True,
               zeroAmplitudeExact=True,componentGapAndCropTests=True,
               knownBadCentreMutationRejected=True,
               allChangedDepthPixelsAccountedFor=True,
               depthAttributionResolutions=[[width,height],[width//2,height//2]],
               entireCentrePlaneUnchangedAllCases=True,
               finiteTerrainDomain=True)
    write_json(out/'results.json',report);write_json(out/'verification.json',check)
    # Auditable full silhouette with winning face, range and source per sample.
    with (out/'skyline.csv').open('w',newline='') as f:
        writer=csv.writer(f,lineterminator='\n');writer.writerow(['case','azimuth_deg','elevation_deg','range_m','face_id','main_ridge_wins','ridge_only_deg','outside_ridge_deg'])
        for name,hh in hs.items():
            for i,t in enumerate(theta):
                writer.writerow([name,f'{t:.3f}',f'{np.rad2deg(hh[0][i]):.7f}',f'{hh[2][i]:.3f}',int(hh[1][i]),int(ridge[hh[1][i]]),f'{np.rad2deg(hh[3][i]):.7f}',f'{np.rad2deg(hh[4][i]):.7f}'])
    with gzip.GzipFile(filename=str(out/'skyline.csv.gz'),mode='wb',mtime=0) as compressed:
        compressed.write((out/'skyline.csv').read_bytes())
    (out/'skyline.csv').unlink()
    sx,sp=section(g,p0)
    with (out/'centre-section.csv').open('w',newline='') as f:
        writer=csv.writer(f,lineterminator='\n');writer.writerow(['distance_m','real_up_m','narrow_up_m','wall_up_m','prefix_max_elevation_deg'])
        prefix=np.maximum.accumulate(np.rad2deg(np.arctan2(sp[:,1]-g['eye'],sx)))
        for i,x in enumerate(sx): writer.writerow([f'{x:.9f}',*[f'{sp[i,1]:.9f}']*3,f'{prefix[i]:.9f}'])
    figures(g,out,report,images,diagnostics,hs,theta,vertices,w,ridge)
    manifest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir()) if p.is_file()}
    write_json(out/'manifest.json',dict(files=manifest,elapsedSeconds=time.monotonic()-started))
    print('passed; seconds',time.monotonic()-started,flush=True)


def figures(g,out,report,images,diagnostics,hs,theta,vertices,w,ridge):
    names=list(images);labels=['REAL · delivered Meili DSM','HYPOTHETICAL · wings lowered 1500 m','HYPOTHETICAL · wings raised toward 6400 m']
    fig,axes=plt.subplots(3,1,figsize=(12,18),layout='constrained')
    for ax,name,label in zip(axes,names,labels):
        ax.imshow(images[name]);ax.axis('off');ax.set_title(label+' | SAME camera / scale',loc='left')
    fig.savefig(out/'views.jpg',dpi=125);plt.close(fig)
    fig,axes=plt.subplots(2,1,figsize=(12,12),layout='constrained')
    for ax,name in zip(axes,names[1:]):
        ax.imshow(diagnostics[name]);ax.axis('off');ax.set_title(name+' vs REAL · orange = changed first-hit depth',loc='left')
    fig.savefig(out/'changes.jpg',dpi=110);plt.close(fig)
    colors=['#56786d','#d0832e','#4b62a1']
    fig,axes=plt.subplots(2,1,figsize=(12,8),layout='constrained')
    for name,color in zip(names,colors):
        axes[0].plot(theta,np.rad2deg(hs[name][0]),color=color,label=name)
        rel=np.linspace(.45,.98,150)
        widths=[component(theta,np.rad2deg(hs[name][0]),r*report['centreSkylineElevationDegrees'])['widthDegrees'] for r in rel]
        axes[1].plot(rel,widths,color=color,label=name)
    for rel in [.5,.7,.9,.95]:axes[0].axhline(rel*report['centreSkylineElevationDegrees'],color='grey',alpha=.25,lw=.6)
    axes[0].set(xlim=(-60,60),ylim=(0,12),xlabel='Azimuth relative to peak direction (degrees; right positive)',ylabel='Visible skyline elevation (degrees)',title='Full terrain, no camera crop; centre skyline is fixed')
    axes[1].set(xlabel='Threshold / fixed centre skyline elevation',ylabel='Connected angular width (degrees)',title='No gap closing: only superlevel component containing azimuth zero')
    for ax in axes:ax.legend();ax.grid(alpha=.15)
    fig.savefig(out/'widths.png',dpi=140);plt.close(fig)
    fig,axes=plt.subplots(3,1,figsize=(12,7),sharex=True,sharey=True,layout='constrained')
    for ax,name,color in zip(axes,names,colors):
        hh=hs[name];e=np.rad2deg(hh[0]);owned=ridge[hh[1]]
        ax.fill_between(theta,0,e,color='#aeb6b8',lw=0)
        ax.fill_between(theta,0,e,where=owned,color=color,lw=0)
        ax.axvline(0,color='black',lw=.6)
        ax.set(ylim=(0,11),xlim=(-35,35),ylabel='Elevation (deg)',title=name+' · colour = main ridge actually owns skyline; grey = other terrain')
    axes[-1].set_xlabel('Azimuth relative to peak direction (degrees); identical axes in all panels')
    fig.savefig(out/'silhouettes.png',dpi=140);plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(13,7),layout='constrained')
    # Plan view has real metric axes and no exaggeration. Grid colours reflect
    # hypothetical radial height change, not an edited camera image.
    p=vertices['wall'];dh=np.linalg.norm(p+np.array([0,6371008.8,0]),axis=1)-np.linalg.norm(g['base']+np.array([0,6371008.8,0]),axis=1)
    v=axes[0].scatter(-g['side'][::6]/1000,g['along'][::6]/1000,c=dh[::6],s=1,cmap='magma',vmin=0,vmax=max(dh))
    axes[0].axvspan(-.7,.7,color='cyan',alpha=.3);axes[0].axhline(14.5,color='cyan',lw=1)
    axes[0].plot([0,0],[0,g['distance']/1000],color='black',lw=.8)
    axes[0].scatter([0,0],[0,g['distance']/1000],c=['black','red'],s=25)
    axes[0].set(xlabel='Right of centre plane (km)',ylabel='Along peak direction (km)',title='Wall radial increment (m) · hypothetical');axes[0].set_aspect('equal');fig.colorbar(v,ax=axes[0],shrink=.6)
    sx,sp=section(g,g['base']);axes[1].plot(sx/1000,sp[:,1]/1000,color=colors[0],label='all three, exactly coincident')
    axes[1].plot([0,g['distance']/1000],[g['eye']/1000,g['peak'][1]/1000],ls='--',color='grey',label='eye → fixed peak')
    axes[1].set(xlabel='Horizontal along distance (km)',ylabel='Local up (km)',title='Whole observer → summit mesh cut');axes[1].set_aspect('equal');axes[1].legend(fontsize=8)
    fig.savefig(out/'geometry.png',dpi=140);plt.close(fig)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True,type=Path);parser.add_argument('--reference',required=True,type=Path)
    args=parser.parse_args();main(args.out,args.reference)
