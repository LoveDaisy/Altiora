"""Offline integrity and independent arithmetic checks for the Article 3 kit."""
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit,unquote
import argparse,hashlib,json,math
import numpy as np
from PIL import Image
from altiora.article3_kit import DATA_FILES,PHOTO_CATALOG
from altiora.article3_figures import FIGURES
from altiora.settlements import aggregate,pareto_indices,select_precision,digest


def require(ok,message):
    if not ok:raise ValueError(message)


def local_path(out,name):
    parsed=urlsplit(name)
    require(not parsed.scheme and not parsed.netloc,'Nonlocal asset path')
    path=(out/unquote(parsed.path)).resolve()
    require(path.is_relative_to(out.resolve()) and path.parent==out.resolve(),'Unsafe or nested asset path')
    return path


class Links(HTMLParser):
    def __init__(self):super().__init__();self.images=[];self.local=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);require(tag not in ('script','iframe','link','object','embed'),'Active or external gallery dependency')
        if tag=='img':self.images.append(a.get('src'))
        for k in ('src','href'):
            if k not in a:continue
            u=urlsplit(a[k]);require(not(k=='src' and (u.scheme or u.netloc)),'Online image dependency')
            if not u.scheme and not u.netloc and u.path:self.local.append(a[k])


def verify_data(b,p,c):
    rows=b['settlements'];fine=p['settlements'];ids=[r['geonameid'] for r in rows]
    require(len(rows)>=2000 and len(set(ids))==len(ids),'Broad scan incomplete or duplicate')
    require(b['stage']=='GLO-90' and p['stage']=='GLO-30','Mixed DEM resolutions')
    require(len([r for r in b['regions'] if r['settlements']])>=8,'Insufficient regions')
    require(b['regions']==aggregate(rows),'Population/region aggregates inconsistent')
    require(60<=len(fine)<=100 and p['completed_count']==len(fine) and p['complete'],'Precision stage incomplete')
    chosen=select_precision(rows,p['requested_count'])
    gaps=p['coverage_gaps'];missing_ids={r['settlement']['geonameid'] for r in gaps}
    require(len(missing_ids)==len(gaps) and len(fine)+len(gaps)==p['requested_count'],'Unaccounted precision candidates')
    require([r['settlement'] for r in fine]==[r for r in chosen if r['geonameid'] not in missing_ids],'Precision selection drift')
    for gap in gaps:
        require(gap['settlement'] in chosen and gap['source_url'].startswith('https://copernicus-dem-30m.s3.amazonaws.com/') and gap['missing_tile'].endswith('.tif'),'Unsubstantiated coverage gap')
    expected={fine[i]['settlement']['geonameid'] for i in pareto_indices(fine)}
    require(set(p['frontier_geonameids'])==expected,'Incorrect Pareto frontier')
    for doc in (b,p):
        require(doc['earth_radius_m']==6371000 and doc['refraction_k']==.13,'Wrong physical baseline')
        source={s['file']:s for s in doc['dem_sources']}
        require(bool(source),'Missing DEM sources')
        for s in source.values():
            require(s['url'].startswith('https://copernicus-dem-'),'Nonofficial DEM source')
            if s['status']=='downloaded':require(len(s['sha256'])==64 and s['bytes']>0,'Missing source identity')
            else:require(s['status']=='ocean_404' and s['elevation_fill_m']==0,'Unknown DEM fill')
    for r in fine:
        require(set(r['dem_source_files'])<=source.keys(),'Unknown precision DEM input')
        require(r['downward_sampling']['maximum_range_m']==15000 and r['downward_sampling']['minimum_visible_drop_range_m']==100,'Mixed valley windows')
        require(r['primary_wall_bearing_deg']==r['settlement']['primary_wall_bearing_deg'],'Precision bearing drift')
        require(r['sector']['near_m']==3000 and r['sector']['far_m']==100000 and r['sector']['half_span_deg']==40,'Mixed distance windows')
        require(abs(r['relief_m']*math.sin(math.radians(r['summit_angle_deg']))-r['angle_reduced_height_m'])<1e-7,'H sin theta inconsistent')
        if 'target' in r:
            require(r['summit_interior_clear'] is True,'Relief target blocked on precision ray')
            require(abs(r['target']['dem_elev_m']-r['observer_eye_m']-r['relief_m'])<1e-7,'Relief identity failed')
            theta=math.degrees(math.atan2(r['relief_m']-r['distance_m']**2/(2*(6371000/(1-.13))),r['distance_m']))
            require(abs(theta-r['summit_angle_deg'])<1e-8,'Independent elevation angle failed')
        s=r['skyline'];f=np.array(s['foreground_deg']);t=np.array(s['target_deg']);step=80/len(t)
        require(len(t)==320 and np.isfinite([f,t]).all(),'Invalid precision skyline')
        require(abs(step*np.maximum(t-np.maximum(f,0),0).sum()-r['wall']['angular_area_deg2'])<1e-7,'Wall angular area inconsistent')
        require(abs(step*(t>np.maximum(f,0)).sum()-r['wall']['visible_width_deg'])<1e-7,'Wall width inconsistent')
    candidates=c['candidates'];require(5<=len(candidates)<=8,'Need 5–8 discovery clues')
    require(len({d['geonameid'] for d in candidates})==len(candidates),'Duplicate discovery')
    regional=p['regional_frontier_geonameids']
    for key,ids in regional.items():
        subset=[r for r in fine if r['settlement']['region']==key]
        require(set(ids)=={subset[j]['settlement']['geonameid'] for j in pareto_indices(subset)},'Regional frontier inconsistent')
    for d in candidates:
        require(d['geonameid'] in (expected if d['frontier_scope']=='global' else set(regional[d['region']])),'Discovery not surfaced on declared precision frontier')
    require(len(c['archetypes'])==4,'Four archetypes required')


