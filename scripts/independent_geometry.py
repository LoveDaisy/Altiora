"""Independent WGS84 ellipsoid ECEF/ENU check; stdlib only, no application imports.
Heights are DEM geoid heights, treated as ellipsoid heights in both endpoints
(no EGM2008 grid available). This comparison is approximate and explicit.
"""
import json, math, struct
from pathlib import Path
m=json.loads((Path(__file__).resolve().parents[1]/'public/data/meili.json').read_text())
o=m['observer']; p=m['summit']
raw=(Path(__file__).resolve().parents[1]/'public/data/meili.u16').read_bytes()
c=(o['lon']-m['lon0'])/m['dLon'];r=(o['lat']-m['lat0'])/m['dLat']
x,y=math.floor(c),math.floor(r);u,v=c-x,r-y
at=lambda row,col:struct.unpack_from('<H',raw,2*(row*m['width']+col))[0]
a,b,cc,d=at(y,x),at(y,x+1),at(y+1,x),at(y+1,x+1)
ground=a+(b-a)*u+(cc-a)*v if u+v<=1 else d+(cc-d)*(1-u)+(b-d)*(1-v)
h0=ground+o['eye']
def ecef(lat,lon,h):
    lat,lon=map(math.radians,[lat,lon]);a=6378137.;e2=6.6943799901413165e-3
    n=a/math.sqrt(1-e2*math.sin(lat)**2)
    return ((n+h)*math.cos(lat)*math.cos(lon),(n+h)*math.cos(lat)*math.sin(lon),(n*(1-e2)+h)*math.sin(lat))
a=ecef(o['lat'],o['lon'],h0);b=ecef(p['lat'],p['lon'],p['height']);d=[v-u for u,v in zip(a,b)]
lat,lon=map(math.radians,[o['lat'],o['lon']])
east=-math.sin(lon)*d[0]+math.cos(lon)*d[1]
north=-math.sin(lat)*math.cos(lon)*d[0]-math.sin(lat)*math.sin(lon)*d[1]+math.cos(lat)*d[2]
up=math.cos(lat)*math.cos(lon)*d[0]+math.cos(lat)*math.sin(lon)*d[1]+math.sin(lat)*d[2]
horiz=math.hypot(east,north)
el=math.degrees(math.atan2(up,horiz));az=math.degrees(math.atan2(east,north))%360
pitch=2.;fov=38.;aspect=1368/460
# Pinhole projection derived from camera basis, no THREE code.
# Spherical great-circle initial bearing independently sets the camera heading.
la1,la2=map(math.radians,[o['lat'],p['lat']]);dl=math.radians(p['lon']-o['lon'])
heading=math.atan2(math.sin(dl)*math.cos(la2), math.cos(la1)*math.sin(la2)-math.sin(la1)*math.cos(la2)*math.cos(dl))
along=east*math.sin(heading)+north*math.cos(heading)
right=east*math.cos(heading)-north*math.sin(heading)
fwd=math.cos(math.radians(pitch))*along+math.sin(math.radians(pitch))*up
v=-math.sin(math.radians(pitch))*along+math.cos(math.radians(pitch))*up
x_ndc=right/fwd/math.tan(math.radians(fov/2))/aspect
y_ndc=v/fwd/math.tan(math.radians(fov/2))
print(json.dumps({'method':'independent WGS84 ECEF + ENU + pinhole, geoid treated as ellipsoid',
 'horizontal_m':horiz,'azimuth_deg':az,'elevation_deg':el,'projected_y_ndc':y_ndc,'projected_x_ndc':x_ndc,
 'viewport_css':[1368,460], 'height_caveat':'No geoid-to-ellipsoid correction; compare at 0.03 degree tolerance'},indent=2))
