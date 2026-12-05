"""Capacity, stable identities and expanded-world exporter regression tests."""
import unittest
import test_core
from core import World, export, walk, U, fid
from interiors import new_cell, object_id, exterior_id, cell_id, marker_id
from multiworld import add, switch, STRIDE, connect
from ftt.navigation.interior_nav_export import nav_id as interior_nav_id
from ftt.travel.door_network import ref_id, connect as connect_local
from world_capacity import *
from world_gates import linked_exterior_object


def obj(slot,base=0x101,x=2048,y=2048):
    return dict(slot=slot,base=base,x=x,y=y,offset=0,scale=1,angle=0)


class WorldCapacity(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests(); self.f.setUp(); self.addCleanup(self.f.tearDown)

    def test_all_capacity_ids_are_unique_and_reserved(self):
        ids=set()
        def add_id(i):
            self.assertNotIn(i,ids); ids.add(i)
        for x in range(MAX_WORLD_SIZE):
            for y in range(MAX_WORLD_SIZE):
                cid=terrain_cell_id(x,y); add_id(cid); add_id(cid+1); add_id(terrain_nav_id(x,y))
        for s in range(MAX_EXTERIOR_OBJECTS):add_id(exterior_reference_id(s))
        for c in range(MAX_INTERIORS):
            cell={'slot':c}; add_id(cell_id(cell)); add_id(marker_id(cell)); add_id(interior_nav_id(cell))
            for s in range(MAX_INTERIOR_OBJECTS):
                add_id(interior_reference_id(c,s)); add_id(interior_reference_id(c,s,True))
        self.assertLess(max(ids)&0xffffff,VIRTUAL_END)
        legacy=[n for n in ids if (n&0xffffff)<VIRTUAL_EXTERIOR_BASE]
        self.assertLess(max(legacy)&0xffffff,STRIDE)
        self.assertLess((max(legacy)&0xffffff)+(MAX_WORLDS-1)*STRIDE,PROJECT_RECORD_BASE)
        self.assertEqual(terrain_cell_id(15,15),0x010011fe)
        self.assertEqual(terrain_nav_id(15,15),0x010300ff)
        self.assertEqual(exterior_reference_id(4095),0x01003fff)
        self.assertEqual(interior_reference_id(31,1023),0x01017fff)
        self.assertEqual(interior_reference_id(31,1023,True),0x01027fff)
        self.assertGreaterEqual(GENERATED_DOOR_BASE,MAX_EXTERIOR_OBJECTS)
        self.assertLess(generated_door_slot(MAX_INTERIORS-1,MAX_INTERIOR_OBJECTS-1),GATE_RENDER_BASE)

    def test_expand_and_export_preserves_world_and_handles_new_cells(self):
        w=World(size=16,relief=0);w.objects=[obj(0),obj(4096),obj(LEGACY_EXTERIOR_OBJECTS-1)]
        w.heights[20][20]+=1; old=[r[:] for r in w.heights]
        expanded=expand_terrain(w,17)
        self.assertEqual([r[:w.n] for r in expanded.heights[:w.n]],old)
        self.assertIs(expanded.objects,w.objects); self.assertEqual(w.size,16)
        self.assertEqual(expanded.heights[-1][-1],old[-1][-1])
        expanded.navigation={'export':True,'cells':{'15,0':[1]*256,'16,0':[1]*256}}
        expanded.arrival={'x':16*4096+2048,'y':2048,'offset':0,'angle':0}
        p=self.f.root/'expanded.esm';export(expanded,self.f.m,p);rs={r.id:r for r in walk(p.read_bytes())}
        self.assertEqual(sum(r.typ=='LAND' for r in rs.values()),289)
        self.assertEqual(rs[terrain_cell_id(16,0)].fields()['XCLC'][:8],bytes([16,0,0,0,0,0,0,0]))
        self.assertEqual(U('<I',rs[terrain_nav_id(15,0)].fields()['NVEX'],4)[0],terrain_nav_id(16,0))
        self.assertIn(exterior_reference_id(LEGACY_EXTERIOR_OBJECTS-1),rs)
        self.assertGreater(U('<I',rs[0].fields()['HEDR'],8)[0],exterior_reference_id(LEGACY_EXTERIOR_OBJECTS-1)&0xffffff)
        q=self.f.root/'expanded.ftt';expanded.save(q);restored=World.load(q);restored.validate();self.assertEqual(restored.heights,expanded.heights)

    def test_dense_objects_and_extended_interiors(self):
        w=World(size=1,relief=0);w.objects=[obj(i) for i in range(4100)]
        for i in range(33):w.interiors.append(new_cell(w,f'Room {i+1}'))
        c=w.interiors[-1];c['objects']=[obj(i) for i in range(1025)]
        c['objects'][-1].update(base=0x102,link=dict(x=3000,y=3000,offset=0,angle=0,distance=160))
        w.validate();p=self.f.root/'dense.esm';export(w,self.f.m,p);rs={r.id:r for r in walk(p.read_bytes())}
        o=c['objects'][-1];a=object_id(c,o);b=exterior_id(c,o)
        self.assertEqual(U('<I',rs[a].fields()['XTEL'])[0],b);self.assertEqual(U('<I',rs[b].fields()['XTEL'])[0],a)
        self.assertIn(exterior_reference_id(4099),rs)
        self.assertEqual(decode_generated_door(linked_exterior_object(c,o)['slot']),(32,1024))

    def test_extended_cross_world_doors_and_world_slot(self):
        w=World(size=1,relief=0);w.objects=[obj(4096,0x102)]
        for i in range(1,MAX_WORLDS):w=add(w,f'World {i}',f'Area{i}',1,relief=0)
        w.objects=[obj(LEGACY_EXTERIOR_OBJECTS-1,0x102)]
        connect(w,self.f.m,(0,-1,4096),(MAX_WORLDS-1,-1,LEGACY_EXTERIOR_OBJECTS-1))
        p=self.f.root/'many.esp';export(w,self.f.m,p);rs={r.id:r for r in walk(p.read_bytes())}
        a=ref_id((-1,4096));b=ref_id((-1,LEGACY_EXTERIOR_OBJECTS-1))+(MAX_WORLDS-1)*STRIDE
        self.assertEqual(U('<I',rs[a].fields()['XTEL'])[0],b);self.assertEqual(U('<I',rs[b].fields()['XTEL'])[0],a)
        self.assertEqual(sum(r.typ=='WRLD' for r in rs.values()),MAX_WORLDS)
        extended=add(w,'Extended world','ExtendedWorld',1);self.assertEqual(extended.world_slot,MAX_WORLDS);self.assertTrue(extended.world_allocations)

    def test_new_slots_from_scatter_and_construction(self):
        from scatter import ScatterStroke, ScatterSettings
        from ftt.construction.construction import copies
        w=World(size=1,relief=0);w.objects=[obj(i) for i in range(4096)]
        self.assertEqual(copies(w,w.objects[0],1,1,0,0)[0]['slot'],4096)
        stroke=ScatterStroke(w,[0x101],ScatterSettings(protect_arrival=False))
        self.assertEqual(next(stroke.slots),4096)

    def test_maximum_size_and_dense_export(self):
        w=World(size=MAX_WORLD_SIZE,relief=0)
        w.objects=[obj(i,x=2048+4096*(i%32),y=2048+4096*((i//32)%32)) for i in range(LEGACY_EXTERIOR_OBJECTS)]
        p=self.f.root/'maximum.esm';report=export(w,self.f.m,p)
        self.assertEqual(report["records"]["LAND"],MAX_WORLD_SIZE**2)
        self.assertEqual(report['records']['REFR'],LEGACY_EXTERIOR_OBJECTS+1)
        rs={r.id:r for r in walk(p.read_bytes())}
        self.assertIn(terrain_cell_id(MAX_WORLD_SIZE-1,MAX_WORLD_SIZE-1),rs)
        self.assertIn(exterior_reference_id(LEGACY_EXTERIOR_OBJECTS-1),rs)