def verify_abyss(a,b,p):
    from altiora.article3_abyss import ADDITIONAL_IDS, CONTROL_IDS
    require(a['stage']=='GLO-30' and a['earth_radius_m']==6371000 and a['refraction_k']==.13,'Mixed abyss physical baseline')
    base=[r['settlement']['geonameid'] for r in p['settlements']]
    require(a['base_geonameids']==base and a['additional_geonameids']==list(ADDITIONAL_IDS),'Abyss sample selection drift')
    broad={r['geonameid']:r for r in b['settlements']}
    fine={r['settlement']['geonameid']:r for r in p['settlements']}
    rows=a['settlements'];ids=[r['settlement']['geonameid'] for r in rows]
    require(ids==base+list(ADDITIONAL_IDS)+['feilaisi-calibration'] and len(set(ids))==len(ids),'Missing or duplicate abyss observers')
    sources={r['file']:r for r in a['dem_sources']}
    require(bool(sources),'Missing abyss DEM provenance')
    for source in sources.values():
        require(source['url'].startswith('https://copernicus-dem-30m.s3.amazonaws.com/'),'Nonuniform abyss DEM')
        if source['status']=='downloaded':require(len(source['sha256'])==64 and source['bytes']>0,'Unpinned abyss surface')
        else:require(source['status']=='ocean_404' and source['elevation_fill_m']==0,'Unknown abyss DEM fill')
    byid={r['settlement']['geonameid']:r for r in rows}
    for r in rows:
        k=r['settlement']['geonameid'];sec=r['sector'];sky=r['skyline']
        require(sec['near_m']==3000 and sec['far_m']==100000 and sec['half_span_deg']==40 and sec['az_step_deg']==.25,'Mixed abyss sectors')
        require(r['observer']['eye_height_m']==2 and r['earth_radius_m']==6371000 and r['refraction_k']==.13,'Mixed abyss eye or Earth')
        require(r['primary_wall_bearing_deg']==sec['azimuth_deg']==r['settlement']['primary_wall_bearing_deg'],'Abyss direction drift')
        require(set(r['dem_source_files'])<=sources.keys(),'Unknown abyss input')
        if k!='feilaisi-calibration':
            original=fine[k]['settlement'] if k in fine else broad[k]
            require(r['settlement']==original,'Abyss catalog identity drift')
        x=np.array(sky['offset_deg']);f=np.array(sky['foreground_deg']);t=np.array(sky['target_deg']);d=np.array(sky['visible_drop_m']);q=np.array(sky['visible_plunge_deg'])
        require(all(len(v)==320 for v in [x,f,t,d,q]) and np.isfinite([x,f,t,d,q]).all(),'Invalid abyss arrays')
        require(np.allclose(x,np.arange(-39.875,40,.25),atol=1e-10,rtol=0),'Abyss angular quadrature drift')
        require((d>=0).all() and (q>=0).all() and (q<90).all(),'Invalid abyss geometry')
        require(np.all(d[t<=np.maximum(f,0)]==0) and np.all(q[t<=np.maximum(f,0)]==0),'Abyss on ray without wall')
        for key,value in [('same_sector_valley_drop_m',max(d)),('same_sector_downward_area_deg2',sum(q)*.25),('same_sector_max_plunge_deg',max(q)),('same_sector_mean_plunge_deg',sum(q)/320)]:
            require(abs(r[key]-value)<1e-7,'Abyss arithmetic inconsistent: '+key)
        require(abs(sum(np.maximum(t-np.maximum(f,0),0))*.25-r['wall']['angular_area_deg2'])<1e-7,'Abyss wall formula drift')
        if k in fine:
            require(np.allclose(f,fine[k]['skyline']['foreground_deg'],atol=1e-8,rtol=0) and np.allclose(t,fine[k]['skyline']['target_deg'],atol=1e-8,rtol=0),'Previously delivered GLO30 wall changed')
    ref=byid['feilaisi-calibration'];eye=ref['observer']
    require(not any(r['wall']['angular_area_deg2']>=ref['wall']['angular_area_deg2'] and r['same_sector_valley_drop_m']>=ref['same_sector_valley_drop_m'] and (r['wall']['angular_area_deg2']>ref['wall']['angular_area_deg2'] or r['same_sector_valley_drop_m']>ref['same_sector_valley_drop_m']) for r in rows),'Feilaisi not on the wall-area / visible-drop frontier')
    require(eye['lat']==28.44121 and eye['lon']==98.87596 and a['calibration_id']=='feilaisi-calibration','Wrong calibration identity')
    require(ref['same_sector_valley_drop_m']>1000 and ref['same_sector_mean_plunge_deg']>10 and ref['wall']['angular_area_deg2']>400,'Feilaisi calibration failed')
    for k in CONTROL_IDS:
        require(ref['same_sector_valley_drop_m']>10*byid[k]['same_sector_valley_drop_m'],'Calibration not separated from valley/plain controls')
    return byid


