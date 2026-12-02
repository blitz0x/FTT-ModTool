"""Consistent seven-field transform form and scrub gestures."""
from tkinter import ttk

def build_transform_fields(self,fields,app,variables,apply,commit_on_blur=False,offset_label='Position Z'):
    ttk.Label(fields,text='Drag labels to adjust • Shift: fine',style='Hint.TLabel',wraplength=190).grid(row=0,columnspan=2,sticky='w')
    for i,(key,var) in enumerate(variables.items(),1):
        label=ttk.Label(fields,text={'x':'Position X','y':'Position Y','offset':offset_label,'angle_x':'Rotation X','angle_y':'Rotation Y','angle':'Rotation Z','scale':'Scale'}[key],cursor='sb_h_double_arrow');label.grid(row=i,column=0,sticky='w')
        entry=ttk.Entry(fields,textvariable=var,width=10);entry.grid(row=i,column=1,sticky='ew');entry.bind('<Return>',lambda e:(apply(),'break')[1])
        if commit_on_blur:entry.bind('<FocusOut>',lambda e:apply())
        for widget,press in ((label,'<Button-1>'),(entry,'<Alt-Button-1>')):
            widget.bind(press,lambda e,k=key:self.scrub_start(e,k));widget.bind('<B1-Motion>',self.scrub_move);widget.bind('<ButtonRelease-1>',self.scrub_end)
        app.tooltips.attach(label,'Drag left/right to adjust. Shift = fine, Ctrl = coarse. Enter in the field applies a typed value.')
        app.tooltips.attach(entry,'Type a value and press Enter, or Alt-drag to adjust.')
    fields.columnconfigure(1,weight=1)

def build_transform_inspector(owner,parent,app,variables,apply,commit_on_blur=False,offset_label='Position Z'):
    ttk.Label(parent,text='OBJECT TRANSFORM',style='Section.TLabel').pack(anchor='w',pady=(4,3))
    fields=ttk.Frame(parent);fields.pack(fill='x',pady=3)
    build_transform_fields(owner,fields,app,variables,apply,commit_on_blur,offset_label)
    button=app.button(parent,'Apply transform',apply);button.pack(fill='x',pady=2)
    return fields,button

def enable_transform(fields,button,enabled):
    for w in fields.winfo_children():
        if isinstance(w,ttk.Entry):w.state(['!disabled'] if enabled else ['disabled'])
    button.state(['!disabled'] if enabled else ['disabled'])
