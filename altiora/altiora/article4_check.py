"""Offline source identity, independent optical arithmetic and gallery validation."""
from __future__ import annotations

import argparse
from collections import Counter
from html.parser import HTMLParser
import json
import math
from pathlib import Path
from urllib.parse import unquote, urlsplit

from PIL import Image

from altiora.article4_kit import (
    CAVEATS, PETERSBURG_FILES, REPO, WORLD,
    digest, photos, verify_inputs,
)
from altiora.article4_figures import FIGURES, SIZES


def require(ok, message):
    if not ok:
        raise ValueError(message)


def close(a, b, label, tol=1e-9):
    require(math.isfinite(a) and math.isfinite(b) and abs(a-b) <= tol, 'Arithmetic mismatch: ' + label)


def local_path(out, name):
    require(isinstance(name, str), 'Missing local path')
    url = urlsplit(name)
    require(not url.scheme and not url.netloc and not url.query and not url.fragment, 'Unsafe local path')
    path = out / unquote(url.path)
    require(path.parent == out and path.resolve().parent == out and not path.is_symlink(), 'Unsafe local path')
    return path


class Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.images = []
        self.local = []
        self.ids = []
        self.fragments = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        require(tag not in ('script', 'iframe', 'link', 'object', 'embed', 'base'), 'Active gallery dependency')
        require(not any(k.startswith('on') for k in a), 'Active gallery dependency')
        if 'id' in a:
            self.ids.append(a['id'])
        if tag == 'img':
            require('src' in a and 'srcset' not in a and a.get('alt'), 'Missing image or active image variant')
            self.images.append(a['src'])
        for key in ('src', 'href'):
            if key not in a:
                continue
            u = urlsplit(a[key])
            require(not (key == 'src' and (u.scheme or u.netloc)), 'Online image dependency')
            if u.scheme or u.netloc:
                require(u.scheme in ('https', 'http'), 'Unsafe gallery URL')
            elif u.path:
                self.local.append(a[key])
            elif u.fragment:
                self.fragments.append(u.fragment)


def verify_links(out, text, names):
    parser = Links(); parser.feed(text); parser.close()
    require(Counter(parser.images) == Counter(names), 'Missing or duplicate gallery image')
    for name in parser.local:
        require(local_path(out, name).is_file(), 'Broken local gallery link: ' + name)
    require(len(set(parser.ids)) == len(parser.ids) and set(parser.fragments) <= set(parser.ids), 'Broken gallery anchor')
    require('url(' not in text.lower() and '@import' not in text.lower(), 'External gallery style dependency')
    return len(parser.local)


def verify_petersburg(data):
    """Use ECEF line-of-sight arithmetic, separate from historical atan2 code."""
    require(set(data) == set(PETERSBURG_FILES), 'Missing Petersburg source document')
    for name in PETERSBURG_FILES:
        require(data[name] == json.loads((WORLD / 'petersburg' / name).read_text()), 'Petersburg source drift: ' + name)
    c = data['comparison.json']; f = c['fov']; p = c['proxy']; cond = c['conditions']
    radius, eye = cond['radius_m'], cond['eye_altitude_m']
    require(cond['refraction'] is False and radius == 6371008.8 and eye == 10, 'Petersburg conditions drift')
    for profile in [data['profiles.json']['proxy_direction'], *data['profiles.json']['side_directions']]:
        lengths = [len(profile[k]) for k in ('distance_m', 'height_m', 'elevation_deg')]
        require(lengths == [591]*3, 'Incomplete profile')
        for d, h, angle in zip(profile['distance_m'], profile['height_m'], profile['elevation_deg']):
            radial, tangent = (radius + h)*math.cos(d/radius) - radius-eye, (radius+h)*math.sin(d/radius)
            close(math.degrees(math.atan(radial/tangent)), angle, 'profile spherical elevation')
    for layer in data['contours.json']['layers']:
        require(all(len(layer[k]) == 601 for k in ('distance_m', 'height_m', 'elevation_deg')), 'Incomplete angular envelope')
        for d, h, angle in zip(layer['distance_m'], layer['height_m'], layer['elevation_deg']):
            close(math.degrees(math.atan(((radius+h)*math.cos(d/radius)-radius-eye)/((radius+h)*math.sin(d/radius)))), angle, 'contour spherical elevation')
    d = p['distance_m']; h = p['height_m']
    close(math.degrees(math.atan(((radius+h)*math.cos(d/radius)-radius-eye)/((radius+h)*math.sin(d/radius)))), p['elevation_deg'], 'proxy spherical elevation')
    # Angle between two edge rays expressed via acos rather than generator atan.
    for key, sensor, focal in [
        ('portrait_400mm_24mm_width_deg', 24, 400), ('portrait_400mm_36mm_height_deg', 36, 400),
        ('landscape_95mm_36mm_width_deg', 36, 95), ('landscape_95mm_retained_height_deg', 36*3096/6720, 95),
    ]:
        close(math.degrees(math.acos((focal*focal-(sensor/2)**2)/(focal*focal+(sensor/2)**2))), f[key], key)
    vertical_half_slope = math.tan(math.pi/6)*2/3
    close(math.degrees(2*math.atan(vertical_half_slope)), f['hypothetical_wide_3to2_vertical_deg'], 'wide vertical FOV')
    close(math.tan(math.radians(p['elevation_deg']))/(2*vertical_half_slope), f['proxy_above_horizon_fraction_60deg_3to2'], 'wide horizon fraction')
    close((math.tan(math.radians(p['elevation_deg']))-math.tan(math.radians(p['fore_max_before_proxy_minus_1km_deg'])))/(2*vertical_half_slope), f['proxy_above_fore_fraction_60deg_3to2'], 'wide foreground fraction')
    profile = data['profiles.json']['proxy_direction']
    before = [i for i, d in enumerate(profile['distance_m']) if d < p['distance_m']-1000]
    i = max(before, key=lambda j: profile['elevation_deg'][j])
    for key, target in [('distance_m', 'fore_distance_m'), ('height_m', 'fore_height_m'), ('elevation_deg', 'fore_max_before_proxy_minus_1km_deg')]:
        close(profile[key][i], p[target], 'highest foreground ' + key)


