"""Bounded saddle probe; independent projected-edge interval union, same mesh.

No optimizer or DEM interpolation is used in the independent chain. A projected
mesh edge is a line v=m*u+b, u=right/forward, v=up/forward. Its elevation tangent
is (m*u+b)/sqrt(1+u*u). Split at its only stationary point to bracket roots.
The union of edge superlevel intervals is the entire triangle skyline superlevel
set: along a fixed forward vertical cut the maximum occurs on a triangle edge.
"""
import argparse
import csv
import gzip
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from model import (HERE, config, load, weight, deform, coordinates, horizon,
                   component, ridge_mask, raster, shade, ray_first, CAMERA)
from reproduce import write_json, depth_changes


def edges(g, p, floor=6.):
    d, s = coordinates(g, p)
    y = p[:, 1]-g['eye']
    tri = g['tri']
    cross = (d[tri].min(axis=1) <= .5) & (d[tri].max(axis=1) > 0)
    # Prove omitted near-plane triangles cannot reach a positive threshold in
    # this domain. Some have positive vertices far outside the angular cone;
    # clip all three half-spaces before judging their possible contribution.
    tan30=np.tan(np.deg2rad(30.))
    for face in tri[cross]:
        poly=[np.array([d[i],-s[i],y[i]]) for i in face]
        for normal in [np.array([1.,0,0]),np.array([tan30,1.,0]),np.array([tan30,-1.,0])]:
            clipped=[]
            for a,b in zip(poly,poly[1:]+poly[:1]):
                va,vb=np.dot(a,normal),np.dot(b,normal)
                if va>=0:clipped.append(a)
                if (va>=0)!=(vb>=0):clipped.append(a+va/(va-vb)*(b-a))
            poly=clipped
        assert not poly or max(v[2] for v in poly)<=0, 'Positive near triangle needs explicit edge clipping'
    fwd = d[tri].min(axis=1) > .5
    ids = tri[fwd][:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    ids = np.sort(ids, axis=1)
    u, v = -s/d, y/d
    # Necessary upper bound: cos(theta)<=1, and linear v has endpoint extrema.
    keep = (v[ids].max(axis=1) >= np.tan(np.deg2rad(floor)))
    ids = np.unique(ids[keep], axis=0)
    order = np.argsort(u[ids], axis=1)
    ids = np.take_along_axis(ids, order, axis=1)
    a, b = ids.T
    keep = u[b]-u[a] > 1e-14
    ids = ids[keep];a,b=ids.T
    m = (v[b]-v[a])/(u[b]-u[a]); intercept = v[a]-m*u[a]
    return dict(lo=u[a], hi=u[b], m=m, b=intercept, ids=ids, d=d, y=y, floor=floor)


def edge_intervals(e, level, domain=(-30., 30.)):
    """All intervals above level; root bisection tolerance ~double precision.

    Domain is the same for both metrics. Never fill gaps or count samples.
    """
    assert level > e['floor']
    lo=np.maximum(e['lo'],np.tan(np.deg2rad(domain[0])))
    hi=np.minimum(e['hi'],np.tan(np.deg2rad(domain[1])))
    ok=lo<hi;lo=lo[ok];hi=hi[ok];m=e['m'][ok];b=e['b'][ok]
    stationary=np.divide(m,b,out=lo.copy(),where=abs(b)>1e-15)
    mid=np.clip(stationary,lo,hi)
    aa=np.r_[lo,mid];bb=np.r_[mid,hi];mm=np.r_[m,m];cc=np.r_[b,b]
    valid=bb>aa;aa=aa[valid];bb=bb[valid];mm=mm[valid];cc=cc[valid]
    target=np.tan(np.deg2rad(level))
    fa=(mm*aa+cc)/np.sqrt(1+aa*aa)-target
    fb=(mm*bb+cc)/np.sqrt(1+bb*bb)-target
    keep=(fa>=0)|(fb>=0)
    aa=aa[keep];bb=bb[keep];mm=mm[keep];cc=cc[keep];fa=fa[keep];fb=fb[keep]
    flip=(fa>=0)!=(fb>=0)
    l=aa[flip].copy();r=bb[flip].copy();mf=mm[flip];bf=cc[flip];sign=fa[flip]>=0
    for _ in range(48):
        c=(l+r)/2
        same=((mf*c+bf)/np.sqrt(1+c*c)>=target)==sign
        l=np.where(same,c,l);r=np.where(same,r,c)
    roots=(l+r)/2
    left=aa.copy();right=bb.copy()
    left[flip]=np.where(sign,aa[flip],roots)
    right[flip]=np.where(sign,roots,bb[flip])
    intervals=np.rad2deg(np.arctan(np.column_stack([left,right])))
    intervals=intervals[np.argsort(intervals[:,0])]
    merged=[]
    for a,b in intervals:
        if merged and a<=merged[-1][1]+1e-10:
            merged[-1][1]=max(merged[-1][1],float(b))
        else: merged.append([float(a),float(b)])
    return merged


def metrics(intervals):
    central=[v for v in intervals if v[0]<=0<=v[1]]
    assert len(central)==1
    a,b=central[0]
    return dict(intervalsDegrees=intervals,centreIntervalDegrees=[a,b],
                connectedDegrees=b-a,totalDegrees=sum(r-l for l,r in intervals),
                censored=bool(intervals[0][0]<=-30 or intervals[-1][1]>=30))


def sampled_intervals(theta, elev, level):
    # Independent sampled interval construction for total as well as centre width.
    inside=elev>=level
    result=[]
    for i in range(len(theta)-1):
        a,b=theta[i:i+2];v,w=elev[i:i+2]
        if inside[i] and inside[i+1]: result.append([a,b])
        elif inside[i]!=inside[i+1]:
            c=a+(level-v)*(b-a)/(w-v)
            result.append([a,c] if inside[i] else [c,b])
    merged=[]
    for a,b in result:
        if merged and abs(a-merged[-1][1])<1e-9: merged[-1][1]=b
        else: merged.append([a,b])
    return metrics([[float(a),float(b)] for a,b in merged])


def local_envelope(e, bounds):
    """Enumerate every possible upper-envelope event in a small azimuth cell.

    Endpoint events and pairwise line intersections exhaust changes of owner;
    each piece's elevation extrema additionally include u=m/b. Lower lines
    are removed only when below one line covering the whole local domain.
    """
    l,r=np.tan(np.deg2rad(bounds))
    use=(e['hi']>=l)&(e['lo']<=r)
    lo=np.maximum(e['lo'][use],l);hi=np.minimum(e['hi'][use],r)
    m=e['m'][use];b=e['b'][use];ids=e['ids'][use]
    full=(lo==l)&(hi==r)
    assert full.any()
    lower=np.max(np.minimum(m[full]*l+b[full],m[full]*r+b[full]))
    keep=np.maximum(m*lo+b,m*hi+b)>=lower-1e-14
    lo=lo[keep];hi=hi[keep];m=m[keep];b=b[keep];ids=ids[keep]
    assert len(lo)<200, 'Local analytic event set unexpectedly large'
    knots=[l,r,*lo,*hi]
    for i in range(len(lo)):
        for j in range(i):
            if abs(m[i]-m[j])<1e-14: continue
            x=(b[j]-b[i])/(m[i]-m[j])
            if max(lo[i],lo[j])<=x<=min(hi[i],hi[j]):knots.append(x)
    stationary=np.divide(m,b,out=np.full_like(m,np.inf),where=abs(b)>1e-15)
    knots.extend(stationary[(stationary>=lo)&(stationary<=hi)])
    knots=np.unique(knots)
    values=np.where((knots[:,None]>=lo[None,:]-1e-13)&(knots[:,None]<=hi[None,:]+1e-13),
                    knots[:,None]*m+b,-np.inf)
    winners=values.argmax(axis=1);v=values.max(axis=1)
    elev=np.rad2deg(np.arctan(v/np.sqrt(1+knots*knots)))
    k=elev.argmin()
    u=knots[k];edge=ids[winners[k]];d=e['d'][edge]
    # Recover the 3D point on this edge from its projective interpolation.
    a0,b0=e['lo'][use][keep][winners[k]],e['hi'][use][keep][winners[k]]
    t=(u-a0)/(b0-a0)
    horizontal=np.sqrt(1+u*u)/((1-t)/d[0]+t/d[1])
    return dict(azimuthDegrees=float(np.rad2deg(np.arctan(u))),
                elevationDegrees=float(elev[k]),horizontalRangeMetres=float(horizontal),
                edgeVertices=edge.tolist(),
                vertexId=int(edge[0]) if abs(t)<1e-8 else int(edge[1]) if abs(t-1)<1e-8 else None,
                candidateEdges=len(lo),eventCount=len(knots),
                boundsDegrees=bounds),np.column_stack([np.rad2deg(np.arctan(knots)),elev])


def targets(g, angles, elevations):
    a,b=np.deg2rad([angles,elevations]);d=np.cos(a);s=-np.sin(a)
    return np.column_stack([d*g['direction'][0]+s*g['direction'][1],
                            g['eye']+np.tan(b),d*g['direction'][1]-s*g['direction'][0]])


def assertions():
    # Analytic envelope of two crossing edges: saddle hidden from coarse grid.
    e=dict(lo=np.array([-.1,-.1]),hi=np.array([.1,.1]),m=np.array([-1.,1.]),
           b=np.array([.2,.2]),ids=np.array([[0,1],[2,3]]),d=np.ones(4),floor=6.)
    saddle,_=local_envelope(e,[-5,5])
    assert abs(saddle['azimuthDegrees'])<1e-12
    low=metrics(edge_intervals(e,11.));high=edge_intervals(e,12.)
    assert low['connectedDegrees']>10 and len(high)==2
    # Both outer samples pass, while the analytic interior saddle is below.
    assert np.rad2deg(np.arctan(.3/np.sqrt(1.01)))>12>saddle['elevationDegrees']
    # Attribution check has teeth: unrelated changed first-hit must fail.
    rejected=False
    try:depth_changes(np.array([[2.]]),np.array([[0]]),np.array([[1.]]),np.array([[0]]),np.array([False]))
    except AssertionError:rejected=True
    assert rejected


def output_events(events):
    """Deduplicate at CSV output precision; retain upper-envelope elevation."""
    upper = {}
    for azimuth, elevation in events:
        key = float(f'{azimuth:.12f}')
        upper[key] = max(upper.get(key, -float('inf')), float(f'{elevation:.12f}'))
    result = np.array(sorted(upper.items()))
    assert np.all(np.diff(result[:, 0]) > 0)
    return result


def main(out):
    if not __debug__:raise RuntimeError('Do not run with -O')
    out=out.resolve()
    if out==HERE or HERE in out.parents:raise ValueError('Use external output')
    out.mkdir(parents=True,exist_ok=True)
    assertions();spec=config();g=load();w=weight(g,spec['support']);tri=g['tri'];q=spec['support']
    ridge=ridge_mask(g,spec['support'])
    centre=float(np.rad2deg(horizon(g,g['base'],np.array([-.001,0,.001]),ridge)[0][1]))
    report=dict(status='passed',domainDegrees=[-30,30],centreElevationDegrees=centre,
                analyticFloorDegrees=6.,cases={},sensitivity=[],definition='component and sum of ALL superlevel intervals in identical domain',
                rootBisectionSteps=48,notes='Numerical precision within fixed mesh, not terrain accuracy')
    scenes={};support=[];events={}
    params={'real':[.760,.761],'wall':[.870,.871]}
    interactive={'real':[.760,.762],'wall':[.869,.871]}
    local_rows=[]
    for name,levels in params.items():
        p,dh=deform(g,spec['cases'][name],w);e=edges(g,p)
        # Locate candidate dip from existing samples; no hard-coded saddle point.
        old=np.genfromtxt(gzip.open(HERE/'evidence/skyline.csv.gz','rt'),delimiter=',',names=True,dtype=None,encoding='utf8')
        rows=old[old['case']==name];mask=(abs(rows['azimuth_deg'])<30)
        oldtheta=rows['azimuth_deg'][mask];oldelev=rows['elevation_deg'][mask]
        after=component(oldtheta,oldelev,levels[1]*centre);before=component(oldtheta,oldelev,levels[0]*centre)
        jump_side='left' if after['leftDegrees']-before['leftDegrees']>before['rightDegrees']-after['rightDegrees'] else 'right'
        # Search the WHOLE newly formed sampled gap, rather than assuming
        # the threshold crossing itself sits close to the minimum.
        boundary=after[jump_side+'Degrees']
        k=int(np.searchsorted(oldtheta,boundary))
        if jump_side=='left':k-=1
        a=b=k
        while a>0 and oldelev[a-1]<levels[1]*centre:a-=1
        while b<len(oldtheta)-1 and oldelev[b+1]<levels[1]*centre:b+=1
        a=max(0,a-1);b=min(len(oldtheta)-1,b+1)
        gap_cells=[[float(oldtheta[i]),float(oldtheta[i+1])] for i in range(a,b)]
        trials=[local_envelope(e,cell) for cell in gap_cells]
        saddle,ev=min(trials,key=lambda v:v[0]['elevationDegrees'])
        window=saddle['boundsDegrees'];events[name]=np.unique(np.vstack([v[1] for v in trials]),axis=0)
        saddle['searchedGapDegrees']=[float(oldtheta[a]),float(oldtheta[b])]
        saddle['q']=saddle['elevationDegrees']/centre
        vertex=saddle['vertexId']
        if vertex is not None:
            saddle['vertexLocation']=dict(longitudeDegrees=float(g['lon'][vertex]),latitudeDegrees=float(g['lat'][vertex]),
                localMetres=p[vertex].tolist(),originalRadialHeightMetres=float(g['h'][vertex]),radialIncrementMetres=float(dh[vertex]))
        saddle['requestedPairBracketsSaddle']=bool(levels[0]<saddle['q']<levels[1])
        print(name,'analytic saddle',json.dumps(saddle),flush=True)
        dense=np.linspace(-30,30,12001);hh=horizon(g,p,dense,ridge);elev=np.rad2deg(hh[0])
        shifted=np.linspace(-30+.0125,30-.0125,2400);sh=horizon(g,p,shifted,ridge)
        records=[]
        for rel in levels:
            exact=metrics(edge_intervals(e,rel*centre))
            measures={'original025':sampled_intervals(oldtheta,oldelev,rel*centre),
                      'fine005':sampled_intervals(dense,elev,rel*centre),
                      'phaseShift025':sampled_intervals(shifted,np.rad2deg(sh[0]),rel*centre)}
            for method,rec in measures.items():
                rec['connectedErrorDegrees']=rec['connectedDegrees']-exact['connectedDegrees']
                rec['totalErrorDegrees']=rec['totalDegrees']-exact['totalDegrees']
                assert np.isfinite(rec['connectedErrorDegrees']) and np.isfinite(rec['totalErrorDegrees'])
            assert not exact['censored']
            records.append(dict(q=rel,elevationDegrees=rel*centre,analytic=exact,sampling=measures))
        interactive_records=[dict(q=rel,elevationDegrees=rel*centre,
            analytic=metrics(edge_intervals(e,rel*centre))) for rel in interactive[name]]
        az=saddle['azimuthDegrees']
        localtheta=np.linspace(az-.03,az+.03,601)
        local_h=horizon(g,p,localtheta,ridge)
        local_elev=np.rad2deg(local_h[0])
        for angle,value in zip(localtheta,local_elev):local_rows.append([name,angle,value])
        local_checks=[]
        for level in records:
            exact_intervals=level['analytic']['intervalsDegrees']
            # Root refinement is local: each analytic crossing in this window
            # has a nearby interpolated crossing of independently cut rays.
            measured=[]
            yy=local_elev-level['elevationDegrees']
            for i in np.flatnonzero((yy[:-1]>=0)!=(yy[1:]>=0)):
                measured.append(float(localtheta[i]-yy[i]*(localtheta[i+1]-localtheta[i])/(yy[i+1]-yy[i])))
            expected=[float(x) for interval in exact_intervals for x in interval if localtheta[0]<x<localtheta[-1]]
            assert len(measured)==len(expected)
            error=max([abs(a-b) for a,b in zip(measured,expected)],default=0.)
            assert error<1e-6
            local_checks.append(dict(q=level['q'],crossingsDegrees=measured,analyticCrossingsDegrees=expected,maxErrorDegrees=error))
        saddle['local0001DegreeCutCrossings']=local_checks
        saddle['sampledMinimumQ']={
            'original025':float(oldelev[(oldtheta>=saddle['searchedGapDegrees'][0])&(oldtheta<=saddle['searchedGapDegrees'][1])].min()/centre),
            'fine005':float(elev[(dense>=saddle['searchedGapDegrees'][0])&(dense<=saddle['searchedGapDegrees'][1])].min()/centre),
            'phaseShift025':float(np.rad2deg(sh[0])[(shifted>=saddle['searchedGapDegrees'][0])&(shifted<=saddle['searchedGapDegrees'][1])].min()/centre)}
        # Direct cuts at the analytic event and either side. Owner may switch.
        az=saddle['azimuthDegrees'];theta=np.array([az-.00001,az,az+.00001])
        source=horizon(g,p,theta,ridge)
        assert abs(float(np.rad2deg(source[0][1]))-saddle['elevationDegrees'])<1e-8
        owners=[]
        for k,a in enumerate(theta):
            face=int(source[1][k]);ids=tri[face]
            owners.append(dict(azimuthDegrees=float(a),faceId=face,mainRidge=bool(ridge[face]),
                horizontalRangeMetres=float(source[2][k]),ridgeOnlyDegrees=float(np.rad2deg(source[3][k])),
                outsideRidgeDegrees=float(np.rad2deg(source[4][k])),vertexIds=ids.tolist(),
                originalRadialHeightsMetres=g['h'][ids].tolist(),radialIncrementsMetres=dh[ids].tolist(),
                localVerticesMetres=p[ids].tolist()))
        levels_ray=np.array([saddle['elevationDegrees']-.00001,saddle['elevationDegrees']+.00001])
        hit,_=ray_first(p,tri,np.array([0.,g['eye'],0.]),targets(g,np.array([az,az]),levels_ray))
        assert np.isfinite(hit[0]) and not np.isfinite(hit[1])
        # A fixed high q becomes disconnected; its missing central width largely
        # remains present in the all-interval total.
        # Requested pair may fail once hidden extrema are resolved; preserve it.
        total_loss=records[0]['analytic']['totalDegrees']-records[1]['analytic']['totalDegrees']
        connected_loss=records[0]['analytic']['connectedDegrees']-records[1]['analytic']['connectedDegrees']
        assert total_loss>=0 and connected_loss>=0
        saddle['sources']=owners
        former=interactive_records[0]['analytic']['centreIntervalDegrees']
        retained=[];excluded=[]
        for l,r in interactive_records[1]['analytic']['intervalsDegrees']:
            a,b=max(l,former[0]),min(r,former[1])
            if b>a:
                retained.append([a,b])
                if not l<=0<=r:excluded.append([a,b])
        lost_below=interactive_records[0]['analytic']['connectedDegrees']-sum(r-l for l,r in retained)
        lost_definition=sum(r-l for l,r in excluded)
        assert abs(lost_below+lost_definition-(interactive_records[0]['analytic']['connectedDegrees']-interactive_records[1]['analytic']['connectedDegrees']))<1e-8
        assert all(r['analytic']['connectedDegrees']>0 for r in records)
        assert interactive_records[0]['analytic']['connectedDegrees']-interactive_records[1]['analytic']['connectedDegrees']>5
        if name=='wall':
            assert records[0]['sampling']['fine005']['connectedErrorDegrees']>19, 'Hidden sub-sample gap regression'
        report['cases'][name]=dict(levels=records,interactiveLevels=interactive_records,saddle=saddle,independentTangentRayHitMiss=True,
            aboveHighButExcludedIntervalsDegrees=excluded,definitionExcludedDegrees=lost_definition,
            belowHighWithinFormerCentreDegrees=lost_below)
        for k,a in enumerate(dense):
            support.append([name,f'{a:.5f}',f'{elev[k]:.9f}',int(hh[1][k]),f'{hh[2][k]:.4f}',int(ridge[hh[1][k]])])
        depth,owner=raster(g,p,CAMERA['width'],CAMERA['height']);scenes[name]=shade(g,p,owner)
        # Limited sensitivity: ±1m deterministic alternating radial error, eye
        # fixed, centre reference recomputed; not a DEM error model or confidence.
        for sign in [-1,1]:
            perturb=sign*np.where(np.arange(len(p))%2,1.,-1.)
            delta=g['local'](g['lon'],g['lat'],g['h']+dh+perturb)-g['local'](g['lon'],g['lat'],g['h']+dh)
            pp=(p+delta.astype('f4')).astype('f4').astype(float)
            cp=float(np.rad2deg(horizon(g,pp,np.array([-.001,0,.001]),ridge)[0][1]))
            ep=edges(g,pp);ss,_=min([local_envelope(ep,cell) for cell in gap_cells],key=lambda v:v[0]['elevationDegrees'])
            rec=[metrics(edge_intervals(ep,rel*cp)) for rel in levels]
            robust=[metrics(edge_intervals(ep,rel*cp)) for rel in interactive[name]]
            assert robust[0]['connectedDegrees']-robust[1]['connectedDegrees']>5
            report['sensitivity'].append(dict(case=name,perturbation=f'alternating radial +/-1m, sign {sign}',
                centreElevationDegrees=cp,saddleQ=ss['elevationDegrees']/cp,levels=rec,interactiveLevels=robust,
                candidatePairStillJumps=bool(rec[0]['connectedDegrees']-rec[1]['connectedDegrees']>5)))
        if name=='wall':
            rounded=np.rint(dh);target=g['local'](g['lon'],g['lat'],g['h']+rounded)
            base=g['local'](g['lon'],g['lat'],g['h'])
            pp=(g['base']+(target-base).astype('f4')).astype('f4').astype(float)
            ep=edges(g,pp);ss,_=min([local_envelope(ep,cell) for cell in gap_cells],key=lambda v:v[0]['elevationDegrees'])
            rec=[metrics(edge_intervals(ep,rel*centre)) for rel in levels]
            robust=[metrics(edge_intervals(ep,rel*centre)) for rel in interactive[name]]
            assert robust[0]['connectedDegrees']-robust[1]['connectedDegrees']>5
            report['sensitivity'].append(dict(case=name,perturbation='radial increments rounded to nearest metre',
                centreElevationDegrees=centre,saddleQ=ss['elevationDegrees']/centre,levels=rec,interactiveLevels=robust,
                candidatePairStillJumps=bool(rec[0]['connectedDegrees']-rec[1]['connectedDegrees']>5)))
        print(name,json.dumps(report['cases'][name]),flush=True)
    with gzip.GzipFile(filename=str(out/'saddle-skyline.csv.gz'),mode='wb',mtime=0) as f:
        import io
        stream=io.StringIO();writer=csv.writer(stream,lineterminator='\n')
        writer.writerow(['case','azimuth_deg','elevation_deg','face_id','horizontal_range_m','main_ridge_wins']);writer.writerows(support)
        f.write(stream.getvalue().encode())
    with (out/'saddle-local-cuts.csv').open('w',newline='') as f:
        writer=csv.writer(f,lineterminator='\n');writer.writerow(['case','azimuth_deg','elevation_deg']);writer.writerows(local_rows)
    write_json(out/'saddle-results.json',report)
    for name,ev in events.items():np.savetxt(out/f'{name}-saddle-events.csv',output_events(ev),delimiter=',',header='azimuth_deg,elevation_deg',comments='',fmt='%.12f')
    figures(out,report,scenes,support)
    print('saddle verification passed',flush=True)


def figures(out,report,scenes,support):
    colors=['#126f89','#c84c28']
    fig,axes=plt.subplots(2,2,figsize=(15,8),layout='constrained')
    pitch=np.deg2rad(CAMERA['pitchDegrees']);scale=CAMERA['height']/(2*np.tan(np.deg2rad(CAMERA['verticalFovDegrees']/2)))
    def screen(a,b):
        a,b=np.deg2rad([a,b]);d=np.cos(a);y=np.tan(b);z=d*np.cos(pitch)+y*np.sin(pitch)
        return 600+scale*np.sin(a)/z,300-scale*(y*np.cos(pitch)-d*np.sin(pitch))/z
    for row,name in enumerate(['real','wall']):
        rec=report['cases'][name];sad=rec['saddle']
        for col,level in enumerate(rec['interactiveLevels']):
            ax=axes[row,col];ax.imshow(scenes[name])
            aa=np.linspace(-30,30,2401);xx,yy=screen(aa,np.full_like(aa,level['elevationDegrees']))
            ax.plot(xx,yy,c=colors[col],lw=1.)
            for l,r in level['analytic']['intervalsDegrees']:
                a=np.linspace(l,r,400);x,y=screen(a,np.full_like(a,level['elevationDegrees']))
                iscentral=l<=0<=r
                ax.plot(x,y,c='#00734e' if iscentral else '#e5a21a',lw=5,alpha=.85)
            x,y=screen(sad['azimuthDegrees'],sad['elevationDegrees'])
            ax.plot(x,y,'o',ms=9,mfc='none',mec='#ed264e',mew=1.5)
            ax.set(xlim=(0,1200),ylim=(600,0),title=f'{name.upper()}  q={level["q"]:.3f}   connected {level["analytic"]["connectedDegrees"]:.3f} deg | sum {level["analytic"]["totalDegrees"]:.3f} deg')
            ax.axis('off')
    fig.suptitle('Same 1200 x 600 camera per panel; terrain unchanged within each row\nGreen = central interval; gold = above-line terrain excluded from connected width; pink ring = saddle',fontsize=12)
    fig.savefig(out/'saddle-views.jpg',dpi=140);plt.close(fig)
    fig,axes=plt.subplots(2,2,figsize=(13,8),layout='constrained')
    for row,name in enumerate(['real','wall']):
        dat=np.array([[float(v[1]),float(v[2])] for v in support if v[0]==name]);rec=report['cases'][name];sad=rec['saddle']
        for col,ax in enumerate(axes[row]):
            ax.plot(dat[:,0],dat[:,1],c='#365962',lw=1)
            for color,level in zip(colors,rec['levels']):
                ax.axhline(level['elevationDegrees'],c=color,label=f'q={level["q"]:.3f}')
                if col==0:
                    l,r=level['analytic']['centreIntervalDegrees'];ax.plot([l,r],[level['elevationDegrees']]*2,c=color,lw=3)
            ax.scatter([sad['azimuthDegrees']],[sad['elevationDegrees']],c='#ed264e',s=25,zorder=5)
            ax.set(xlabel='Relative azimuth (deg)',ylabel='Elevation (deg)',title=name+' | '+('fixed angular domain' if col==0 else 'local saddle; fine 0.005 deg curve'))
            ax.set_xlim((-30,30) if col==0 else (sad['azimuthDegrees']-.2,sad['azimuthDegrees']+.2))
            ax.set_ylim((6.8,10.5) if col==0 else (sad['elevationDegrees']-.025,sad['elevationDegrees']+.025))
            ax.grid(alpha=.2);ax.legend()
    fig.savefig(out/'saddle-lines.png',dpi=140);plt.close(fig)
    # Resolve the sub-sample wall gap explicitly, without magnifying the scene.
    fig,axes=plt.subplots(1,2,figsize=(12,4),layout='constrained')
    for ax,name in zip(axes,['real','wall']):
        rec=report['cases'][name];sad=rec['saddle'];ev=np.loadtxt(out/f'{name}-saddle-events.csv',delimiter=',',skiprows=1)
        local=np.array([[float(v[1]),float(v[2])] for v in csv.reader((out/'saddle-local-cuts.csv').open()) if v and v[0]==name])
        ax.plot(ev[:,0],ev[:,1],c='#126f89',lw=1.5,label='analytic edge envelope events')
        ax.scatter(local[:,0],local[:,1],s=4,c='#cb7d18',label='independent 0.0001 deg cuts')
        for level in rec['levels']:ax.axhline(level['elevationDegrees'],lw=.8,ls='--',label=f'q={level["q"]}')
        ax.set(xlim=(sad['azimuthDegrees']-.01,sad['azimuthDegrees']+.01),
            ylim=(sad['elevationDegrees']-.0005,sad['elevationDegrees']+.004),
            xlabel='Relative azimuth (deg)',ylabel='Elevation (deg)',title=name+' | local numerical geometry, not field accuracy')
        ax.grid(alpha=.2);ax.legend(fontsize=7)
    fig.savefig(out/'saddle-sampling.png',dpi=160);plt.close(fig)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True,type=Path)
    main(parser.parse_args().out)
