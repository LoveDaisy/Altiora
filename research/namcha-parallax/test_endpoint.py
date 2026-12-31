"""Standard-library regression: independently reconstruct the review's 3mm witness."""
import json,math,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent

def witness():
    f=json.loads((HERE/'endpoint-regression.json').read_text());s=f['station'];t=f['target'];z=f['support'];R=6371008.8
    D=t['distance_m'];d=D-.003;p=math.radians(s['lat']);l=math.radians(s['lon']);b=math.radians(t['azimuth_deg']);q=d/R
    lat=math.asin(math.sin(p)*math.cos(q)+math.cos(p)*math.sin(q)*math.cos(b))
    lon=l+math.atan2(math.sin(b)*math.sin(q)*math.cos(p),math.cos(q)-math.sin(p)*math.sin(lat))
    c=(math.degrees(lon)-95)*3600-z['FLM']['cols'][0];r=(30-math.degrees(lat))*3600-z['FLM']['rows'][0];v=z['DEM']['values']
    h=(1-r)*((1-c)*v[0][0]+c*v[0][1])+r*((1-c)*v[1][0]+c*v[1][1])
    alpha=math.atan2((R+t['height_m'])*math.cos(D/R)-(R+s['eye_absolute_m']),(R+t['height_m'])*math.sin(D/R))
    ray=(R+s['eye_absolute_m'])*math.cos(alpha)/math.cos(alpha+d/R)-R
    return dict(offset_before_target_m=.003,u=c,v=r,surface_m=h,radial_ray_m=ray,clearance_m=ray-h)

class Regression(unittest.TestCase):
    def test_retained_cell_witness(self):
        w=witness();self.assertTrue(0<w['u']<1 and 0<w['v']<1);self.assertLess(w['clearance_m'],-1e-5)
    def test_old_sample_is_rejected(self):
        i=json.loads((HERE/'evidence/independent.json').read_text());q=next(c for c in i['common_targets'] if c['station']=='max_stencil' and c['target']=='far_B10')
        self.assertFalse(q['sphere']['visible'],'old terminal blind spot reproduced')
        self.assertLess(q['sphere']['terminal_min_clearance_m'],-1e-5)
        self.assertTrue(q['endpoint_sensitive'])

if __name__=='__main__':
    print(json.dumps(witness(),indent=2));unittest.main()
