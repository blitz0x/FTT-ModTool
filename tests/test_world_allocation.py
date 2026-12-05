import unittest
from copy import deepcopy
from core import World, export, walk, U, fid, fields, z, P
from multiworld import add, switch, remove, connect
from world_capacity import MAX_WORLDS, WORLD_STRIDE, terrain_cell_id, terrain_nav_id, exterior_reference_id, expand_terrain
from world_allocation import POOL, LEGACY_END, PAGE, canonical_id, local_id, ensure, validate, preserve_history
from interiors import new_cell, cell_id, marker_id, object_id, exterior_id
from test_world_capacity import obj
import test_core


def extend(w,n=19):
    while w.next_world_slot<n:
        i=w.next_world_slot;w=add(w,'Area '+str(i),'World_'+str(i),1,relief=0)
    return w

class AllocationTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
    def test_pool_disjoint_legacy(self):
        self.assertEqual(len(POOL),len(set(POOL)))
        for p in POOL:
            self.assertEqual(p%PAGE,0)
            self.assertLessEqual(p+PAGE,0x700000)
            if p<MAX_WORLDS*WORLD_STRIDE:self.assertGreaterEqual(p%WORLD_STRIDE,LEGACY_END)
    def test_save_reload_growth_and_retired_slots(self):
        w=extend(World(size=1,relief=0),25);slot=w.world_slot
        w.objects=[obj(0),obj(32000)]
        ensure(w);prior=deepcopy(w.world_allocations);old=canonical_id(w,slot,exterior_reference_id(32000))
        path=self.f.root/'many.ftt';w.save(path);r=World.load(path);self.assertEqual(r.world_allocations,prior)
        r=expand_terrain(r,3);r.objects=r.objects+[obj(15000)];ensure(r)
        self.assertEqual(old,canonical_id(r,slot,exterior_reference_id(32000)))
        for k,v in prior.items():self.assertTrue(v.items()<=r.world_allocations[k].items())
        retired=deepcopy(r.world_allocations[str(slot)]);r=remove(r,slot);self.assertEqual(r.world_allocations[str(slot)],retired)
        r=add(r,'Another','Another',1);self.assertGreater(r.world_slot,slot);validate(r)
    def test_export_cross_world_nav_interior_links_and_exclusions(self):
        w=World(size=1,relief=0,auto_navigation=False);w.objects=[obj(0,0x102)]
        w=extend(w,21);slot=w.world_slot;w.objects=[obj(0,0x102),obj(32000)]
        c=new_cell(w,'Room');c['objects']=[obj(0,0x102,x=3000,y=3000)];c['objects'][0]['link']=dict(x=3000,y=3000,offset=0,angle=0,distance=160);w.interiors.append(c)
        w=expand_terrain(w,2);w.navigation={'export':True,'cells':{'0,0':[1]*256,'1,0':[1]*256}}
        connect(w,self.f.m,(0,-1,0),(slot,-1,0));p=self.f.root/'big.esp';export(w,self.f.m,p);first=p.read_bytes();rs={r.id:r for r in walk(first)}
        self.assertEqual(sum(r.typ=='WRLD' for r in rs.values()),21)
        def id(n):return canonical_id(w,slot,n)
        a=exterior_reference_id(0);b=id(a);self.assertEqual(U('<I',rs[a].fields()['XTEL'])[0],b);self.assertEqual(U('<I',rs[b].fields()['XTEL'])[0],a)
        inside=id(object_id(c,c['objects'][0]));outside=id(exterior_id(c,c['objects'][0]));self.assertEqual(U('<I',rs[inside].fields()['XTEL'])[0],outside)
        self.assertEqual(U('<I',rs[outside].fields()['XTEL'])[0],inside)
        self.assertEqual(rs[inside].path[-2][1],fid(id(cell_id(c))))
        self.assertEqual(U('<I',rs[id(terrain_nav_id(0,0))].fields()['NVEX'],4)[0],id(terrain_nav_id(1,0)))
        self.assertIn(id(terrain_cell_id(1,1))+1,rs)
        w=switch(w,0);export(w,self.f.m,p);self.assertEqual(first,p.read_bytes())
        w.export_exclusions=[f'location:{slot}',f'location:{slot}:0'];export(w,self.f.m,p);self.assertNotIn(id(0x01000800),{r.id for r in walk(p.read_bytes())})
    def test_undo_keeps_pages_and_rejects_corruption(self):
        w=extend(World(size=1),19);old=deepcopy(w);n=add(w,'Later','Later',1);preserve_history(old,n);self.assertEqual(old.next_world_slot,n.next_world_slot);self.assertEqual(old.world_allocations,n.world_allocations)
        old=add(old,'New','New',1);self.assertGreater(old.world_slot,n.world_slot)
        key=str(old.world_slot);page=next(iter(old.world_allocations[key]));old.world_allocations[key][page]=0x800
        with self.assertRaises(ValueError):old.validate()
    def test_quest_in_extended_world(self):
        from test_quest_targets import QuestTargetTests
        f=QuestTargetTests();f.setUp();self.addCleanup(f.doCleanups)
        f.w=extend(f.w,19);slot=f.w.world_slot;c=new_cell(f.w,'Destination');f.w.interiors.append(c)
        s,k=f.make(visit_target=['interior',slot,c['slot']],markers=True)
        d=s['npcs'][f.f.n];d['placement']=dict(world=slot,cell=c['slot'],x=4000,y=4000,z=0,angle=0)
        rs=f.publish(s);cid=canonical_id(f.w,slot,cell_id(c));mid=canonical_id(f.w,slot,marker_id(c))
        self.assertIn(fid(cid),[b for t,b in fields(rs[0x1000000|int(k)+1].data()) if t=='SCRO']);self.assertIn(mid,rs)
    def test_schedule_in_extended_world(self):
        from test_npc_schedule import ScheduleTests,row
        f=ScheduleTests();f.setUp();self.addCleanup(f.doCleanups)
        w=extend(f.w,19);slot=w.world_slot;c=new_cell(w,'Destination');w.interiors.append(c)
        s=w.narrative;d=s['npcs'][f.key];d['placement']=dict(world=slot,cell=c['slot'],x=4000,y=4000,z=0,angle=0);d['schedule']=[row(s,type='Sleep',target=['interior',slot,c['slot']],radius=0,hour=22,duration=8)]
        p=f.root/'schedule.esp';export(w,f.m,p);rs=list(walk(p.read_bytes()));cid=canonical_id(w,slot,cell_id(c));self.assertEqual(U('<I',next(r for r in rs if r.typ=='PACK').fields()['PLDT'],4)[0],cid)
    def test_map_marker_extended_world(self):
        from test_map_markers import MapMarkers
        from ftt.travel.map_markers import put
        f=MapMarkers();f.setUp();self.addCleanup(f.doCleanups);w=extend(f.w,19);slot=w.world_slot;put(w,slot,None,'Extended home',dict(x=600,y=600,z=520,angle=0),flags=3)
        export(w,f.m,f.p);first=f.check_marker(f.p.read_bytes(),3,canonical_id(w,slot,0x01000801),'Extended home');self.assertEqual(first,canonical_id(w,slot,0x01000a00))
        w.export_exclusions=[f'location:{slot}'];export(w,f.m,f.p);self.assertFalse(any('XMRK' in r.fields() for r in walk(f.p.read_bytes())))
    def test_extended_script_reference(self):
        from test_cross_object_scripts import CrossObjectTests
        from core import PERSIST
        f=CrossObjectTests();f.setUp();self.addCleanup(f.doCleanups);f.attach();f.w.objects.remove(f.target)
        w=extend(f.w,19);slot=w.world_slot;f.target['base']=0x101;c=new_cell(w,'Script room');c['objects'].append(f.target);w.interiors.append(c)
        p=f.f.root/'scripted.esp';export(w,f.f.m,p);rs=list(walk(p.read_bytes()));r=next(r for r in rs if r.fields().get('EDID')==z(f.key));self.assertEqual(r.id,canonical_id(w,slot,object_id(c,f.target)));self.assertTrue(r.flags&PERSIST)
        self.assertIn(fid(r.id),[b for r in rs if r.typ=='SCPT' for k,b in fields(r.data()) if k=='SCRO'])
    def test_pool_exhaustion_keeps_existing_reservations_and_allows_save(self):
        from unittest.mock import patch
        w=extend(World(size=1),19);w.objects=[obj(0)];prior=deepcopy(w.world_allocations)
        with patch('world_allocation.POOL',tuple(n for pages in prior.values() for n in pages.values())):
            self.assertFalse(ensure(w,strict=False));self.assertEqual(w.world_allocations,prior)
            with self.assertRaisesRegex(ValueError,'pool exhausted'):ensure(w)
            path=self.f.root/'exhausted.ftt';w.save(path);self.assertEqual(World.load(path).world_allocations,prior)
    def test_extended_original_environment_assignment(self):
        from test_record_environment import EnvironmentTests
        from location_environment import game_id
        f=EnvironmentTests();f.setUp();self.addCleanup(f.doCleanups);w=extend(World(size=1),19);slot=w.world_slot
        # Use an official climate on the extended world.
        w.environment={'climate':'game:00000303'}
        p=f.root/'environment.esp';export(w,f.m,p);rs={r.id:r for r in walk(p.read_bytes())};self.assertEqual(U('<I',rs[canonical_id(w,slot,0x01000800)].fields()['CNAM'])[0],0x303)
    def test_extended_dlc_relocation(self):
        from test_multiworld_masters import ProjectMasterTests,asset,DM,HH,OWB,table
        f=ProjectMasterTests();f.setUp();self.addCleanup(f.doCleanups)
        w=f.project();w=extend(w,19);slot=w.world_slot;w.objects=[obj(0,0x102),obj(1,asset(OWB))];w.texture=asset(HH,0x111)
        # The primary door already leads to world 1; use a second primary door.
        w=switch(w,0);w.objects.append(obj(2,0x102));connect(w,f.m,(0,-1,2),(slot,-1,0))
        p=f.root/'extended-dlc.esp';export(w,f.m,p);rs=list(walk(p.read_bytes()));own=len(table(rs))<<24;by={r.id:r for r in rs};a=own|0x3002;b=own|local_id(w,slot,0x3000)
        self.assertEqual(U('<I',by[a].fields()['XTEL'])[0],b);self.assertEqual(U('<I',by[b].fields()['XTEL'])[0],a)
        self.assertEqual(by[own|local_id(w,slot,0x3001)].fields()['NAME'],fid(table(rs).index('OldWorldBlues.esm')<<24|0x101))
    def test_publish_reservations_must_be_saved(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from app import App
        from multiworld import project_content
        from session import stamp
        w=extend(World(size=1),19);p=self.f.root/'save.ftt';w.save(p)
        a=SimpleNamespace(world=w,project=p,project_stamp=stamp(p),_saved_project_content=project_content(deepcopy(vars(w))),save=Mock(return_value=True))
        self.assertTrue(App.save_world_allocations_for_publish(a));a.save.assert_not_called()
        w.objects=[obj(0)];self.assertTrue(App.save_world_allocations_for_publish(a));a.save.assert_called_once()
        a.save.return_value=False;self.assertFalse(App.save_world_allocations_for_publish(a))
