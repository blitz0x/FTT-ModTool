import unittest,time
import test_starter_templates as fixture
from core import Master,record,z,group,P,fid,World,export,walk,U
from ftt.construction.housing_templates import catalog,copy_layout
from workflow_wizards import open_task

class HousingCopy(unittest.TestCase):
    def setUp(self):
        f=fixture.Templates();f.setUp();self.addCleanup(f.doCleanups);self.a=f.a;self.f=f
        m=self.a.game_master
        def ref(n,b,x,y,h=100,angle=0,flags=0,extra=()):
            return record('REFR',n,[('NAME',fid(b)),('DATA',P('<6f',x,y,h,0,0,angle)),*extra],flags)
        m.path.write_bytes(m.path.read_bytes()+group(0,'CELL',group(2,0,group(3,0,record('CELL',0x400,[('EDID',z('TestCabin')),('FULL',z('Test Cabin')),('DATA',b'\1')]),group(6,0x400,group(9,0x400,ref(0x401,0x101,-400,-300),ref(0x402,0x101,-100,-300,100,1.5),ref(0x403,0x200,-200,-200),ref(0x404,0x102,-400,-100,extra=[('XTEL',fid(0x999))]),ref(0x405,0x108,-350,-120),ref(0x406,0x101,-200,-100,flags=0x800)))))))
        self.a.game_master=Master(m.path);self.a.sync();self.a.update()
    def test_preserve_transforms_and_export(self):
        a=self.a;m=a.game_master;p=copy_layout(m,0x400);self.assertEqual(len(p.objects),4);self.assertEqual(p.objects[1]['x']-p.objects[0]['x'],300);self.assertAlmostEqual(p.objects[1]['angle'],85.9437,places=3);self.assertFalse(any('link' in o or 'ref' in o for o in p.objects));self.assertEqual(catalog(m)[0][0],0x400)
        self.assertTrue(a.locations.create_interior('Cabin copy',p.objects,spawn=p.spawn,ambient=p.ambient));self.assertTrue(a.save());w=World.load(a.project);self.assertEqual(w.interiors[0]['objects'],p.objects);self.assertEqual(w.interiors[0]['spawn'],p.spawn)
        dest=self.f.f.root/'Copy.esp';export(w,m,dest);r=list(walk(dest.read_bytes()));self.assertFalse(any(x.id in range(0x400,0x407) for x in r));self.assertFalse(any('XTEL' in x.fields() for x in r if x.typ=='REFR'));self.assertEqual(sum(x.typ=='REFR' for x in r),5);a.undo_action();self.assertFalse(a.world.interiors);a.redo_action();self.assertEqual(len(a.world.interiors[0]['objects']),4)
    def test_ui_preview_create_and_empty(self):
        a=self.a;d=open_task(a,'interior');self.assertIs(d,open_task(a,'interior'));a.update();d.after_cancel(d.job);d.job=None;d.load(0x400);a.update();self.assertIsNotNone(d.layout,d.status.get());self.assertIsNotNone(d.scene);self.assertTrue(d.scene.winfo_ismapped());d.name.set('My cabin');self.assertTrue(d.submit(),d.status.get() if d.winfo_exists() else '');self.assertEqual(len(a.world.interiors[0]['objects']),4)
        d=open_task(a,'interior');d.blank.set(True);d.toggle_blank();d.name.set('Empty');self.assertTrue(d.submit());self.assertEqual(len(a.world.interiors[1]['objects']),0);d=a.interior_window.open_starter_room();a.update();d.after_cancel(d.job);d.job=None;d.load(0x400);self.assertTrue(d.submit());self.assertEqual(len(a.world.interiors[1]['objects']),4);self.assertIsNone(a.interior_window.open_starter_room())
    def test_cancel(self):
        d=open_task(self.a,'interior');d.destroy();self.assertFalse(self.a.world.interiors)
if __name__=='__main__':unittest.main()
