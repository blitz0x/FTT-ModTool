import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np


class FaceSelectionCameraTests(unittest.TestCase):
    def test_selection_redraw_without_another_click(self):
        from test_asset_workshop import WorkshopTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        from pbr_library import Library
        from test_material_brush import material
        from test_asset_materials import color
        from ftt.materials.material_paint_tools import hit_face
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);f.src.write_bytes(color((200,30,20,255)))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            lib=Library(Path(a.preferences_path).parent/'MaterialLibrary');lib.save('Example',material());a.game_master=f.f.m;a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx;s.selected=f.row;w=s.asset_workshop();a.update();p=w.open_material_brush();a.update()
            def wait_highlight(ids):
                deadline=time.monotonic()+5
                while time.monotonic()<deadline:
                    a.update()
                    key=p.projection_camera()[1]
                    if p.selection_photo_key==(key,frozenset(ids)) and p.canvas.find_withtag('face_selection_overlay'):
                        self.assertEqual(p.projection_key,key)
                        self.assertEqual(p.selected_faces,ids)
                        # Ensure the selected surface is actually visible in the fixture.
                        self.assertTrue(np.isin(p.projection.owner,list(ids)).any())
                        return
                    time.sleep(.015)
                self.fail('No current-camera selection highlight without another click')
            for tool in ('Select Face','Select Island'):
                p.set_view('Top');a.update();p.set_select_tool(tool)
                # Select by clicking a visible pixel, rather than relying on a
                # particular screen resolution or top-level window size.
                projection=p.project();ys,xs=np.nonzero(projection.paintable_pixels);self.assertTrue(len(xs))
                n=len(xs)//2;x,y=int(xs[n]),int(ys[n]);face=hit_face(projection,x,y)
                p.press(SimpleNamespace(x=x,y=y,state=0));p.release();a.update()
                ids=set(p.selected_faces);self.assertEqual(ids,{face} if tool=='Select Face' else set(p.face_groups.island(face)))
                selection=p.selection;mask=selection.mask(p.doc.image.size).tobytes();wait_highlight(ids)
                # Keep the right button held past the debounce timer, then
                # release: the highlight must update even without a left click.
                p.canvas.event_generate('<Button-3>',x=100,y=100)
                p.canvas.event_generate('<B3-Motion>',x=130,y=90);a.update();wait_highlight(ids)
                p.canvas.event_generate('<B3-Motion>',x=145,y=85)
                p.canvas.event_generate('<ButtonRelease-3>',x=145,y=85);a.update();wait_highlight(ids)
                for event,kwargs in [('<MouseWheel>',dict(x=100,y=100,delta=120)),('<Button-2>',dict(x=100,y=100)),('<B2-Motion>',dict(x=115,y=115)),('<ButtonRelease-2>',dict(x=115,y=115))]:
                    p.canvas.event_generate(event,**kwargs);a.update()
                wait_highlight(ids)
                p.set_view('Top');a.update();wait_highlight(ids)
                self.assertIs(p.selection,selection);self.assertEqual(p.selection.mask(p.doc.image.size).tobytes(),mask)
                p.clear_selection();a.update();self.assertFalse(p.canvas.find_withtag('face_selection_overlay'));self.assertIsNone(p.selection_photo_key)
            p.destroy();w.destroy();s.close();a.update()
        finally:a.destroy()
