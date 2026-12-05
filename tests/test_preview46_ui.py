import tkinter as tk
from tkinter import ttk
import unittest,time
from design_ui import configure_theme,ScrollPanel,ACC,BORDER
from dark_dialogs import messagebox

class SharedUITests(unittest.TestCase):
    def setUp(self):
        self.root=tk.Tk();self.addCleanup(self.root.destroy);self.root.geometry('500x350');configure_theme(self.root);self.root.update()
    def settle(self,p):
        for _ in range(8):self.root.update();time.sleep(.02)
        p.layout();self.root.update();p.canvas.yview_moveto(0);self.root.update()
    def panel(self):
        p=ScrollPanel(self.root);p.pack(fill='both',expand=True);return p
    def test_keyboard_focus_reveals_offscreen_entry(self):
        p=self.panel()
        first=ttk.Entry(p.content);first.pack()
        for i in range(90):ttk.Label(p.content,text=f'Field {i}').pack()
        e=ttk.Entry(p.content);e.pack();p.bind_children();self.settle(p)
        self.assertLess(p.canvas.yview()[1],1)
        self.root.focus_force();first.focus_set();self.root.update()
        e.event_generate('<FocusIn>');self.root.update();self.assertEqual(p.canvas.yview()[0],0)
        first.event_generate('<KeyPress-Tab>');self.root.update();self.assertIs(self.root.focus_get(),e)
        self.assertAlmostEqual(p.canvas.yview()[1],1,delta=.02)
    def test_list_wheel_remains_native(self):
        p=self.panel();l=tk.Listbox(p.content,height=4);l.pack()
        for i in range(80):l.insert('end',str(i))
        for i in range(90):ttk.Label(p.content,text=str(i)).pack()
        p.bind_children();self.settle(p);before=p.canvas.yview()
        l.event_generate('<Button-5>');self.root.update();self.assertGreater(l.yview()[0],0);self.assertEqual(p.canvas.yview(),before)
        p.content.event_generate('<Button-5>');self.root.update();self.assertGreater(p.canvas.yview()[0],0)
    def test_nested_panel_owns_its_wheel(self):
        outer=self.panel();inner=ScrollPanel(outer.content);inner.pack(fill='x');inner.canvas.configure(height=100)
        for i in range(20):ttk.Label(inner.content,text=str(i)).pack()
        for i in range(25):ttk.Label(outer.content,text=str(i)).pack()
        inner.bind_children();outer.bind_children();self.settle(outer);self.settle(inner);before=outer.canvas.yview()
        inner.content.event_generate('<Button-5>');self.root.update();self.assertGreater(inner.canvas.yview()[0],0);self.assertEqual(outer.canvas.yview(),before)
    def test_focus_colors(self):
        s=ttk.Style(self.root)
        for name in ('TButton','Accent.TButton','TEntry','TCombobox','TSpinbox'):
            self.assertEqual(s.lookup(name,'bordercolor',('focus',)),ACC)
            self.assertEqual(s.lookup(name,'bordercolor',('focus','disabled')),BORDER)
    def test_confirmation_alignment_and_safe_default(self):
        errors=[]
        def check():
            d=self.root.grab_current()
            try:
                def descendants(w):
                    for c in w.winfo_children():yield c;yield from descendants(c)
                buttons=[w for w in descendants(d) if isinstance(w,ttk.Button)]
                self.assertEqual(buttons[0].master.pack_info()['anchor'],'e')
                no=next(w for w in buttons if w.cget('text')=='No');self.assertEqual(no.cget('style'),'Accent.TButton');no.invoke()
            except BaseException as e:errors.append(e);d.destroy()
        self.root.after(150,check);self.assertFalse(messagebox.askyesno('Confirm','Remove this entry?',parent=self.root));self.assertFalse(errors,errors)
