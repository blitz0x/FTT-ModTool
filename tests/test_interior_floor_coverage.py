"""Regression for combined room kits with recessed geometry and raised floors."""
import unittest
from types import SimpleNamespace
from copy import deepcopy
from meshes import Mesh
from ftt.navigation.interior_navigation import generate,height,generation_message,navigation_category,unpack_draft
from ftt.navigation.auto_interior_nav import seed
from ftt.navigation.interior_nav_export import build
from interiors import new_cell
from core import World


def model(*quads):
    verts=[];faces=[];parts=[]
    for x,y,w,h,z,material in quads:
        i=len(verts);first=len(faces)
        verts.extend([(x,y,z),(x+w,y,z),(x+w,y+h,z),(x,y+h,z)])
        faces.extend([(i,i+1,i+2),(i,i+2,i+3)])
        if material:parts.append((first,2,material))
    return Mesh(verts,faces,parts=parts)


def obj(slot=0,base=1,x=1024,y=1024,z=0):
    return dict(slot=slot,base=base,x=x,y=y,offset=z,scale=1.,angle=0.)


def covered(d,x,y,z):
    return any(f[3] and (h:=height(f[:3],x,y)) is not None and abs(h-z)<1e-4 for f in d['faces'])


class FloorCoverage(unittest.TestCase):
    def setUp(self):
        self.kit=model((0,0,128,128,-96,None),(128,0,384,256,0,None),
                       (0,0,128,128,96,None),(128,0,384,256,192,None))
        self.cell=dict(objects=[obj()],spawn=[1280,1152,8,0])
    def test_recessed_small_room_and_main_floor(self):
        report={};d=generate(self.cell,lambda _:self.kit,lambda _:'Rooms & building kits',step=32,clearance=0,kit_floors=True,report=report)
        self.assertTrue(covered(d,1088,1088,-96))
        for x in (1200,1350,1490):
            for y in (1060,1150,1240):self.assertTrue(covered(d,x,y,0))
        self.assertFalse(any(p[2] in (96,192) for f in d['faces'] for p in f[:3]))
        self.assertTrue(report['arrival_covered']);self.assertGreater(report['raised_faces'],0)
    def test_local_overhead_recovers_other_level_without_spawn_hint(self):
        # A separate lower roof must not be promoted just because a taller
        # roof exists elsewhere in the same NIF.
        mesh=model((0,0,128,128,-192,None),(128,0,256,256,0,None),(128,0,256,256,192,None),
                   (384,0,128,128,32,None))
        d=generate(dict(objects=[obj()]),lambda _:mesh,lambda _:'Walls',step=32,clearance=0,kit_floors=True)
        self.assertTrue(covered(d,1280,1152,0));self.assertFalse(covered(d,1472,1088,32))
    def test_open_top_arrival_hint(self):
        mesh=model((0,0,128,128,-96,None),(128,0,384,256,0,None),(550,0,32,32,192,None))
        d=generate(self.cell,lambda _:mesh,lambda _:'Rooms & building kits',step=32,clearance=0,kit_floors=True)
        self.assertTrue(covered(d,1280,1152,0));self.assertFalse(covered(d,1590,1040,192))
    def test_floor_material_on_opaque_static_but_not_furniture_or_roof(self):
        mesh=model((0,0,256,256,0,'textures/architecture/motel/carpet01.dds'))
        e=SimpleNamespace(typ='STAT',edid='generic01',name='',model='meshes/misc/generic01.nif')
        cat=navigation_category(e);self.assertEqual(cat,'Unclassified statics')
        d=generate(self.cell,lambda _:mesh,lambda _:cat,step=32,clearance=0,kit_floors=True)
        self.assertTrue(covered(d,1152,1152,0))
        for cat in ('Furniture','Containers','Clutter & props','Ceilings & roofs'):
            self.assertFalse(generate(self.cell,lambda _:mesh,lambda _:cat,kit_floors=True)['faces'])
        roof=model((0,0,256,256,0,'textures/architecture/motel/roof_floor_atlas.dds'))
        self.assertFalse(generate(self.cell,lambda _:roof,lambda _:'Unclassified statics',kit_floors=True)['faces'])
    def test_obstacle_and_hole_retained(self):
        furniture=model((200,64,64,64,64,None))
        d=generate(dict(self.cell,objects=[obj(),obj(1,2)]),{1:self.kit,2:furniture}.get,lambda b:'Rooms & building kits' if b==1 else 'Furniture',step=32,clearance=0,kit_floors=True)
        self.assertFalse(covered(d,1250,1120,0));self.assertTrue(covered(d,1410,1120,0))
        self.assertFalse(covered(d,1050,1210,0))
    def test_seed_native_output_and_existing_draft_preserved(self):
        master=SimpleNamespace(entries={1:SimpleNamespace(typ='STAT',edid='MotelRoom',name='',model='room.nif')})
        w=World(size=1);c=new_cell(w,'Room');c.update(self.cell);w.interiors.append(c)
        note=seed(c,master,w,load=lambda _:self.kit);self.assertIn('enabled for publishing',note)
        self.assertTrue(covered(unpack_draft(c['navigation']),1280,1152,0));build(c,12)
        before=deepcopy(c);seed(c,master,w,load=lambda _:self.fail('Must preserve draft'));self.assertEqual(c,before)
    def test_uncovered_arrival_diagnostic(self):
        report={};generate(dict(self.cell,spawn=[2000,2000,8,0]),lambda _:self.kit,lambda _:'Rooms & building kits',step=32,kit_floors=True,report=report)
        self.assertFalse(report['arrival_covered']);self.assertIn('Arrival marker is not on a walkable triangle',generation_message(report))
