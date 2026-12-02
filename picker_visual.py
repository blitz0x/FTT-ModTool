"""Shared selection inspector: real textures, models, or record metadata.
Texture data is loaded through the app's bounded asynchronous asset cache.
"""
from window_policy import EditorWindow
import io
import tkinter as tk
from processing import track_future
from tkinter import ttk
from asset_visuals import model_entry
from mesh_view import Preview
from preview_link import PreviewLink


def texture_path(path):
    path=path.replace('\\','/').strip('/').lower()
    if not path or not path.endswith(('.dds','.png','.tga','.bmp','.jpg','.jpeg')):return None
    return path if path.startswith('textures/') else 'textures/'+path


def record_texture(index,row):
    """Resolve the actual indexed record's texture, not a similarly numbered base record."""
    from core import string, U
    if row.typ not in ('LTEX','TXST') and not row.top:return None
    fields=index.read(row).fields()
    if row.typ=='LTEX':
        ref=fields.get('TNAM',b'')
        if len(ref)!=4:return None
        n=U('<I',ref)[0];context=index.sources[row.source].context
        if not n or n>>24>=len(context):return None
        target=index.winners.get((context[n>>24],n&0xffffff))
        if not target or target.typ!='TXST':return None
        fields=index.read(target).fields()
    if row.typ in ('LTEX','TXST'):return texture_path(string(fields.get('TX00',b'')))
    for key in ('ICON','MICO'):
        raw=fields.get(key,b'')
        if raw:
            path=texture_path(string(raw))
            if path:return path
    return None


