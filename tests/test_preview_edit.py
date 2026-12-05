import unittest
from types import SimpleNamespace as E
import test_game_preview
from interiors import new_cell
from preview_edit import surface_point
from game_preview import GameCamera
from meshes import Mesh
from test_original_scenery import place

class PreviewEdit(unittest.TestCase):
    setUp=test_game_preview.PreviewGUI.setUp
    def start(self,inside=False):
        a=self.a
        if inside:
            c=new_cell(a.world,'Copied room');a.world.interiors.append(c);rows=c['objects'];x=y=4096
        else:rows=a.world.objects;x=y=2048
        rows.append(dict(slot=0,base=0x101,x=x,y=y,offset=20,angle=15,scale=1))
        d=a.open_interiors() if inside else None
        a.update();p=d.open_game_preview() if d else a.open_game_preview();a.update();p.show_tools.set(True);p.toggle_tools();p.selected=0;p.update_selection();return p
    def test_delete_duplicate_undo_redo_in_both_locations(self):
        for inside in (False,True):
            p=self.start(inside);self.assertEqual(str(p.copy_button.cget('state')),'normal')
            p.key_down(E(keysym='d',state=4));self.assertEqual(len(p.objects()),2);self.assertEqual(p.selected,1);self.assertEqual(p.objects()[1]['x']-p.objects()[0]['x'],128)
            p.key_down(E(keysym='Delete',state=0));self.assertEqual(len(p.objects()),1)
            p.history(None,False);self.assertEqual(len(p.objects()),2);p.history(None,False);self.assertEqual(len(p.objects()),1)
            p.history(None,True);self.assertEqual(len(p.objects()),2);p.history(None,True);self.assertEqual(len(p.objects()),1);p.close()
        self.assertFalse(self.errors)
    def test_place_surface_depth_and_cancel(self):
        p=self.start(True);p.camera=GameCamera(x=4096,y=4096,z=120,yaw=0,pitch=0,width=160,height=120,exaggeration=1)
        p.scene=[(Mesh([(-100,100,-100),(100,100,-100),(0,100,100)],[(0,1,2)]),(4096,4096,120,0,1),0)];p.ground=None
        point=p.surface_at(79,59);self.assertIsNotNone(point);self.assertAlmostEqual(point[1],4196,delta=.1)
        p.begin_asset_placement(0x101);self.assertTrue(p.edit_object('place',point));self.assertEqual(len(p.objects()),2);self.assertAlmostEqual(p.objects()[1]['y'],4196,delta=.1)
        p.begin_asset_placement(0x101);self.assertFalse(p.edit_object('place',None));self.assertEqual(len(p.objects()),2);p.escape();self.assertIsNone(p.place_base);self.assertTrue(p.winfo_exists());p.close();self.assertFalse(self.errors)
    def test_original_project_owned_only(self):
        a=self.a;w=a.world;w.route=dict(cell=0x103,door=0x102,x=-100,y=200,z=10,angle=0,landing=dict(x=-100,y=40,z=18,angle=0));w.arrival=dict(x=2048,y=2248,angle=0);k=place(w,a.game_master,0x103,x=-100)
        p=a.open_game_preview();a.update();p.show_tools.set(True);p.toggle_tools();p.camera.x=2048;p.camera.y=2088;p.camera.z=w.height(2048,2248)+112;p.camera.yaw=0;self.assertTrue(p.use_door());p.selected=next(o['slot'] for o in p.objects() if o['ref']==-int(k));p.update_selection()
        self.assertTrue(p.edit_object('duplicate'));self.assertEqual(len(w.original_areas['259']['objects']),2);self.assertTrue(p.edit_object('delete'));self.assertEqual(len(w.original_areas['259']['objects']),1);p.history(None,False);self.assertEqual(len(w.original_areas['259']['objects']),2)
        old=next((o for o in p.objects() if o['ref']>0),None)
        if old:p.selected=old['slot'];self.assertFalse(p.edit_object('delete'))
        p.close();self.assertFalse(self.errors)
    def test_linked_door_delete_and_export(self):
        from test_door_network import door
        from ftt.travel.door_network import connect
        from core import export,walk
        p=self.start();a=self.a;w=a.world;w.objects.append(door(1));c=new_cell(w,'Door room');c['objects']=[door(0,4000,4000)];w.interiors.append(c);connect(w,a.game_master,(-1,1),(c['slot'],0));p.selected=1
        self.assertTrue(p.edit_object('duplicate'));self.assertEqual(len(w.door_links),1);p.selected=1;self.assertTrue(p.edit_object('delete'));self.assertFalse(w.door_links)
        out=self.f.root/'preview-edit.esm';export(w,a.game_master,out);self.assertFalse(any(r.typ=='REFR' and 'XTEL' in r.fields() for r in walk(out.read_bytes())))
        p.history(None,False);self.assertEqual(len(a.world.door_links),1);p.close();self.assertFalse(self.errors)
    def test_remote_world_edit_scope(self):
        from multiworld import add,switch,worlds
        a=self.a;p=self.start();w=add(a.world,'Second','Second',size=1,relief=0);w.objects=[dict(slot=0,base=0x101,x=500,y=500,offset=0,angle=0,scale=1)];a.world=switch(w,0);a.sync();a.update();p.remote_world=worlds(a.world)[1];p.selected=0
        self.assertTrue(p.edit_object('duplicate'));self.assertEqual(len(worlds(a.world)[1].objects),2);self.assertEqual(len(a.world.objects),1);self.assertTrue(p.edit_object('delete'));self.assertEqual(len(worlds(a.world)[1].objects),1);p.history(None,False);self.assertEqual(len(worlds(a.world)[1].objects),2);p.close();self.assertFalse(self.errors)
    def test_browser_select_and_cancel(self):
        p=self.start();p.choose_asset();d=p.asset_chooser;self.a.update();d.category.set('Search all');d.query.set('101');self.a.update();self.assertTrue(d.rows);d.list.selection_set(0);d.select();d.accept();self.a.update();self.assertIsNotNone(p.place_base);p.escape();self.assertIsNone(p.place_base);p.close();self.assertFalse(self.errors)

class Projection(unittest.TestCase):
    def test_inverse(self):
        for yaw,pitch in [(0,0),(35,20),(220,-35)]:
            c=GameCamera(x=100,y=-70,z=42,yaw=yaw,pitch=pitch,width=800,height=600,exaggeration=1);d=500;depth=c.far/(c.far-c.near)*(1-c.near/d)
            p=surface_point(c,301,200,depth);x,y,z=c.project(*p);self.assertAlmostEqual(x,301.5);self.assertAlmostEqual(y,200.5);self.assertAlmostEqual(z,d)
        self.assertIsNone(surface_point(c,0,0,1))
