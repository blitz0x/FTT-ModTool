"""Saved-project browser and cross-project import into the open workspace."""
import tkinter as tk
from tkinter import ttk, filedialog
from pathlib import Path
from datetime import datetime
from dark_dialogs import messagebox, simpledialog
from window_policy import EditorWindow, center_dialog
from ftt.projects.saved_projects import discover, register, key, check_deletion, delete_project
from ftt.projects.project_transfer import items, transfer_review, CATEGORIES
from session import stamp


class ProjectLibrary(EditorWindow):
    def __init__(self,app):
        super().__init__(app);self.app=app;self.title('Project library');self.geometry('1120x720');self.minsize(880,570);self.rows={};self.content_rows={};self.selected_routes=set();self.source=None;self.source_stamp=None;self.loaded_path=None
        body=ttk.Frame(self,padding=12);body.pack(fill='both',expand=True)
        ttk.Label(body,text='Project library',style='Title.TLabel').pack(anchor='w')
        self.destination=tk.StringVar(self);ttk.Label(body,textvariable=self.destination,style='Hint.TLabel').pack(anchor='w',pady=(0,8))
        top=ttk.Frame(body);top.pack(fill='x',pady=(0,6));ttk.Label(top,text='Find projects').pack(side='left');self.query=tk.StringVar(self);ttk.Entry(top,textvariable=self.query).pack(side='left',fill='x',expand=True,padx=6)
        self.filter=tk.StringVar(self,value='All projects');ttk.Combobox(top,state='readonly',textvariable=self.filter,values=('All projects','Favorites'),width=15).pack(side='left',padx=4)
        ttk.Button(top,text='Add existing…',command=self.browse).pack(side='left');ttk.Button(top,text='Refresh',command=self.refresh).pack(side='left',padx=4)
        pane=ttk.Panedwindow(body,orient='horizontal');pane.pack(fill='both',expand=True)
        left=ttk.Frame(pane,padding=(0,0,6,0));right=ttk.Frame(pane,padding=(6,0,0,0));pane.add(left,weight=2);pane.add(right,weight=3)
        ttk.Label(left,text='Saved mods',style='Section.TLabel').pack(anchor='w');self.tree=self.make_tree(left,('group','modified'),('Group','Last saved'),('Project',210),('browse',));self.tree.bind('<<TreeviewSelect>>',self.select_project);self.tree.bind('<Double-Button-1>',lambda e:self.open_selected());self.tree.bind('<Return>',lambda e:self.open_selected())
        self.details=tk.StringVar(self);ttk.Label(left,textvariable=self.details,style='Hint.TLabel',wraplength=440,justify='left').pack(fill='x',pady=6)
        bar=ttk.Frame(left);bar.pack(fill='x');self.fav=ttk.Button(bar,text='Favorite',command=self.favorite);self.fav.pack(side='left');self.group=ttk.Button(bar,text='Set group…',command=self.set_group);self.group.pack(side='left',padx=4);self.open_btn=ttk.Button(bar,text='Open project',style='Accent.TButton',command=self.open_selected);self.open_btn.pack(side='right')
        delete_bar=ttk.Frame(left);delete_bar.pack(fill='x',pady=(6,0));self.delete_btn=ttk.Button(delete_bar,text='Delete project…',command=self.delete_selected);self.delete_btn.pack(side='left')
        ttk.Label(right,text='Copy content into the open project',style='Section.TLabel').pack(anchor='w');ttk.Label(right,text='Choose another saved mod, load its contents, then select the content you want to reuse.',style='Hint.TLabel',wraplength=350,justify='left').pack(fill='x',pady=4)
        self.load_btn=ttk.Button(right,text='Load saved contents',command=self.load_contents);self.load_btn.pack(fill='x',pady=4)
        search=ttk.Frame(right);search.pack(fill='x',pady=(4,0));self.content_query=tk.StringVar(self);self.category=tk.StringVar(self,value='All content')
        ttk.Label(search,text='Find content').pack(side='left');ttk.Entry(search,textvariable=self.content_query,width=15).pack(side='left',fill='x',expand=True,padx=5)
        ttk.Combobox(search,textvariable=self.category,state='readonly',values=('All content',*dict.fromkeys(CATEGORIES.values())),width=18).pack(side='left')
        self.content_query.trace_add('write',lambda *_:self.draw_contents());self.category.trace_add('write',lambda *_:self.draw_contents())
        self.content=self.make_tree(right,('type',),('Type',),('Item',210),('extended',));self.content.bind('<<TreeviewSelect>>',lambda e:self.update_buttons())
        selection_bar=ttk.Frame(right);selection_bar.pack(fill='x')
        self.selection_status=tk.StringVar(self);ttk.Label(selection_bar,textvariable=self.selection_status,style='Hint.TLabel').pack(side='left')
        ttk.Button(selection_bar,text='Select visible',style='Compact.TButton',command=lambda:self.select_visible()).pack(side='right');ttk.Button(selection_bar,text='Clear',style='Compact.TButton',command=lambda:self.clear_selection()).pack(side='right',padx=4)
        self.connected=tk.BooleanVar(self,value=False);self.residents=tk.BooleanVar(self,value=False)
        ttk.Checkbutton(right,text='Include connected project locations',variable=self.connected).pack(anchor='w',pady=(6,0))
        ttk.Checkbutton(right,text='Include NPCs placed in those locations',variable=self.residents).pack(anchor='w')
        self.copy_btn=ttk.Button(right,text='Review and copy into open project…',style='Accent.TButton',command=self.copy_selected);self.copy_btn.pack(fill='x',pady=(6,2))
        self.share_btn=ttk.Button(right,text='Save selected content as reusable project…',command=self.share_selected);self.share_btn.pack(fill='x',pady=(0,4))
        ttk.Label(right,text='Required dependencies are included automatically. Copies remain independent. Selections are retained across filters. Clear removes all selections.',style='Hint.TLabel',wraplength=420,justify='left').pack(fill='x')
        foot=ttk.Frame(body);foot.pack(fill='x',pady=(8,0));ttk.Button(foot,text='New project…',command=self.new_project).pack(side='left');ttk.Button(foot,text='Close',command=self.destroy).pack(side='right')
        self.query.trace_add('write',lambda *_:self.draw());self.filter.trace_add('write',lambda *_:self.draw());self.refresh();center_dialog(self,app)
        self.bind('<FocusIn>',lambda e:self.update_buttons(),add='+')
    def make_tree(self,parent,columns,heads,first,mode):
        f=ttk.Frame(parent);f.pack(fill='both',expand=True,pady=4);t=ttk.Treeview(f,columns=columns,show='tree headings',selectmode=mode[0]);t.heading('#0',text=first[0]);t.column('#0',width=first[1],minwidth=85)
        for c,h in zip(columns,heads):t.heading(c,text=h);t.column(c,width=110,minwidth=65)
        sb=ttk.Scrollbar(f,orient='vertical',command=t.yview);t.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');t.pack(fill='both',expand=True);return t
    def refresh(self):
        self.all_rows=discover(self.app.preferences_path,self.app.project);self.draw()
    def current(self):
        sel=self.tree.selection();return self.rows.get(sel[0]) if sel else None
    def draw(self):
        if not hasattr(self,'all_rows'):return
        prev=self.current();p=prev['path'] if prev else None;self.tree.delete(*self.tree.get_children());self.rows={}
        words=self.query.get().casefold().split()
        for r in self.all_rows:
            if self.filter.get()=='Favorites' and not r['favorite']:continue
            if not all(w in (str(r['path'])+' '+r['group']).casefold() for w in words):continue
            current=self.app.project and key(r['path'])==key(self.app.project)
            label=('★ ' if r['favorite'] else '')+r['path'].stem+(' (open)' if current else '')
            i=self.tree.insert('','end',text=label,values=(r['group'] or 'Ungrouped',datetime.fromtimestamp(r['mtime']).strftime('%Y-%m-%d %H:%M') if r['exists'] else 'Missing'));self.rows[i]=r
            if p==r['path']:self.tree.selection_set(i)
        self.select_project()
    def select_project(self,event=None):
        r=self.current();p=r['path'] if r else None
        if p!=self.loaded_path:
            self.source=None;self.source_stamp=None;self.loaded_path=None;self.content_rows={};self.selected_routes.clear();self.content.delete(*self.content.get_children())
        self.details.set((str(p)+'\n'+f"{r['size']/1048576:.1f} MB" if r['exists'] else str(p)+'\nFile not found') if r else 'Select a project to view its location.')
        self.update_buttons()
    def update_buttons(self):
        r=self.current();a=self.app;current=bool(r and a.project and key(r['path'])==key(a.project));available=bool(r and r['exists'] and not current)
        self.destination.set('Open project: '+(a.project.stem if a.project else 'None — create or open a project before copying.'))
        self.remember_selection()
        hidden=len(self.selected_routes)-len(self.content.selection())
        self.selection_status.set(f'{len(self.selected_routes)} selected'+(f' ({hidden} hidden)' if hidden else '')+f' · {len(self.content_rows)} visible')
        self.fav.configure(text='Remove favorite' if r and r['favorite'] else 'Favorite');self.fav.state(['!disabled'] if r else ['disabled']);self.group.state(['!disabled'] if r else ['disabled'])
        self.delete_btn.configure(text='Remove missing entry…' if r and not r['exists'] else 'Delete project…');self.delete_btn.state(['!disabled'] if r and not current else ['disabled'])
        self.open_btn.state(['!disabled'] if available else ['disabled']);self.load_btn.state(['!disabled'] if available else ['disabled']);self.copy_btn.state(['!disabled'] if available and a.project and self.source is not None and self.selected_routes else ['disabled']);self.share_btn.state(['!disabled'] if available and self.source is not None and self.selected_routes else ['disabled'])
    def browse(self):
        p=filedialog.askopenfilename(parent=self,title='Add an existing project',filetypes=[('FTT projects','*.ftt *.nvfw.json')]);
        if not p:return
        try:register(self.app.preferences_path,p);self.refresh()
        except Exception as exc:messagebox.showerror('Project library',str(exc),parent=self)
    def favorite(self):
        r=self.current()
        if r:register(self.app.preferences_path,r['path'],favorite=not r['favorite']);self.refresh()
    def set_group(self):
        r=self.current()
        if not r:return
        value=simpledialog.askstring('Organize project','Group name (for example: Adventures, Companions, Experiments). Leave blank to ungroup.',initialvalue=r['group'],parent=self)
        if value is not None:register(self.app.preferences_path,r['path'],group=value.strip()[:80]);self.refresh()
    def delete_selected(self):
        r=self.current();a=self.app
        if not r:return
        p=r['path'];protected=(getattr(a,'session_path',None),a.preferences_path)
        try:
            expected=check_deletion(a.preferences_path,p,a.project,protected)
            if expected is None:
                title='Remove missing project';prompt=f'Remove this missing project from the library and recent projects?\n\n{p}'
            else:
                title='Delete project';prompt=f'Permanently delete {p.name}?\n\n{p}\n\nThis deletes the saved project and its embedded content. It cannot be undone. Published mods, other projects and separate backups are not deleted.'
            if not messagebox.askyesno(title,prompt,parent=self):return
            deleted=delete_project(a.preferences_path,p,expected=expected,active=a.project,protected=(getattr(a,'session_path',None),a.preferences_path))
            a.status.set(('Deleted project: ' if deleted else 'Removed missing project: ')+p.name)
        except (OSError,ValueError,TypeError) as exc:messagebox.showerror('Cannot delete project',str(exc),parent=self)
        finally:self.refresh()
    def open_selected(self):
        r=self.current()
        if not r or not r['exists'] or (self.app.project and key(r['path'])==key(self.app.project)):return
        self.app.open_project(r['path']);self.refresh()
    def new_project(self):self.app.new();self.refresh()
    def load_contents(self):
        r=self.current()
        if not r or not r['exists']:return
        self.source=None;self.source_stamp=None;self.loaded_path=None;self.content_rows={};self.selected_routes.clear();self.content.delete(*self.content.get_children());self.update_buttons()
        try:
            if self.app.project and key(r['path'])==key(self.app.project):raise ValueError('Choose another saved project.')
            source,st=self.app.read_project(r['path']);self.source=source;self.source_stamp=st;self.loaded_path=r['path'];self.content.delete(*self.content.get_children());self.content_rows={}
            self.content_query.set('');self.category.set('All content');self.draw_contents()
            if not self.content_rows:messagebox.showinfo('Saved contents','No transferable content in this project.',parent=self)
        except Exception as exc:messagebox.showerror('Cannot read project',str(exc),parent=self)
    def remember_selection(self):
        self.selected_routes.difference_update(self.content_rows.values())
        self.selected_routes.update(self.content_rows[i] for i in self.content.selection() if i in self.content_rows)
    def draw_contents(self):
        self.remember_selection()
        self.content.delete(*self.content.get_children());self.content_rows={}
        if self.source is not None:
            words=self.content_query.get().casefold().split();category=self.category.get()
            for route,name,kind in sorted(items(self.source),key=lambda x:(CATEGORIES[x[0][0]],x[1].casefold(),str(x[0]))):
                group=CATEGORIES[route[0]]
                if category!='All content' and category!=group:continue
                if not all(w in (name+' '+kind+' '+group).casefold() for w in words):continue
                i=self.content.insert('','end',text=name,values=(kind,));self.content_rows[i]=route
        self.content.selection_set(tuple(i for i,k in self.content_rows.items() if k in self.selected_routes))
        self.update_buttons()
    def select_visible(self):
        self.content.selection_set(tuple(i for i,k in self.content_rows.items() if not (k[0]=='npc' and not self.source.narrative['npcs'][k[1]].get('clone'))));self.update_buttons()
    def clear_selection(self):
        self.selected_routes.clear();self.content.selection_remove(*self.content.selection());self.update_buttons()
    def share_selected(self):
        r=self.current();self.remember_selection();selection=sorted(self.selected_routes,key=str)
        if not r or not selection or self.source is None or r['path']!=self.loaded_path:return
        try:
            if stamp(r['path'])!=self.source_stamp:raise ValueError('Source changed. Reload saved contents first.')
            from ftt.projects.portable_content import prepare,write_new
            candidate,review=prepare(self.source,selection,self.app.game_master,r['path'].stem+' content',connected=self.connected.get(),residents=self.residents.get())
            if not messagebox.askyesno('Reusable content',review+'\n\nOnly share assets you have permission to redistribute. Save as a new independent FTT project?',parent=self):return
            path=filedialog.asksaveasfilename(parent=self,defaultextension='.ftt',filetypes=[('Reusable FTT project','*.ftt')])
            if not path:return
            if stamp(r['path'])!=self.source_stamp:raise ValueError('Source changed during review. Reload saved contents.')
            write_new(path,candidate);register(self.app.preferences_path,path,group='Reusable content');self.refresh()
            messagebox.showinfo('Reusable content saved','Use the Project library to copy the content into another mod. The source project is unchanged.',parent=self)
        except Exception as exc:messagebox.showerror('Cannot share content',str(exc),parent=self)
    def copy_selected(self):
        a=self.app;r=self.current();self.remember_selection();selection=sorted(self.selected_routes,key=str)
        if not selection or not r or not a.project or self.source is None or r['path']!=self.loaded_path:return
        try:
            if key(r['path'])==key(a.project):raise ValueError('Open a different receiving project first.')
            if stamp(r['path'])!=self.source_stamp:raise ValueError('The source project changed. Reload saved contents first.')
            if not a.publish_ready() or not a.prepare_location_change():return
            a.end_stroke();a.finish_edit();a.settings()
            destination=a.project;original=a.world
            candidate,review=transfer_review(self.source,original,selection,a.game_master,self.connected.get(),self.residents.get())
            text=f"Copy {len(selection)} selected item(s) from {r['path'].stem} into {a.project.stem}?\n\nThe original project will not change. The copy is undoable."
            text+='\n\n'+review
            if not messagebox.askyesno('Copy project content',text,parent=self):return
            if stamp(r['path'])!=self.source_stamp:raise ValueError('Source changed during review. Reload saved contents.')
            if a.project!=destination or a.world is not original:raise ValueError('Destination changed during review. Review the transfer again.')
            a.snapshot('Copy from '+r['path'].stem);a.activate_exterior(candidate);a.finish_edit();a.queue_project_autosave();a.workflows.refresh();a.status.set('Copied project content. Save to keep the changes.')
            messagebox.showinfo('Content copied','The selected content is now in your open project. Save the project to retain the changes.',parent=self);self.update_buttons()
        except Exception as exc:messagebox.showerror('Cannot copy project content',str(exc),parent=self)


def open_library(app):
    win=getattr(app,'saved_project_library_window',None)
    if win is not None and win.winfo_exists():win.refresh();win.lift();return win
    app.saved_project_library_window=ProjectLibrary(app);return app.saved_project_library_window
