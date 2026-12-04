"""Shared, bounded asset thumbnails and selection previews for asset-bearing lists.
All Tk/GL work stays on the UI thread; mesh decoding uses App.mesh_for's worker.
"""
from window_policy import EditorWindow
from collections import OrderedDict
import tkinter as tk
from tkinter import ttk
from mesh_view import Preview, projected_faces
from preview_link import PreviewLink
from viewport import Camera


def entry_for(app, base):
    return getattr(getattr(app,'game_master',None),'entries',{}).get(base)


def model_entry(app, row):
    """Record Studio uses a different FormID namespace. Match model paths, never IDs."""
    if not row or not getattr(row,'model',None):return None
    master=getattr(app,'game_master',None)
    key=(id(master),getattr(app,'mesh_epoch',None))
    if getattr(app,'_visual_model_key',None)!=key:
        app._visual_model_key=key;app._visual_model_index={}
        for e in getattr(master,'entries',{}).values():
            if e.model:app._visual_model_index.setdefault(e.model.replace('/','\\').casefold(),e)
    return app._visual_model_index.get(row.model.replace('/','\\').casefold())


def thumbnail_photo(widget, renderer, mesh, width=64, height=48):
    if renderer:
        try:
            from gpu_view import thumbnail
            return tk.PhotoImage(master=widget,data=thumbnail(renderer,mesh,width,height),format='PPM')
        except Exception:pass
    # Same camera/shading as the standard software preview; no fake mesh proxies.
    if len(mesh.faces)>18000:return None
    try:
        from PIL import Image,ImageDraw
        cam=Camera(exaggeration=1);cam.width=width;cam.height=height
        b=mesh.bounds;cam.x,cam.y,cam.z=((a+c)/2 for a,c in b);cam.extent=max(1,*(c-a for a,c in b));cam.zoom=1.35
        im=Image.new('RGB',(width,height),'#10151b');draw=ImageDraw.Draw(im)
        for _,q,col in sorted(projected_faces(mesh,mesh.vertices,cam,18000),key=lambda x:x[0],reverse=True):draw.polygon([(p[0],p[1]) for p in q],fill=col)
        return tk.PhotoImage(master=widget,data=f'P6\n{width} {height}\n255\n'.encode()+im.tobytes(),format='PPM')
    except Exception:return None


class RowVisuals:
    """Treeview thumbnails, bounded work and image retention, independent of selection."""
    def __init__(self,tree,app,get_asset):
        self.tree,self.app,self.get_asset=tree,app,get_asset;self.cache=OrderedDict();self.shown={};self.job=None;self.closed=False
        ttk.Style(tree).configure('AssetVisual.Treeview',rowheight=54)
        tree.configure(style='AssetVisual.Treeview');self.placeholder=tk.PhotoImage(master=tree,width=64,height=48)
        self.placeholder.put('#293440',to=(0,0,64,48));self.placeholder.put('#768493',to=(24,12,40,36));self.placeholder.put('#293440',to=(26,14,38,34))
        self.missing=tk.PhotoImage(master=tree,width=64,height=48);self.missing.put('#202832',to=(0,0,64,48));self.missing.put('#65717c',to=(22,23,42,25))
        tree.bind('<Destroy>',self.close,add='+');self.job=tree.after(80,self.tick)
    def close(self,event=None):
        if event is not None and event.widget is not self.tree:return
        self.closed=True
        if self.job is not None:
            try:self.tree.after_cancel(self.job)
            except tk.TclError:pass
            self.job=None
        self.shown.clear();self.cache.clear()
    def visible(self):
        t=self.tree
        return list(dict.fromkeys(i for y in range(0,t.winfo_height(),12) if (i:=t.identify_row(y))))
    def tick(self):
        self.job=None
        if self.closed:return
        try:
            t=self.tree;app=self.app
            if not t.winfo_ismapped():return
            renderer=getattr(getattr(app,'view',None),'renderer',None)
            scope=(id(getattr(app,'game_master',None)),getattr(app,'mesh_epoch',None),id(renderer),bool(app.use_textures.get()))
            if getattr(self,'scope',None)!=scope:self.scope=scope;self.cache.clear();self.shown.clear()
            visible=self.visible();rendered=0
            for iid in list(self.shown):
                if iid not in visible:
                    if t.exists(iid):t.item(iid,image='')
                    self.shown.pop(iid,None)
            for iid in visible:
                a=self.get_asset(iid);key=(a.id,a.model) if a else None
                if key is None or not a.model:photo=self.missing
                elif key in self.cache:photo=self.cache[key];self.cache.move_to_end(key)
                else:
                    photo=self.placeholder
                    mesh=app.mesh_for(a.id,True)
                    if a.id in app.mesh_cache:
                        if mesh is None:photo=self.missing;self.cache[key]=photo
                        elif rendered<2:
                            rendered+=1;photo=thumbnail_photo(t,renderer,mesh) or self.missing;self.cache[key]=photo
                if self.shown.get(iid) is not photo or str(photo) not in t.item(iid,'image'):
                    t.item(iid,image=photo);self.shown[iid]=photo
            while len(self.cache)>128:self.cache.popitem(last=False)
        except tk.TclError:pass
        finally:
            if not self.closed:self.job=self.tree.after(160,self.tick)


