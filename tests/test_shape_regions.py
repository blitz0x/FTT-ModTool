import json, math, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from ftt.characters.body_studio import ShapeFrame, validated_regions, validated_masks, preset, read_preset, shape_frames, piece_vertices
from ftt.characters.character_preview import Piece, load_pieces, resolved_pieces, combine
from meshes import Mesh, MeshLibrary, parse_nif
from ftt.projects.project_characters import capture, restore, dec
from ftt.characters.character_workshop import Character
import test_project_characters

class RegionTests(unittest.TestCase):
    def setUp(self):
        self.vertices=[(x,y,z) for z in (0,16.5,35.5,49,51.5,58,61.5,73.5,81.5,86) for x in (-10,10) for y in (-5,5)]
        self.head=[(-5,0,86),(5,0,100)]
    def frame(self,regions=None,masks=None):return ShapeFrame(self.vertices,head_vertices=self.head,regions=regions,masks=masks)
    def test_moved_band_and_protection(self):
        a=self.frame();b=self.frame({'Waist':[.515,.035]});hip=(10,5,51.5);waist=(10,5,61.5)
        self.assertEqual(a.region_weight(hip,'Waist'),0);self.assertGreater(a.region_weight(waist,'Waist'),0);self.assertGreater(b.region_weight(hip,'Waist'),0);self.assertEqual(b.region_weight(waist,'Waist'),0)
        locked=self.frame({'Waist':[.515,.035]},[['Body',.515,.02]])
        self.assertEqual(locked.deform([hip],{'Waist':100}),[hip]);self.assertEqual(locked.region_weight(hip,'Waist'),0)
        self.assertEqual(b.deform([(10,5,86)],{'Waist':100}),[(10,5,86)])
    def test_directional_depth_controls(self):
        a=self.frame();front=(10,5,58);back=(10,-5,58);rear=(10,-5,49);pelvis=(10,5,49)
        for name,src,protected,direction in [('Abdomen depth',front,back,1),('Glute depth',rear,pelvis,-1)]:
            for value in (100,-100):
                p,q=a.deform([src,protected],{name:value});self.assertGreater((p[1]-src[1])*direction*value,0);self.assertEqual(q,protected);self.assertEqual((p[0],p[2]),(src[0],src[2]))
    def test_preset_roundtrip_and_validation(self):
        d=preset({'Waist':60,'Glute depth':-25},{'Waist':[.6,.04]},[['Body',.52,.02]])
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'shape.json';p.write_text(json.dumps(d));self.assertEqual(read_preset(p),d)
            p.write_text(json.dumps({**d,'sliders':{'Waist':201}}))
            with self.assertRaises(ValueError):read_preset(p)
        for bad in ({'Waist':[float('nan'),.05]},{'Waist':[.5,0]},{'unknown':[.5,.1]}):
            with self.assertRaises(ValueError):validated_regions(bad)
        with self.assertRaises(ValueError):validated_masks([['Other',.5,.1]])
        with self.assertRaises(ValueError):validated_masks([['Body',.5,.1]]*17)
    def test_face_mask_independent_of_body(self):
        h=ShapeFrame([(x,y,z) for z in (86,92.72,100) for x in (-5,5) for y in (-3,3)],True,masks=[['Body',.48,.2]])
        self.assertGreater(h.region_weight((5,3,92.72),'Cheek width'),0)
        h=ShapeFrame([(x,y,z) for z in (86,92.72,100) for x in (-5,5) for y in (-3,3)],True,masks=[['Face',.48,.2]])
        self.assertEqual(h.region_weight((5,3,92.72),'Cheek width'),0)

class RegionExportTests(unittest.TestCase):
    def setUp(self):
        f=test_project_characters.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.c=f.c
    def test_preview_matches_custom_region_export(self):
        c=self.c;c.shape_values={'Waist':-185,'Chest':160};c.shape_regions={'Waist':[.515,.04]};c.shape_masks=[['Body',.745,.02]]
        pieces,_=load_pieces(c,None);pieces=resolved_pieces(c,pieces,True);frames=shape_frames(pieces,c.shape_regions,c.shape_masks);body=next(p for p in pieces if p.label=='Upper body');expected=piece_vertices(body,c.shape_values,frames)
        d=capture(c);self.assertFalse(d['error'],d['error']);nifs=[dec(data) for path,data in d['assets'].items() if path.endswith('.nif')];self.assertEqual(len(nifs),1)
        actual=parse_nif(nifs[0]);self.assertEqual(len(actual.vertices),len(expected));self.assertTrue(all(math.dist(a,b)<.0001 for a,b in zip(actual.vertices,expected)));self.assertEqual(actual.faces,body.mesh.faces)
        fresh=Character(c.index,c.row,MeshLibrary(self.f.root));restore(fresh,d);self.assertEqual(fresh.shape_regions,c.shape_regions);self.assertEqual(fresh.shape_masks,c.shape_masks);self.assertEqual(fresh.shape_values,c.shape_values)
    def test_old_draft_defaults(self):
        d=capture(self.c);d.pop('regions');d.pop('masks');fresh=Character(self.c.index,self.c.row,MeshLibrary(self.f.root));restore(fresh,d);self.assertEqual(fresh.shape_regions,{});self.assertEqual(fresh.shape_masks,[])
    def test_region_ui_overlay_and_save(self):
        from app import App
        from ftt.records.record_ui import RecordStudio
        from core import World
        import time
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.f.root/'settings.json')
        try:
            a.world=World(size=1);a.game_master=self.f.m;s=RecordStudio(a,autoload=False);s.index=self.f.idx;s.root=self.f.root;s.selected=self.c.row;w=s.asset_workshop();deadline=time.monotonic()+5
            while w.model_future and time.monotonic()<deadline:a.update();time.sleep(.02)
            w.open_shapes();w.geometry('1100x700');a.update();b=w.shape_window;b.show_weights.set(True);b.select_region('Waist');self.assertTrue(w.models[1].region_points)
            b.edit_regions();a.update();d=next(x for x in w.winfo_children() if isinstance(x,__import__('tkinter').Toplevel));self.assertEqual(d.title(),'Shape influence & protection')
            def children(widget):
                for x in widget.winfo_children():yield x;yield from children(x)
            from tkinter import ttk
            entries=[x for x in children(d) if isinstance(x,ttk.Entry) and not isinstance(x,ttk.Combobox)];self.assertEqual(len(entries),2);entries[0].delete(0,'end');entries[0].insert(0,'51.5');entries[1].delete(0,'end');entries[1].insert(0,'4')
            next(x for x in children(d) if isinstance(x,ttk.Button) and x.cget('text')=='Apply & close').invoke();a.update();self.assertEqual(w.character.shape_regions,{'Waist':[.515,.04]});self.assertTrue(w.models[1].region_points)
            b.vars['Waist'].set(50);b.apply();self.assertGreater(w.models[1].canvas.winfo_height(),100)
            with patch('ftt.characters.character_workshop_ui.messagebox.askyesno',return_value=True):self.assertTrue(w.save_project());__import__("test_character_save").wait_save(w)
            w.destroy();w=s.asset_workshop();a.update();self.assertEqual(w.character.shape_regions,{'Waist':[.515,.04]});self.assertEqual(w.shape_window.vars['Waist'].get(),50);w.destroy();s.close()
        finally:a.destroy()
