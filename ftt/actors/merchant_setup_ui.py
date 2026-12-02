"""One draft-only dialog for stock, hours and service setup."""
import tkinter as tk
from tkinter import ttk
from copy import deepcopy
from window_policy import EditorWindow,center_dialog
from dark_dialogs import messagebox
from ftt.actors.merchant_setup import PRESETS,starter_stock,merge_stock,validate_hours,business_schedule
from ftt.actors.npc_roles import CATEGORIES
from ftt.actors.npc_inventory import item_label,catalog
from ftt.actors.npc_schedule import validate

class ShopSetup(EditorWindow):
    def __init__(self,owner,roles):
        super().__init__(owner);self.owner=owner;self.roles=roles;self.previous_grab=self.grab_current();self.protocol('WM_DELETE_WINDOW',self.destroy)
        self.title('Set up shop and services');self.transient(owner);self.geometry('700x570');self.minsize(610,510)
        body=ttk.Frame(self,padding=12);body.pack(fill='both',expand=True)
        foot=ttk.Frame(body);foot.pack(side='bottom',fill='x',pady=(6,0))
        ttk.Button(foot,text='Cancel',command=self.destroy).pack(side='right');self.apply_button=ttk.Button(foot,text='Apply shop setup',command=self.apply,style='Accent.TButton');self.apply_button.pack(side='right',padx=6)
        ttk.Label(body,text='What does this character offer?',style='Title.TLabel').pack(anchor='w')
        form=ttk.Frame(body);form.pack(fill='x',pady=5);form.columnconfigure(1,weight=1)
        self.preset=tk.StringVar(self,value='Custom / keep existing' if roles.rows else 'General store');self.funds=tk.StringVar(self,value='0' if roles.rows else '500')
        self.limited=tk.BooleanVar(self,value=roles.hours is not None or (not roles.old and not roles.rows));a,b=roles.hours or [8,18];self.open=tk.StringVar(self,value=f'{a:02}:00');self.close=tk.StringVar(self,value=f'{b:02}:00')
        self.schedule=tk.BooleanVar(self,value=not owner.schedule_panel.rows)
        ttk.Label(form,text='Shop type').grid(row=0,column=0,sticky='w',pady=3);ttk.Combobox(form,textvariable=self.preset,values=list(PRESETS),state='readonly').grid(row=0,column=1,columnspan=3,sticky='ew',padx=6)
        ttk.Label(form,text='Minimum shop funds (caps)').grid(row=1,column=0,sticky='w',pady=3);ttk.Entry(form,textvariable=self.funds,width=12).grid(row=1,column=1,sticky='w',padx=6)
        ttk.Checkbutton(form,text='Limit trade and services to opening hours',variable=self.limited).grid(row=2,column=0,columnspan=4,sticky='w',pady=3)
        self.times=[]
        for col,label,var in ((0,'Opens',self.open),(2,'Closes',self.close)):
            ttk.Label(form,text=label).grid(row=3,column=col,sticky='w');e=ttk.Combobox(form,textvariable=var,values=[f'{i:02}:00' for i in range(24)],state='readonly',width=9);e.grid(row=3,column=col+1,sticky='w',padx=6);self.times.append(e)
        ttk.Checkbutton(form,text='Set matching daily activity near starting position',variable=self.schedule).grid(row=4,column=0,columnspan=4,sticky='w',pady=3)
        services=ttk.LabelFrame(body,text='Additional services (optional)',padding=5);services.pack(fill='x',pady=4);self.services={}
        for i,(kind,label) in enumerate((('repair','Repair'),('training','Skill training'),('barber','Haircuts'),('surgeon','Appearance changes'))):
            v=self.services[kind]=tk.BooleanVar(self,value=owner.services_panel.enabled[kind].get());ttk.Checkbutton(services,text=label,variable=v).grid(row=i//2,column=i%2,sticky='w',padx=8)
        ttk.Label(body,text='Starter stock preview — merges with existing stock; quantities never decrease.',style='Hint.TLabel',wraplength=640).pack(anchor='w',pady=(5,2))
        self.tree=ttk.Treeview(body,columns=('quantity',),show='tree headings',height=5);self.tree.heading('#0',text='Item');self.tree.heading('quantity',text='Minimum qty');self.tree.column('quantity',width=95,stretch=False);self.tree.pack(fill='both',expand=True)
        self.note=tk.StringVar(self);ttk.Label(body,textvariable=self.note,style='Hint.TLabel',wraplength=630,justify='left').pack(fill='x',pady=4)
        for v in (self.preset,self.funds,self.limited,self.open,self.close,self.schedule):v.trace_add('write',lambda *_:self.preview())
        self.preview();center_dialog(self,owner);self.grab_set()
    def destroy(self):
        previous=self.previous_grab;super().destroy()
        if previous is not None and previous.winfo_exists():previous.grab_set()
    def plan(self):
        try:funds=int(self.funds.get())
        except ValueError:raise ValueError('Enter whole-number shop funds.')
        h=[int(self.open.get()[:2]),int(self.close.get()[:2])] if self.limited.get() else None
        if h is not None:validate_hours(h)
        additions,flags,notes=starter_stock(self.roles.master_data,self.preset.get(),funds)
        merged=merge_stock(self.roles.rows,additions)
        schedule=business_schedule(h) if self.schedule.get() else None
        if schedule is not None:validate({'clone':True,'schedule':schedule},self.owner.world,self.owner.s)
        return additions,merged,flags,notes,h,schedule
    def preview(self):
        for e in self.times:e.configure(state='readonly' if self.limited.get() else 'disabled')
        self.tree.delete(*self.tree.get_children())
        try:
            additions,merged,flags,notes,h,schedule=self.plan();items=catalog(self.roles.master_data)
            for r in additions:self.tree.insert('','end',text=item_label(r['item'],items[r['item']]).split(' | ')[0],values=(r['count'],))
            self.note.set(' · '.join([f'{len(merged)} stock types after merge.',*notes,'Place this NPC indoors. Service dialogue and training details can be customized on the Services page.']))
            self.apply_button.state(['!disabled'])
        except ValueError as e:self.note.set(str(e));self.apply_button.state(['disabled'])
    def apply(self):
        try:_,merged,flags,_,h,schedule=self.plan()
        except ValueError as e:messagebox.showerror('Shop setup',str(e),parent=self);return
        p=self.owner.schedule_panel
        if schedule is not None and p.rows and not messagebox.askyesno('Replace daily routine?','Replace existing activities with this shop schedule?',parent=self):return
        new_stock=not self.roles.old and not self.roles.rows
        self.roles.rows=merged;self.roles.hours=deepcopy(h)
        for k,n in CATEGORIES.items():
            if new_stock and flags:self.roles.flags[k].set(bool(flags&n))
            elif flags&n:self.roles.flags[k].set(True)
        for k,v in self.services.items():self.owner.services_panel.enabled[k].set(v.get())
        if schedule is not None:p.rows=schedule;p.refresh()
        self.roles.refresh();self.destroy()
        if hasattr(self.owner,'refresh_life_summary'):self.owner.refresh_life_summary()
