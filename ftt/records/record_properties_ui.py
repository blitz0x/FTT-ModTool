"""Reusable inline inspector with original values, per-field reset and typed references."""
from window_policy import EditorWindow
import tkinter as tk
from tkinter import ttk
from ftt.records.record_schema import COMMON,text_properties,is_model_property, typed_properties, reference_row, reference_options
from records import editable_fields, modified
from ftt.records.record_creation import suggest_id, check_id
import copy
import ftt.records.record_lists as lists

class Properties(ttk.Frame):
    def __init__(self,parent,studio):
        super().__init__(parent);self.studio=studio;self.row=None;self.rec=None;self.duplicate=False;self.local=None;self.model_picker=None;self.vars={};self.original={};self.specs={};self.optional=set();self.drafts={};self.widgets={};self.ref_labels={};self.picker=None;self.pending=None;self.active=False
        self.info=tk.StringVar(value='Select a record to view its properties.');self.search=tk.StringVar();self.profile=tk.StringVar(value="Standard");self.notice=tk.StringVar();self.dirty=tk.BooleanVar()
        ttk.Label(self,textvariable=self.info,foreground='#79b7d6',wraplength=380).pack(fill='x',anchor='w')
        bar=ttk.Frame(self);bar.pack(fill='x',pady=3);ttk.Label(bar,text='Find property').pack(side='left');ttk.Entry(bar,textvariable=self.search).pack(side='left',fill='x',expand=True,padx=4);self.studio.button(bar,'Clear',lambda:self.search.set('')).pack(side='right')
        profilebar=ttk.Frame(self);profilebar.pack(fill="x",pady=2);ttk.Label(profilebar,text="Property view").pack(side="left");ttk.Combobox(profilebar,textvariable=self.profile,values=("Standard","Advanced"),state="readonly",width=12).pack(side="left",padx=5);self.profile.trace_add("write",lambda *_:self.draw())
        self.scroller=ttk.Frame(self);self.canvas=tk.Canvas(self.scroller,bg='#171b22',highlightthickness=0,height=90);scroll=ttk.Scrollbar(self.scroller,orient='vertical',command=self.canvas.yview);self.canvas.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.canvas.pack(fill='both',expand=True)
        self.inner=ttk.Frame(self.canvas);self.win=self.canvas.create_window(0,0,window=self.inner,anchor='nw');self.inner.bind('<Configure>',lambda e:self.canvas.configure(scrollregion=self.canvas.bbox('all')));self.canvas.bind('<Configure>',lambda e:self.canvas.itemconfigure(self.win,width=e.width))
        self.canvas.bind('<MouseWheel>',self.wheel);self.canvas.bind('<Button-4>',self.wheel);self.canvas.bind('<Button-5>',self.wheel)
        footer=ttk.Frame(self);footer.pack(side='bottom',fill='x',pady=4);self.reset_btn=studio.button(footer,'Reset all',self.reset_all);self.reset_btn.pack(side='left');self.stage_btn=studio.button(footer,'Save change',self.commit);self.stage_btn.pack(side='right');ttk.Label(self,textvariable=self.notice,foreground='#d7b77c',wraplength=370).pack(side='bottom',fill='x',anchor='w');self.scroller.pack(fill='both',expand=True);self.search.trace_add('write',lambda *_:self.draw());self.set_enabled(False)
    def wheel(self,event):
        delta=(-1 if event.num==4 else 1) if event.num in (4,5) else (-1 if event.delta>0 else 1)
        self.canvas.yview_scroll(delta*3,'units');return 'break'
    def set_enabled(self,on):
        for b in (self.stage_btn,self.reset_btn):b.state(['!disabled'] if on else ['disabled'])
    def key(self):return (self.row.key,self.duplicate,self.local) if self.row else None
    def stash(self):
        if self.row and self.active:
            vals=self.current();key=self.key()
            if vals!=self.baseline:self.drafts[key]=vals
            else:self.drafts.pop(key,None)
    def clear(self):
        self.stash();self.close_picker();self.row=None;self.rec=None;self.vars={};self.original={};self.specs={};self.optional=set();self.active=False;self.info.set('Select a record to view its properties.');self.notice.set('');self.draw();self.set_enabled(False)
    def show(self,row,duplicate=False,local=None):
        if self.row==row and self.duplicate==duplicate and self.local==local:return
        self.stash();self.close_picker();self.row=row;self.duplicate=duplicate;self.local=local;self.rec=self.studio.index.read(row);self.original=editable_fields(self.rec);self.specs={**COMMON,**text_properties(self.rec),**typed_properties(self.rec)};self.specs.update({spec.key:spec for spec in lists.specs_for(self.rec)});self.optional=set();from ftt.records.record_defaults import optional_fields
        from core import fields
        tags=optional_fields(self.rec.typ,list(fields(self.rec.data())));self.optional={k for k,p in self.specs.items() if (p.tag or k) in tags}
        self.active=self.studio.index.editable(row,duplicate) and (duplicate or self.studio.index.winners[row.identity]==row)
        if not duplicate:self.original.pop('EDID',None)
        previous=next((a['changes'] for a in self.studio.patch.data['edits'] if a['kind']=='override' and a.get('identity')==list(row.identity)),{}) if not duplicate else {}
        self.baseline={k:previous.get(k,v) for k,v in self.original.items()}
        if duplicate and 'EDID' in self.baseline:
            if local is None:self.baseline['EDID']=suggest_id(self.studio.index,self.studio.patch,row)
            else:
                previous=next(a for a in self.studio.patch.data['edits'] if a.get('local')==local and a['kind'] in ('duplicate','new'));self.baseline.update(previous['changes'])
        vals=self.drafts.get(self.key(),self.baseline);self.vars={k:tk.StringVar(self,value=vals.get(k,v)) for k,v in self.baseline.items()}
        for v in self.vars.values():v.trace_add('write',self.changed)
        self.info.set(('Create • ' if row.offset<0 else 'Duplicate • ' if duplicate else 'Properties • ')+ (row.edid or row.name or row.typ)+('' if self.active else ' (read-only)'));self.draw();self.canvas.yview_moveto(0);self.changed()
    def current(self):return {k:v.get() for k,v in self.vars.items()}
    def changes(self):return {k:v for k,v in self.current().items() if v!=self.original[k] or (k=="EDID" and self.duplicate)}
    def changed(self,*_):
        if not self.row:return
        for k,widget in self.widgets.items():
            if k not in self.vars:continue
            v=self.vars[k].get();widget.set(('Modified' if self.specs[k].kind=='reference_list' else 'Modified • was '+self.original[k][:35]) if v!=self.original[k] else 'Optional • unset' if k in self.optional else 'Default' if self.row.offset<0 else 'Original')
        for k,display in self.ref_labels.items():self.update_ref(display,self.specs[k],self.vars[k].get())
        if not self.active:self.set_enabled(False);return
        try:
            changes=self.changes();modified(self.rec,changes,self.duplicate)
            from ftt.records.record_schema import validate_references
            validate_references(self.studio.index,self.row,self.rec,changes,lists.local_targets(self.studio.index,self.studio.patch.data['edits']))
            lists.targets(self.studio.index,self.row,self.rec,changes,lists.local_targets(self.studio.index,self.studio.patch.data['edits']))
            has_previous=any(a['kind']=='override' and a.get('identity')==list(self.row.identity) for a in self.studio.patch.data['edits']);dirty=self.current()!=self.baseline
            if self.duplicate:check_id(self.studio.index,self.studio.patch,self.current().get('EDID',''),self.local)
            can_stage=(bool(changes) and (self.local is None or dirty)) if self.duplicate else (dirty and (bool(changes) or has_previous))
            self.stage_btn.state(['!disabled'] if can_stage else ['disabled']);self.reset_btn.state(['!disabled'] if changes else ['disabled']);extra=sorted({v.rsplit(':',1)[0] for k,v in changes.items() if self.specs[k].kind=='reference' and ':' in v and not v.lower().startswith('project:')});self.notice.set(f'{len(changes)} modified field(s) • '+('Ready to stage' if can_stage else 'No unstaged changes')+('\nAdds master(s): '+', '.join(extra) if extra else ''))
        except Exception as e:self.stage_btn.state(['disabled']);self.reset_btn.state(['!disabled']);self.notice.set(str(e))
    def draw(self):
        for w in self.inner.winfo_children():w.destroy()
        self.widgets={};self.ref_labels={};q=self.search.get().casefold().split();last=None
        for k in sorted(self.vars,key=lambda k:(self.specs[k].section!='Identity & assets',self.specs[k].section,list(self.vars).index(k))):
            p=self.specs[k]
            if self.profile.get()=="Standard" and not q and not standard_property(p):continue
            if not all(word in f'{p.label} {p.section} {k} {p.help}'.casefold() for word in q):continue
            if p.section!=last:ttk.Label(self.inner,text=p.section.upper(),foreground='#79b7d6',font=('Segoe UI',10,'bold')).pack(anchor='w',pady=(8,2));last=p.section
            f=ttk.Frame(self.inner,padding=(2,2));f.pack(fill='x');line=ttk.Frame(f);line.pack(fill='x');lab=ttk.Label(line,text=p.label);lab.pack(side='left');self.studio.app.tooltips.attach(lab,p.help) if hasattr(self.studio.app,'tooltips') else None
            badge=tk.StringVar();self.widgets[k]=badge;ttk.Label(line,textvariable=badge,foreground='#a4b2c0').pack(side='right');v=self.vars[k];inputs=ttk.Frame(f);inputs.pack(fill='x')
            if p.kind=='flag':w=ttk.Checkbutton(inputs,text='Enabled',variable=v,onvalue='1',offvalue='0');w.pack(side='left')
            elif p.kind=='color':
                from tkinter import colorchooser
                w=ttk.Entry(inputs,textvariable=v,width=12);w.pack(side='left',fill='x',expand=True)
                import re
                swatch=tk.Label(inputs,width=3,bg=v.get() if re.fullmatch(r'#[0-9a-fA-F]{6}',v.get()) else '#000000');swatch.pack(side='left',padx=4)
                def update_swatch(*_,v=v,swatch=swatch):
                    if swatch.winfo_exists():
                        try:swatch.configure(bg=v.get())
                        except tk.TclError:pass
                v.trace_add('write',update_swatch)
                if self.active:
                    def choose_color(v=v):
                        try:result=colorchooser.askcolor(color=v.get(),parent=self)[1]
                        except tk.TclError:return
                        if result:v.set(result.upper())
                    self.studio.button(inputs,'Choose color…',choose_color).pack(side='right')
            elif p.kind=='enum':
                options={str(n):label for n,label in p.choices}; reverse={label:n for n,label in options.items()}
                display=tk.StringVar(value=options.get(v.get(),'Unknown ('+v.get()+')'))
                w=ttk.Combobox(inputs,textvariable=display,values=list(reverse),state='readonly');w.pack(side='left',fill='x',expand=True)
                w.bind('<<ComboboxSelected>>',lambda _,v=v,d=display,rev=reverse:v.set(rev[d.get()]))
                v.trace_add('write',lambda *_,v=v,d=display,opts=options:d.set(opts.get(v.get(),'Unknown ('+v.get()+')')))
            elif p.kind=='reference_list':
                display=tk.StringVar(value=f'{len(lists.parse(p,v.get()))} entries');w=ttk.Label(inputs,textvariable=display);w.pack(side='left',fill='x',expand=True)
                v.trace_add('write',lambda *_,v=v,p=p,display=display:display.set(f'{len(lists.parse(p,v.get()))} entries'))
                if self.active:self.studio.button(inputs,'Edit entries…',lambda k=k:self.choose_list(k)).pack(side='right')
            elif p.kind=='reference':
                display=tk.StringVar();self.ref_labels[k]=display;self.update_ref(display,p,v.get());w=ttk.Label(inputs,textvariable=display,wraplength=260);w.pack(side='left',fill='x',expand=True);b=self.studio.button(inputs,'Choose…',lambda k=k:self.choose(k));b.pack(side='right');
                if not self.active:b.state(['disabled'])
            else:
                from object_schema import multiline
                if k=='menu.terminal':
                    from object_schema import terminal_rows
                    display=tk.StringVar(value=f'{len(terminal_rows(v.get()))} entries');w=ttk.Label(inputs,textvariable=display);w.pack(side='left',fill='x',expand=True)
                    v.trace_add('write',lambda *_,v=v,display=display:display.set(f'{len(terminal_rows(v.get()))} entries'))
                    if self.active:self.studio.button(inputs,'Edit menu…',lambda k=k:self.choose_terminal_menu(k)).pack(side='right')
                elif multiline(self.rec.typ,k) or k.startswith('menu.'):
                    w=ttk.Entry(inputs,textvariable=v);w.pack(side='left',fill='x',expand=True)
                    if self.active:self.studio.button(inputs,'Edit text…',lambda k=k:self.choose_text(k)).pack(side='right',padx=3)
                else:w=ttk.Entry(inputs,textvariable=v);w.pack(side='left',fill='x',expand=True)
            if not self.active and p.kind not in ('reference','reference_list') and k!='menu.terminal':w.state(['disabled'])
            if self.active and is_model_property(self.rec.typ,k):self.studio.button(inputs,'Browse models',lambda k=k:self.choose_model(k)).pack(side='right',padx=3)
            if self.active:self.studio.button(inputs,'Reset',lambda k=k:self.vars[k].set(suggest_id(self.studio.index,self.studio.patch,self.row) if k=='EDID' and self.duplicate else self.original[k])).pack(side='right',padx=(3,0))
            old=self.original[k];desc=('Enabled' if old=='1' else 'Disabled') if p.kind=='flag' else dict((str(n),label) for n,label in p.choices).get(old,old) if p.kind=='enum' else old
            if p.kind=='reference':
                try:
                    original_ref=reference_row(self.studio.index,self.row.source,p,old);desc=f'{original_ref.edid or original_ref.name or original_ref.typ} [{old}]' if original_ref else '(None)'
                except Exception:desc='Unresolved ['+old+']'
            self.studio.app.tooltips.attach(w,p.help+'\nOriginal: '+desc) if hasattr(self.studio.app,'tooltips') else None;ttk.Separator(f).pack(fill='x',pady=2)
            for wid in (f,line,lab,inputs,w):wid.bind('<MouseWheel>',self.wheel,add='+');wid.bind('<Button-4>',self.wheel,add='+');wid.bind('<Button-5>',self.wheel,add='+')
        if self.rec and self.rec.typ in ('NPC_','CREA'):
            ttk.Label(self.inner,text='These are stored actor values. Template inheritance, auto-calculation and scripts can override them at runtime. Use Character Studio for custom NPC appearance and placement.',wraplength=340,foreground='#d7b77c').pack(anchor='w',pady=4)
        if self.rec and self.rec.typ=='PACK':
            from ftt.actors.behavior_schema import PACKAGE_TYPES,package_type
            from core import fields
            kind=package_type(list(fields(self.rec.data())))
            ttk.Label(self.inner,text='Package type: '+PACKAGE_TYPES.get(kind,'Unknown')+'. Choose a matching template when creating a new package; behavior type and location/target modes are inherited. Assign packages in actor AI package order.',wraplength=340,foreground='#79b7d6').pack(anchor='w',pady=4)
        if self.rec and self.rec.typ=='RACE':
            ttk.Label(self.inner,text='Head, body and FaceGen data are inherited from the selected template. These controls edit race metadata, not its geometry.',wraplength=340,foreground='#d7b77c').pack(anchor='w',pady=4)
        if self.rec and self.rec.typ=='PERK' and 'abilities' not in self.specs:
            ttk.Label(self.inner,text='Complex perk effects are preserved read-only. Supported ability-only templates allow rank and priority editing.',wraplength=340,foreground='#d7b77c').pack(anchor='w',pady=4)
        if self.rec and self.rec.typ=='PERK' and 'conditions' not in self.specs:
            ttk.Label(self.inner,text='Unsupported perk requirements are preserved read-only.',wraplength=340,foreground='#d7b77c').pack(anchor='w',pady=4)
        if self.rec and self.rec.typ in ('QUST','INFO'):
            ttk.Label(self.inner,text='Existing scripts, stage indices, objective targets and response structure are preserved. Edited subtitles may no longer match recorded dialogue.',wraplength=340,foreground='#d7b77c').pack(anchor='w',pady=4)
        if self.rec and self.rec.typ=='RCPE' and 'conditions' not in self.specs:
            ttk.Label(self.inner,text='Conditions are read-only: unsupported recipe condition layout. Existing conditions will be preserved.',wraplength=340,foreground='#d7b77c').pack(anchor='w',pady=4)
        if self.rec and any(s.key not in self.specs for s in lists.all_specs(self.rec.typ)):
            ttk.Label(self.inner,text='Contents are read-only: this record has an unsupported collection layout, effect conditions or ownership metadata. Other fields remain editable.',wraplength=340,foreground='#d7b77c').pack(anchor='w',pady=4)
        if not self.widgets:ttk.Label(self.inner,text='Select an asset to inspect its properties.' if not self.row else 'No supported fields match. See Raw record for the complete record.',wraplength=350).pack(anchor='w')
        self.changed()
    def update_ref(self,display,p,value):
        if value.lower().startswith('project:'):
            try:
                local=lists.local_targets(self.studio.index,self.studio.patch.data['edits']);ident=lists.resolve(self.studio.index,self.row.source,p,value,local);display.set(local[ident[1]][1]+' [Project]')
            except ValueError:display.set('Unresolved ['+value+']')
            return
        try:r=reference_row(self.studio.index,self.row.source,p,value);display.set(f'{r.edid or r.name or r.typ} [{value}]' if r else '(None)')
        except Exception:display.set('Unresolved ['+value+']')
    def close_picker(self):
        if self.model_picker:
            if self.model_picker.winfo_exists():self.model_picker.destroy()
            self.model_picker=None
        if self.picker:
            if self.pending:self.picker.after_cancel(self.pending);self.pending=None
            self.picker.destroy();self.picker=None
    def choose(self,k):
        self.close_picker();p=self.specs[k];v=self.vars[k];d=self.picker=EditorWindow(self);d.title('Choose '+p.label);d.geometry('850x530');d.minsize(610,380);d.protocol('WM_DELETE_WINDOW',self.close_picker);frame=ttk.Frame(d,padding=10);frame.pack(fill='both',expand=True);ttk.Label(frame,text=p.help,wraplength=620).pack(anchor='w');q=tk.StringVar();e=ttk.Entry(frame,textvariable=q);e.pack(fill='x',pady=5);e.focus_set();count=tk.StringVar();ttk.Label(frame,textvariable=count).pack(anchor='w');f=ttk.Frame(frame);f.pack(fill='both',expand=True);lb=tk.Listbox(f,bg='#10151b',fg='#dce4ed',selectbackground='#385b74',exportselection=False);sb=ttk.Scrollbar(f,command=lb.yview);lb.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');lb.pack(fill='both',expand=True);options=[]
        from picker_visual import AssetInspector
        from ftt.records.record_schema import reference_row
        def asset():
            sel=lb.curselection()
            if not sel or sel[0]>=len(options):return None
            try:return reference_row(self.studio.index,self.row.source,p,options[sel[0]][1])
            except (ValueError,KeyError):return None
        # Pack the preview before the expanding list to preserve its width.
        lb.pack_forget();sb.pack_forget();right=ttk.Frame(f,width=290);right.pack(side='right',fill='y',padx=(8,0));right.pack_propagate(False)
        visual=AssetInspector(right,self.studio.app,asset,index=lambda:self.studio.index);visual.pack(fill='both',expand=True);sb.pack(side='right',fill='y');lb.pack(fill='both',expand=True)
        lb.bind('<<ListboxSelect>>',visual.refresh)
        def refresh():
            self.pending=None
            if not d.winfo_exists():return
            opts,n=reference_options(self.studio.index,self.row.source,p,q.get(),cross=True);local=[(f'{name} [{typ} · Project]',f'project:{i:06X}') for i,(typ,name) in lists.local_targets(self.studio.index,self.studio.patch.data['edits']).items() if typ in p.types and all(w in f'{name} {typ} project'.casefold() for w in q.get().casefold().split())];n+=len(local);options[:]=([('(None)','00000000')] if p.nullable and not q.get() else [])+(sorted(local)+opts)[:100];lb.delete(0,'end')
            for label,value in options:lb.insert('end',label)
            count.set(f'{n:,} matches • up to 100 shown • + master = new dependency')
        def schedule(*_):
            if self.pending:d.after_cancel(self.pending)
            self.pending=d.after(200,refresh)
        def accept(*_):
            if lb.curselection():v.set(options[lb.curselection()[0]][1]);self.close_picker()
        q.trace_add('write',schedule);lb.bind('<Double-Button-1>',accept);lb.bind('<Return>',accept);self.studio.button(frame,'Use selected',accept).pack(side='right',pady=4);refresh()
    def choose_list(self,k):
        from ftt.records.record_list_ui import ReferenceListEditor
        self.close_picker();v=self.vars[k];spec=self.specs[k]
        if spec.condition:
            from ftt.records.record_condition_ui import ConditionEditor
            self.model_picker=ConditionEditor(self,self.studio,self.row,lists.parse(spec,v.get()),lambda rows:v.set(lists.dumps(rows)),spec.label)
        else:self.model_picker=ReferenceListEditor(self,self.studio,self.row,spec,v.get(),v.set)
    def choose_terminal_menu(self,k):
        from terminal_menu_ui import TerminalMenuEditor
        self.close_picker();v=self.vars[k];self.model_picker=TerminalMenuEditor(self,self.studio,v.get(),v.set)
    def choose_text(self,k):
        self.close_picker();v=self.vars[k];d=self.model_picker=EditorWindow(self);d.title(self.specs[k].label);d.geometry('690x470');f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text=self.specs[k].label,font=('Segoe UI',12,'bold')).pack(anchor='w');ttk.Label(f,text='One button per line; up to 10.' if k=='menu.buttons' else 'Edit the in-game text. Changes are saved with the record.',wraplength=620).pack(anchor='w',pady=5)
        t=tk.Text(f,wrap='word',bg='#151b22',fg='#e1e7ee',insertbackground='#e1e7ee',undo=True);t.pack(fill='both',expand=True);t.insert('1.0',v.get());t.focus_set()
        bar=ttk.Frame(f);bar.pack(fill='x',pady=8);self.studio.button(bar,'Cancel',self.close_picker).pack(side='right')
        def apply():v.set(t.get('1.0','end-1c'));self.close_picker()
        self.studio.button(bar,'Apply text',apply).pack(side='right',padx=5)
    def choose_model(self,k='MODL'):
        from ftt.records.record_creation_ui import Chooser
        self.close_picker();self.model_picker=Chooser(self.studio,lambda path:self.vars[k].set(path),models=True)
    def reset_all(self):
        for k,v in self.vars.items():
            if k!='EDID':v.set(self.original[k])
    def commit(self):
        if not self.active or self.studio.busy:return
        if self.stage_btn.instate(['disabled']):return
        changes=self.changes();before=copy.deepcopy(self.studio.patch.data);row=self.row
        try:
            if not self.duplicate and not changes:
                self.studio.patch.data['edits']=[a for a in self.studio.patch.data['edits'] if not(a['kind']=='override' and a.get('identity')==list(row.identity))]
                if before==self.studio.patch.data:return
            else:
                if self.duplicate:check_id(self.studio.index,self.studio.patch,changes.get('EDID',''),self.local)
                staged=self.studio.patch.stage(self.studio.index,row,changes,self.duplicate,self.local)
            was_duplicate=self.duplicate;self.studio.changed(before);self.drafts.pop(self.key(),None);self.baseline=self.current();self.clear();self.show(row,was_duplicate,staged['local'] if was_duplicate else None);self.notice.set('Saved to project. Included in full-project publishing.');self.studio.invalidate_usage()
        except Exception as e:self.studio.patch.data=before;self.notice.set(str(e))


def standard_property(p):
    """Standard hides low-level tuning only; search always includes all fields."""
    words=(p.section+' '+p.label).casefold()
    return not any(w in words for w in ('advanced','unknown','unused','padding','rotation','multiplier','animation','directional fade','fog power','fatigue modifier'))
