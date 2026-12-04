"""Context-aware picker for individual placed gameplay targets."""
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow
from ftt.gameplay.script_references import all_objects,bind,asset_name,asset_type,npc_index,original_index
from ftt.gameplay.target_guidance import guidance,empty_message,OBJECTS,ACTORS,ORIGINAL
from reference_script import INTERACTIONS

class ReferenceTargetPicker(EditorWindow):
    def __init__(self,parent,app,callback,command=None,context=None):
        super().__init__(parent);self.parent=parent;self.app=app;self.world=app.world;self.callback=callback;self.command=command;self.guide=guidance(command)
        self.title(self.guide.title);self.geometry('860x590');self.minsize(620,440)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text=self.guide.title,style='Title.TLabel').pack(anchor='w')
        if context:ttk.Label(f,text=context,style='Section.TLabel').pack(anchor='w',pady=(3,0))
        prompt=ttk.Label(f,text=self.guide.prompt,style='Hint.TLabel',wraplength=740);prompt.pack(fill='x',anchor='w',pady=6)
        self.scope=tk.StringVar(self,value=self.guide.scopes[0]);row=ttk.Frame(f);row.pack(fill='x',pady=(5,0));ttk.Label(row,text='Look in').pack(side='left',padx=(0,8));sc=ttk.Combobox(row,textvariable=self.scope,state='readonly',values=self.guide.scopes);sc.pack(side='left',fill='x',expand=True);sc.bind('<<ComboboxSelected>>',lambda e:self.refresh())
        if ORIGINAL in self.guide.scopes:ttk.Button(row,text='Browse original game…',command=lambda:self.change_scope(ORIGINAL)).pack(side='left',padx=(6,0))
        row=ttk.Frame(f);row.pack(fill='x',pady=5);ttk.Label(row,text='Search name or location').pack(side='left',padx=(0,8));self.query=tk.StringVar(self);entry=ttk.Entry(row,textvariable=self.query);entry.pack(side='left',fill='x',expand=True);ttk.Button(row,text='Clear',command=lambda:self.query.set('')).pack(side='left',padx=(6,0))
        bar=ttk.Frame(f);bar.pack(side='bottom',fill='x',pady=(6,0));ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='right');self.use=ttk.Button(bar,text=self.guide.confirm,style='Accent.TButton',command=self.choose);self.use.pack(side='right',padx=6)
        self.selected=tk.StringVar(self);selection=ttk.Label(f,textvariable=self.selected,wraplength=740,style='Hint.TLabel');selection.pack(side='bottom',fill='x',pady=(3,0))
        self.status=tk.StringVar(self);status=ttk.Label(f,textvariable=self.status,wraplength=740);status.pack(side='bottom',fill='x',pady=(6,0));f.bind('<Configure>',lambda e:[label.configure(wraplength=max(220,e.width-28)) for label in (prompt,selection,status)],add='+')
        table=ttk.Frame(f);table.pack(fill='both',expand=True)
        self.tree=ttk.Treeview(table,columns=('asset','location','slot','position'),show='headings',selectmode='browse',displaycolumns=('asset','location','position'));self.tree.pack(side='left',fill='both',expand=True)
        scroll=ttk.Scrollbar(table,orient='vertical',command=self.tree.yview);scroll.pack(side='right',fill='y');self.tree.configure(yscrollcommand=scroll.set)
        for k,label,width in [('asset','Name',260),('location','Location',300),('slot','Reference ID',110),('position','Position X, Y',125)]:self.tree.heading(k,text=label);self.tree.column(k,width=width)
        self.items={};self.query.trace_add('write',lambda *_:self.refresh());self.tree.bind('<<TreeviewSelect>>',lambda e:self.selection_changed());self.tree.bind('<Double-Button-1>',self.double_choose);self.tree.bind('<Return>',lambda e:self.choose());self.bind('<Escape>',lambda e:self.destroy())
        self.refresh();self.grab_set();entry.focus_set();self.bind('<Destroy>',lambda e:parent.grab_set() if e.widget is self and parent.winfo_exists() else None,add='+')
    def change_scope(self,scope):
        self.scope.set(scope);self.refresh()
    def double_choose(self,event):
        if self.tree.identify_row(event.y):self.choose()
    def selection_changed(self):
        sel=self.tree.selection();valid=bool(sel and sel[0] in self.items)
        self.use.state(['!disabled'] if valid else ['disabled'])
        if valid:
            row=self.tree.item(sel[0],'values');self.selected.set('Selected: '+row[0]+' — '+row[1])
        else:self.selected.set('Select a row to continue.' if self.items else '')
    def refresh(self):
        self.tree.delete(*self.tree.get_children());self.items={};q=self.query.get().casefold().split();count=0;error=None
        try:
            if self.scope.get()==ACTORS:
                from multiworld import worlds
                ws=worlds(self.world)
                def location(d):
                    p=d['placement'];v=ws[p['world']];return v.name+' / '+('Exterior' if p['cell']==-1 else next((c['name'] for c in v.interiors if c['slot']==p['cell']),'Unknown interior'))
                rows=((key,(d['name'],location(d),key.removeprefix('FTT_Npc_').upper(),f'{d["placement"]["x"]:.0f}, {d["placement"]["y"]:.0f}'),'NPC_',key) for key,d in npc_index(self.world).items())
            elif self.scope.get()==ORIGINAL:
                self.status.set('Reading eligible original-game objects and characters…');self.update_idletasks()
                rows=((key,(name,loc,key.removeprefix('FTT_Orig_').upper(),f'{pos[0]:.0f}, {pos[1]:.0f}'),typ,key) for key,(name,loc,typ,pos) in original_index(self.app.game_master).items())
            else:
                rows=((None,(asset_name(self.world,self.app.game_master,slot,o),loc,str(o['slot']),f'{o["x"]:.0f}, {o["y"]:.0f}'),asset_type(self.world,self.app.game_master,slot,o),(slot,cell,o)) for slot,cell,loc,o in all_objects(self.world))
            for key,row,typ,item in rows:
                if self.command in INTERACTIONS and typ not in INTERACTIONS[self.command]:continue
                if not all(t in ' '.join(row).casefold() for t in q):continue
                count+=1
                if count>2000:continue
                k=key if key is not None else str(len(self.items));self.items[k]=item;self.tree.insert('','end',iid=k,values=row)
        except (ValueError,OSError,AttributeError,KeyError) as exc:error='Unable to read this list. Check game setup or try another source. Details: '+str(exc)
        self.status.set(error or (f'{count:,} matching {self.guide.noun}'+(' — showing first 2,000; search to narrow.' if count>2000 else '') if count else empty_message(self.guide,self.scope.get(),self.query.get(),bool(self.app.game_master))))
        self.selection_changed()
    def compatible(self,slot,o):
        return self.command not in INTERACTIONS or asset_type(self.world,self.app.game_master,slot,o) in INTERACTIONS[self.command]
    def choose(self):
        try:
            sel=self.tree.selection()
            if not sel:raise ValueError('Select a row first.')
            if self.world is not self.app.world:raise ValueError('Project changed. Reopen this picker.')
            item=self.items[sel[0]]
            if isinstance(item,str):
                if self.scope.get()==ACTORS:
                    if item not in npc_index(self.world):raise ValueError('NPC is no longer placed in a constructed location.')
                else:
                    row=original_index(self.app.game_master).get(item)
                    if not row:raise ValueError('Original target is no longer available.')
                    if self.command in INTERACTIONS and row[2] not in INTERACTIONS[self.command]:raise ValueError('This target is no longer compatible.')
                self.callback(item);self.destroy();return
            slot,cell,o=item
            if not any(a==slot and b==cell and item is o for a,b,_,item in all_objects(self.world)):raise ValueError('Object changed. Reopen this picker.')
            if not self.compatible(slot,o):raise ValueError('This object is not compatible with the selected action.')
            if 'script_uid' not in o:
                self.app.snapshot_scene('Assign script reference identity',slot);key=bind(o);self.app.finish_edit()
            else:key=bind(o)
            self.callback(key);self.destroy()
        except (ValueError,OSError,KeyError) as exc:self.status.set(str(exc))


def open_target_picker(parent,app,callback,command=None,context=None):
    if command=='MoveTo':
        from ftt.gameplay.arrival_destination_ui import ArrivalDestinationPicker
        return ArrivalDestinationPicker(parent,app,callback,context)
    return ReferenceTargetPicker(parent,app,callback,command,context)
