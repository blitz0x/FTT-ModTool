import unittest,time
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch
from test_outfit_inspection import scene
from native_animation import UnsafePose
from ftt.characters.outfit_animation_inspection import scan_clip

class AnimatedInspectionTests(unittest.TestCase):
    def scan(self, count=3, cancel=None, fail=False):
        bases=(scene(False),scene(False));rig=SimpleNamespace(clip=SimpleNamespace(duration=2.,skipped=['track']))
        def pose(r,b,w,t,*args):
            if fail or t==1:raise UnsafePose('bad edge')
            return (scene(False),scene(t>0,t>0))
        with patch('ftt.characters.outfit_animation_inspection.comparison_pose',side_effect=pose):
            return scan_clip(bases,rig,'walk',[],count,cancel=cancel)
    def test_animated_crossing_and_strain_and_rejected(self):
        report=self.scan();self.assertEqual(report.worst,2);self.assertEqual(report.unsupported,1)
        self.assertEqual([s.time for s in report.samples],[0.,1.,2.]);self.assertTrue(report.samples[1].error)
        a,b=report.samples[2].reports;self.assertEqual((a.crossed,b.crossed,b.stretched),(0,1,1));self.assertTrue(b.points);self.assertTrue(b.stretch_points)
        self.assertFalse(report.samples[0].reports[1].points)
    def test_unsafe_and_cancel(self):
        r=self.scan(fail=True);self.assertIsNone(r.worst);self.assertFalse(r.worst_meshes)
        e=Event();e.set()
        with self.assertRaisesRegex(ValueError,'canceled'):self.scan(cancel=e)
        with self.assertRaisesRegex(ValueError,'2–24'):self.scan(count=25)
    def test_actual_rig_and_reference_unchanged(self):
        from native_animation import Rig,Bone,Clip,REST,bind_comparison,IDENTITY
        bases=(scene(False),scene(False));rig=Rig([Bone('bip01',-1,REST),Bone('hand',0,REST)],Clip(0,1,{'hand':lambda t:((0,-4*t,0),(1,0,0,0),1.)}))
        for m in bases:m.animation_weights=[(('bip01',1.),)]*3+[(('hand',1.),)]*3
        ref=tuple(bases[1].vertices);w=bind_comparison(rig,bases);r=scan_clip(bases,rig,'test',w,3)
        self.assertEqual(r.samples[0].reports[1].crossed,0);self.assertEqual(r.samples[-1].reports[1].crossed,1);self.assertEqual(tuple(bases[1].vertices),ref)
    def test_gui_review_restore_cancel(self):
        import tkinter as tk
        from tkinter import ttk
        from concurrent.futures import ThreadPoolExecutor
        from ftt.characters.character_workshop_ui import CharacterModelView
        from animation_ui import AnimationPreview
        from ftt.characters.outfit_inspection_ui import open_inspection
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('no display')
        try:
            with ThreadPoolExecutor(1) as pool:
                root.models=[CharacterModelView(tk.Canvas(root)) for _ in range(2)];bases=(scene(False),scene(False))
                for v,m in zip(root.models,bases):v.canvas.pack();v.set(m)
                root.model_future=None;root.head_only=tk.BooleanVar(root,value=False);root.character=SimpleNamespace(library=SimpleNamespace(root='.'),female=False);root.studio=SimpleNamespace(app=SimpleNamespace(mesh_executor=pool));root.animation=AnimationPreview(root,ttk.Frame(root))
                def wait(d):
                    end=time.monotonic()+5
                    while d.future and time.monotonic()<end:root.update();time.sleep(.01)
                    self.assertIsNone(d.future)
                d=open_inspection(root);wait(d);cam=root.models[0].camera;state=(cam.yaw,cam.zoom,cam.x,cam.y,cam.z)
                with patch('ftt.characters.outfit_animation_inspection.load_scan',return_value=self.scan()):d.scan_animation();wait(d)
                self.assertEqual(len(d.summary.get_children()),3);self.assertIsNotNone(d.clip_report);self.assertIsNone(root.grab_current())
                d.show_worst();self.assertIs(root.models[1].mesh,d.clip_report.worst_meshes[1]);self.assertEqual(len(root.models[1].fit_points),2);self.assertTrue(root.animation.base)
                root.animation.stop();self.assertIs(root.models[1].mesh,bases[1]);self.assertFalse(root.models[1].fit_points)
                d.show_worst();d.restore_pose();self.assertIs(root.models[1].mesh,bases[1]);self.assertEqual((cam.yaw,cam.zoom,cam.x,cam.y,cam.z),state)
                d.show_worst();d.invalidate();self.assertIs(root.models[1].mesh,bases[1]);self.assertIsNone(d.clip_report)
                with patch('ftt.characters.outfit_animation_inspection.load_scan',return_value=self.scan()):d.scan_animation();wait(d)
                d.show_worst();d.destroy();self.assertIs(root.models[1].mesh,bases[1]);self.assertFalse(root.animation.base)
        finally:root.destroy()