class SelectionVisual(ttk.Frame):
    """Live draggable model preview for ordinary text lists and selectors."""
    def __init__(self,parent,app,get_asset,height=110):
        super().__init__(parent);self.app=app;self.get_asset=get_asset;self.closed=False;self.job=None
        self.canvas=tk.Canvas(self,bg='#10151b',height=height,highlightthickness=0);self.canvas.pack(fill='both',expand=True)
        self.preview=Preview(self.canvas,getattr(app.view,'renderer',None));self.link=PreviewLink(self,app)
        self.bind('<Destroy>',self.close,add='+');self.job=self.after(80,self.tick)
    def tick(self):
        self.job=None
        if self.closed:return
        try:
            if self.winfo_ismapped():self.link.show(self.preview,self.get_asset())
        except tk.TclError:pass
        finally:
            if not self.closed:self.job=self.after(180,self.tick)
    def close(self,event=None):
        if event is not None and event.widget is not self:return
        self.closed=True
        if self.job is not None:
            try:self.after_cancel(self.job)
            except tk.TclError:pass
            self.job=None


def choose_asset(owner,app,entries,callback,title='Choose door appearance',initial='',selected_id=None):
    """Visual modal selector. Preserve the caller's existing modal grab."""
    d=EditorWindow(owner);d.title(title);d.geometry('900x600');d.minsize(680,420);d.transient(owner);previous=owner.grab_current()
    root=ttk.Frame(d,padding=14);root.pack(fill='both',expand=True);ttk.Label(root,text=title,style='Title.TLabel').pack(anchor='w');ttk.Label(root,text='Search by name, then select a model to see its preview.',style='Hint.TLabel').pack(anchor='w',pady=(3,6));q=tk.StringVar(d,value=initial);searchrow=ttk.Frame(root);searchrow.pack(fill='x',pady=(0,6));ttk.Label(searchrow,text='Search').pack(side='left',padx=(0,6));search=ttk.Entry(searchrow,textvariable=q);search.pack(side='left',fill='x',expand=True);ttk.Button(searchrow,text='Clear',command=lambda:q.set('')).pack(side='left',padx=(6,0));footer=ttk.Frame(root);footer.pack(side='bottom',fill='x',pady=(8,0));body=ttk.Frame(root);body.pack(fill='both',expand=True);left=ttk.Frame(body);left.pack(side='left',fill='both',expand=True)
    t=ttk.Treeview(left,show='tree',selectmode='browse');scroll=ttk.Scrollbar(left,command=t.yview);t.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');t.pack(fill='both',expand=True);t.column('#0',width=340,minwidth=150)
    data={str(a.id):a for a in entries};t.visuals=RowVisuals(t,app,data.get)
    def selected():
        s=t.selection();return data.get(s[0]) if s else None
    right=ttk.Frame(body,width=290);right.pack(side='right',fill='y',padx=(12,0));right.pack_propagate(False);ttk.Label(right,text='Model preview',style='Section.TLabel').pack(anchor='w');p=SelectionVisual(right,app,selected,height=200);p.pack(fill='both',expand=True,pady=4);detail=tk.StringVar(d);ttk.Label(right,textvariable=detail,wraplength=280).pack(fill='x');ttk.Label(right,text='Drag to rotate · wheel to zoom',style='Hint.TLabel').pack(anchor='w',pady=(4,0))
    def close():
        d.destroy()
        if previous and previous.winfo_exists():previous.grab_set()
    def accept(*_):
        a=selected()
        if a:close();callback(a)
    def update_selection(*_):
        a=selected();detail.set((a.name or a.edid) if a else 'Select a model to preview');use.state(['!disabled'] if a else ['disabled'])
    def refresh(*_):
        sel=t.selection();t.delete(*t.get_children());words=q.get().casefold().split()
        for a in sorted(data.values(),key=lambda a:(a.name or a.edid).casefold()):
            if all(w in f'{a.name} {a.edid} {a.id:08X} {a.model}'.casefold() for w in words):t.insert('','end',iid=str(a.id),text=f'{a.name} · {a.edid}' if a.name and a.name!=a.edid else a.edid)
        if sel and t.exists(sel[0]):t.selection_set(sel[0]);t.see(sel[0])
        n=len(t.get_children());count.set(f'{n:,} matching models — select one to continue.' if n else 'No matches. Clear the search or try another name.' if data else 'No eligible models. Check game setup or try another asset category.');update_selection()
    count=tk.StringVar(d);ttk.Label(footer,textvariable=count,style='Hint.TLabel',wraplength=400).pack(side='left',fill='x',expand=True);ttk.Button(footer,text='Cancel',command=close).pack(side='right');use=ttk.Button(footer,text='Use selected model',style='Accent.TButton',command=accept);use.pack(side='right',padx=5)
    t.bind('<<TreeviewSelect>>',update_selection,add='+');q.trace_add('write',refresh);refresh()
    if selected_id is not None and t.exists(str(selected_id)):t.selection_set(str(selected_id));t.see(str(selected_id))
    update_selection();t.bind('<Double-Button-1>',lambda e:accept() if t.identify_row(e.y) else None);t.bind('<Return>',accept);d.bind('<Escape>',lambda e:close());d.protocol('WM_DELETE_WINDOW',close);from window_policy import center_dialog
    center_dialog(d,owner);d.lift();d.grab_set();search.focus_set();return d


def open_selection_visual(owner,app,get_asset):
    """One live preview per placed-object workspace; a modal owner retains its grab.
    Keep the same non-modal preview behavior as the library.
    """
    existing=getattr(owner,'_placed_visual_popup',None)
    if existing and existing.winfo_exists():existing.lift();return existing
    d=EditorWindow(owner);owner._placed_visual_popup=d;d.title('Selected object · 3D preview');d.geometry('440x400')
    frame=ttk.Frame(d,padding=8);frame.pack(fill='both',expand=True);ttk.Label(frame,text='Drag to rotate · Wheel to zoom',style='Hint.TLabel').pack(anchor='w');p=SelectionVisual(frame,app,get_asset,height=250);p.pack(fill='both',expand=True)
    def close():
        d.destroy();owner._placed_visual_popup=None
    ttk.Button(frame,text='Close',command=close).pack(anchor='e',pady=4);d.protocol('WM_DELETE_WINDOW',close);d.bind('<Escape>',lambda e:close())
    return d
