import unittest,math,zlib
from unittest.mock import patch
from types import SimpleNamespace
from core import *
from vanilla_interior import load_scene,plane_position,surface_position
from viewport import Camera
from ftt.travel.arrival import vanilla_landing
import test_core

class VanillaInteriorTests(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.f=f
        p=f.m.path;data=p.read_bytes();self.ref_parts=[('NAME',fid(0x101)),('DATA',P('<6f',-320,160,-48,.1,.2,math.pi/2)),('XSCL',P('<f',1.5))]
        raw=b''.join(sub(k,v) for k,v in self.ref_parts)
        ref=record('REFR',0x500,P('<I',len(raw))+zlib.compress(raw),COMP|PERSIST)
        other=record('REFR',0x501,self.ref_parts,0x800)
        unsupported=record('REFR',0x502,[('NAME',fid(0x999)),('DATA',P('<6f',0,0,0,0,0,0))])
        deleted=record('REFR',0x503,self.ref_parts,0x20)
        cell=record('CELL',0x103,[('EDID',z('TestInterior')),('DATA',b'\1')]);neighbor=record('CELL',0x110,[('EDID',z('Neighbor')),('DATA',b'\1')]);group_old=group(0,'CELL',group(2,0,group(3,0,cell)))
        group_new=group(0,'CELL',group(2,0,group(3,0,cell,group(6,0x103,group(8,0x103,ref),group(9,0x103,other,unsupported,deleted)),neighbor,group(6,0x110,group(9,0x110,record('REFR',0x505,self.ref_parts))))))
        self.assertIn(group_old,data);p.write_bytes(data.replace(group_old,group_new));self.master=Master(p)
    def test_scene_reads_only_requested_cell(self):
        before=self.master.path.read_bytes();refs,skipped=load_scene(self.master,0x103);self.assertEqual([o['ref'] for o in refs],[0x500,0x501]);self.assertEqual(skipped,1);o=refs[0];self.assertEqual((o['x'],o['y'],o['offset'],o['scale']),(-320,160,-48,1.5));self.assertAlmostEqual(o['angle'],90,places=4);self.assertAlmostEqual(o['angle_x'],math.degrees(.1),places=5);self.assertFalse(o['disabled']);self.assertTrue(refs[1]['disabled']);self.assertEqual(self.master.path.read_bytes(),before);self.assertEqual(load_scene(self.master,0x110)[0][0]['ref'],0x505)
    def test_pick_surface_and_plane(self):
        cam=Camera(x=-320,y=160,z=0,extent=1000,exaggeration=1,width=800,height=600,yaw=0,pitch=90);p=cam.project(-320,160,-48);self.assertAlmostEqual(plane_position(cam,*p[:2],-48)[0],-320);mesh=SimpleNamespace(faces=[(0,1,2)]);tri=[(-400,80,-48),(-240,80,-48),(-320,240,-48)];upper=[(x,y,z+100) for x,y,z in tri];self.assertAlmostEqual(surface_position(cam,*p[:2],[(mesh,tri),(mesh,upper)])[2],52);self.assertIsNone(surface_position(cam,0,0,[(mesh,tri)]))
    def test_gui_draft_cancel_save_export_and_undo(self):
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=self.master;a.world=World(size=1);a.sync();errors=[];a.report_callback_exception=lambda *e:errors.append(e);n=a.open_arrival();a.update();v=n.vanilla
        for k in ('cell','door'):v.labels[k].set(next(label for label,i in v.ids[k].items() if i=={'cell':0x103,'door':0x102}[k]))
        a.update();self.assertNotIn('disabled',v.place_btn.state());self.assertFalse(v.manual.winfo_ismapped());self.assertTrue(v.save_btn.winfo_ismapped())
        w=v.open_interior();a.update();self.assertEqual(len(w.refs),2);w.mode.set('Plane');w.plane.set('-48');w.camera.pitch=90;w.camera.yaw=0;w.draw();x,y=w.camera.project(-300,150,-48)[:2];w.place(SimpleNamespace(x=x,y=y));w.rotate(90);w.reverse();w.turn();w.close();self.assertEqual(v.values['x'].get(),'');self.assertIsNone(a.world.route)
        w=v.open_interior();a.update();w.mode.set('Plane');w.plane.set('-48');w.camera.pitch=90;w.camera.yaw=0;w.draw();x,y=w.camera.project(-300,150,-48)[:2];w.place(SimpleNamespace(x=x,y=y));w.rotate(90);w.reverse();w.turn();w.draw();self.assertTrue(w.canvas.find_withtag('door-landing'));w.apply();self.assertEqual(float(v.values['x'].get()),-300);self.assertIsNone(a.world.route)
        with patch('ftt.travel.vanilla_travel_ui.messagebox.askyesno',return_value=True):v.save()
        q=a.world.route;self.assertEqual((q['cell'],q['x'],q['y'],q['z'],q['angle'],q['distance'],q['turn']),(0x103,-300,150,-48,90,-160,180));out=self.f.root/'gate.esp';export(a.world,self.master,out);refs={r.id:r for r in walk(out.read_bytes()) if r.typ=='REFR'};self.assertNotIn(0x500,refs);self.assertNotIn(0x501,refs);self.assertEqual(U('<6f',refs[0x01000802].fields()['DATA'])[:3],(-300,150,-48));self.assertEqual(U('<6f',refs[0x01000803].fields()['XTEL'],4)[:3],tuple(round(v,5) for v in vanilla_landing(q)[:3]));n.history(False);self.assertIsNone(a.world.route);n.history(True);self.assertEqual(a.world.route,q);self.assertEqual(errors,[]);n.close()
