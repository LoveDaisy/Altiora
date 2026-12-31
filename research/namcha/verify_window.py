"""Independent closed-window audit: explicit integer-arcsecond source rows/cols.

Does not import followup or its index selection. Requires the SHA-locked cache.
"""
import argparse,gzip,hashlib,json
from pathlib import Path
import numpy as np
import rasterio
from rasterio.windows import Window

HERE=Path(__file__).resolve().parent

def check(cache,results):
    report=json.loads((results/'followup.json').read_text());records={}
    manifest=json.loads((HERE/'results/manifest.json').read_text())
    sources=[next(x for x in manifest['sources'] if 'E095' in x['url']),report['aw3d30'],*report['glo_masks'].values(),
        json.loads((HERE/'results/endpoint_audit.json').read_text())['skadi_source']]
    for src in sources:
        path=cache/src['url'].split('/')[-1]
        assert hashlib.sha256(path.read_bytes()).hexdigest()==src['sha256'],str(path)
    # Bounds as integer arcseconds: E342126..342306 / N106614..106776.
    # GLO/Skadi samples on whole seconds, AW on half seconds (Area centres).
    for label,source,window in [('glo',sources[0],Window(126,1224,181,163)),
        ('aw',report['aw3d30'],Window(126,1224,180,162))]:
        with rasterio.open(cache/source['url'].split('/')[-1]) as s:
            arr=s.read(1,window=window)
            lo,la=s.xy(window.row_off,window.col_off)
            last=s.xy(window.row_off+window.height-1,window.col_off+window.width-1)
            if label=='aw':
                row,col=np.unravel_index(arr.argmax(),arr.shape)
                maximum=report['aw3d30']['local_maximum']
                xy=s.xy(window.row_off+row,window.col_off+col)
                np.testing.assert_allclose([maximum['lon'],maximum['lat']],xy,atol=2e-14,rtol=0)
                assert maximum['height_m']==float(arr[row,col])
        q=report['closed_centre_windows'][label]
        assert list(arr.shape)==q['shape']
        assert [window.row_off,window.row_off+window.height-1]==q['source_rows_inclusive']
        assert [window.col_off,window.col_off+window.width-1]==q['source_cols_inclusive']
        np.testing.assert_allclose(q['first_center'],[lo,la],atol=2e-14,rtol=0)
        np.testing.assert_allclose(q['last_center'],last,atol=2e-14,rtol=0)
        assert hashlib.sha256(arr.tobytes()).hexdigest()==q['pixel_sha256']
        records[label]=dict(shape=list(arr.shape),pixel_sha256=q['pixel_sha256'])
        if label=='glo':a=arr
    sk=np.frombuffer(gzip.open(cache/sources[-1]['url'].split('/')[-1],'rb').read(),dtype='>i2').reshape(3601,3601)
    q=report['closed_centre_windows']['skadi'];arr=sk[1224:1387,126:307]
    assert q['shape']==list(arr.shape)==[163,181]
    assert q['source_rows_inclusive']==[1224,1386] and q['source_cols_inclusive']==[126,306]
    assert hashlib.sha256(arr.tobytes()).hexdigest()==q['pixel_sha256']
    records['skadi']=dict(shape=list(arr.shape),pixel_sha256=q['pixel_sha256'])
    # Direct source windows, not regenerated run counts, validate categorical RLE.
    runs=json.loads((results/'source_mask_runs.json').read_text())
    assert runs['shape']==[163,181]
    for kind in ['FLM','EDM']:
        with rasterio.open(cache/report['glo_masks'][kind]['url'].split('/')[-1]) as s:
            raw=s.read(1,window=Window(126,1224,181,163))
        decoded=np.zeros((163,181),dtype=raw.dtype)
        for r,row in enumerate(runs['rows']):
            end=0
            for start,length,flm,edm in row:
                assert start==end and length>0;end=start+length
                decoded[r,start:end]=flm if kind=='FLM' else edm
            assert end==181
        np.testing.assert_array_equal(raw,decoded)
        counts={str(int(v)):int(n) for v,n in zip(*np.unique(raw,return_counts=True))}
        assert counts==report['glo_mask_window_counts'][kind]
        records[kind]=counts
    for axis,direction in [(0,'south'),(1,'east')]:
        dif=abs(np.diff(a,axis=axis));r,c=np.unravel_index(dif.argmax(),dif.shape)
        rr,cc=r+(axis==0),c+(axis==1)
        q=next(j for j in report['largest_adjacent_glo_jumps'] if j['direction']==direction)
        np.testing.assert_allclose(q['lon'],95+np.array([126+c,126+cc])/3600,atol=2e-14,rtol=0)
        np.testing.assert_allclose(q['lat'],30-np.array([1224+r,1224+rr])/3600,atol=2e-14,rtol=0)
        np.testing.assert_array_equal(q['glo_height_m'],[a[r,c],a[rr,cc]])
    assert report['common_aw_centres_pairwise']['aw_minus_glo']['samples']==162*180
    return dict(independent_window_check_passed=True,windows=records,largest_jumps_checked=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--cache',required=True);p.add_argument('--results',default=str(HERE/'results'));p.add_argument('--out')
    args=p.parse_args();r=check(Path(args.cache),Path(args.results));text=json.dumps(r,indent=2)+'\n'
    if args.out:Path(args.out).write_text(text)
    print(text)
