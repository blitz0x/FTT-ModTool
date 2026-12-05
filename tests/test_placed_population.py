import unittest
from core import Master,World,export,walk,group,record,z,P,U,fid,fields,PERSIST
from ftt.actors.patrol import updated
from ftt.actors.placed_population import index,resident
from ftt.actors.npc_placement import local_actors
from narrative import state
import test_npc_design

class PopulationTests(unittest.TestCase):
    setUp=test_npc_design.NPCDesignTests.setUp

    def install(self):
        path=self.m.path
        def placed(typ,num,base,x):
            return record(typ,num,[('NAME',fid(base)),('DATA',P('<6f',x,200,0,0,0,0))])
        refs=group(6,0x103,group(9,0x103,placed('ACHR',0x701,0x913,300),placed('ACHR',0x702,0x913,600),placed('ACRE',0x703,0x771,900)))
        creature=group(0,'CREA',record('CREA',0x771,[('EDID',z('Coyote')),('AIDT',bytes(20))]))
        marker=group(0,'STAT',record('STAT',0x999,[('EDID',z('XMarkerHeading'))]))
        persistent=group(0,'WRLD',group(1,0x104,record('CELL',0x998,[('EDID',z('Persistent'))],PERSIST),group(6,0x998,group(8,0x998,placed('ACHR',0x704,0x913,10)))))
        path.write_bytes(path.read_bytes()+marker+creature+group(0,'CELL',group(2,0,group(3,0,refs)))+persistent)
        self.m=Master(path)
        self.w.narrative={}
    def test_original_routes_in_empty_project(self):
        self.install()
        for cid,expected in [(0x103,3),(0x106,1)]:
            self.assertEqual(len(list(local_actors(self.w,(-1,cid),self.m))),expected)
        self.assertFalse(self.w.narrative)
        keys=['resident:falloutnv.esm:000701','resident:falloutnv.esm:000703','resident:falloutnv.esm:000704']
        pts=[dict(xyz=[150,120,0]),dict(xyz=[230,230,4])]
        for k in keys:self.w.narrative=updated(self.w,k,pts,self.m)
        path=self.root/'test.json'
        self.w.save(path);world=World.load(path)
        out=self.root/'Residents.esp';export(world,self.m,out)
        rows=list(walk(out.read_bytes()))
        packs={r.id:r for r in rows if r.typ=='PACK'}
        self.assertEqual(len(packs),3)
        targets={U('<I',p.fields()['CTDA'],12)[0] for p in packs.values()}
        self.assertEqual(targets,{0x701,0x703,0x704})
        self.assertFalse(any(r.typ in ('ACHR','ACRE') for r in rows))
        for typ,expected in [('CREA',1),('NPC_',2)]:
            r=next(r for r in rows if r.typ==typ)
            ids=[U('<I',b)[0] for t,b in fields(r.data()) if t=='PKID']
            self.assertEqual(len(ids),expected)
            self.assertTrue(set(ids)<=packs.keys())
        self.assertIsNone(resident(world,self.m,'resident:falloutnv.esm:000702')['patrol'])
        for k in keys:world.narrative=updated(world,k,[],self.m)
        self.assertFalse(world.narrative['resident_patrols'])

    def test_winning_sources_and_leveled_spawn(self):
        from location_sources import prepare
        from ftt.actors.placed_population import owners
        self.install()
        path=self.m.path
        spawn=record('REFR',0x790,[('NAME',fid(0x791)),('DATA',P('<6f',1,2,3,0,0,0))])
        parent=lambda raw:group(0,'CELL',group(2,0,group(3,0,group(6,0x103,group(9,0x103,raw)))))
        lists=group(0,'LVLC',record('LVLC',0x791,[('EDID',z('CoyoteSpawn')),('LVLO',P('<h2xIh2x',1,0x771,1))]))
        path.write_bytes(path.read_bytes()+parent(spawn)+lists)
        other=path.with_name('Population.esp')
        other.write_bytes(record('TES4',0,[('MAST',z('FalloutNV.esm'))])+parent(record('ACHR',0x701,[],32)))
        self.m=Master(path);prepare(self.m,[path,other])
        found=index(self.m)[1]
        self.assertNotIn('resident:falloutnv.esm:000701',found)
        key='resident:falloutnv.esm:000790'
        self.assertEqual(found[key]['kind'],'LVLC')
        self.assertEqual(owners(self.m,tuple(found[key]['definition'])),{('falloutnv.esm',0x771)})

    def test_scene_selection_to_patrol_save(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from ftt.actors.npc_placement import NPCPlacement
        from ftt.actors.patrol_ui import PatrolPanel
        self.install()
        key='resident:falloutnv.esm:000701'
        ctrl=NPCPlacement.__new__(NPCPlacement)
        ctrl.active=lambda:True
        ctrl.visible=Mock();ctrl.visible.get.return_value=True
        ctrl.mode='Select';ctrl.key=None;ctrl.label=Mock()
        ctrl.app=Mock(world=self.w,game_master=self.m)
        ctrl.workspace=SimpleNamespace(active=(-1,0x103),original_editor=SimpleNamespace(actor=None))
        ctrl.refresh=Mock();ctrl.redraw=Mock();ctrl.hint=Mock()
        panel=ctrl.patrol=PatrolPanel.__new__(PatrolPanel)
        panel.actor=None;panel.ctrl=ctrl;panel.frame=Mock();panel.title=Mock()
        editor=Mock();editor.canvas.find_overlapping.return_value=[1]
        editor.canvas.gettags.return_value=('npc:'+key,)
        event=SimpleNamespace(x=14,y=12)
        self.assertTrue(ctrl.click(event,editor,original=True))
        self.assertEqual(ctrl.key,key)
        panel.open()
        self.assertTrue(panel.valid())
        editor.canvas.find_overlapping.return_value=[]
        panel.click(event,editor.canvas,(150,150,0))
        panel.click(event,editor.canvas,(230,150,0))
        panel.save()
        self.assertEqual(len(resident(self.w,self.m,key)['patrol']['stops']),2)
        self.assertFalse(state(self.w)['npcs'])