def verify_optics(g):
    require(g['building_height_m'] == 12 and g['mountain_height_m'] == 2621 and g['retreat_m'] == 320, 'Teaching geometry drift')
    require(len(g['views']) == 2, 'Missing distance comparison')
    for row, distance in zip(g['views'], (30, 350)):
        md = 48000 + distance-30
        require(row['building_distance_m'] == distance and row['mountain_distance_m'] == md, 'Camera retreat did not update both ranges')
        # Independent angular geometry from normalized object edge vectors.
        building = math.degrees(math.acos(distance/math.hypot(distance, 12)))
        mountain = math.degrees(math.acos(md/math.hypot(md, 2621)))
        close(row['building_angle_deg'], building, 'building angular height')
        close(row['mountain_angle_deg'], mountain, 'mountain angular height')
        close(row['angular_ratio'], mountain/building, 'angular ratio')
        close(row['projected_ratio'], math.tan(math.radians(mountain))/math.tan(math.radians(building)), 'projected ratio')
    require(g['fixed_viewpoint'] == dict(view_index=1, focal_lengths_mm=[24, 95], sensor_mm=[36, 24]), 'Fixed viewpoint drift')
    require([(r['focal_mm'], r['sensor_width_mm']) for r in g['overview']] == [(24,36),(27,36),(40,36),(60,36),(95,36),(160,36),(400,24)], 'Mixed equivalent focal lengths/orientation')
    for row in g['overview']:
        focal, sensor = row['focal_mm'], row['sensor_width_mm']
        close(row['horizontal_fov_deg'], math.degrees(math.acos((focal*focal-(sensor/2)**2)/(focal*focal+(sensor/2)**2))), 'overview FOV')


def verify(out):
    out=Path(out).resolve();lock=verify_inputs()
    m=json.loads((out/'manifest.json').read_text())
    require(m['schema_version']==2 and m['generated_by']=='altiora article4','Incomplete research kit')
    require(m['input_lock']==lock and m['caveats']==CAVEATS,'Source lock or caveat drift')
    pins={p['file']:p for p in photos()} if m['with_photos'] else {}
    expected=set(FIGURES)|set(pins)
    names=[a['file'] for a in m['assets']]
    require(set(names)==expected and len(names)==len(expected),'Missing or duplicate asset')
    data_files={'petersburg_data.json','optical_geometry.json','README.md','preview.html'}
    require({r['file'] for r in m['data_files']}==data_files and len(m['data_files'])==4,'Missing data identity')
    require({p.name for p in out.iterdir()}==expected|data_files|{'manifest.json'},'Unexpected or missing kit file')
    for a in m['assets']+m['data_files']:
        p=local_path(out,a['file'])
        require(p.is_file() and digest(p)==a['sha256'] and p.stat().st_size==a['bytes'],'SHA/size mismatch: '+a['file'])
    for a in m['assets']:
        name=a['file']
        require(a.get('author') and a.get('license') and a.get('license_url') and a.get('caveat'),'Missing credit or caveat')
        with Image.open(out/name) as im:
            require(list(im.size)==a['dimensions_px'],'Image dimensions mismatch')
            if name in pins:
                require(a==pins[name],'Photo provenance drift: '+name)
            else:
                license='CC BY 4.0'+('; Copernicus DEM terms apply' if name.startswith('fig02') else '')
                require(a['author']=='Altiora' and a['license']==license and a['license_url']=='https://creativecommons.org/licenses/by/4.0/' and a['type']=='data_figure' and a['caption']==FIGURES[name],'Diagram credit drift')
                require(im.format=='PNG' and tuple(im.size)==SIZES[name],'Diagram dimensions/format mismatch')
                require(all(abs(v-300)<.1 for v in im.info.get('dpi',[])) and len(im.info.get('dpi',[]))==2,'Missing 300 DPI')
                require(im.getpixel((0,0))[:3]==(250,248,243),'Wrong paper background')
        with Image.open(out/name) as im:im.verify()
    data=json.loads((out/'petersburg_data.json').read_text());verify_petersburg(data)
    verify_optics(json.loads((out/'optical_geometry.json').read_text()))
    require(m['data_provenance']['terrain']==data['sources.json']['terrain'],'Terrain attribution drift')
    page=(out/'preview.html').read_text()
    for value in CAVEATS.values():require(value in page,'Missing gallery caveat')
    links=verify_links(out,page,names)
    return dict(status='PASS',errors=0,photographs=len(pins),diagrams=len(FIGURES),local_links=links,petersburg_source_documents=len(data),source_inputs=len(lock['inputs']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('assets', type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.assets), ensure_ascii=False, indent=2))
    except (ValueError, OSError, KeyError, TypeError, StopIteration) as exc:
        parser.exit(1, f'Article 4 verification failed: {exc}\n')


if __name__ == '__main__':
    main()
