import unittest
from pathlib import Path
from core import World,export,record,group,P,walk,z,node_count
from ftt.navigation.original_nav_check import inspect
from ftt.navigation.interior_nav_doors import snapshot,inspect as inspect_doors
from ftt.navigation.interior_navigation import pack_draft,regions,signature
from test_interior_nav_doors import room,face,link,pose
import test_core

class WorldReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.f=test_core.Tests();self.f.setUp();self.addCleanup(self.f.tearDown)
        self.m=self.f.m;self.w=World(size=1,relief=0,route=dict(cell=0x103,door=0x102,x=800,y=800,z=8,angle=0))
        self.m.path.write_bytes(self.m.path.read_bytes()+self.nav_group())
    def nav_group(self,form=0x700,cell=0x103,shift=0,flags=0,malformed=False):
        nav=record('NAVM',form,[('NVER',P('<I',12)),('DATA',P('<6I',cell,3,1,0,0,0)),('NVVX',P('<9f',shift,0,0,shift+2000,0,0,shift,2000,0)),('NVTR',P('<6hI',0,1,9 if malformed else 2,-1,-1,-1,0))],flags)
        return group(0,'CELL',group(2,0,group(3,0,group(6,cell,group(9,cell,nav)))))
    def plugin(self,name,body,deps=('FalloutNV.esm',)):
        p=self.f.root/name;parts=[('HEDR',P('<fII',1.34,node_count(body),0x1000))]
        for d in deps:parts.extend([('MAST',z(d)),('DATA',P('<Q',0))])
        p.write_bytes(record('TES4',0,parts)+body);return p
    def profile(self,*paths):
        from location_sources import context_for
        self.m.location_sources=[(p,context_for(p)) for p in (self.m.path,*paths)];self.m.location_profile=True
    def test_winning_override_and_tombstone(self):
        a=self.plugin('A.esp',self.nav_group(shift=3000));b=self.plugin('B.esp',self.nav_group(),('FalloutNV.esm','A.esp'))
        self.profile(a);self.assertIsNone(inspect(self.w,self.m)[0]['mesh'])
        self.profile(a,b);r=inspect(self.w,self.m)[0];self.assertEqual((r['mesh'],r['source']),('00000700','B.esp'))
        c=self.plugin('C.esp',self.nav_group(flags=0x20));self.profile(a,b,c);self.assertIsNone(inspect(self.w,self.m)[0]['mesh'])
    def test_relocated_override_and_new_profile_mesh(self):
        a=self.plugin('A.esp',self.nav_group(cell=0x999));self.profile(a);self.assertIsNone(inspect(self.w,self.m)[0]['mesh'])
        b=self.plugin('B.esp',self.nav_group(form=0x02000700),('FalloutNV.esm','A.esp'));self.profile(a,b);r=inspect(self.w,self.m)[0];self.assertEqual(r['mesh'],'b.esp:000700');self.assertEqual(r['source'],'B.esp')
    def test_invalid_winner_and_stale_source(self):
        a=self.plugin('A.esp',self.nav_group(malformed=True));self.profile(a);r=inspect(self.w,self.m)[0];self.assertIsNone(r['mesh']);self.assertIn('unreadable',r['status'])
        self.m.location_stamps={a:(0,0)};r=inspect(self.w,self.m)[0];self.assertIsNone(r['mesh']);self.assertIn('reload',r['status'])
    def test_manual_mode_checks_original_without_writing_it(self):
        self.w.auto_navigation=False;before=self.m.path.read_bytes();out=self.f.root/'manual.esp';r=export(self.w,self.m,out)
        self.assertEqual(r['original_navigation'][0]['mesh'],'00000700');self.assertEqual(before,self.m.path.read_bytes());self.assertFalse(any(x.id==0x700 for x in walk(out.read_bytes())))
    def test_missing_physical_cell(self):
        self.w.route.update(kind='mojave',landing=dict(x=100000,y=100000,z=8,angle=0));r=inspect(self.w,self.m)[0];self.assertIsNone(r['cell']);self.assertIn('physical',r['status'])
    def test_exact_stair_regions_and_export_warning(self):
        w=World(size=1,relief=0,auto_navigation=False);a=room(w,'Steps',[face(),[[64,0,16],[64,64,16],[0,64,16],1]],slots=(0,1));b=room(w,'Other',[face()],slots=(0,1));c=room(w,'Third',[face()]);w.door_links=[link((0,0),(1,0)),link((0,1),(2,0),pa=dict(x=54,y=54,z=24,angle=0))]
        from ftt.navigation.interior_navigation import unpack_draft
        d=unpack_draft(a['navigation']);self.assertEqual(len(regions(d)[1]),1);self.assertEqual(len(regions(d,exact=True)[1]),2);self.assertEqual(len(set(inspect_doors(snapshot(w))[1].values())),2)
        # Standalone manual draft export; no fake step connectivity.
        w.door_links=[];
        for cell in w.interiors:
            for obj in cell['objects']:obj['base']=0x101
            cell['navigation']['source']=signature(cell)
        a['navigation_export']=True;r=export(w,self.m,self.f.root/'steps.esp');self.assertTrue(any('stair/step seams' in x for x in r['navigation_door_warnings']))
    def test_original_home_indoor_landing(self):
        w=World(size=1);a=room(w,'Home',[face()]);a['spawn']=[10,10,8,0];a['objects'][0]['original_home_link']=dict(cell=0x106,object='0');w.original_areas={'262':{'grid':[0,0],'objects':{'0':dict(x=800,y=800,offset=0,angle=0)}}}
        rows,_=inspect_doors(snapshot(w));self.assertEqual(rows[0].a.status,'Walkable landing');self.assertEqual(rows[0].link.label,'Original-world home entrance')
        w.export_exclusions=['original:mojave:0:0'];self.assertTrue(inspect_doors(snapshot(w))[0][0].link.excluded)
    def test_actual_profile_loader(self):
        from dlc import load_data
        a=self.plugin('A.esp',self.nav_group(shift=3000));m=load_data(self.f.root,[self.m.path,a]);r=inspect(self.w,m)[0]
        self.assertIsNone(r['mesh']);self.assertIn('profile',r['scope'])
    def test_missing_draft_warnings_only_for_included_content(self):
        from interiors import new_cell
        from ftt.navigation.automatic_navigation import prepare
        from test_door_network import door
        from ftt.travel.door_network import connect
        w=World(size=1,relief=0);a=new_cell(w,'First');w.interiors.append(a);b=new_cell(w,'Second');w.interiors.append(b)
        a['objects']=[door(0)];b['objects']=[door(0)];connect(w,self.m,(0,0),(1,0))
        self.assertEqual(len(prepare(w,self.m)[2]),2)
        w.export_exclusions=['pair:0:0:0'];self.assertFalse(prepare(w,self.m)[2])
        w.narrative={'npcs':{'0':{'placement':{'world':0,'cell':0}}}};self.assertEqual(len(prepare(w,self.m)[2]),1)
        w.export_exclusions.append('npcs:0');self.assertFalse(prepare(w,self.m)[2])
