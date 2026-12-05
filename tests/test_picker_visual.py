import tkinter as tk
from tkinter import ttk
import time, unittest
from unittest.mock import patch, Mock
from core import Master, World, group, record, z, fid
import test_core
from test_gpu import dds
from meshes import Mesh
from interiors import new_cell
from test_door_network import door
from picker_visual import AssetInspector, record_texture
from records import Index
from direct_view import DirectView

class PickerRegression(unittest.TestCase):
    def setUp(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);self.f=f
        path=f.m.path;path.write_bytes(path.read_bytes()+group(0,'LTEX',record('LTEX',0x110,[('EDID',z('Dirt')),('TNAM',fid(0x120))]))+group(0,'TXST',record('TXST',0x120,[('EDID',z('DirtSet')),('TX00',z('Landscape\\Dirt.dds'))])))
        folder=f.root/'textures'/'landscape';folder.mkdir(parents=True);(folder/'dirt.dds').write_bytes(dds()[:80]+__import__('struct').pack('<I',4)+dds()[84:]);self.master=Master(path)
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):self.a=App(f.root/'prefs.json')
        self.addCleanup(self.a.destroy);self.errors=[];self.a.report_callback_exception=lambda *e:self.errors.append(e);self.a.game_master=self.master;self.a.world=World(size=1);self.a.sync();self.a.update()
    def descendants(self,w):
        for c in w.winfo_children():yield c;yield from self.descendants(c)
    def pump(self,predicate):
        end=time.monotonic()+4
        while time.monotonic()<end:
            self.a.update()
            if predicate():return True
            time.sleep(.03)
        return False
    def test_picker_preview_repeat_and_accept(self):
        a=self.a;got=[];d=a.choose('Choose landscape paint material',{'LTEX'},got.append);a.update();ins=next(c for c in self.descendants(d) if isinstance(c,AssetInspector));lb=next(c for c in self.descendants(d) if isinstance(c,tk.Listbox));i=next(i for i in range(lb.size()) if 'Dirt [' in lb.get(i));lb.selection_set(i);lb.event_generate('<<ListboxSelect>>');self.assertTrue(self.pump(lambda:ins.photo is not None));self.assertEqual(ins.heading.get(),'2D texture inspector');self.assertIn('textures/landscape/dirt.dds',ins.detail.get());ins.repeat.set(True);ins.refresh();self.assertEqual(ins.photo.width(),192);self.assertEqual(ins.photo.height(),192);next(c for c in self.descendants(d) if isinstance(c,ttk.Button) and c.cget('text')=='Use selected').invoke();self.assertEqual(got[0].id,0x110);self.assertTrue(ins.closed);self.assertEqual(self.errors,[])
    def test_record_texture(self):
        i=Index([self.f.m.path]);r=i.by_key['falloutnv.esm',0x110];self.assertEqual(record_texture(i,r),'textures/landscape/dirt.dds');self.assertEqual(record_texture(i,i.by_key['falloutnv.esm',0x120]),'textures/landscape/dirt.dds');d=tk.Toplevel(self.a);ins=AssetInspector(d,self.a,lambda:r,index=i);ins.pack(fill='both',expand=True);self.assertTrue(self.pump(lambda:ins.photo is not None));d.destroy();self.assertEqual(self.errors,[])
    def test_focus_interior_door(self):
        a=self.a;c=new_cell(a.world,'Room');c['objects']=[door(0,4000,4000)];a.world.interiors.append(c);a.ensure_mesh_library();a.mesh_cache[0x102]=(Mesh([(-20,-5,0),(20,5,100),(20,-5,100)],[(0,1,2)]),'');a.focus_door((c['slot'],0));a.update();self.assertEqual(a.interior_window.obj_slot,0);self.assertGreater(a.interior_window.camera.zoom,0);self.assertEqual(self.errors,[])
    def test_native_repaint_deferred(self):
        v=DirectView.__new__(DirectView);v.canvas=Mock();v.redraw=Mock();v.closed=False;v.visible=True;v.repaint_pending=True;v.poll_repaint();v.redraw.assert_called_once();self.assertFalse(v.repaint_pending);v.canvas.after.assert_called_once();v.closed=True;v.poll_repaint();v.redraw.assert_called_once()
