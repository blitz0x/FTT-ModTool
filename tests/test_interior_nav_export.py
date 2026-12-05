import unittest
from unittest.mock import patch
from core import World, export, walk, U, fid
from interiors import new_cell,cell_id
from ftt.navigation.interior_navigation import generate,pack_draft,signature
from ftt.navigation.interior_nav_export import build,nav_id
from ftt.navigation.nav_finalize import audit_plugin
from test_interior_navigation import floor,obj
from multiworld import add,STRIDE
import test_core

class NativeInteriorTests(unittest.TestCase):
    def setUp(self):
        self.fx=test_core.Tests();self.fx.setUp();self.addCleanup(self.fx.tearDown)
        self.w=World(size=1,relief=0,auto_navigation=False)
    def room(self,w,name='Room',objects=None,mesh=None):
        c=new_cell(w,name);w.interiors.append(c)
        c['objects']=objects or [obj(0,0x101,x=1024,y=1024)]
        c['navigation']=pack_draft(generate(c,lambda _:mesh or floor(),lambda _:'Floors',clearance=0));c['navigation_export']=True
        return c
    def emit(self,w=None):
        p=self.fx.root/'TestInterior.esp';r=export(w or self.w,self.fx.m,p);return p.read_bytes(),r
    def test_stacked_and_blocked(self):
        c=self.room(self.w,objects=[obj(0,0x101,z=-256),obj(1,0x101,z=0)])
        raw=c['navigation'];c['navigation']=dict(raw,states='02'+raw['states'][2:]);blob,r=self.emit();nav=next(x for x in walk(blob) if x.typ=='NAVM');f=nav.fields()
        self.assertEqual(nav.id,nav_id(c));self.assertEqual(nav.path[-2:],((6,fid(cell_id(c))),(9,fid(cell_id(c)))))
        self.assertEqual(U('<6I',f['DATA'])[2],15);self.assertIn('NVGD',f);self.assertNotIn('NVDP',f);self.assertEqual(r['navigation_preflight']['regions'],2)
        self.assertIn(64,[x[-1] for x in __import__('struct').iter_unpack('<6hI',f['NVTR'])]);self.assertEqual({z for _,_,z in __import__('struct').iter_unpack('<3f',f['NVVX'])},{-256,0})
    def test_independent_overlapping_rooms_and_exterior(self):
        self.room(self.w,'A');self.room(self.w,'B');self.w.navigation={'export':True,'spatial_grid':True,'cells':{'0,0':[1]*256}};b,r=self.emit();self.assertEqual(r['navigation_preflight']['regions'],3);self.assertEqual(r['navigation_preflight']['meshes'],3)
    def test_ramp_and_step_gap(self):
        c=self.room(self.w,mesh=floor(rise=64));_,r=build(c);self.assertEqual(r['regions'],1)
        c=self.room(self.w,'Steps',[obj(0,0x101),obj(1,0x101,x=128,z=16)]);_,r=build(c);self.assertEqual(r['regions'],2);self.assertTrue(r['step_seam_warning'])
    def test_stale_missing_and_opt_in(self):
        c=self.room(self.w);c['objects'][0]['x']+=64
        with self.assertRaisesRegex(ValueError,'stale'):self.emit()
        c['navigation_export']=False;b,_=self.emit();self.assertFalse(any(r.typ=='NAVM' for r in walk(b)))
        c['navigation_export']=True;c['navigation']=dict(c['navigation'],source=signature(c),missing=[0x101]);self.assertRaisesRegex(ValueError,'missing source',self.emit)
    def test_multiworld_remap_and_persistence(self):
        self.room(self.w,'First');w=add(self.w,'Second exterior','SecondWorld',size=1);c=self.room(w,'Second');b,r=self.emit(w);self.assertEqual(r['navigation_preflight']['meshes'],2);nav=next(x for x in walk(b) if x.id==nav_id(c)+STRIDE);self.assertEqual(U('<I',nav.fields()['DATA'])[0],cell_id(c)+STRIDE)
        p=self.fx.root/'reopen.json';w.save(p);self.assertTrue(World.load(p).interiors[0]['navigation_export'])
    def test_selective_export_and_archive(self):
        import zipfile
        from core import export_archive
        a=self.room(self.w,'Keep');b=self.room(self.w,'Omit');self.w.export_exclusions=[f'location:0:{b["slot"]}']
        path=self.fx.root/'NavArchive.zip';report=export_archive(self.w,self.fx.m,path)
        with zipfile.ZipFile(path) as z:records=list(walk(z.read(report['plugin'])))
        self.assertEqual([r.id for r in records if r.typ=='NAVM'],[nav_id(a)])
        self.assertEqual([r['cell'] for r in report['interior_navigation']],['Keep'])
        self.w.export_exclusions=['location:0'];blob,report=self.emit();self.assertFalse(any(r.typ=='WRLD' for r in walk(blob)));self.assertEqual(report['navigation_preflight']['meshes'],2)
    def test_ui_toggle_and_undo(self):
        from app import App
        from ftt.navigation.interior_navigation_ui import InteriorNavigationEditor
        c=self.room(self.w);c.pop('navigation_export')
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):app=App(self.fx.root/'settings.json')
        self.addCleanup(app.destroy);app.world=self.w;app.game_master=self.fx.m;app.sync();win=InteriorNavigationEditor(app,c['slot']);app.update()
        win.native_export.set(True)
        with patch('ftt.navigation.interior_navigation_ui.messagebox.askyesno',return_value=True):win.toggle_native_export()
        self.assertTrue(win.cell()['navigation_export']);win.native_preflight()
        import time
        deadline=time.monotonic()+5
        while win.job and time.monotonic()<deadline:app.update();time.sleep(.01)
        self.assertIsNone(win.job);self.assertIn('8 triangles',win.status.get());win.history(False);self.assertFalse(win.cell().get('navigation_export',False));win.close()
