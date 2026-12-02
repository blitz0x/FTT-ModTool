"""Pick an individual placed object across constructed locations."""
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow
from ftt.gameplay.script_references import all_objects,bind,asset_name,asset_type,npc_index,original_index

class ReferenceTargetPicker(EditorWindow):
    def __init__(self,parent,app,callback,command=None):
        super().__init__(parent);self.parent=parent;self.app=app;self.world=app.world;self.callback=callback;self.command=command
        self.title('Choose placed script target');self.geometry('820x550');self.minsize(600,380)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Choose the individual reference to control',style='Title.TLabel').pack(anchor='w')
        ttk.Label(f,text='Choose a placed object or NPC, not a base asset. Original targets must already be persistent; original records are never modified by the picker.',style='Hint.TLabel',wraplength=730).pack(anchor='w',pady=6)
        from reference_script import INTERACTIONS
        self.scope=tk.StringVar(value='Project NPCs' if INTERACTIONS.get(command)==frozenset(('NPC_','CREA')) else 'Project objects');sc=ttk.Combobox(f,textvariable=self.scope,state='readonly',values=('Project objects','Project NPCs','Original game / DLC'));sc.pack(fill='x',pady=(5,0));sc.bind('<<ComboboxSelected>>',lambda e:self.refresh())
        self.query=tk.StringVar();ttk.Entry(f,textvariable=self.query).pack(fill='x',pady=5)
        table=ttk.Frame(f);table.pack(fill='both',expand=True)
        self.tree=ttk.Treeview(table,columns=('asset','location','slot','position'),show='headings',selectmode='browse');self.tree.pack(side='left',fill='both',expand=True)
        scroll=ttk.Scrollbar(table,orient='vertical',command=self.tree.yview);scroll.pack(side='right',fill='y');self.tree.configure(yscrollcommand=scroll.set)
        for k,label,width in [('asset','Placed asset',240),('location','Location',230),('slot','Reference ID',115),('position','Position X, Y',130)]:self.tree.heading(k,text=label);self.tree.column(k,width=width)
        self.items={};self.query.trace_add('write',lambda *_:self.refresh());self.tree.bind('<Double-Button-1>',lambda e:self.choose());self.status=tk.StringVar();ttk.Label(f,textvariable=self.status,wraplength=730).pack(anchor='w')
        bar=ttk.Frame(f);bar.pack(fill='x',pady=6);ttk.Button(bar,text='Cancel',command=self.destroy).pack(side='right');ttk.Button(bar,text='Use selected reference',style='Accent.TButton',command=self.choose).pack(side='right',padx=6)
        self.refresh();self.grab_set();self.bind('<Destroy>',lambda e:parent.grab_set() if e.widget is self and parent.winfo_exists() else None,add='+')
    def refresh(self):
        self.tree.delete(*self.tree.get_children());self.items={};q=self.query.get().casefold().split()
        if self.scope.get()!='Project objects':
            try:
                if self.scope.get()=='Project NPCs':
                    from multiworld import worlds
                    ws=worlds(self.world)
                    def location(d):
                        p=d['placement'];v=ws[p['world']]
                        return v.name+' / '+('Exterior' if p['cell']==-1 else next(c['name'] for c in v.interiors if c['slot']==p['cell']))
                    rows=[(key,(d['name'],location(d),key.removeprefix('FTT_Npc_').upper(), f'{d["placement"]["x"]:.0f}, {d["placement"]["y"]:.0f}'),'NPC_') for key,d in npc_index(self.world).items()]
                else:
                    self.status.set('Indexing persistent original references (first use)…');self.update_idletasks()
                    rows=[(key,(name+' ['+typ+']',loc,key.removeprefix('FTT_Orig_').upper(),f'{pos[0]:.0f}, {pos[1]:.0f}'),typ) for key,(name,loc,typ,pos) in original_index(self.app.game_master).items()]
                from reference_script import INTERACTIONS
                count=0
                for key,row,typ in rows:
                    if self.command and typ not in INTERACTIONS[self.command]:continue
                    if not all(t in ' '.join(row).casefold() for t in q):continue
                    count+=1
                    if count>2000:continue
                    self.items[key]=key;self.tree.insert('','end',iid=key,values=row)
                self.status.set(f'{count} matching targets'+(' — showing first 2,000; search to narrow' if count>2000 else ''))
            except (ValueError,OSError) as exc:self.status.set(str(exc))
            return
        for slot,cell,loc,o in all_objects(self.world):
            if not self.compatible(slot,o):continue
            name=asset_name(self.world,self.app.game_master,slot,o)
            row=(name,loc,str(o['slot']),f'{o["x"]:.0f}, {o["y"]:.0f}')
            if not all(t in ' '.join(row).casefold() for t in q):continue
            k=str(len(self.items));self.items[k]=(slot,cell,o);self.tree.insert('','end',iid=k,values=row)
        self.status.set(f'{len(self.items)} matching placed objects'+(' (compatible with '+self.command+')' if self.command else ''))
    def compatible(self,slot,o):
        from reference_script import INTERACTIONS
        return self.command is None or asset_type(self.world,self.app.game_master,slot,o) in INTERACTIONS[self.command]
    def choose(self):
        try:
            sel=self.tree.selection()
            if not sel:raise ValueError('Select an object first.')
            if self.world is not self.app.world:raise ValueError('Project changed. Reopen this picker.')
            item=self.items[sel[0]]
            if isinstance(item,str):
                if self.scope.get()=='Project NPCs':
                    if item not in npc_index(self.world):raise ValueError('NPC is no longer placed in a constructed location.')
                elif item not in original_index(self.app.game_master):raise ValueError('Original target is no longer available.')
                self.callback(item);self.destroy();return
            slot,cell,o=item
            if not any(a==slot and b==cell and item is o for a,b,_,item in all_objects(self.world)):raise ValueError('Object changed. Reopen this picker.')
            if not self.compatible(slot,o):raise ValueError('Incompatible interaction target.')
            if 'script_uid' not in o:
                self.app.snapshot_scene('Assign script reference identity',slot);key=bind(o);self.app.finish_edit()
            else:key=bind(o)
            self.callback(key);self.destroy()
        except (ValueError,OSError) as exc:self.status.set(str(exc))
