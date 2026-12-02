"""Focused project material adjustment; map authoring stays in Material Studio."""
import base64, io, tkinter as tk
from copy import deepcopy
from tkinter import ttk
from dark_dialogs import messagebox
from window_policy import EditorWindow, hold_owner
from ftt.materials.pbr_materials import SCALARS, NEW_SCALARS, stem, validate_entry, inspect_dds, encode
from background_publish import run_job, PublishCancelled

LABELS={'roughness_scale':'Roughness multiplier','reflectance':'Nonmetal reflection','metal_gain':'Metal brightness','parallax_depth':'Height / parallax depth'}

def adjust(entry, scalars):
    result=deepcopy(entry)
    if not result['maps']:raise ValueError('Assign a material or create maps first.')
    result['scalars']=dict(scalars)
    validate_entry(stem(result['diffuse']),result)
    # Material layers hold maps, not scalar settings. Preserve the editable stack.
    return result

def calibrate(entry, raw, size):
    from PIL import Image
    from ftt.materials.pbr_creator import weathered_orm
    result=deepcopy(entry)
    new=weathered_orm(raw,size)
    if 'orm' in entry['maps']:
        with Image.open(io.BytesIO(base64.b64decode(entry['maps']['orm']))) as old, Image.open(io.BytesIO(new)) as im:
            ao=old.convert('RGB').getchannel('R').resize((size,size),Image.Resampling.BOX)
            _,rough,metal=im.convert('RGB').split();new=encode(Image.merge('RGB',(ao,rough,metal)),'orm')
    result['maps']['orm']=base64.b64encode(new).decode('ascii')
    result['scalars']={**NEW_SCALARS,'parallax_depth':0.}
    result.pop('paint_layers',None)
    validate_entry(stem(result['diffuse']),result)
    return result

class ProjectMaterial(EditorWindow):
    def __init__(self, owner, path, entry, expected, commit, raw, full, assign=None):
        super().__init__(owner);self.owner=owner;self.path=path;self.entry=deepcopy(entry);self.original=deepcopy(entry);self.expected=expected;self.commit=commit;self.raw=raw;self.full=full;self.assign=assign
        self.title('Project material');self.geometry('620x480');self.minsize(520,430)
        f=ttk.Frame(self,padding=14);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Project material',style='Section.TLabel').pack(anchor='w');ttk.Label(f,text=path,wraplength=560).pack(anchor='w',pady=(4,2));ttk.Label(f,text='Changes affect every eligible surface using this texture path. Library originals are unchanged.',wraplength=560,style='Hint.TLabel').pack(anchor='w')
        self.map_status=tk.StringVar(self);ttk.Label(f,textvariable=self.map_status,wraplength=560).pack(anchor='w',pady=8)
        self.vars={};self.fields=[]
        for k,(lo,hi,default) in SCALARS.items():
            row=ttk.Frame(f);row.pack(fill='x',pady=3);ttk.Label(row,text=LABELS[k],width=24).pack(side='left');v=tk.DoubleVar(self,value=entry['scalars'].get(k,default if entry['maps'] else NEW_SCALARS[k]));self.vars[k]=v
            field=ttk.Entry(row,textvariable=v,width=8);field.pack(side='right');slider=ttk.Scale(row,from_=lo,to=hi,variable=v);slider.pack(side='left',fill='x',expand=True,padx=5);self.fields.extend((field,slider))
        ttk.Label(f,text='Height requires a height map; 0 disables parallax. Metallic reflections require engine support and an enabled reflection setting.',wraplength=560,style='Hint.TLabel').pack(anchor='w',pady=5)
        row=ttk.Frame(f);row.pack(fill='x',pady=5);ttk.Button(row,text='Conservative settings',command=self.defaults).pack(side='left',fill='x',expand=True);ttk.Button(row,text='Calibrate weathered surface…',command=self.weathered).pack(side='left',fill='x',expand=True,padx=(5,0))
        row=ttk.Frame(f);row.pack(fill='x',pady=5)
        if assign:ttk.Button(row,text='Assign from library…',command=lambda:self.handoff(assign)).pack(side='left',fill='x',expand=True)
        ttk.Button(row,text='Open full Material Studio…',command=lambda:self.handoff(full)).pack(side='left',fill='x',expand=True,padx=5)
        self.initial_values={k:v.get() for k,v in self.vars.items()};self.status=tk.StringVar(self,value='Adjust the material, then apply to update the model preview.');ttk.Label(f,textvariable=self.status,wraplength=560,style='Hint.TLabel').pack(side='bottom',fill='x')
        row=ttk.Frame(f);row.pack(side='bottom',fill='x',pady=5);ttk.Button(row,text='Cancel',command=self.destroy).pack(side='right');self.apply_btn=ttk.Button(row,text='Apply to project',style='Accent.TButton',command=self.apply);self.apply_btn.pack(side='right',padx=5);self.refresh();hold_owner(self,owner)
    def refresh(self):
        maps=self.entry['maps'];parts=[]
        for k,label in (('orm','AO / roughness / metallic'),('normal','Normal'),('height','Height')):
            if k in maps:
                w,h,fmt=inspect_dds(base64.b64decode(maps[k]),k);parts.append(f'{label}: {w}×{h} {fmt}'+(' (unsupported height format)' if k=='height' and fmt=='BC7' else ''))
            else:parts.append(f'{label}: none')
        self.map_status.set('  •  '.join(parts));state=['!disabled'] if maps else ['disabled'];self.apply_btn.state(state)
        for field in self.fields:field.state(state)
    def defaults(self):
        if self.entry['maps']:
            for k,v in NEW_SCALARS.items():self.vars[k].set(v)
    def weathered(self):
        try:
            if not self.raw:raise ValueError('No source texture is available.')
            if not messagebox.askyesno('Calibrate material','Replace roughness and metallic estimates, retain the base color, normals, height and existing AO, and disable parallax? Editable material paint layers will be flattened if present.',parent=self):return
            from PIL import Image
            with Image.open(io.BytesIO(self.raw)) as im:w,h=im.size
            size=min(2048,max(256,2**round(__import__('math').log2(max(w,h)))))
            self.entry=run_job(self,self.owner.studio.app,'Calibrating surface…',lambda control:calibrate(self.entry,self.raw,size));self.refresh()
            for k,v in self.entry['scalars'].items():self.vars[k].set(v)
            self.status.set('Calibration ready; Apply to project to update the asset.')
        except PublishCancelled:return
        except Exception as e:messagebox.showerror('Material calibration',str(e),parent=self)
    def draft(self):
        values={k:v.get() for k,v in self.vars.items()}
        return adjust(self.entry,values) if self.entry['maps'] and (values!=self.initial_values or self.entry!=self.original) else self.entry
    def apply(self):
        try:
            result=self.draft()
            if result!=self.original:self.commit(self.path,result,self.expected)
            self.destroy()
        except Exception as e:messagebox.showerror('Project material',str(e),parent=self)
    def handoff(self, callback):
        try:
            if self.draft()!=self.original and not messagebox.askyesno('Discard draft?', 'Discard unapplied material adjustments?',parent=self):return
            self.destroy();callback()
        except Exception as e:messagebox.showerror('Project material',str(e),parent=self)
