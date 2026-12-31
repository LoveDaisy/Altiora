"""Offline acceptance of the delivered kit, including independently checked tampering."""
import json,shutil,tempfile,unittest
from pathlib import Path
from altiora.article3_check import verify_data,verify_abyss
from altiora.research import verify_article3, verify_manifests

OUT=Path(__file__).resolve().parents[2]/'articles/03-looking-up-from-human-settlements/assets'

class Article3IntegrityTests(unittest.TestCase):
    def test_delivered_offline_kit(self):
        result=verify_article3()
        self.assertEqual(result,dict(regions=10,broad_settlements=11853,precision_settlements=89,abyss_observers=105))

    def test_resigned_population_metadata_is_not_evidence(self):
        b,p,c=[json.loads((OUT/n).read_text()) for n in ('settlement_scan_regions.json','pareto_frontier_glo30.json','discovery_candidates.json')]
        b['regions'][0]['catalog_population']+=1
        with self.assertRaisesRegex(ValueError,'aggregates inconsistent'):verify_data(b,p,c)

    def test_abyss_arithmetic_and_sector_identity_cannot_be_resigned(self):
        import copy
        b,p,a=[json.loads((OUT/n).read_text()) for n in ('settlement_scan_regions.json','pareto_frontier_glo30.json','abyss_wall_glo30.json')]
        for key in ['same_sector_valley_drop_m','same_sector_downward_area_deg2','same_sector_max_plunge_deg','same_sector_mean_plunge_deg']:
            changed=copy.deepcopy(a);changed['settlements'][0][key]+=1
            with self.assertRaisesRegex(ValueError,'Abyss arithmetic'):verify_abyss(changed,b,p)
        changed=copy.deepcopy(a);changed['settlements'][0]['sector']['azimuth_deg']+=180
        with self.assertRaisesRegex(ValueError,'direction drift'):verify_abyss(changed,b,p)
        changed=copy.deepcopy(a);changed['settlements'].pop()
        with self.assertRaisesRegex(ValueError,'Missing or duplicate'):verify_abyss(changed,b,p)

    def test_output_identity_failure_precedes_acceptance(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp);shutil.copytree(OUT,target,dirs_exist_ok=True)
            (target/'abyss_wall_glo30.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'Evidence identity'):
                verify_manifests([target])

if __name__=='__main__':unittest.main()
