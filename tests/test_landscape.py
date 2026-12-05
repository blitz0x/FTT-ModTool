import unittest, tempfile, struct, json
from pathlib import Path
from unittest.mock import patch
from core import World, Entry, export, walk, fields, land_parts, fid
from landscape import dab, layer_parts, validate_paint, vertex_color, MAX_LAYERS
from gpu_view import terrain_mesh
from viewport import TerrainView
from app import App
import test_core


def read_quad(parts, quadrant):
    out={};active=None
    for k,v in parts:
        if k=='ATXT':
            tex,q,_,layer=struct.unpack('<IBBh',v);active=(tex,layer) if q==quadrant else None
        elif k=='VTXT' and active is not None:
            out[active[0]]={pos:a for pos,a in struct.iter_unpack('<H2xf',v)}
    return out

class LandscapeTests(unittest.TestCase):
    def test_brush_blend_and_erase(self):
        w=World(size=1,relief=0);p=(2048,2048);k=str(16*w.n+16)
        dab(w,p,512,20,100);self.assertEqual(w.paint[k],{'100':255})
        dab(w,p,512,10,101);self.assertEqual(w.paint[k],{'100':127,'101':128});validate_paint(w)
        self.assertLess(w.paint[str(16*w.n+18)]['100'],127)
        dab(w,p,512,20,0);self.assertNotIn(k,w.paint)
    def test_shared_edges_and_alpha(self):
        w=World(size=2,relief=0);dab(w,(4096,2048),512,20,100);dab(w,(4096,2048),512,10,101)
        a=read_quad(layer_parts(w,0,0,99),1);b=read_quad(layer_parts(w,1,0,99),0)
        for tex in (100,101):
            for y in range(17):self.assertAlmostEqual(a[tex].get(y*17+16,0),b[tex].get(y*17,0))
        self.assertAlmostEqual(a[100][288],1);self.assertAlmostEqual(a[101][288],128/255)
        c=read_quad(layer_parts(w,0,0,99),3);self.assertAlmostEqual(c[101][16],a[101][288])
    def test_export_and_reject_unknown(self):
        f=test_core.Tests();f.setUp()
        try:
            f.m.entries[0x110]=Entry(0x110,'LTEX','Dirt','');w=World(size=1,relief=0);p=f.root/'Paint.esm';export(w,f.m,p)
            old=p.read_bytes();dab(w,(1000,1000),512,20,0x110);export(w,f.m,p)
            land=next(r for r in walk(p.read_bytes()) if r.typ=='LAND');parts=list(fields(land.data()));self.assertTrue(any(k=='ATXT' for k,v in parts));self.assertIn(fid(0x110),dict(parts)['VTEX']);self.assertNotEqual(old,p.read_bytes())
            dab(w,(2000,2000),256,20,0x111)
            with self.assertRaisesRegex(ValueError,'vanilla LTEX'):export(w,f.m,p)
        finally:f.tearDown()
    def test_layer_cap_and_validation(self):
        w=World(size=1,relief=0)
        for i in range(MAX_LAYERS):dab(w,(128+i*400,128),128,20,100+i)
        before=json.dumps(w.paint)
        with self.assertRaises(ValueError):dab(w,(3500,3500),128,20,999)
        self.assertEqual(json.dumps(w.paint),before);validate_paint(w)
        w.paint['-1']={'100':255}
        with self.assertRaises(ValueError):w.validate()
    def test_view_color_cache(self):
        w=World(size=1,relief=0);v=TerrainView();v.reset(w);c=v.camera;c.width=600;c.height=600
        colors={100:(200,10,10)};color=lambda _: '#808080';b=v.elevation_bounds(w);a=terrain_mesh(w,c,color,b,v.terrain_cache,colors)
        dab(w,(2048,2048),512,20,100);v.invalidate_terrain();m=terrain_mesh(w,c,color,b,v.terrain_cache,colors);i=m.vertices.index((2048,2048,512));self.assertEqual(m.colors[i],(200/255,10/255,10/255));self.assertIsNot(a,m)
    def test_gui_history_and_recovery(self):
        f=test_core.Tests();f.setUp();a=App(f.root/'settings.json')
        try:
            f.m.entries[0x110]=Entry(0x110,'LTEX','Dirt','');a.game_master=f.m;a.world=World(size=1,relief=0);a.mode.set('Map');a.sync();a.paint_palette=[0x110];a.paint_material=0x110;a.refresh_paint_panel();a.save_paint_palette();a.activate_paint('Paint');a.start_paint((2000,2000));a.paint_dab((2100,2100));a.end_stroke();self.assertEqual(len(a.undo),1);before=json.dumps(a.world.paint);self.assertNotEqual(before,'{}');a.undo_action();self.assertFalse(a.world.paint);a.redo_action();self.assertEqual(json.dumps(a.world.paint),before);self.assertTrue(a.autosave())
        finally:a.destroy()
        b=App(f.root/'settings.json')
        try:self.assertEqual(json.dumps(b.world.paint),before);self.assertEqual(b.paint_palette,[0x110])
        finally:b.destroy();f.tearDown()
