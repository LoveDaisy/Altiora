"""Publication kit for 看不见的深谷不算数——从仰角到可见山墙."""
from __future__ import annotations
import json
from pathlib import Path
from altiora.article2_compute import benchmark,meili_mechanism,json_write


def run_article2(out_dir: Path,mode='enhanced',threads=4,only=None):
    from altiora.cli import _cap_cpu_threads
    _cap_cpu_threads(threads)
    if mode not in ('enhanced','faithful'):raise ValueError('Invalid rendering mode')
    out_dir=Path(out_dir);out_dir.mkdir(parents=True,exist_ok=True)
    if only not in ('charts','terrain'):
        metrics=benchmark(out_dir)
        meili_mechanism(out_dir,metrics['viewpoints'][0])
    if only=='metrics':return metrics
    # Diagnostic partial builds explicitly require a prior metrics export in this output.
    metrics=json.loads((out_dir/'metrics_world_viewpoints.json').read_text())
    mechanism=json.loads((out_dir/'mechanism_evidence.json').read_text())
    from altiora.article2_figures import charts
    from altiora.article2_plates import plates
    if only!='terrain': charts(out_dir,metrics,mechanism)
    if only!='charts': plates(out_dir,metrics,mode,threads)
    from altiora.article2_kit import finalize
    return finalize(out_dir,mode,threads,partial=only is not None)
