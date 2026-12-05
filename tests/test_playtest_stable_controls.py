import tkinter as tk
from tkinter import ttk
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch
from design_ui import ScrollPanel, configure_theme
from core import World
from nvforever_playtest_ui import open_playtest


def descendants(w):
    for c in w.winfo_children():
        yield c
        yield from descendants(c)


def mouse_click(root,b):
    x,y=b.winfo_width()//2,b.winfo_height()//2
    b.event_generate('<Motion>',x=x,y=y,warp=True);root.update()
    b.event_generate('<Enter>',x=x,y=y);root.update()
    b.event_generate('<ButtonPress-1>',x=x,y=y);root.update()
    b.event_generate('<ButtonRelease-1>',x=x,y=y);root.update()


class StableControlsTests(unittest.TestCase):
    def setUp(self):
        self.root=tk.Tk();self.addCleanup(self.root.destroy)
        self.root.geometry('360x180+20+20');configure_theme(self.root);self.root.update()

    def test_focus_events_never_scroll_even_without_pointer_over_button(self):
        root=self.root;panel=ScrollPanel(root);panel.pack(fill='both',expand=True)
        ttk.Frame(panel.content,height=165).pack(fill='x');calls=[]
        b=ttk.Button(panel.content,text='Build & start test game',command=lambda:calls.append(1));b.pack(fill='x')
        ttk.Frame(panel.content,height=400).pack(fill='x');panel.bind_children();root.update()
        panel.canvas.yview_moveto(0);root.update();offset=panel.canvas.canvasy(0);top=b.winfo_rooty()
        self.assertLess(top+3,panel.canvas.winfo_rooty()+panel.canvas.winfo_height())
        self.assertGreater(top+b.winfo_height(),panel.canvas.winfo_rooty()+panel.canvas.winfo_height())
        # No pointer-location heuristic: delayed or programmatic focus must not scroll.
        panel.canvas.event_generate('<Motion>',x=5,y=5,warp=True);root.update()
        b.event_generate('<FocusIn>');root.update();self.assertEqual(panel.canvas.canvasy(0),offset)
        b.event_generate('<Motion>',x=25,y=3,warp=True);root.update()
        b.event_generate('<ButtonPress-1>',x=25,y=3);root.update()
        b.event_generate('<FocusIn>');root.update();self.assertEqual(b.winfo_rooty(),top)
        b.event_generate('<ButtonRelease-1>',x=25,y=3);root.update();self.assertEqual(calls,[1])

    def test_actual_launcher_first_click_builds_and_launches(self):
        root=self.root
        with TemporaryDirectory() as tmp:
            p=Path(tmp);root.preferences_path=p/'settings.json';root.project=p/'Skip Intro.json';root.world=World(size=1)
            root.game_master=SimpleNamespace(path=p/'FalloutNV.esm',data_dir=p);root.status=tk.StringVar(root)
            for name in ('character_save_ready','publish_ready','require_master','confirm_export_selection','save','end_stroke','finish_edit','settings'):
                setattr(root,name,Mock(return_value=True))
            backend=Mock();backend.home=p;backend.transition_info.return_value=None
            backend.publish.return_value=({'published_resources':0,'project_revision':'a'*64,'plugin_sha256':'b'*64},p,'Test.esp')
            proc=Mock();proc.pid=123;proc.poll.return_value=None;log=p/'launch.log';log.write_text('')
            backend.launch.return_value=(proc,log,['FalloutNV.esm','Test.esp'])
            with patch('nvforever_playtest_ui.DirectPlaytest',return_value=backend),patch('nvforever_playtest_ui.run_job',side_effect=lambda d,a,t,fn:fn(None)),patch('nvforever_playtest_ui.messagebox.showerror') as error:
                for scale in (1.0,1.33,1.67):
                    root.tk.call('tk','scaling',scale)
                    d=open_playtest(root);root.update();d.focus_force();root.update()
                    self.assertFalse(any(isinstance(w,(ScrollPanel,tk.Canvas,ttk.Scrollbar)) for w in descendants(d)))
                    b=next(w for w in descendants(d) if isinstance(w,ttk.Button) and w.cget('text')=='Build & start test game')
                    d.geometry('200x200');root.update();self.assertGreaterEqual(d.winfo_height(),d.minsize()[1])
                    self.assertGreaterEqual(b.winfo_rooty(),d.winfo_rooty());self.assertLessEqual(b.winfo_rooty()+b.winfo_height(),d.winfo_rooty()+d.winfo_height())
                    # Click real widget, not Button.invoke(). No scroll target to move.
                    xy=(b.winfo_rootx(),b.winfo_rooty());mouse_click(root,b)
                    self.assertEqual((b.winfo_rootx(),b.winfo_rooty()),xy)
                    backend.executable.assert_called_once_with('engine');backend.publish.assert_called_once();backend.launch.assert_called_once()
                    self.assertEqual(backend.launch.call_args.args[2],'engine');error.assert_not_called()
                    backend.reset_mock();root.native_playtest_process=None;d.destroy();root.update()
