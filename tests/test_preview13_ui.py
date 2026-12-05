"""Desktop UI regressions: font metrics, modal overflow, keyboard choices and idle callbacks."""
import tempfile, unittest, tkinter as tk
from tkinter import ttk,font
from pathlib import Path
from unittest.mock import patch
from design_ui import configure_theme
from dark_dialogs import modal,messagebox

class UIAudit(unittest.TestCase):
    def setUp(self):
        self.root=tk.Tk();self.addCleanup(self.root.destroy);self.root.geometry('800x600');configure_theme(self.root);self.root.update()
    def test_tree_rows_follow_large_font(self):
        self.root.tk.call('tk','scaling',2.5);style=configure_theme(self.root)
        lines=font.Font(root=self.root,family='Segoe UI',size=10).metrics('linespace')
        self.assertGreaterEqual(int(style.lookup('Treeview','rowheight')),lines+4)
    def test_oversize_dialog_scroll_and_keyboard_reveal(self):
        errors=[];seen={}
        def build(d,f,finish):
            ttk.Label(f,text='Wide content',width=100).pack()
            for i in range(22):ttk.Label(f,text=f'Field {i}').pack()
            button=ttk.Button(f,text='Finish',command=lambda:finish('done'));button.pack();seen.update(d=d,f=f,button=button)
            return button
        def check():
            d=seen['d'];f=seen['f'];b=seen['button'];c=f.master
            try:
                d.update();self.assertLessEqual(d.winfo_width(),500);self.assertLessEqual(d.winfo_height(),350)
                self.assertLess(c.yview()[1]-c.yview()[0],1);self.assertLess(c.xview()[1]-c.xview()[0],1)
                b.focus_force();b.event_generate('<FocusIn>');d.update()
                self.assertAlmostEqual(c.yview()[1],1,delta=.06)
                b.event_generate('<Return>')
            except BaseException as e:errors.append(e);d.destroy()
        self.root.after(180,check)
        with patch('window_policy.monitor_work_area',return_value=(0,0,500,350)):
            self.assertEqual(modal(self.root,'Oversize',build),'done',errors)
        self.assertFalse(errors)
    def test_confirmation_keyboard_uses_focused_button(self):
        def choose():
            d=self.root.grab_current()
            def descend(w):
                for c in w.winfo_children():yield c;yield from descend(c)
            yes=next(w for w in descend(d) if isinstance(w,ttk.Button) and w.cget('text')=='Yes')
            yes.focus_force();yes.event_generate('<Return>')
        self.root.after(120,choose)
        self.assertTrue(messagebox.askyesno('Confirm','Proceed?',parent=self.root))

class DeferredLocationTests(unittest.TestCase):
    def test_resume_is_coalesced_cancelled_and_visibility_guarded(self):
        from app import App
        with tempfile.TemporaryDirectory() as td:
            with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(Path(td)/'settings.json')
            try:
                a.select_workflow('World Builder',remember=False);loc=a.locations
                with patch.object(loc,'resume') as resume:
                    loc.queue_resume();first=loc._resume_timer;loc.queue_resume();self.assertEqual(first,loc._resume_timer)
                    loc.cancel_resume();a.update_idletasks();resume.assert_not_called()
                    loc.queue_resume();a.update_idletasks();resume.assert_called_once();self.assertIsNone(loc._resume_timer)
                    resume.reset_mock();loc.queue_resume();a.workflows.active='Home';a.update_idletasks();resume.assert_not_called()
                    loc.queue_resume();token=loc._resume_timer
                    self.assertIn(token,a.tk.splitlist(a.tk.call('after','info')))
                    a.destroy();a=None;self.assertIsNone(loc._resume_timer)
            finally:
                if a is not None:a.destroy()
