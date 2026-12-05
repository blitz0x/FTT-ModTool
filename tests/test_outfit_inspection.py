import unittest,time
from threading import Event
from types import SimpleNamespace
from meshes import Mesh
from ftt.characters.character_preview import Piece,combine
from ftt.characters.outfit_inspection import snapshot,compare,inspect,skin_path


def scene(cross=True,stretch=False):
    # XY garment, vertical skin crosses interior of garment, or is separated.
    g=Mesh([(0,0,0),(6 if stretch else 2,0,0),(0,2,0)],[(0,1,2)],parts=[(0,1,'textures/armor/test.dds')])
    y=0 if cross else 4
    skin=Mesh([(.5,.5+y,-1),(.5,.5+y,1),(.5,1+y,1)],[(0,1,2)])
    c=SimpleNamespace(shape_values={})
    return combine(c,[Piece('Inventory outfit: Test',g),Piece('Left hand',skin)])[0]

class FitInspectionTests(unittest.TestCase):
    def test_intersections_and_strain(self):
        a,b=compare(snapshot(scene(False)),snapshot(scene(True,True)))
        self.assertTrue(a.complete and b.complete);self.assertEqual((a.crossed,b.crossed),(0,1));self.assertEqual(b.stretched,1);self.assertTrue(b.strain_checked);self.assertEqual(len(b.points),1)
    def test_coplanar_or_endpoint_contact_not_crossing(self):
        from ftt.characters.outfit_inspection import crossing
        a=((0,0,0),(2,0,0),(0,2,0));self.assertIsNone(crossing(a,a));self.assertIsNone(crossing(a,((0,0,0),(-1,-1,1),(-1,-1,-1))))
    def test_embedded_skin_and_partial(self):
        c=SimpleNamespace(shape_values={});m=scene();g=Mesh(m.vertices,m.faces,parts=[(0,1,'textures/armor/test.dds'),(1,1,'textures/characters/female/upperbodyfemale.dds')]);merged=combine(c,[Piece('Inventory outfit: test',g)])[0];s=snapshot(merged);self.assertEqual((len(s.garments),len(s.skin)),(1,1));self.assertEqual(inspect(s).crossed,1);self.assertFalse(inspect(s,max_pairs=0).complete)
        self.assertFalse(skin_path('textures/armor/skin.dds'));self.assertTrue(skin_path('textures/custom.dds',{'textures/custom.dds'}))
    def test_cancel_and_no_outfit(self):
        e=Event();e.set()
        with self.assertRaisesRegex(ValueError,'canceled'):inspect(snapshot(scene()),e)
        with self.assertRaisesRegex(ValueError,'body outfit'):snapshot(Mesh([],[]))
    def test_gui_scan_and_invalidation(self):
        import tkinter as tk
        from concurrent.futures import ThreadPoolExecutor
        from ftt.characters.outfit_inspection_ui import open_inspection
        from ftt.characters.character_workshop_ui import CharacterModelView
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('no display')
        try:
            with ThreadPoolExecutor(1) as pool:
                root.models=[CharacterModelView(tk.Canvas(root)) for _ in range(2)]
                for v,m in zip(root.models,(scene(False),scene(True,True))):v.canvas.pack();v.set(m)
                root.model_future=None;root.head_only=tk.BooleanVar(root,value=False);root.animation=SimpleNamespace(running=False,base=[]);root.studio=SimpleNamespace(app=SimpleNamespace(mesh_executor=pool))
                d=open_inspection(root);end=time.monotonic()+5
                while d.future and time.monotonic()<end:root.update();time.sleep(.01)
                self.assertIsNotNone(d.report);self.assertEqual(len(root.models[1].fit_points),2);self.assertIsNone(root.grab_current());self.assertIs(open_inspection(root),d)
                d.show.set(False);d.overlay();self.assertFalse(root.models[1].fit_points);d.show.set(True);d.overlay();self.assertTrue(root.models[1].fit_points)
                d.invalidate();self.assertFalse(root.models[1].fit_points);self.assertIsNone(d.report);d.destroy();self.assertIsNone(root.fit_inspector)
        finally:root.destroy()
