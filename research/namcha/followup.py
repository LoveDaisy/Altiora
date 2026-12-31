"""Small endpoint probe: no new radial scan and no terrain correction.

Downloads one anonymous AW3D30 DSM and reads one fixed Sentinel-2 COG window.
All raw inputs/cache and generated output must live outside the checkout.
"""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import urllib.request

import numpy as np
import rasterio
from rasterio.windows import Window, from_bounds
from pyproj import Geod, Transformer
from terrain import TILES, URLS, digest, fetch, image_extent, write_json
from independent import ecef

HERE=Path(__file__).resolve().parent
AW='https://opentopography.s3.sdsc.edu/raster/AW3D30/AW3D30_global/ALPSMLC30_N029E095_DSM.tif'
ITEM='S2B_46RFT_20251218_0_L2A'
STAC=f'https://earth-search.aws.element84.com/v1/collections/sentinel-2-l2a/items/{ITEM}'
TCI=f'https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/46/R/FT/2025/12/{ITEM}/TCI.tif'
GLO_BASE='https://copernicus-dem-30m.s3.amazonaws.com/'+TILES[1]+'/'
MASK_URLS={k:GLO_BASE+'AUXFILES/'+TILES[1].replace('_DEM','_'+k)+'.tif' for k in ['FLM','EDM']}
BOUNDS=(95.035,29.615,95.085,29.66)
IMAGE_WINDOW=Window(9695,1707,494,508)
POINTS=[('geonames',95.05483,29.63144),('wikipedia',95.05583,29.62917),
        ('peakwiki',95.05955,29.63410),('glo_max',95.06527777777778,29.639166666666664)]
G=Geod(ellps='WGS84')


def closed_indices(origin, spacing, size, lower, upper):
    """Inclusive centre interval; snap only roundoff within 1e-7 source pixel.

    Comparing reconstructed degree coordinates loses a boundary column (e.g.
    95.08500000000001 > 95.085). Work on the signed source index lattice instead.
    """
    ends=np.sort((np.array([lower,upper])-origin)/spacing)
    ends=np.where(abs(ends-np.rint(ends))<1e-7,np.rint(ends),ends)
    return np.arange(max(0,int(np.ceil(ends[0]))),min(size-1,int(np.floor(ends[1])))+1)


class Grid:
    """Windowed native samples; bilinear comparisons honour each grid's centres."""
    def __init__(self,path):
        with rasterio.open(path) as s:
            w=from_bounds(*BOUNDS,s.transform).round_offsets().round_lengths()
            w=Window(w.col_off-2,w.row_off-2,w.width+4,w.height+4)
            self.a=s.read(1,window=w);self.transform=s.window_transform(w)
            self.lon0,self.lat0=self.transform*(.5,.5)
            self.dx,self.dy=self.transform.a,self.transform.e
            self.metadata=dict(crs=str(s.crs),transform=list(s.transform)[:6],shape=[s.height,s.width],
                tags=s.tags(),window=[w.col_off,w.row_off,w.width,w.height],
                window_pixel_sha256=hashlib.sha256(self.a.tobytes()).hexdigest())
        assert np.isfinite(self.a).all() and self.a.min()>0

    def sample(self,lon,lat):
        c=(np.asarray(lon)-self.lon0)/self.dx;r=(np.asarray(lat)-self.lat0)/self.dy
        j=np.floor(c).astype(int);i=np.floor(r).astype(int);x=c-j;y=r-i
        if np.any(i<0) or np.any(j<0) or np.any(i+1>=self.a.shape[0]) or np.any(j+1>=self.a.shape[1]):
            raise ValueError('outside probe window')
        return (1-y)*((1-x)*self.a[i,j]+x*self.a[i,j+1])+y*((1-x)*self.a[i+1,j]+x*self.a[i+1,j+1])

    def maximum(self):
        yy=self.lat0+np.arange(self.a.shape[0])*self.dy
        xx=self.lon0+np.arange(self.a.shape[1])*self.dx
        iy,ix=self.indices()
        r,c=np.unravel_index(self.a[np.ix_(iy,ix)].argmax(),(len(iy),len(ix)))
        r,c=iy[r],ix[c]
        return dict(lon=float(xx[c]),lat=float(yy[r]),height_m=float(self.a[r,c]))

    def indices(self):
        return (closed_indices(self.lat0,self.dy,self.a.shape[0],BOUNDS[1],BOUNDS[3]),
                closed_indices(self.lon0,self.dx,self.a.shape[1],BOUNDS[0],BOUNDS[2]))

    def selection(self):
        iy,ix=self.indices();col,row,_,_=self.metadata['window']
        return dict(shape=[len(iy),len(ix)],source_rows_inclusive=[int(row+iy[0]),int(row+iy[-1])],
            source_cols_inclusive=[int(col+ix[0]),int(col+ix[-1])],
            pixel_sha256=hashlib.sha256(self.a[np.ix_(iy,ix)].tobytes()).hexdigest(),
            first_center=[float(self.lon0+ix[0]*self.dx),float(self.lat0+iy[0]*self.dy)],
            last_center=[float(self.lon0+ix[-1]*self.dx),float(self.lat0+iy[-1]*self.dy)])


