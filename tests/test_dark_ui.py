import tkinter as tk
from tkinter import ttk
import tempfile, unittest
from pathlib import Path
from design_ui import configure_theme, BG, FG
from dark_dialogs import messagebox,simpledialog,colorchooser,filedialog
from tooltips import Tooltips

class DarkUITests(unittest.TestCase):
    def setUp(self):
        self.root=tk.Tk();self.root.geometry('800x600');configure_theme(self.root);self.root.tooltips=Tooltips(self.root,delay=0);self.root.update();self.addCleanup(self.root.destroy)
    def children(self,w):
        for child in w.winfo_children():yield child;yield from self.children(child)
    def click(self,label):
        def act():
            for w in self.children(self.root):
                if w.winfo_class()=='TButton' and w.cget('text')==label:
                    w.invoke();return
            self.fail('Missing dialog button '+label)
        self.root.after(100,act)
    def test_classic_and_heading_styles(self):
        w=tk.Toplevel(self.root); label=ttk.Label(w,text='Quest stages',style='Section.TLabel');label.pack();frame=ttk.LabelFrame(w,text='Project content');frame.pack();entry=tk.Entry(w);entry.pack();self.root.update()
        self.assertEqual(w.cget('background'),BG);self.assertEqual(entry.cget('foreground'),FG);self.assertTrue(label.cget('image'));self.assertTrue(frame.cget('labelwidget'))
    def test_tooltip_lifecycle(self):
        b=ttk.Button(self.root,text='Save to project');b.pack();self.root.update();tips=self.root.tooltips;self.assertTrue(b.tooltip_text);tips.schedule(b);self.root.update();self.assertTrue(tips.popup.winfo_viewable());self.assertTrue(any(w.winfo_class()=='Label' and 'shared project' in w.cget('text') for w in self.children(tips.popup)));b.destroy();self.root.update();self.assertIsNone(tips.popup)
    def test_confirmation_and_input(self):
        self.click('Yes');self.assertIs(messagebox.askyesno('Test','Proceed?',parent=self.root),True)
        self.click('Cancel');self.assertIsNone(messagebox.askyesnocancel('Test','Proceed?',parent=self.root))
        self.click('OK');self.assertEqual(simpledialog.askstring('Test','Name',initialvalue='Veronica',parent=self.root),'Veronica')
        self.click('Use color');self.assertEqual(colorchooser.askcolor('#79b7d6',parent=self.root),((121,183,214),'#79b7d6'))
    def test_hair_swatches_and_cancel(self):
        errors=[]
        def choose():
            try:
                widgets=list(self.children(self.root))
                swatch=next(w for w in widgets if w.winfo_class()=='TButton' and w.cget('text')=='Copper')
                self.assertTrue(swatch.winfo_viewable());self.assertTrue(swatch.cget('image'))
                self.assertFalse(any(w.winfo_ismapped() for w in widgets if w.winfo_class()=='TSpinbox'))
                swatch.invoke();self.assertEqual(swatch.cget('style'),'Accent.TButton')
                next(w for w in widgets if w.winfo_class()=='TButton' and w.cget('text')=='Use color').invoke()
            except Exception as exc:
                errors.append(exc);self.root.grab_current().destroy()
        self.root.after(100,choose)
        self.assertEqual(colorchooser.askcolor('#000000',parent=self.root,title='NPC hair color'),((182,87,41),'#b65729'))
        self.assertFalse(errors,errors)
        self.click('Cancel');self.assertEqual(colorchooser.askcolor('#000000',parent=self.root,title='NPC hair color'),(None,None))
    def test_custom_color_and_reset(self):
        errors=[]
        def choose():
            try:
                widgets=list(self.children(self.root));button=lambda name:next(w for w in widgets if w.winfo_class()=='TButton' and w.cget('text')==name)
                button('Red').invoke();button('Reset to original').invoke()
                next(w for w in widgets if w.winfo_class()=='TCheckbutton' and w.cget('text')=='Custom color (advanced)').invoke();self.root.update_idletasks()
                entry=next(w for w in widgets if w.winfo_class()=='TEntry');self.assertTrue(entry.winfo_ismapped());self.assertEqual(entry.get(),'#123456')
                entry.delete(0,'end');entry.insert(0,'#a1b2c3');self.assertEqual([w.get() for w in widgets if w.winfo_class()=='TSpinbox'],['161','178','195'])
                button('Use color').invoke()
            except Exception as exc:
                errors.append(exc);self.root.grab_current().destroy()
        self.root.after(100,choose)
        self.assertEqual(colorchooser.askcolor('#123456',parent=self.root),((161,178,195),'#a1b2c3'));self.assertFalse(errors,errors)
    def test_file_picker(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'example.json').write_text('{}')
            self.click('Open');self.assertEqual(filedialog.askopenfilename(parent=self.root,initialdir=td,initialfile='example.json',filetypes=[('JSON','*.json')]),str(p/'example.json'))
            self.click('Save');self.assertEqual(filedialog.asksaveasfilename(parent=self.root,initialdir=td,initialfile='new',defaultextension='.json'),str(p/'new.json'))
            self.click('Select folder');self.assertEqual(filedialog.askdirectory(parent=self.root,initialdir=td),td)
            self.click('Cancel');self.assertEqual(filedialog.askopenfilename(parent=self.root,initialdir=td),'')
