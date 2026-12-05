import unittest
from core import Master,World,export,walk,group,record,z,P,U,PERSIST
from interiors import new_cell
from ftt.actors.patrol import updated
import test_npc_design

class PatrolTests(unittest.TestCase):
    setUp=test_npc_design.NPCDesignTests.setUp
    def exercise(self,cell):
        master=self.m.path
        master.write_bytes(master.read_bytes()+group(0,'STAT',record('STAT',0x999,[('EDID',z('XMarkerHeading'))])))
        m=Master(master)
        self.d['placement']=dict(world=-1 if cell==0x103 else 0,cell=cell,x=128,y=128,z=0,angle=0)
        points=[dict(xyz=[128,128,6]),dict(xyz=[256,256,12])]
        self.w.narrative=updated(self.w,self.key,points,m)
        path=self.root/'Patrol.json'
        self.w.save(path)
        world=World.load(path)
        self.assertEqual(world.narrative,self.w.narrative)
        route=world.narrative['npcs'][self.key]['patrol']
        output=self.root/'Patrol.esp'
        export(world,m,output)
        recs={r.id:r for r in walk(output.read_bytes())}
        form=lambda k:0x01000000|int(k)
        pack=recs[form(route['id'])].fields()
        self.assertEqual(pack['PKDT'][4],13)
        self.assertEqual(pack['PKPT'],bytes((1,0)))
        self.assertEqual(U('<I',recs[form(self.key)].fields()['PKID'])[0],form(route['id']))
        stops=route['stops']
        self.assertEqual(U('<IIi',pack['PLDT']),(0,form(stops[0]['id']),32))
        for i,s in enumerate(stops):
            ref=recs[form(s['id'])]
            self.assertTrue(ref.flags&PERSIST)
            self.assertEqual(ref.path[-1][0],8)
            self.assertEqual(U('<I',ref.fields()['XLKR'])[0],form(stops[1-i]['id']))
            self.assertEqual(U('<6f',ref.fields()['DATA'])[:2],tuple(s['xyz'][:2]))
        self.assertEqual(updated(world,self.key,stops,m),world.narrative)
        world.narrative=updated(world,self.key,[],m)
        export(world,m,output)
        self.assertFalse(any(r.typ=='PACK' for r in walk(output.read_bytes())))
    def test_outdoor(self):self.exercise(-1)
    def test_indoor(self):
        self.w.interiors.append(new_cell(self.w,'Hall'))
        self.exercise(0)

    def test_original_interior(self):
        self.d['placement']=dict(world=-1,cell=0x103,x=128,y=128,z=0,angle=0)
        self.exercise(0x103)

    def test_viewport_edits(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from ftt.actors.patrol_ui import PatrolPanel
        self.d['placement']=dict(world=0,cell=-1,x=128,y=128,z=0,angle=0)
        app=Mock(world=self.w,game_master=self.m)
        ctrl=Mock(app=app,key=self.key,workspace=SimpleNamespace(active=(0,-1)))
        ctrl.active.return_value=True
        panel=PatrolPanel.__new__(PatrolPanel)
        panel.ctrl=ctrl
        panel.frame=Mock()
        panel.title=Mock()
        panel.open()
        canvas=Mock()
        canvas.find_overlapping.return_value=[]
        event=SimpleNamespace(x=20,y=20)
        for x in (128,256):panel.click(event,canvas,(x,128,0))
        panel.draw(canvas,lambda x,y,z:(x,y),self.w)
        self.assertEqual(canvas.create_text.call_count,2)
        canvas.find_overlapping.return_value=[42]
        canvas.gettags.return_value=('patrol-stop:0',)
        panel.click(event,canvas)
        panel.tool('Move')
        canvas.find_overlapping.return_value=[]
        panel.click(event,canvas,(192,128,0))
        panel.save()
        pts=app.world.narrative['npcs'][self.key]['patrol']['stops']
        self.assertEqual([p['xyz'][0] for p in pts],[192,256])
        app.snapshot_fields.assert_called_once()
        panel.open()
        panel.clear()
        panel.close()
        self.assertEqual(app.world.narrative['npcs'][self.key]['patrol']['stops'],pts)