def download(url,path):
    if path.exists():return
    import time
    start=time.monotonic();tmp=path.with_suffix('.part')
    with urllib.request.urlopen(url,timeout=20) as src,open(tmp,'wb') as dst:
        while chunk:=src.read(65536):
            if time.monotonic()-start>120:raise TimeoutError('source download exceeded 120s')
            dst.write(chunk)
    tmp.rename(path)


def stats(a,b):
    d=np.asarray(a)-b;med=float(np.median(d))
    return dict(samples=int(d.size),raw_median_difference_m=med,
        median_centred_rmse_m=float(np.sqrt(np.mean((d-med)**2))),
        raw_difference_p05_p95_m=np.percentile(d,[5,95]).tolist(),
        pearson_r=float(np.corrcoef(np.ravel(a),np.ravel(b))[0,1]))


def main():
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True);p.add_argument('--out',required=True)
    args=p.parse_args();cache=Path(args.cache).resolve();out=Path(args.out).resolve()
    for path in [cache,out]:
        if path.is_relative_to(HERE.parents[1]):raise ValueError('raw cache/output must be outside checkout')
        path.mkdir(parents=True,exist_ok=True)
    results=out/'results';figures=out/'figures';results.mkdir(exist_ok=True);figures.mkdir(exist_ok=True)
    lock=json.loads((HERE/'results/followup.json').read_text()) if (HERE/'results/followup.json').exists() else None
    baseline=json.loads((HERE/'results/manifest.json').read_text())
    fetch(cache,baseline['sources'])
    awpath=cache/AW.rsplit('/',1)[-1]
    download(AW,awpath)
    awsha=digest(awpath)
    if lock and awsha!=lock['aw3d30']['sha256']:raise ValueError('cannot reproduce AW3D30 source version')
    aw=Grid(awpath);glo=Grid(cache/(TILES[1]+'.tif'))
    masks={};mask_sources={}
    for kind,url in MASK_URLS.items():
        path=cache/url.rsplit('/',1)[-1];download(url,path);sha=digest(path)
        if lock and sha!=lock['glo_masks'][kind]['sha256']:raise ValueError('cannot reproduce '+kind+' source')
        grid=Grid(path)
        if grid.transform!=glo.transform or grid.a.shape!=glo.a.shape:raise ValueError('mask/DEM grid mismatch')
        masks[kind]=grid.a;mask_sources[kind]=dict(url=url,sha256=sha,bytes=path.stat().st_size,metadata=grid.metadata)
    skpath=cache/'N29E095.hgt.gz'
    sklock=json.loads((HERE/'results/endpoint_audit.json').read_text())['skadi_source']
    if not skpath.exists():
        raise ValueError('first run audit_endpoint.py to fetch locked Skadi input')
    if digest(skpath)!=sklock['sha256']:raise ValueError('cannot reproduce Skadi source version')
    sk=np.frombuffer(gzip.open(skpath,'rb').read(),dtype='>i2').reshape(3601,3601)
    def sksample(lon,lat):
        x=(np.asarray(lon)-95)*3600;y=(30-np.asarray(lat))*3600
        c=np.floor(x).astype(int);r=np.floor(y).astype(int);x=x-c;y=y-r
        return (1-y)*((1-x)*sk[r,c]+x*sk[r,c+1])+y*((1-x)*sk[r+1,c]+x*sk[r+1,c+1])
    points=[]
    maximum=aw.maximum();allpoints=[*POINTS,('aw_max',maximum['lon'],maximum['lat'])]
    for name,lo,la in allpoints:
        _,_,distance=G.inv(lo,la,*POINTS[3][1:])
        points.append(dict(name=name,lon=lo,lat=la,distance_to_glo_max_m=float(distance),
            glo_bilinear_m=float(glo.sample(lo,la)),aw_bilinear_m=float(aw.sample(lo,la)),
            skadi_bilinear_m=float(sksample(lo,la))))
        row=(la-glo.lat0)/glo.dy;col=(lo-glo.lon0)/glo.dx
        row=round(row) if abs(row-round(row))<1e-7 else row
        col=round(col) if abs(col-round(col))<1e-7 else col
        r,c=int(np.floor(row)),int(np.floor(col));fy,fx=row-r,col-c
        cells=[(r+dr,c+dc) for dr in [0,1] for dc in [0,1]
               if (fy if dr else 1-fy)*(fx if dc else 1-fx)>1e-7]
        points[-1]['glo_support_masks']={k:sorted({int(v[i,j]) for i,j in cells}) for k,v in masks.items()}
        points[-1]['glo_nearest_masks']={k:int(v[int(round(row)),int(round(col))]) for k,v in masks.items()}
        yy=glo.lat0+np.arange(glo.a.shape[0])*glo.dy;xx=glo.lon0+np.arange(glo.a.shape[1])*glo.dx
        lons,lats=np.meshgrid(xx,yy)
        _,_,dist=G.inv(np.full_like(lons,lo),np.full_like(lats,la),lons,lats)
        points[-1]['glo_500m_mask_counts']={k:{str(int(a)):int(b) for a,b in zip(*np.unique(v[dist<=500],return_counts=True))} for k,v in masks.items()}
    # Common comparison support: actual AW cell centres inside the fixed bounding box.
    yy=aw.lat0+np.arange(aw.a.shape[0])*aw.dy;xx=aw.lon0+np.arange(aw.a.shape[1])*aw.dx
    ay,ax=aw.indices();xx=xx[ax];yy=yy[ay]
    lo,la=np.meshgrid(xx,yy);av=aw.sample(lo,la);gv=glo.sample(lo,la);sv=sksample(lo,la)
    pairwise={'aw_minus_glo':stats(av,gv),'aw_minus_skadi':stats(av,sv),'glo_minus_skadi':stats(gv,sv)}
    # Largest native GLO adjacent jump, location paired with both values.
    gy=glo.lat0+np.arange(glo.a.shape[0])*glo.dy;gx=glo.lon0+np.arange(glo.a.shape[1])*glo.dx
    iy,ix=glo.indices()
    a=glo.a[np.ix_(iy,ix)];dr,dc=np.unravel_index(abs(np.diff(a,axis=0)).argmax(),(a.shape[0]-1,a.shape[1]))
    er,ec=np.unravel_index(abs(np.diff(a,axis=1)).argmax(),(a.shape[0],a.shape[1]-1))
    jumps=[]
    for direction,r,c,rr,cc in [('south',dr,dc,dr+1,dc),('east',er,ec,er,ec+1)]:
        lons=np.array([gx[ix[c]],gx[ix[cc]]]);lats=np.array([gy[iy[r]],gy[iy[rr]]])
        jumps.append(dict(direction=direction,lon=lons.tolist(),lat=lats.tolist(),glo_height_m=[float(a[r,c]),float(a[rr,cc])],
            aw_bilinear_m=aw.sample(lons,lats).tolist(),skadi_bilinear_m=sksample(lons,lats).tolist(),
            glo_masks={k:[int(v[iy[r],ix[c]]),int(v[iy[rr],ix[cc]])] for k,v in masks.items()},
            separation_m=float(G.inv(lons[0],lats[0],lons[1],lats[1])[2])))
    image_cache=cache/'sentinel-window.tif'
    with rasterio.Env(GDAL_HTTP_TIMEOUT='20',GDAL_HTTP_MAX_RETRY='0',GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR',CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif'):
        if not image_cache.exists():
            with rasterio.open(TCI) as s:
                rgb=s.read(window=IMAGE_WINDOW);profile=s.profile.copy()
                profile.update(height=rgb.shape[1],width=rgb.shape[2],transform=s.window_transform(IMAGE_WINDOW))
                with rasterio.open(image_cache,'w',**profile) as dst:dst.write(rgb)
        with rasterio.open(image_cache) as s:
            rgb=s.read();tr=s.transform;image_crs=str(s.crs)
    rgbsha=hashlib.sha256(rgb.tobytes()).hexdigest()
    if lock and rgbsha!=lock['sentinel2']['pixel_sha256']:raise ValueError('cannot reproduce image pixels')
    if rgb.shape!=(3,508,494) or tuple(tr)[:6]!=(10.,0.,696950.,0.,-10.,3282930.) or image_crs!='EPSG:32646':
        raise ValueError('image cache geometry mismatch')
    sy=closed_indices(30.,-1/3600,3601,BOUNDS[1],BOUNDS[3])
    sx=closed_indices(95.,1/3600,3601,BOUNDS[0],BOUNDS[2])
    report=dict(bounds_west_south_east_north=BOUNDS,
        closed_centre_windows=dict(glo=glo.selection(),aw=aw.selection(),
            skadi=dict(shape=[len(sy),len(sx)],source_rows_inclusive=[int(sy[0]),int(sy[-1])],source_cols_inclusive=[int(sx[0]),int(sx[-1])],
                pixel_sha256=hashlib.sha256(sk[np.ix_(sy,sx)].tobytes()).hexdigest(),
                note='Skadi sampled bilinearly at AW centres; native closed interval audited separately in tests'),
            sentinel='Fixed UTM image window, not selected by geographic centre bounds; geometry/hash unchanged'),
        aw3d30=dict(url=AW,sha256=awsha,bytes=awpath.stat().st_size,metadata=aw.metadata,local_maximum=maximum,
            independence='PRISM optical product with external void filling; no local MSK/STK obtained, pixel independence unresolved',
            vertical_datum='EGM96; no EGM96/EGM2008 conversion applied'),
        glo30=dict(url=URLS[1],metadata=glo.metadata,vertical_datum='EGM2008'),
        glo_masks=mask_sources,named_points=points,common_aw_centres_pairwise=pairwise,largest_adjacent_glo_jumps=jumps,
        sentinel2=dict(item=ITEM,stac_url=STAC,url=TCI,datetime_utc='2025-12-18T04:30:19.316000Z',
            tile_cloud_percent=.020425,window=list(IMAGE_WINDOW.flatten()),crs=image_crs,transform=list(tr)[:6],
            shape=list(rgb.shape),pixel_sha256=rgbsha,
            limitation='Single orthorectified 10m true colour, snow clipping/shadow; not stereo elevation or surveyed summit control'))
    # Fixed, previously selected eye: direction sensitivity only, no new LOS claim.
    eye=json.loads((HERE/'results/cases.json').read_text())['max_stencil']
    eye_h=eye['ground_m']+2.;origin=ecef(eye['lon'],eye['lat'],eye_h)
    lon,lat=np.deg2rad([eye['lon'],eye['lat']])
    up=np.array([np.cos(lat)*np.cos(lon),np.cos(lat)*np.sin(lon),np.sin(lat)])
    north=np.array([-np.sin(lat)*np.cos(lon),-np.sin(lat)*np.sin(lon),np.cos(lat)])
    east=np.array([-np.sin(lon),np.cos(lon),0.])
    targets=[('native',*POINTS[3][1:],baseline['summit']['height_m']),
             ('native7782',*POINTS[3][1:],7782.),('geonames7782',*POINTS[0][1:],7782.),
             ('wiki7782',*POINTS[1][1:],7782.),('peakwiki7782_direction_only',*POINTS[2][1:],7782.)]
    directions=[];native_vector=None
    for name,lo,la,h in targets:
        v=ecef(lo,la,h)-origin;unit=v/np.linalg.norm(v)
        if native_vector is None:native_vector=unit
        directions.append(dict(endpoint=name,lon=lo,lat=la,target_height_m=h,
            azimuth_deg=float(np.rad2deg(np.arctan2(v@east,v@north))%360),
            elevation_deg=float(np.rad2deg(np.arctan2(v@up,np.hypot(v@east,v@north)))),
            angle_from_native_deg=float(np.rad2deg(np.arccos(np.clip(unit@native_vector,-1,1))))))
    report['fixed_eye_directions']=dict(lon=eye['lon'],lat=eye['lat'],ground_m=eye['ground_m'],eye_m=2.,
        method='WGS84 ECEF; orthometric heights approximated as ellipsoidal, no geoid conversion; direction only, not visibility',targets=directions)
    # Exact small categorical evidence as row runs, not original large rasters.
    runs=[]
    flm=masks['FLM'][np.ix_(iy,ix)];edm=masks['EDM'][np.ix_(iy,ix)]
    for f,e in zip(flm,edm):
        changes=np.r_[0,np.flatnonzero((np.diff(f)!=0)|(np.diff(e)!=0))+1,len(f)]
        runs.append([[int(start),int(end-start),int(f[start]),int(e[start])] for start,end in zip(changes[:-1],changes[1:])])
    write_json(results/'source_mask_runs.json',dict(shape=list(flm.shape),first_center=[float(gx[ix[0]]),float(gy[iy[0]])],
        spacing=[glo.dx,glo.dy],run_fields=['start_col','length','FLM','EDM'],rows=runs))
    report['glo_mask_window_counts']={k:{str(int(v)):int(n) for v,n in zip(*np.unique(a[np.ix_(iy,ix)],return_counts=True))} for k,a in masks.items()}
    write_json(results/'followup.json',report)
    # Two geometrically defined transects; values are raw datum-specific DSMs.
    profiles=[]
    for name,start in [('geonames',POINTS[0]),('peakwiki',POINTS[2])]:
        az,_,distance=G.inv(*start[1:],*POINTS[3][1:]);d=np.linspace(0,distance,201)
        lo,la,_=G.fwd(np.full_like(d,start[1]),np.full_like(d,start[2]),np.full_like(d,az),d)
        values=(d,lo,la,glo.sample(lo,la),aw.sample(lo,la),sksample(lo,la));profiles.append((name,values))
        with open(results/f'{name}_followup_transect.csv','w',newline='') as f:
            writer=csv.writer(f);writer.writerow(['distance_m','lon','lat','glo_egm2008_m','aw_egm96_m','skadi_unharmonized_m'])
            writer.writerows(zip(*values))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,(ax,bx)=plt.subplots(1,2,figsize=(12,6))
    ax.imshow(rgb.transpose(1,2,0),extent=[tr.c,tr.c+rgb.shape[2]*tr.a,tr.f+rgb.shape[1]*tr.e,tr.f],origin='upper')
    project=Transformer.from_crs('EPSG:4326',image_crs,always_xy=True)
    for p in points:
        x,y=project.transform(p['lon'],p['lat']);label=p['name']
        ax.plot(x,y,'+',color='red',ms=8)
        off={'glo_max':(14,22),'aw_max':(14,-22),'peakwiki':(10,10),'geonames':(-80,10),'wikipedia':(-80,-15)}[label]
        ax.annotate(label,(x,y),xytext=off,textcoords='offset points',fontsize=8,color='red',arrowprops=dict(arrowstyle='-',color='red'))
    x,y=project.transform(lo,la);ax.plot(x,y,'--',lw=.7,color='orange',label='Peakwiki to GLO maximum')
    # Actual GLO native centres, independently projected into image coordinates.
    contour_lon,contour_lat=np.meshgrid(glo.lon0+np.arange(glo.a.shape[1])*glo.dx,glo.lat0+np.arange(glo.a.shape[0])*glo.dy)
    px,py=project.transform(contour_lon,contour_lat)
    ax.contour(px,py,glo.a,levels=[6500,7000,7300],colors='cyan',linewidths=.5,alpha=.8)
    ax.set_aspect('equal');ax.set(xlabel='UTM 46N easting (m)',ylabel='Northing (m)',title='Sentinel-2B 2025-12-18 / native GLO contours\n10m orthorectified true colour; cyan: 6500/7000/7300m')
    for name,v in profiles:
        d,_,_,gv,av,sv=v
        for z,color,label in [(gv,'#ab3428','GLO-30'),(av,'#24708e','AW3D30'),(sv,'#555555','Skadi')]:
            bx.plot(d,z,color=color,ls='-' if name=='geonames' else '--',label=f'{name}: {label}',lw=1)
    bx.axhline(7782,color='red',ls=':',label='7782m nominal (datum unknown)')
    bx.set(xlabel='Distance to GLO maximum from each named point (m)',ylabel='Raw DSM elevation (m; datums differ)',title='Three products do not close the nominal summit\nSimilarity is not proof of independent measurement')
    bx.legend(fontsize=7);bx.grid(alpha=.2)
    fig.text(.01,.01,'Contains modified Copernicus Sentinel data 2025. AW3D30: JAXA (2021), distributed by OpenTopography. GLO/Skadi credits and limitations: ENDPOINTS.md.',fontsize=6)
    fig.tight_layout(rect=[0,.035,1,1]);fig.savefig(figures/'endpoint_followup.png',dpi=150);plt.close(fig)
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    fig,axes=plt.subplots(1,2,figsize=(10,5))
    for ax,kind,labels in zip(axes,['FLM','EDM'],[{1:'Edited',2:'Unedited/unfilled',3:'ASTER',4:'SRTM90',5:'SRTM30',7:'SRTM30plus'},
            {1:'Not edited',2:'External infill',3:'Interpolated'}]):
        v=masks[kind][np.ix_(iy,ix)];keys=sorted(np.unique(v));colors=['#ab7188','#4eaa77','#e5b24c','#657db5','#a66b3d','#aa49b6'][:len(keys)]
        mapped=np.searchsorted(keys,v)
        ax.imshow(mapped,origin='upper',extent=image_extent(gx[ix[0]],gy[iy[0]],glo.dx,glo.dy,v.shape),
            interpolation='nearest',cmap=ListedColormap(colors),vmin=-.5,vmax=len(keys)-.5,aspect=1/np.cos(np.deg2rad(29.64)))
        for p in points[:4]:
            ax.plot(p['lon'],p['lat'],'r+',ms=7);ax.annotate(p['name'],(p['lon'],p['lat']),fontsize=6,xytext=(4,4),textcoords='offset points')
        ax.set(xlabel='Longitude WGS84',ylabel='Latitude WGS84',title=kind+' from the same AWS GLO tile')
        ax.legend(handles=[Patch(color=color,label=f'{int(k)}: {labels[int(k)]}') for k,color in zip(keys,colors)],fontsize=6,loc='lower right')
    fig.text(.01,.01,'Derived Copernicus WorldDEM-30. Majority-resampled class masks indicate provenance, not local accuracy. Credits: README / ENDPOINTS.md.',fontsize=6)
    fig.tight_layout(rect=[0,.03,1,1]);fig.savefig(figures/'endpoint_sources.png',dpi=150);plt.close(fig)
    print(json.dumps(dict(aw_max=maximum,points=points,pairwise=pairwise,jumps=jumps,mask_counts=report['glo_mask_window_counts']),indent=2))


if __name__=='__main__':main()
