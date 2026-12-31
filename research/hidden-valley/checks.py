"""Mechanism checks and comparison to existing JS application; no network."""
import argparse
import json
from pathlib import Path
import numpy as np
from geometry import load, deform, section, coordinates, camera, CAMERA
from render import _raster, ray_first
from probe import coverage


def main(reference, output):
    g=load()
    specs=json.loads(Path(__file__).with_name('cases.json').read_text())['cases']
    assert np.array_equal(deform(g,dict(specs['hidden_raise'],amplitude=0))[0],g['base'])
    for spec in specs.values():
        p,dh=deform(g,spec)
        assert np.array_equal(p[dh==0],g['base'][dh==0])
        assert 0<np.max(abs(dh))<=abs(spec['amplitude'])
        d,s=coordinates(g,g['base'])
        assert np.all(dh[np.hypot(d,s)<100]==0), 'Observer support must be unchanged'
    # Known ray fraction and miss, plus raster front/back ordering and clipping.
    vertices=np.array([[-1.,-1.,2.],[1.,-1.,2.],[0.,1.,2.]])
    triangles=np.array([[0,1,2]])
    hit,_=ray_first(vertices,triangles,np.zeros(3),np.array([[0.,0.,4.],[10.,0.,4.]]))
    assert abs(hit[0]-.5)<1e-12 and np.isinf(hit[1])
    proj=np.array([[0.,0.,2.],[8.,0.,2.],[4.,8.,2.],
                   [0.,0.,4.],[8.,0.,4.],[4.,8.,4.]])
    depth,owner=_raster(proj,np.array([[3,4,5],[0,1,2]]),8,8,.5)
    assert depth[2,3]==2 and owner[2,3]==1
    clipped=proj[:3].copy();clipped[0,2]=.1
    depth,_=_raster(clipped,triangles,8,8,.5)
    assert np.isfinite(depth).any() and depth[np.isfinite(depth)].min()>=.5
    low,dh=deform(g,specs['hidden_dig']);high,_=deform(g,specs['hidden_raise'])
    cert,_,_=coverage(g,low,high,support_mask=dh!=0)
    assert cert['paddedCoverage'] and cert['supportMinAlong']>cert['foregroundMaxAlong']
    report=dict(status='passed',zeroAmplitudeExact=True,unchangedVerticesExact=True,
                syntheticRayRasterAndNearClip=True,coverage=cert)
    if reference:
        oracle=json.loads((reference/'application-reference.json').read_text())
        assert oracle['cameraConfig']==CAMERA
        base=np.fromfile(reference/'application-position.f32',dtype='<f4').reshape(-1,3)
        maxerr=float(abs(base-g['base']).max())
        assert base.shape==g['base'].shape and maxerr<.0005
        assert abs(oracle['eye']-g['eye'])<1e-7
        assert np.array_equal(oracle['peak'],g['peak'])
        x,p=section(g,g['base'])
        ref=np.array(oracle['section'])
        assert len(x)==len(ref)
        secerr=float(abs(np.column_stack([x,p])-ref).max())
        assert secerr<.003
        projected=camera(g,g['base'],1294,230)
        projerr=max(float(abs(projected[p['index']]-p['screen']).max()) for p in oracle['projection'])
        assert projerr<1e-7
        report['applicationComparison']=dict(vertices=len(base),maxVertexCoordinateErrorMetres=maxerr,
                                              sectionPoints=len(x),maxSectionCoordinateErrorMetres=secerr,
                                              eyeErrorMetres=abs(oracle['eye']-g['eye']),peakExact=True)
        report['applicationComparison']['cameraProjectionMaxError']=projerr
        report['applicationComparison']['cameraProjectionPoints']=len(oracle['projection'])
    if output:output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--reference',type=Path);p.add_argument('--out',type=Path)
    a=p.parse_args();main(a.reference,a.out)
