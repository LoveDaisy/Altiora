"""Reproducible Article 3 pipeline. Heavy stages belong on a compute host."""
from pathlib import Path
import json,shutil
from altiora.cli import _cap_cpu_threads
from altiora.settlements import broad_scan,precision_scan


def run_article3(out_dir,threads=4,mode='enhanced',only=None,count=90):
    _cap_cpu_threads(threads);out=Path(out_dir);out.mkdir(parents=True,exist_ok=True)
    if only in (None,'broad'):broad_scan(out)
    if only in (None,'precision'):
        rows=json.loads((out/'settlement_scan_regions.json').read_text())['settlements'];precision_scan(out,rows,count)
    if only in (None,'abyss'):
        from altiora.article3_abyss import scan
        scan(out)
    if only in (None,'charts','terrain','finalize') and not (out/'discovery_candidates.json').exists():
        shutil.copyfile(Path(__file__).parent/'data/article3_discoveries.json',out/'discovery_candidates.json')
    if only in (None,'charts'):
        from altiora.article3_figures import figures
        figures(out)
    if only in (None,'terrain'):
        from altiora.article3_plates import plates
        plates(out,mode,threads)
    if only in (None,'finalize'):
        from altiora.article3_kit import finalize
        finalize(out,mode)
