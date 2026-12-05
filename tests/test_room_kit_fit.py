import unittest
from types import SimpleNamespace as NS
from ftt.construction.room_kit_snap import fit_piece,fit_assembly,FLOOR,WALL,CEILING
from ftt.construction.assembly_preview import preview_rows
from meshes import Mesh
from unittest.mock import patch

def piece(base,x,y,z,slot=None,**kw):
    o=dict(base=base,x=x,y=y,offset=z,angle=0,scale=1,**kw)
    if slot is not None:o['slot']=slot
    return o

class KitFit(unittest.TestCase):
    def setUp(self):
        self.b={1:((-64,64),(-64,64),(-8,0)),2:((-64,64),(-8,8),(4,132)),3:((-64,64),(-64,64),(0,8)),4:((-64,64),(-64,64),(-16,-8))}
        self.c={1:FLOOR,2:WALL,3:CEILING,4:FLOOR}
        self.floor=piece(1,1024,1024,0,0)
    def fit(self,o,neighbors=None):return fit_piece(o,[self.floor] if neighbors is None else neighbors,self.b.get,self.c.get)
    def test_floor_seam_and_height(self):
        raw=piece(4,1148,1028,3)
        fitted,target=self.fit(raw)
        self.assertEqual((fitted['x'],fitted['y'],fitted['offset'],target),(1152,1024,8,0));self.assertEqual(raw['offset'],3)
    def test_wall_floor_and_ceiling(self):
        wall,target=self.fit(piece(2,1024,1080,3));self.assertEqual((wall['y'],wall['offset'],target),(1088,-4,0))
        wall['slot']=1
        ceil,target=self.fit(piece(3,1024,1050,135),[wall]);self.assertEqual((ceil['offset'],target),(128,1))
    def test_no_far_or_tilted_fit(self):
        for o in (piece(1,1150,1024,128),piece(1,1150,1024,0,angle_x=15),piece(8,1150,1024,0),piece(1,1150,1024,0,slot=0)):
            self.assertEqual(self.fit(o),(o,None))
    def test_rigid_assembly(self):
        anchor=piece(2,1200,1000,12);floor=piece(4,1148,1028,3)
        out,target=fit_assembly(anchor,[floor,piece(2,1200,1000,12)],[self.floor],self.b.get,self.c.get)
        self.assertEqual((out['x'],out['y'],out['offset'],target),(1204,996,17,0));self.assertEqual(anchor['x'],1200)
        self.assertEqual(fit_assembly(anchor,[floor,piece(1,1148,1028,256)],[self.floor],self.b.get,self.c.get),(anchor,None))
    def test_preview_uses_all_transformed_items(self):
        mesh=Mesh([(0,0,0),(1,0,0),(0,1,0)],[(0,1,2)])
        editor=NS(reference_group=[1,2],app=NS(scene_mesh_for=lambda b:mesh))
        items=[piece(1,3,4,5),piece(2,6,7,8)]
        with patch('ftt.construction.assembly_preview.group_objects',return_value=items) as build:
            rows,error=preview_rows(editor,items[0]);build.assert_called_once_with(editor,items[0],'interior')
        self.assertEqual(rows,[(o,mesh) for o in items]);self.assertIsNone(error)
        with patch('ftt.construction.assembly_preview.group_objects',side_effect=ValueError('outside')):
            self.assertEqual(preview_rows(editor,items[0]),([], 'outside'))

class KitUI(unittest.TestCase):
    def test_default_fit_alt_and_undo(self):
        from app import App
        from core import World,Entry
        from interiors import new_cell
        from preferences import read_settings
        import test_core
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        a=App(f.root/'settings.json');self.addCleanup(a.destroy)
        f.m.entries[0x101]=Entry(0x101,'STAT','KitFloor','');f.m.entries[0x102]=Entry(0x102,'STAT','KitWall','')
        a.game_master=f.m;a.world=World(size=1);c=new_cell(a.world,'Room');a.world.interiors.append(c);a.sync();d=a.open_interiors();a.update()
        a.mesh_cache[0x101]=(Mesh([(-64,-64,-8),(64,64,0),(64,-64,0)],[(0,1,2)]),'')
        a.mesh_cache[0x102]=(Mesh([(-64,-8,4),(64,8,132),(64,-8,4)],[(0,1,2)]),'')
        c['objects'].append(piece(0x101,4096,4096,0,0));d.refresh();d.asset=f.m.entries[0x102];d.place_selected();d.plane.set('3');d.grid_snap.set(False)
        self.assertTrue(d.kit_fit.get())
        with patch.object(d,'plane_pick',return_value=(4096,4152)):
            o,target=d.placement_candidate(100,100);self.assertEqual((o['y'],o['offset'],target),(4160,-4,0))
            o,target=d.placement_candidate(100,100,True);self.assertEqual((o['y'],o['offset'],target),(4152,3,None))
            d.click(NS(x=100,y=100,state=0));self.assertEqual((d.obj()['y'],d.obj()['offset']),(4160,-4))
        d.history(False);self.assertEqual(len(d.cell()['objects']),1)
        d.kit_fit.set(False);self.assertFalse(read_settings(a.preferences_path)['interior_kit_fit'])
