"""Modeless preset chooser. Placement is performed in the owning paint studio."""
import io
import tkinter as tk
from tkinter import ttk
from dark_dialogs import colorchooser
from PIL import Image
from ftt.materials.paint_presets import PRESETS, Stamp, render_mask
from window_policy import EditorWindow

class PresetWindow(EditorWindow):
    def __init__(self,studio):
        super().__init__(studio);self.studio=studio;self.title('Face makeup, scars & tattoos');self.geometry('460x390');self.minsize(410,340)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Choose a preset',style='Section.TLabel').pack(anchor='w')
        spec=studio.stamp_spec;self.name=tk.StringVar(self,value=spec.name if spec else next(iter(PRESETS)))
        c=ttk.Combobox(f,textvariable=self.name,values=tuple(PRESETS),state='readonly');c.pack(fill='x',pady=5);c.bind('<<ComboboxSelected>>',self.defaults)
        for seq in ('<MouseWheel>','<Button-4>','<Button-5>'):c.bind(seq,lambda e:'break')
        self.color=tk.StringVar(self);self.scale=tk.StringVar(self);self.angle=tk.StringVar(self);self.opacity=tk.StringVar(self)
        fields=ttk.Frame(f);fields.pack(fill='x',pady=4)
        for i,(label,var) in enumerate([('Width (% of UV texture)',self.scale),('Rotation (degrees)',self.angle),('Opacity (%)',self.opacity)]):
            ttk.Label(fields,text=label).grid(row=i,column=0,sticky='w',pady=3);ttk.Entry(fields,textvariable=var,width=12).grid(row=i,column=1,sticky='w',padx=8)
        ttk.Label(fields,text='Color').grid(row=3,column=0,sticky='w',pady=3);self.swatch=tk.Button(fields,width=11,command=self.pick_color,relief='flat');self.swatch.grid(row=3,column=1,sticky='w',padx=8)
        self.preview=tk.Canvas(f,bg='#10151b',height=100,highlightthickness=0);self.preview.pack(fill='both',expand=True,pady=5);self.photo=None
        self.message=tk.StringVar(self,value='');ttk.Label(f,textvariable=self.message,wraplength=400,style='Hint.TLabel').pack(anchor='w')
        ttk.Label(f,text='Click the head or UV view to place. Mirror uses the main studio mirror setting. Each click creates a layer.',wraplength=400).pack(anchor='w',pady=5)
        buttons=ttk.Frame(f);buttons.pack(fill='x');ttk.Button(buttons,text='Close',command=self.destroy).pack(side='right');ttk.Button(buttons,text='Ready to place',style='Accent.TButton',command=self.arm).pack(side='right',padx=6)
        if spec:
            self.color.set('#%02x%02x%02x'%spec.color);self.scale.set(f'{spec.scale*100:g}');self.angle.set(f'{spec.angle:g}');self.opacity.set(str(spec.opacity));self.refresh()
        else:self.defaults()
        for var in (self.color,self.scale,self.angle,self.opacity):var.trace_add('write',lambda *_:self.refresh())
        self.preview.bind('<Configure>',lambda e:self.refresh())
    def defaults(self,e=None):
        color,scale,opacity=PRESETS[self.name.get()];self.color.set(color);self.scale.set(f'{scale*100:g}');self.angle.set('0');self.opacity.set(str(opacity));self.refresh()
    def pick_color(self):
        _,h=colorchooser.askcolor(color=self.color.get(),parent=self,title='Preset color')
        if h:self.color.set(h)
    def spec(self):
        color=self.color.get();spec=Stamp(self.name.get(),tuple(int(color[i:i+2],16) for i in (1,3,5)),float(self.scale.get())/100,float(self.angle.get()),int(self.opacity.get()));spec.validate();return spec
    def refresh(self):
        try:
            from dataclasses import replace
            spec=self.spec();self.swatch.configure(bg=self.color.get(),activebackground=self.color.get());m=render_mask(replace(spec,scale=.45),300);m.thumbnail((max(20,self.preview.winfo_width()-12),max(20,self.preview.winfo_height()-8)),Image.Resampling.LANCZOS)
            bg=Image.new('RGB',m.size,(183,139,119));bg.paste(spec.color,(0,0,m.width,m.height),m);buf=io.BytesIO();bg.save(buf,format='PPM');self.photo=tk.PhotoImage(master=self.preview,data=buf.getvalue(),format='PPM');self.preview.delete('all');self.preview.create_image(self.preview.winfo_width()//2,self.preview.winfo_height()//2,image=self.photo);self.message.set('Preview shows color and rotation; actual width is set above.')
        except (ValueError,TypeError,OverflowError,tk.TclError):self.message.set('Enter width 0.5–50%, rotation −180–180°, opacity 1–100%.')
    def arm(self):
        try:spec=self.spec()
        except (ValueError,OverflowError):self.message.set('Correct the preset values before placing.');return
        self.studio.stamp_spec=spec;self.studio.tool.set('Stamp');self.studio.change_tool();self.destroy();self.studio.lift();self.studio.focus_set()
