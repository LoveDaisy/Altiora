"""Explicit hypothetical terrain edits; baseline coordinates define all masks."""
from dataclasses import replace
import numpy as np
from scipy.ndimage import maximum_filter
from altiora.metrics import destination
from altiora.viewshed import EARTH_RADIUS_M, geodesic_distance_and_bearing


def local_axes(dem, observer, azimuth_deg):
    """Spherical sea-level tangent projection, matching historical experiment axes."""
    lat=np.deg2rad(dem.lat_north-np.arange(dem.nrows)*dem.dlat)[:,None]
    lon=np.deg2rad(dem.lon_west+np.arange(dem.ncols)*dem.dlon)[None,:]
    p,l=np.deg2rad([observer.lat,observer.lon]); a=np.deg2rad(azimuth_deg)
    east=EARTH_RADIUS_M*np.cos(lat)*np.sin(lon-l)
    north=EARTH_RADIUS_M*(np.cos(p)*np.sin(lat)-np.sin(p)*np.cos(lat)*np.cos(lon-l))
    return north*np.cos(a)+east*np.sin(a), east*np.cos(a)-north*np.sin(a)


def smooth(a,b,x):
    q=np.clip((x-a)/(b-a),0.,1.)
    return q*q*(3-2*q)


def modify_meili(dem,observer,azimuth_deg,kind):
    """Return new grid and edit record; native baseline is never mutated.

    Hidden fill: historic overall fill towards observer ground, calibrated to
    +718 m at the valley centre (about 50%). Hidden dig and visible-slope bump
    use compact 450 m support at 3952.296 / 8000 m respectively.
    Wings: original 700 m centre strip and foreground <=14.5 km untouched;
    bilinear interpolation has no edited support near the entire centre plane.
    """
    if kind=='real': return dem,dict(kind=kind,changed_cells=0)
    t,s=local_axes(dem,observer,azimuth_deg)
    if kind=='hidden_fill':
        # Historical overall half-fill, not the local +718 m bump (which can
        # emerge from its own foreground shadow). All edits stay below eye level.
        ground=dem.sample_bilinear(observer.lat,observer.lon)
        la,lo=destination(observer.lat,observer.lon,azimuth_deg,3952.296141497731)
        valley=dem.sample_bilinear(float(la),float(lo))
        fraction=718./(ground-valley)
        if not 0<fraction<1:raise ValueError('Valley fill reference must be deeper than 718 m')
        # Historic along/side envelope: observer and summit remain untouched.
        distance=geodesic_distance_and_bearing(observer.lat,observer.lon,28.438333333333333,98.6825)[0]
        weight=(smooth(700,1600,t)*(1-smooth(.8*distance-900,.8*distance,t))
                *(1-smooth(6100,7000,abs(s))))
        # Preserve complete bilinear stencils at/above the horizontal eye plane.
        # Moving a low vertex in a mixed high/low cell can otherwise alter the
        # positive-angle boundary, even if every edited vertex stays below eye.
        protected=maximum_filter(dem.elev>=ground,size=3,mode='nearest')
        delta=fraction*np.maximum(ground-dem.elev,0)*weight*(~protected)
        spec=dict(mode='overall fill towards observer ground',fraction=float(fraction),
                  reference_center_raise_m=718.,reference_center_along_m=3952.296141497731,
                  target_ground_m=ground,along_support_m=[700,.8*distance],half_width_m=7000.,
                  preserve_above_ground_bilinear_stencils=True)
    elif kind=='flat_to_eye':
        # Fill the visible gorge all the way up to observer ground height (~flat plateau
        # below the eye-level line) while strictly preserving above-ground mountain walls.
        ground=dem.sample_bilinear(observer.lat,observer.lon)
        distance=geodesic_distance_and_bearing(observer.lat,observer.lon,28.438333333333333,98.6825)[0]
        weight=(smooth(120,450,t)*(1-smooth(.82*distance-900,.82*distance,t))
                *(1-smooth(12000,15000,abs(s))))
        protected=maximum_filter(dem.elev>=ground,size=3,mode='nearest')
        delta=np.maximum(ground-dem.elev,0)*weight*(~protected)
        spec=dict(mode='fill gorge flat to observer ground height',fraction=1.0,
                  target_ground_m=ground,along_support_m=[120,.82*distance],half_width_m=15000.,
                  preserve_above_ground_bilinear_stencils=True)
    elif kind in ('hidden_dig','visible_raise'):
        center=8000. if kind=='visible_raise' else 3952.296141497731
        q=((t-center)/450.)**2+(s/450.)**2
        weight=np.where(q<1,(1+np.cos(np.pi*np.sqrt(np.minimum(q,1))))/2,0.)
        delta=( -718. if kind=='hidden_dig' else 718.)*weight
        spec=dict(center_along_m=center,radius_along_m=450.,radius_side_m=450.,amplitude_m=-718. if kind=='hidden_dig' else 718.)
    elif kind in ('lower_wings','broaden_wings'):
        weight=(smooth(700,1700,abs(s))*(1-smooth(6500,8500,abs(s)))
                *smooth(14500,17000,t)*(1-smooth(21000,24000,t)))
        delta=-1500*weight if kind=='lower_wings' else np.maximum(6400-dem.elev,0)*weight
        spec=dict(protected_center_halfwidth_m=700.,along_support_m=[14500,24000],
                  side_support_m=[700,8500],lowering_m=1500. if kind=='lower_wings' else None,
                  raise_towards_m=6400. if kind=='broaden_wings' else None)
    else: raise ValueError(kind)
    changed=delta!=0
    grid=replace(dem,elev=(dem.elev.astype(float)+delta).astype('f4'))
    return grid,dict(kind=kind,parameters=spec,changed_cells=int(changed.sum()),
        max_raise_m=float(delta.max()),max_lower_m=float(delta.min()),
        changed_terrain_max_m=float(grid.elev[changed].max()) if changed.any() else None,
        protected_center_exact=bool(np.array_equal(grid.elev[abs(s)<=700],dem.elev[abs(s)<=700])) if 'wings' in kind else None)