def verify(out):
    out=Path(out).resolve();m=json.loads((out/'manifest.json').read_text())
    require(m['generated_by']=='altiora article3' and m['partial'] is False,'Incomplete kit')
    photos=json.loads(PHOTO_CATALOG.read_text())['photos'];renders=json.loads((out/'render_evidence.json').read_text())
    require(8<=len(renders['plates'])<=9,'Need original six plus 2–3 abyss terrain plates')
    expected=set(FIGURES)|set(renders['plates'])|{p['file'] for p in photos};names=[a['file'] for a in m['assets']]
    require(set(names)==expected and len(names)==len(expected),'Incomplete/duplicate image set')
    require(len(m['data_files'])==len(DATA_FILES) and {r['file'] for r in m['data_files']}==set(DATA_FILES),'Missing/duplicate data file')
    for a in m['assets']+m['data_files']:
        path=local_path(out,a['file']);require(digest(path)==a['sha256'] and path.stat().st_size==a['bytes'],'SHA/size mismatch: '+a['file'])
    b,p,c=[json.loads((out/n).read_text()) for n in DATA_FILES[:3]];verify_data(b,p,c)
    abyss=verify_abyss(json.loads((out/'abyss_wall_glo30.json').read_text()),b,p)
    byphoto={p['file']:p for p in photos};closed=set()
    for a in m['assets']:
        require(a.get('author') and a.get('license') and a.get('license_url'),'Missing image credit')
        with Image.open(out/a['file']) as im:
            require(list(im.size)==a['dimensions_px'],'Image dimensions mismatch')
            if a['type']!='photograph':
                require(im.width>=2500 and im.height>=1500,'Small generated image')
                dpi=im.info.get('dpi',[])
                require(len(dpi)==2 and all(abs(d-300)<.1 for d in dpi),'Missing 300 DPI')
            else:require(max(im.size)>=2000,'Low resolution photograph')
            im.verify()
        if a['type']=='photograph':
            pin=byphoto[a['file']]
            require(all(a.get(k)==pin.get(k) for k in ('sha256','author','license','source_page_url','download_url','geonameid','matching_scope')),'Photo provenance drift')
            require(pin['license'] in ('CC BY 2.0','CC BY 4.0','CC BY-SA 4.0','CC BY-SA 3.0','CC BY 3.0','CC0','Public Domain','CC BY-NC-SA 4.0'),'Unverified license')
            require(pin['watermark_free_visual_inspection'] is True,'Watermark check missing')
            closed.add(pin['geonameid'])
        if a['type']=='terrain_plate':
            r=a['parameters'];require(r==renders['plates'][a['file']],'Conflicting terrain provenance copies')
            require('CC BY-NC-SA 4.0' in a['license'],'EOX license wrong')
            require(r['mode']==m['mode'] and r['imagery']['layer']=='s2cloudless-2024_3857','Wrong terrain mode/layer')
            require(r['imagery']['missing_tiles']==[] and r['imagery']['tiles_loaded']==len(r['imagery']['source_tiles']),'Incomplete satellite coverage')
            require(r['camera']['refraction_k']==.13 and r['camera']['eye_height_m']==2,'Wrong camera baseline')
            if m['mode']=='enhanced':require(r['erosion']['droplets']==600000 and r['erosion']['pixel_size_m']<=11,'10m enhancement missing')
    require(len(closed)>=3 and closed<={d['geonameid'] for d in c['candidates']+c.get('abyss_discoveries',[])},'Three discovered settlements need photo closure')
    require(closed<={r['geonameid'] for r in renders['plates'].values()},'Photo missing paired terrain plate')
    new=c.get('abyss_discoveries',[])
    require(2<=len(new)<=3 and len({abyss[d['geonameid']]['settlement']['region'] for d in new})>=2,'Abyss discoveries need two mountain regions')
    require({d['geonameid'] for d in new}<=closed,'Abyss discovery missing open photograph')
    for d in new:
        r=abyss[d['geonameid']]
        require(r['same_sector_valley_drop_m']>=200 and r['same_sector_mean_plunge_deg']>=3,'Not an abyss-facing settlement')
    links=Links();links.feed((out/'preview.html').read_text());require(sorted(links.images)==sorted(names),'Gallery omits/repeats images')
    for link in links.local:require(local_path(out,link).is_file(),'Broken gallery link')
    require({p.name for p in out.iterdir()}==expected|set(DATA_FILES)|{'manifest.json','preview.html'},'Unexpected delivery files')
    return dict(status='passed',broad_settlements=len(b['settlements']),regions=len(b['regions']),precision_settlements=len(p['settlements']),abyss_observers=len(abyss),data_figures=len(FIGURES),terrain_plates=len(renders['plates']),verified_photographs=len(photos),photo_settlements=len(closed),broken_local_links=0)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('out_dir',type=Path)
    print(json.dumps(verify(parser.parse_args().out_dir),ensure_ascii=False,indent=2))
