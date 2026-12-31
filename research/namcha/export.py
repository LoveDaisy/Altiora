"""Flatten reusable curves and plot explicitly conditional endpoint comparisons."""
import argparse,csv,json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def export(root):
    root=Path(root);allsets={};rows=[]
    for name,folder in [('native',root/'results'),*[(n,root/'scenarios'/n) for n in ['geonames7782','wiki7782','native7782']]]:
        curves=json.loads((folder/'curves.json').read_text());cases=json.loads((folder/'cases.json').read_text())
        allsets[name]=(curves,cases)
        for c in curves:
            r={k:c[k] for k in ['band_start_km','band_end_km','sampled_count','visible_candidates','terrain_only_drop_m','primary_coarse_drop_m','stencil_candidates_tested','stencil_search_exhausted']}
            r['endpoint_scenario']=name
            for key in ['line','stencil','radius_line','radius_stencil']:
                for field in ['drop_m','distance_m','lon','lat','ground_m','bearing_deg']:
                    r[key+'_'+field]='' if c[key] is None else c[key][field]
            rows.append(r)
    with open(root/'curves.csv','w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    fig,axs=plt.subplots(1,2,figsize=(10,4.7))
    colors=['#555555','#c6442f','#267d9b','#7d5494']
    for (name,(curves,cases)),color in zip(allsets.items(),colors):
        axs[0].plot([c['band_end_km']-.5 for c in curves],[c['line']['drop_m'] for c in curves],color=color,label=name,lw=1.2)
        for key,marker in [('max_line','x'),('max_stencil','o')]:
            c=cases[key];axs[1].scatter(c['lon'],c['lat'],color=color,marker=marker,s=50)
            axs[1].annotate(name+' '+key.replace('max_',''),(c['lon'],c['lat']),xytext=(5,5 if key=='max_line' else -10),textcoords='offset points',fontsize=6,color=color)
    axs[0].scatter([33],[6300],color='black',marker='+',s=60,label='Old text ~33km / ~6300m')
    axs[0].set(xlabel='1km band centre (km)',ylabel='Target height minus DSM ground (m)',title='Endpoint hypotheses change the curve');axs[0].legend(fontsize=7);axs[0].grid(alpha=.2)
    axs[1].set(xlabel='Observer longitude (WGS84)',ylabel='Observer latitude (WGS84)',title='Maximum candidates move with the endpoint');axs[1].grid(alpha=.2)
    fig.text(.01,.01,'Derived Copernicus GLO-30. 7782m endpoints are unsupported target hypotheses above unmodified DSM, not corrected terrain. Attribution: README.',fontsize=6)
    fig.tight_layout(rect=[0,.03,1,1]);(root/'figures').mkdir(exist_ok=True);fig.savefig(root/'figures'/'endpoint_scenarios.png',dpi=150);plt.close(fig)
    print('exported',len(rows),'curve rows')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);a=p.parse_args();export(a.root)