def image_bytes(raw,size=192,repeat=False,square=False):
    from PIL import Image
    from dds_preview import thumbnail_source
    with Image.open(io.BytesIO(thumbnail_source(raw,size))) as src:
        if src.width*src.height>67_108_864:raise ValueError('Texture dimensions exceed preview budget')
        im=src.convert('RGB')
        if square:im=im.resize((size,size),Image.Resampling.LANCZOS)
        else:im.thumbnail((size,size),Image.Resampling.LANCZOS)
        if repeat:
            tile=im.resize((size//2,size//2),Image.Resampling.LANCZOS);im=Image.new('RGB',(size,size))
            for y in (0,size//2):
                for x in (0,size//2):im.paste(tile,(x,y))
        return f'P6\n{im.width} {im.height}\n255\n'.encode()+im.tobytes()


class AssetInspector(ttk.Frame):
    def __init__(self,parent,app,get_selection,index=None,compact=False):
        super().__init__(parent);self.app=app;self.compact=compact;self.get_selection=get_selection;self.index=index;self.job=None;self.closed=False;self.key=None;self.render_key=None;self.path=None;self.asset=None;self.photo=None;self.model_future=None;self.direct_model=False
        self.heading=tk.StringVar(self,value='Selection inspector');self.detail=tk.StringVar(self,value='Select a result to inspect it.');self.status=tk.StringVar(self);self.repeat=tk.BooleanVar(self,value=False)
        ttk.Label(self,textvariable=self.heading,style='Section.TLabel').pack(anchor='w');ttk.Label(self,textvariable=self.detail,wraplength=190 if compact else 275,justify='left').pack(fill='x',pady=5)
        self.body=ttk.Frame(self);self.body.pack(fill='both',expand=True)
        self.canvas=tk.Canvas(self.body,bg='#10151b',height=120 if compact else 180,highlightthickness=0);self.preview=Preview(self.canvas,getattr(app.view,'renderer',None));self.link=PreviewLink(self,app)
        self.image=tk.Label(self.body,bg='#10151b',fg='#dce4ed',text='Select an asset',wraplength=180 if compact else 240);self.image.pack(fill='both',expand=True)
        self.repeat_button=ttk.Checkbutton(self,text='Repeat texture (2 × 2)',variable=self.repeat,command=self.refresh);self.repeat_button.pack(anchor='w',pady=3);self.repeat_button.state(['disabled'])
        ttk.Label(self,textvariable=self.status,wraplength=190 if compact else 275,style='Hint.TLabel').pack(fill='x',pady=(2,0));self.bind('<Destroy>',self.close,add='+');self.job=self.after(80,self.tick)
    def close(self,event=None):
        if event is not None and event.widget is not self:return
        self.closed=True
        if self.model_future is not None:self.model_future.cancel();self.model_future=None
        if self.job is not None:
            try:self.after_cancel(self.job)
            except tk.TclError:pass
            self.job=None
    def tick(self):
        self.job=None
        if self.closed:return
        try:
            if self.winfo_ismapped():self.refresh()
        except tk.TclError:pass
        finally:
            if not self.closed:self.job=self.after(140,self.tick)
    def refresh(self,*_):
        row=self.get_selection();master=self.app.game_master;index=self.index() if callable(self.index) else self.index
        key=(id(master),id(index),getattr(self.app,'mesh_epoch',None),row)
        if key!=self.key:
            if self.model_future is not None:self.model_future.cancel();self.model_future=None
            self.direct_model=False;self.key=key;self.render_key=None;self.photo=None;self.image.configure(image='',text='No visual preview');self.path=None;self.asset=None;self.error=''
            if row is None:self.detail.set('Select a result to inspect it.')
            else:
                self.detail.set((row.name or row.edid or row.typ) if self.compact else f'{row.name or row.edid or row.typ}\n{row.edid} · {row.typ} {row.id:08X}\n{row.source}')
                try:
                    if index:
                        self.asset=model_entry(self.app,row)
                        if row.typ in ('LTEX','TXST') or not row.model:self.path=record_texture(index,row)
                        self.direct_model=bool(row.model and not self.asset and not self.path)
                    else:
                        self.path=getattr(master,'landscape_paths',{}).get(row.id) if row.typ=='LTEX' else getattr(row,'preview_texture',None)
                        self.asset=model_entry(self.app,row) if row.model else None
                        self.direct_model=bool(row.model and not self.asset and not self.path)
                except (ValueError,KeyError,OSError, __import__('struct').error) as exc:self.error=str(exc)
                if not self.compact:
                    if self.path:self.detail.set(self.detail.get()+'\n'+self.path)
                    elif row.model:self.detail.set(self.detail.get()+'\n'+row.model)
            self.canvas.pack_forget();self.image.pack_forget()
            if self.path:
                self.heading.set('2D texture inspector');self.image.pack(fill='both',expand=True);self.repeat_button.state(['!disabled']);self.status.set('Landscape tile · repeats every 256 game units' if row.typ=='LTEX' else 'Inventory icon' if getattr(row,'preview_texture',None) else 'Original texture image')
            elif self.asset or self.direct_model:
                self.heading.set('3D model inspector');self.canvas.pack(fill='both',expand=True);self.repeat_button.state(['disabled']);self.status.set('Drag to rotate · wheel to zoom')
                if self.direct_model:
                    self.preview.set(message='Loading model from game Data…')
                    try:
                        self.app.ensure_mesh_library();library=self.app.mesh_library
                        if library is None:raise ValueError('Game Data folder is not loaded')
                        self.model_future=track_future(self,'Loading asset model…',self.app.mesh_executor.submit(library.load,row.model))
                    except Exception as exc:self.preview.set(message=str(exc))
            else:
                self.heading.set('Selection inspector');self.image.pack(fill='both',expand=True);self.repeat_button.state(['disabled']);self.status.set(self.error or ('Texture path unavailable' if row and row.typ in ('LTEX','TXST') else 'No resolved visual asset' if row else ''))
                self.image.configure(text='Preview unavailable' if row else 'Select an asset')
        if self.path:
            path,raw,msg=self.app.land_for(row.id if index is None and row.typ=='LTEX' else self.path)
            k=(path,id(raw),msg,self.repeat.get())
            if k==self.render_key:return
            self.render_key=k
            if not raw:self.image.configure(image='',text=msg or 'Texture unavailable');return
            try:
                fallback=False
                try:data=image_bytes(raw,192,self.repeat.get())
                except (ImportError,OSError,ValueError,NotImplementedError) as decode_error:
                    fallback=True
                    if not self.app.renderer:raise ValueError('Texture decoder unavailable: '+str(decode_error))
                    from terrain_visual import texture_preview
                    data=texture_preview(self.app.renderer,path,raw,192);self.app.request_redraw()
                self.photo=tk.PhotoImage(master=self,data=data,format='PPM')
                if self.repeat.get() and fallback:
                    tile=self.photo.subsample(2,2);self.photo=tk.PhotoImage(master=self,width=192,height=192)
                    for x in (0,96):
                        for y in (0,96):self.photo.tk.call(str(self.photo),'copy',str(tile),'-to',x,y)
                self.image.configure(image=self.photo,text='')
            except Exception as exc:self.image.configure(image='',text='Preview unavailable\n'+str(exc))
        elif self.asset:self.link.show(self.preview,self.asset)
        elif self.direct_model and self.model_future is not None and self.model_future.done():
            future=self.model_future;self.model_future=None
            try:
                self.preview.renderer=self.app.view.renderer;self.preview.set(future.result())
                self.status.set('Game Data model · drag to rotate · wheel to zoom')
            except Exception as exc:
                self.preview.set(message='Model unavailable');self.status.set(str(exc))


def choose_record(owner,app,title,types,callback,*,allowed_ids=None,selected_id=None,repeat=False):
    d=EditorWindow(owner);d.title(title);d.geometry('850x550');d.minsize(610,370);previous=owner.grab_current();master=app.game_master
    f=ttk.Frame(d,padding=10);f.pack(fill='both',expand=True);ttk.Label(f,text='Search by name, FormID or source plugin').pack(anchor='w');q=tk.StringVar(d);entry=ttk.Entry(f,textvariable=q);entry.pack(fill='x',pady=(3,7));footer=ttk.Frame(f);footer.pack(side='bottom',fill='x',pady=(8,0));body=ttk.Frame(f);body.pack(fill='both',expand=True)
    right=ttk.Frame(body,width=290);right.pack(side='right',fill='y',padx=(8,0));right.pack_propagate(False);left=ttk.Frame(body);left.pack(side='left',fill='both',expand=True);lb=tk.Listbox(left,bg='#10151b',fg='#dce4ed',selectbackground='#385b74',exportselection=False);sb=ttk.Scrollbar(left,command=lb.yview);sb.pack(side='right',fill='y');lb.configure(yscrollcommand=sb.set);lb.pack(fill='both',expand=True);results=[]
    def selected():
        s=lb.curselection();return results[s[0]] if s and s[0]<len(results) else None
    inspector=AssetInspector(right,app,selected);inspector.pack(fill='both',expand=True);inspector.repeat.set(repeat);count=tk.StringVar(d);ttk.Label(footer,textvariable=count).pack(side='left')
    def close():
        d.destroy()
        if previous and previous.winfo_exists():previous.grab_set()
    def accept(*_):
        a=selected()
        if a and app.game_master is master:close();callback(a)
    def change(*_):
        use.state(['!disabled'] if selected() else ['disabled']);inspector.refresh()
    def refresh(*_):
        old=selected();results[:]=[e for e in master.search(q.get(),types) if (e.typ!='CELL' or e.id in master.interiors) and (allowed_ids is None or e.id in allowed_ids)][:2000];lb.delete(0,'end')
        for i,e in enumerate(results):
            lb.insert('end',e.label())
            if e.id==(old.id if old else selected_id):lb.selection_set(i);lb.see(i)
        count.set(f'{len(results):,} results shown');change()
    ttk.Button(footer,text='Cancel',command=close).pack(side='right');use=ttk.Button(footer,text='Use selected',style='Accent.TButton',command=accept);use.pack(side='right',padx=5);q.trace_add('write',refresh);lb.bind('<<ListboxSelect>>',change);lb.bind('<Double-Button-1>',accept);lb.bind('<Return>',accept);d.bind('<Escape>',lambda _:close());d.protocol('WM_DELETE_WINDOW',close);refresh();d.grab_set();entry.focus_set();from window_policy import center_dialog;center_dialog(d,owner);return d
