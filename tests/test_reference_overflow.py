"""Dynamic overflow reference allocation: structural tests, no game runtime."""
import unittest
from copy import deepcopy
from unittest.mock import patch
from core import World,export,walk,U,fid,fields,z
from world_capacity import *
from world_allocation import canonical_id,ensure,validate,POOL_SET,POOL,PAGE,preserve_history
from interiors import new_cell,cell_id,marker_id,object_id,exterior_id
from multiworld import add,switch,connect
from ftt.travel.door_network import connect as link
from ftt.navigation.interior_nav_export import nav_id
from world_gates import linked_exterior_object
from test_world_capacity import obj
from test_world_allocation import extend
import test_core

class Overflow(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
    def publish(self,w,name='overflow.esp'):
        p=self.f.root/name;report=export(w,self.f.m,p);return p,report,{r.id:r for r in walk(p.read_bytes())}
    def test_legacy_reference_formula_exhaustively(self):
        for s in range(32768):self.assertEqual(exterior_reference_id(s),PREFIX+(0x3000+s if s<4096 else 0x32000+s-4096))
        for c in range(48):
            for s in range(2048):
                for generated in (False,True):
                    if c<32 and s<1024:n=(0x20000 if generated else 0x10000)+c*1024+s
                    else:n=(0x49000 if generated else 0x39000)+(c*1024+s-1024 if c<32 else 32768+(c-32)*2048+s)
                    self.assertEqual(interior_reference_id(c,s,generated),PREFIX+n)
                self.assertEqual(generated_door_slot(c,s),100000+c*2048+s)
    def test_single_legacy_world_relocates_unchanged_door_targets(self):
        w=World(size=1,relief=0,auto_navigation=False);w.objects=[obj(0,0x102),obj(32768,0x102,x=3000,y=3000)]
        link(w,self.f.m,(-1,0),(-1,32768));p,report,rs=self.publish(w,'single.esm');self.assertEqual(report['world_count'],1);self.assertEqual(rs[0].flags&1,1)
        a=exterior_reference_id(0);b=canonical_id(w,0,exterior_reference_id(32768));self.assertNotEqual(b,exterior_reference_id(32768));self.assertEqual(U('<I',rs[a].fields()['XTEL'])[0],b);self.assertEqual(U('<I',rs[b].fields()['XTEL'])[0],a)
        self.assertIn((b&0xffffff)//PAGE*PAGE,POOL_SET);self.assertIn('arrival_marker',report)
        # With no changes, re-export after a disk roundtrip is byte identical.
        first=p.read_bytes();q=self.f.root/'single.ftt';w.save(q);r=World.load(q);self.assertEqual(w.world_allocations,r.world_allocations);export(r,self.f.m,p);self.assertEqual(first,p.read_bytes())
    def test_192_rooms_and_full_interior_with_generated_overflow_door(self):
        w=World(size=1,relief=0,auto_navigation=False)
        for i in range(MAX_INTERIORS):w.interiors.append(new_cell(w,f'Room {i+1}'))
        c=w.interiors[-1];c['objects']=[obj(i) for i in range(MAX_INTERIOR_OBJECTS)]
        o=c['objects'][-1];o.update(base=0x102,link=dict(x=3000,y=3000,offset=0,angle=0,distance=160))
        p,report,rs=self.publish(w);cid=cell_id(c);a=canonical_id(w,0,object_id(c,o));b=canonical_id(w,0,exterior_id(c,o))
        self.assertEqual(sum(r.typ=='CELL' for r in rs.values()),MAX_INTERIORS+2);self.assertIn(marker_id(c),rs);self.assertEqual(rs[a].path[-2:],((6,fid(cid)),(8,fid(cid))))
        self.assertEqual(U('<I',rs[a].fields()['XTEL'])[0],b);self.assertEqual(U('<I',rs[b].fields()['XTEL'])[0],a)
        self.assertEqual(decode_generated_door(linked_exterior_object(c,o)['slot']),(MAX_INTERIORS-1,MAX_INTERIOR_OBJECTS-1));self.assertLess(len(w.world_allocations['0']),50)
        with self.assertRaises(ValueError):new_cell(w,'No free cell')
    def test_cross_world_overflow_and_exclusion(self):
        w=World(size=1,relief=0,auto_navigation=False);w.objects=[obj(99999,0x102)];w=extend(w,19);slot=w.world_slot
        c=new_cell(w,'Other interior');c['objects']=[obj(4095,0x102)];w.interiors.append(c);connect(w,self.f.m,(0,-1,99999),(slot,c['slot'],4095))
        p,_,rs=self.publish(w);a=canonical_id(w,0,exterior_reference_id(99999));b=canonical_id(w,slot,object_id(c,c['objects'][0]));self.assertEqual(U('<I',rs[a].fields()['XTEL'])[0],b);self.assertEqual(U('<I',rs[b].fields()['XTEL'])[0],a)
        self.assertNotEqual(a,b);self.assertEqual(rs[b].path[-1],(8,fid(canonical_id(w,slot,cell_id(c)))));prior=deepcopy(w.world_allocations)
        w.export_exclusions=[f'location:{slot}',f'location:{slot}:0'];_,_,rs=self.publish(w);self.assertNotIn(b,rs);self.assertNotIn('XTEL',rs[a].fields());self.assertEqual(prior,w.world_allocations)
    def test_save_undo_delete_and_new_pages_stable(self):
        w=World(size=1,relief=0);w.objects=[obj(32768)];ensure(w);old=deepcopy(w);a=canonical_id(w,0,exterior_reference_id(32768));w.objects.append(obj(99999));ensure(w);prior=deepcopy(w.world_allocations);preserve_history(old,w);self.assertEqual(old.world_allocations,prior);old.objects=[];ensure(old);self.assertEqual(old.world_allocations,prior)
        old.objects=[obj(32768)];ensure(old);self.assertEqual(canonical_id(old,0,exterior_reference_id(32768)),a)
        old.world_allocations['0']['0']=next(iter(POOL));self.assertRaises(ValueError,validate,old)
    def test_pool_exhaustion_is_atomic(self):
        w=World(size=1,relief=0);w.objects=[obj(32768)];ensure(w);prior=deepcopy(w.world_allocations);w.objects.append(obj(99999))
        with patch('world_allocation.POOL',tuple(prior['0'].values())):
            self.assertFalse(ensure(w,strict=False));self.assertEqual(w.world_allocations,prior)
            with self.assertRaisesRegex(ValueError,'pool exhausted'):ensure(w)
            self.assertEqual(w.world_allocations,prior)
    def test_script_targets_overflow_reference(self):
        from test_cross_object_scripts import CrossObjectTests
        from core import PERSIST
        f=CrossObjectTests();f.setUp();self.addCleanup(f.doCleanups);f.attach();f.target['slot']=99999
        p=f.f.root/'scripted-overflow.esp';export(f.w,f.f.m,p);rs=list(walk(p.read_bytes()));r=next(r for r in rs if r.fields().get('EDID')==z(f.key));self.assertEqual(r.id,canonical_id(f.w,0,exterior_reference_id(99999)));self.assertTrue(r.flags&PERSIST);self.assertIn(fid(r.id),[b for r in rs if r.typ=='SCPT' for k,b in fields(r.data()) if k=='SCRO'])
    def test_publication_requires_saved_new_pages_in_legacy_world(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from app import App
        from multiworld import project_content
        from session import stamp
        w=World(size=1);p=self.f.root/'save.ftt';w.save(p);a=SimpleNamespace(world=w,project=p,project_stamp=stamp(p),_saved_project_content=project_content(deepcopy(vars(w))),save=Mock(return_value=True))
        self.assertTrue(App.save_world_allocations_for_publish(a));a.save.assert_not_called();w.objects=[obj(32768)];self.assertTrue(App.save_world_allocations_for_publish(a));a.save.assert_called_once()
    def test_dense_100000_reference_export(self):
        w=World(size=4,relief=0,auto_navigation=False);w.objects=[obj(i,x=2048+4096*(i%4),y=2048+4096*((i//4)%4)) for i in range(MAX_EXTERIOR_OBJECTS)]
        p,report,rs=self.publish(w);self.assertEqual(report['records']['REFR'],MAX_EXTERIOR_OBJECTS+1);self.assertIn(canonical_id(w,0,exterior_reference_id(MAX_EXTERIOR_OBJECTS-1)),rs);self.assertEqual(len(w.world_allocations['0']),673)

    def test_creation_tools_cross_legacy_boundary(self):
        from ftt.construction.construction import copies
        from scatter import ScatterSettings,ScatterStroke
        from interiors import free_slot
        w=World(size=1,relief=0);w.objects=[obj(i) for i in range(LEGACY_EXTERIOR_OBJECTS)]
        self.assertEqual(copies(w,w.objects[0],1,1,0,0)[0]['slot'],LEGACY_EXTERIOR_OBJECTS)
        self.assertEqual(next(ScatterStroke(w,[0x101],ScatterSettings()).slots),LEGACY_EXTERIOR_OBJECTS)
        self.assertEqual(free_slot([obj(i) for i in range(LEGACY_INTERIOR_OBJECTS)],MAX_INTERIOR_OBJECTS),LEGACY_INTERIOR_OBJECTS)
    def test_overflow_generated_door_editing(self):
        from ftt.travel.generated_door_edit import object_for,update_transform
        w=World(size=1,relief=0);c=new_cell(w,'High room');c['slot']=191
        o=obj(4095,0x102);o['link']=dict(x=3000,y=3000,offset=0,angle=0,distance=160);c['objects']=[o];w.interiors=[c]
        render=generated_door_slot(191,4095);self.assertEqual(render,986431);r=object_for(w,render);self.assertEqual(r['slot'],render)
        update_transform(w,render,dict(r,x=2500,angle=180));self.assertEqual(o['link']['x'],2500);self.assertEqual(o['link']['angle'],180)
        _,_,rs=self.publish(w);self.assertEqual(U('<6f',rs[canonical_id(w,0,exterior_id(c,o))].fields()['DATA'])[0],2500)
    def test_dlc_overflow_reference_relocation(self):
        from test_multiworld_masters import ProjectMasterTests,asset,DM,table
        f=ProjectMasterTests();f.setUp();self.addCleanup(f.doCleanups)
        w=World(size=1,relief=0,auto_navigation=False);w.objects=[obj(99999,asset(DM))]
        p=f.root/'single-dlc.esp';export(w,f.m,p);rs=list(walk(p.read_bytes()));names=table(rs);own=len(names)<<24;ref=own|(canonical_id(w,0,exterior_reference_id(99999))&0xffffff)
        self.assertEqual(next(r for r in rs if r.id==ref).fields()['NAME'],fid(names.index('DeadMoney.esm')<<24|0x101))
    def test_quest_and_schedule_target_high_room(self):
        from test_quest_targets import QuestTargetTests
        from test_npc_schedule import ScheduleTests,row
        f=QuestTargetTests();f.setUp();self.addCleanup(f.doCleanups)
        c=new_cell(f.w,'High destination');c['slot']=191;f.w.interiors.append(c)
        s,k=f.make(visit_target=['interior',0,191],markers=True);d=s['npcs'][f.f.n];d['placement']=dict(world=0,cell=191,x=4000,y=4000,z=0,angle=0)
        rs=f.publish(s);self.assertIn(fid(cell_id(c)),[b for t,b in fields(rs[0x1000000|int(k)+1].data()) if t=='SCRO']);self.assertIn(marker_id(c),rs)
        g=ScheduleTests();g.setUp();self.addCleanup(g.doCleanups);w=g.w;c=new_cell(w,'High destination');c['slot']=191;w.interiors.append(c);s=w.narrative;d=s['npcs'][g.key];d['placement']=dict(world=0,cell=191,x=4000,y=4000,z=0,angle=0);d['schedule']=[row(s,type='Sleep',target=['interior',0,191],radius=0,hour=22,duration=8)]
        p=g.root/'highroom.esp';export(w,g.m,p);self.assertEqual(U('<I',next(r for r in walk(p.read_bytes()) if r.typ=='PACK').fields()['PLDT'],4)[0],cell_id(c))
