import unittest, json, zipfile
import test_clone_outfit_playtest as fixtures
from outfit_diagnostics import collect,write_bundle
from outfit_playtest import runtime_commands

class DiagnosticsTests(unittest.TestCase):
    def test_compare_actual_three_outfits(self):
        f=fixtures.CloneOutfitTests();f.setUp();self.addCleanup(f.doCleanups)
        report,files=collect(f.w,f.conn,f.identity,f.c)
        self.assertEqual(report['individual']['sliders'],{'Waist':-55,'Hips':35})
        self.assertEqual(report['template']['sliders'],{'Waist':-95,'Hips':95})
        self.assertEqual(report['shared']['sliders'],{'Waist':-160,'Hips':180})
        item=report['outfits'][0]
        self.assertEqual(item['source_armor']['local_id'],'000205')
        for label in ('source_asset','template_outfit','shared_outfit'):
            self.assertGreater(item['comparisons'][label]['changed_vertices'],0)
        target=f.f.f.root/'diag.zip';write_bundle(target,report,files)
        with zipfile.ZipFile(target) as z:
            self.assertIsNone(z.testzip());self.assertEqual(json.loads(z.read('report.json')),report)
            self.assertIn(item['path'],z.namelist());self.assertIn(f.plugin,z.namelist())
    def test_modes_separate_mutations(self):
        inspect=runtime_commands(0xf00001,'01',0x800)
        self.assertEqual(inspect,'prid 01000800\nshowinventory\ngetitemcount 01F00001\ngetequipped 01F00001')
        self.assertIn('additem 01F00001 1',runtime_commands(0xf00001,'01',mode='add'))
        self.assertIn('equipitem 01F00001',runtime_commands(0xf00001,'01',mode='equip'))
        self.assertIn('resetinventory',runtime_commands(0xf00001,'01',mode='reset'))
        self.assertNotIn('resetinventory',inspect)
        with self.assertRaises(ValueError):runtime_commands(0xf00001,'XX')
