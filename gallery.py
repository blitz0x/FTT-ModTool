"""Responsive, virtualized asset gallery. Only visible thumbnails are rendered."""
from window_policy import EditorWindow
import math
import tkinter as tk
from tkinter import ttk
from collections import OrderedDict
from asset_browser import CATEGORIES, PAGE_SIZE
from design_ui import BG, PANEL, FG, MUTED, ACC, BORDER, SELECT, FONT
from preferences import read_settings, update_settings
from gpu_view import thumbnail
from mesh_view import Preview

SIZES = {'Compact': 152, 'Standard': 208, 'Large': 280}
SORTS = ('Relevance / Editor ID', 'Display name', 'Editor ID', 'Source plugin')


def filter_results(matches, source='All sources', order=SORTS[0]):
    rows = [a for a in matches if source == 'All sources' or getattr(a, 'source', 'FalloutNV.esm') == source]
    if order == 'Display name': rows.sort(key=lambda a: ((a.name or a.edid).casefold(), a.edid.casefold(), a.id))
    elif order == 'Editor ID': rows.sort(key=lambda a: (a.edid.casefold(), a.id))
    elif order == 'Source plugin': rows.sort(key=lambda a: (getattr(a, 'source', '').casefold(), a.edid.casefold(), a.id))
    return rows


class Gallery(EditorWindow):
    CACHE_LIMIT = 96
    def __init__(self, app, parent=None):
        super().__init__(parent or app)
        self.app = app
        self.title(getattr(app,'gallery_title','Visual Asset Gallery'))
        self.allow_scatter=getattr(app,'allow_scatter',True);self.place_label=getattr(app,'gallery_place_label','Place in world');self.pref_prefix=getattr(app,'gallery_pref_prefix','gallery')
        self.geometry('1180x790'); self.minsize(980, 620); self.configure(bg=BG)
        self.timer = self.layout_timer = self.search_timer = None
        self.photos = OrderedDict(); self.tiles = {}; self.rows = []; self.selected_id = None
        self.signature = None; self.render_key = None; self.cols = 1; self.closed = False; self._syncing = False
        prefs = read_settings(app.preferences_path)
        self.size = tk.StringVar(self, value=prefs.get(self.pref_prefix+'_size', 'Standard'))
        if self.size.get() not in SIZES: self.size.set('Standard')
        self.order = tk.StringVar(self, value=prefs.get(self.pref_prefix+'_sort', SORTS[0]))
        if self.order.get() not in SORTS: self.order.set(SORTS[0])
        self.source = tk.StringVar(self, value='All sources')
        self.query = tk.StringVar(self, value=app.query.get())
        self.category = tk.StringVar(self, value=app.kind.get())
        self.heading = ttk.Frame(self, padding=(12,9)); self.heading.pack(fill='x')
        ttk.Label(self.heading, text='Asset Library', style='Title.TLabel').pack(side='left')
        self.count = ttk.Label(self.heading, style='Hint.TLabel'); self.count.pack(side='right')
        top = ttk.Frame(self, padding=(12,0,12,5)); top.pack(fill='x')
        ttk.Label(top,text='Category').pack(side='left',padx=(0,5))
        ttk.Combobox(top,textvariable=self.category,values=getattr(app,'gallery_categories',CATEGORIES),state='readonly',width=23).pack(side='left',padx=(0,10))
        ttk.Label(top,text='Search').pack(side='left',padx=(0,5))
        self.search = ttk.Entry(top,textvariable=self.query); self.search.pack(side='left',fill='x',expand=True)
        ttk.Button(top,text='Clear',command=lambda:self.query.set('')).pack(side='left',padx=(4,8))
        ttk.Button(top,text='Favorites',command=lambda:self.category.set('Favorites')).pack(side='left')
        ttk.Button(top,text='Recent',command=lambda:self.category.set('Recently used')).pack(side='left',padx=(5,0))
        opts=ttk.Frame(self,padding=(12,0,12,8)); opts.pack(fill='x')
        ttk.Label(opts,text='Source').pack(side='left')
        self.source_box=ttk.Combobox(opts,textvariable=self.source,values=('All sources',),state='readonly',width=19); self.source_box.pack(side='left',padx=(5,12))
        ttk.Label(opts,text='Sort').pack(side='left')
        ttk.Combobox(opts,textvariable=self.order,values=SORTS,state='readonly',width=20).pack(side='left',padx=(5,12))
        ttk.Label(opts,text='Thumbnail size').pack(side='left')
        ttk.Combobox(opts,textvariable=self.size,values=tuple(SIZES),state='readonly',width=10).pack(side='left',padx=5)
        ttk.Checkbutton(opts,text='Show helpers',variable=app.show_helpers,command=app.refresh_assets).pack(side='right')
        body=ttk.Frame(self,padding=(12,0,12,0)); body.pack(fill='both',expand=True)
        sidebar=ttk.Frame(body,width=304,padding=(10,4,0,4)); sidebar.pack(side='right',fill='y'); sidebar.pack_propagate(False)
        self.canvas=tk.Canvas(body,bg=BG,highlightthickness=0,takefocus=True); scrollbar=ttk.Scrollbar(body,orient='vertical',command=self.scroll)
        scrollbar.pack(side='right',fill='y'); self.canvas.pack(side='left',fill='both',expand=True); self.canvas.configure(yscrollcommand=scrollbar.set)
        ttk.Label(sidebar,text='Selected asset · 3D preview',style='Section.TLabel').pack(anchor='w')
        actions=ttk.Frame(sidebar);actions.pack(side='bottom',fill='x',pady=(4,0))
        self.favorite=ttk.Button(actions,text='Add to favorites',command=self.toggle_selected); self.favorite.pack(fill='x',pady=2)
        self.place_button=ttk.Button(actions,text=self.place_label,style='Accent.TButton',command=self.place); self.place_button.pack(fill='x',pady=2)
        self.scatter=ttk.Button(actions,text='Add to scatter palette',command=self.scatter_selected)
        if self.allow_scatter:self.scatter.pack(fill='x',pady=2)
        detail_frame=ttk.Frame(sidebar);detail_frame.pack(side='bottom',fill='x',pady=(6,0))
        self.detail=tk.StringVar(self,value='Select a thumbnail to inspect an asset.')
        self.detail_text=tk.Text(detail_frame,height=5,width=28,wrap='word',bg=PANEL,fg=FG,relief='flat',highlightthickness=0,font=(FONT,9),state='disabled',takefocus=False)
        detail_scroll=ttk.Scrollbar(detail_frame,orient='vertical',command=self.detail_text.yview);detail_scroll.pack(side='right',fill='y');self.detail_text.pack(side='left',fill='both',expand=True);self.detail_text.configure(yscrollcommand=detail_scroll.set)
        # Keep the model view usable under high DPI and in compact windows.
        def compact_detail(event):
            from tkinter import font
            line=font.Font(font=self.detail_text.cget('font')).metrics('linespace')
            rows=max(2,min(5,int((event.height-400)/max(1,line))))
            if int(self.detail_text.cget('height'))!=rows:self.detail_text.configure(height=rows)
        sidebar.bind('<Configure>',compact_detail,add='+')
        preview_actions=ttk.Frame(sidebar);preview_actions.pack(side='bottom',fill='x',pady=(3,0))
        self.preview=ttk.Button(preview_actions,text='Enlarge preview',command=self.preview_selected);self.preview.pack(side='left',fill='x',expand=True)
        self.reset_preview=ttk.Button(preview_actions,text='Reset view',command=lambda:app.preview_link.reset(self.model_preview));self.reset_preview.pack(side='right',padx=(4,0))
        ttk.Label(sidebar,text='Drag to rotate · Wheel to zoom',style='Hint.TLabel').pack(side='bottom',anchor='w',pady=(2,0))
        self.preview_canvas=tk.Canvas(sidebar,bg='#10151b',height=160,highlightthickness=1,highlightbackground=BORDER);self.preview_canvas.pack(fill='both',expand=True,pady=(6,0))
        self.model_preview=Preview(self.preview_canvas,app.view.renderer)
        self.preview_canvas.bind('<Double-Button-1>',lambda e:self.preview_selected())
        self.footer=ttk.Label(self,text='Browse assets with the mouse wheel or scrollbar.',style='Hint.TLabel',padding=(12,6)); self.footer.pack(fill='x')
        for v,fn in ((self.query,self.queue_search),(self.category,self.change_category),(self.source,self.filter_changed),(self.order,self.filter_changed),(self.size,self.size_changed)):
            v.trace_add('write',fn)
        for sequence,fn in (('<Configure>',self.queue_layout),('<MouseWheel>',self.wheel),('<Button-4>',self.wheel),('<Button-5>',self.wheel),('<Button-1>',self.click),('<Double-Button-1>',self.double_click),('<Button-3>',self.context),('<Return>',lambda e:self.place()),('<space>',lambda e:self.toggle_selected())):
            self.canvas.bind(sequence,fn)
        for key in ('Left','Right','Up','Down','Home','End','Prior','Next'):
            self.canvas.bind('<'+key+'>',self.keyboard)
        self.bind('<Control-f>',lambda e:(self.search.focus_set(),self.search.select_range(0,'end'),'break')[-1]); self.bind('<Escape>',lambda e:self.destroy())
        self.protocol('WM_DELETE_WINDOW',self.destroy)
        self.refresh(); self.search.focus_set()

    def queue_search(self,*_):
        if self._syncing or self.closed:return
        if self.search_timer is not None:self.after_cancel(self.search_timer)
        self.search_timer=self.after(180,self.apply_search)
    def apply_search(self):
        self.search_timer=None
        q=self.query.get()
        if self.app.query.get()!=q:self.app.query.set(q)
        else:self.refresh()
    def change_category(self,*_):
        if self._syncing or self.closed:return
        if self.search_timer is not None:self.after_cancel(self.search_timer);self.search_timer=None
        # One shared catalog for gallery and placement list.
        category=self.category.get();query=self.query.get()
        if self.app.query.get()!=query:self.app.query.set(query)
        if self.app.kind.get()!=category:self.app.kind.set(category)
        else:self.refresh()
    def filter_changed(self,*_):
        if self._syncing or self.closed:return
        self.save_prefs();self.refresh()
    def size_changed(self,*_):
        if self._syncing or self.closed:return
        self.save_prefs();self.queue_layout()
    def save_prefs(self):
        try:update_settings(self.app.preferences_path,**{self.pref_prefix+'_size':self.size.get(),self.pref_prefix+'_sort':self.order.get()})
        except OSError:pass
    def refresh(self,reset=True):
        if self.closed:return
        app=self.app
        self._syncing=True
        try:
            if self.search_timer is None and self.query.get()!=app.query.get():self.query.set(app.query.get())
            if self.category.get()!=app.kind.get():self.category.set(app.kind.get())
            if getattr(self,'source_master',None) is not app.game_master:
                initial=app.current_asset()
                self.selected_id=initial.id if initial else None
                self.source_master=app.game_master
                self.photos.clear()
                sources=sorted({getattr(e,'source','FalloutNV.esm') for e in app.game_master.entries.values()} if app.game_master else set(),key=str.casefold)
                options=('All sources',*sources);self.source_box.configure(values=options)
                if self.source.get() not in options:self.source.set('All sources')
        finally:self._syncing=False
        rows=filter_results(app.asset_matches,self.source.get(),self.order.get())
        sig=(id(app.game_master),app.kind.get(),app.query.get(),self.source.get(),self.order.get(),tuple(a.id for a in rows))
        changed=sig!=self.signature;self.signature=sig;self.rows=rows;self.index={a.id:i for i,a in enumerate(rows)}
        self.count.configure(text=f'{len(rows):,} matching assets')
        if self.selected_id not in self.index:self.selected_id=None
        self.update_detail()
        if changed:
            self.clear_tiles();self.canvas.yview_moveto(0)
        else:
            for i in self.tiles:self.update_tile(i)
        self.queue_layout()
    def update_detail(self):
        a=self.selected()
        detail=f'{a.name or a.edid}\nEditor ID: {a.edid}\nRecord: {a.typ}  {a.id:08X}\nSource: {getattr(a,"source","FalloutNV.esm")}\nModel: {a.model or "No model path"}' if a else 'Select a thumbnail to inspect an asset.'
        if a and a.typ=='LIGH':
            from lighting import description
            detail+='\n'+description(self.app.game_master,a.id)
        if self.detail.get()!=detail or not self.detail_text.get('1.0','end-1c'):
            self.detail.set(detail);self.detail_text.configure(state='normal');self.detail_text.delete('1.0','end');self.detail_text.insert('1.0',detail);self.detail_text.configure(state='disabled')
        self.favorite.configure(text='Remove from favorites' if a and a.id in self.app.favorites else 'Add to favorites')
        for b in (self.favorite,self.preview,self.place_button,self.scatter,self.reset_preview):b.state(['!disabled'] if a else ['disabled'])
        self.app.preview_link.select(a,self.model_preview)
    def follow_asset(self,a):
        self.selected_id=a.id if a and a.id in self.index else None
        self.update_detail()
        for i in self.tiles:self.update_tile(i)
    def mesh_ready(self,base):
        a=self.selected()
        if a and (a.id==base or a.id not in self.app.mesh_cache):self.app.preview_link.show(self.model_preview,a)
    def selected(self):
        i=getattr(self,'index',{}).get(self.selected_id);return self.rows[i] if i is not None else None
    def queue_layout(self,*_):
        if self.closed:return
        if self.layout_timer is None:self.layout_timer=self.after(20,self.layout)
    def clear_tiles(self):
        self.canvas.delete('all');self.tiles.clear()
    def scroll(self,*args):
        self.canvas.yview(*args);self.queue_layout()
    def wheel(self,e):
        delta=getattr(e,'delta',0);n=-1 if getattr(e,'num',0)==4 or delta>0 else 1
        self.scroll('scroll',n*3,'units');return 'break'
    def layout(self):
        self.layout_timer=None
        if self.closed:return
        c=self.canvas;w=max(1,c.winfo_width());h=max(1,c.winfo_height());tile=SIZES.get(self.size.get(),208)
        # Fixed card proportions, never stretch thumbnails across empty grid cells.
        cols=max(1,w//(tile+10));tw=max(104,min(tile,(w-10)//cols-10));th=round(tw*.73);rh=th+78
        key=(id(self.app.game_master),id(self.app.view.renderer),bool(self.app.use_textures.get()),tw,th)
        geometry=(cols,tw,th,rh,w)
        if geometry!=getattr(self,'geometry_key',None):self.clear_tiles();self.geometry_key=geometry
        if key!=self.render_key:self.clear_tiles();self.photos.clear();self.render_key=key
        self.cols=cols;self.tw=tw;self.th=th;self.rh=rh;self.left=max(0,(w-cols*(tw+10))//2)
        nr=math.ceil(len(self.rows)/cols);total=max(h,nr*rh+8);c.configure(scrollregion=(0,0,w,total),yscrollincrement=36)
        if not self.rows:
            c.delete('all');self.tiles.clear();msg='Select the game Data folder to load assets.' if not self.app.game_master else 'Choose a category or search by asset name, Editor ID, model path or FormID.' if self.app.kind.get()=='Search all' and not self.app.query.get().strip() else 'No assets match these filters. Try another category or search.'
            c.create_text(w/2, min(h/2,120),text=msg,width=max(100,w-36),fill=MUTED,font=(FONT,11),justify='center',tags='empty');return
        first=max(0,int(c.canvasy(0)//rh)-1);last=min(nr,math.ceil(c.canvasy(h)/rh)+1)
        wanted=set(range(first*cols,min(len(self.rows),last*cols)))
        for i in list(self.tiles):
            if i not in wanted:c.delete(f'tile{i}');del self.tiles[i]
        # Empty-state text has no tile tag.
        c.delete('empty')
        for i in sorted(wanted):
            if i not in self.tiles:self.draw_tile(i)
            else:self.update_tile(i)
        self.footer.configure(text=f'Showing {first*cols+1:,}–{min(len(self.rows),last*cols):,} of {len(self.rows):,} assets  •  Scroll to browse  •  Double-click to place')
        self.schedule_tick(20)
    def position(self,i):return self.left+(i%self.cols)*(self.tw+10)+5,(i//self.cols)*self.rh+5
    def draw_tile(self,i):
        a=self.rows[i];c=self.canvas;x,y=self.position(i);tag=f'tile{i}'
        frame=c.create_rectangle(x,y,x+self.tw,y+self.rh-8,fill=PANEL,outline=BORDER,width=1,tags=(tag,))
        c.create_rectangle(x+3,y+3,x+self.tw-3,y+self.th+3,fill='#10151b',outline='',tags=(tag,))
        preview=c.create_text(x+self.tw/2,y+self.th/2,text='Loading…',fill=MUTED,width=self.tw-14,tags=(tag,))
        # Truncate IDs only visually; full text is in the inspector and clipboard.
        def short(s,n):return s if len(s)<=n else s[:n-1]+'…'
        n=max(12,(self.tw-14)//7)
        c.create_text(x+7,y+self.th+11,anchor='nw',text=short(a.name or a.edid,n),fill=FG,font=(FONT,10,'bold'),tags=(tag,))
        c.create_text(x+7,y+self.th+32,anchor='nw',text=short(a.edid,n+4),fill=MUTED,font=(FONT,9),tags=(tag,))
        c.create_text(x+7,y+self.th+49,anchor='nw',text=short(getattr(a,'source','FalloutNV.esm'),n+3),fill=MUTED,font=(FONT,8),tags=(tag,))
        star=c.create_text(x+self.tw-8,y+8,anchor='ne',text='',fill='#e8c780',font=(FONT,13,'bold'),tags=(tag,))
        self.tiles[i]={'frame':frame,'preview':preview,'star':star,'ready':False,'photo':None}
        self.update_tile(i)
    def update_tile(self,i):
        a=self.rows[i];t=self.tiles[i];self.canvas.itemconfigure(t['frame'],outline=ACC if a.id==self.selected_id else BORDER,width=2 if a.id==self.selected_id else 1);self.canvas.itemconfigure(t['star'],text='★' if a.id in self.app.favorites else '');self.canvas.tag_raise(t['star'])
    def schedule_tick(self,ms):
        if self.timer is None and not self.closed and any(not t['ready'] for t in self.tiles.values()):self.timer=self.after(ms,self.tick)
    def tick(self):
        self.timer=None
        if self.closed:return
        app=self.app;c=self.canvas;pending=False;rendered=0
        # Render at most two thumbnails per callback. Mesh decoding stays on existing worker.
        for i,t in list(self.tiles.items()):
            if t['ready']:continue
            a=self.rows[i];x,y=self.position(i);tag=f'tile{i}';cachekey=(self.render_key,a.id)
            if cachekey in self.photos:
                p=self.photos[cachekey];self.photos.move_to_end(cachekey)
            else:
                if rendered>=2:pending=True;continue
                mesh=app.mesh_for(a.id,True)
                if a.id not in app.mesh_cache:pending=True;continue
                rendered+=1;p=None
                if mesh and app.view.renderer:
                    try:p=tk.PhotoImage(master=c,data=thumbnail(app.view.renderer,mesh,self.tw-6,self.th),format='PPM')
                    except Exception:pass
                if p is not None:
                    self.photos[cachekey]=p
                    while len(self.photos)>self.CACHE_LIMIT:self.photos.popitem(last=False)
                elif a.typ=='LIGH' and not mesh and getattr(app.game_master,'lights',{}).get(a.id):
                    from lighting import lookup
                    l=lookup(app.game_master,a.id)
                    if l:
                        cx=x+self.tw/2;cy=y+self.th*.38
                        c.delete(t['preview']);c.create_oval(cx-13,cy-13,cx+13,cy+13,fill=l.color,outline='#f8e4a3',width=2,tags=tag)
                        c.create_text(cx,y+self.th*.77,text=f'Light · {l.radius} units',fill=FG,width=self.tw-8,tags=tag)
                        t['ready']=True;self.update_tile(i);continue
                elif mesh and len(mesh.faces)<=6000:
                    from viewport import Camera
                    from mesh_view import projected_faces
                    b=mesh.bounds;cam=Camera(width=self.tw-6,height=self.th,exaggeration=1);cam.x,cam.y,cam.z=((lo+hi)/2 for lo,hi in b);cam.extent=max(1,*(hi-lo for lo,hi in b));cam.zoom=1.65
                    c.delete(t['preview'])
                    for _,q,col in sorted(projected_faces(mesh,mesh.vertices,cam,6000),key=lambda v:v[0],reverse=True):c.create_polygon(*[v for pt in q for v in (pt[0]+x+3,pt[1]+y+3)],fill=col,outline='',tags=(tag,))
                    t['ready']=True;self.update_tile(i);continue
                else:
                    c.itemconfigure(t['preview'],text='Preview unavailable\nEnable OpenGL' if mesh else 'No supported model')
                    t['ready']=True;continue
            if p is not None:
                c.delete(t['preview']);t['photo']=p;c.create_image(x+3+(self.tw-6)/2,y+3+self.th/2,image=p,tags=(tag,));t['ready']=True;self.update_tile(i)
        if pending:self.schedule_tick(80)
    def hit(self,e):
        if not hasattr(self,'tw'):return None
        x,y=self.canvas.canvasx(e.x)-self.left-5,self.canvas.canvasy(e.y)-5
        if x<0 or y<0:return None
        col=int(x//(self.tw+10));row=int(y//self.rh);i=row*self.cols+col
        if col>=self.cols or x%(self.tw+10)>self.tw or y%self.rh>self.rh-8 or not 0<=i<len(self.rows):return None
        return self.rows[i]
    def click(self,e):
        a=self.hit(e)
        if a:self.canvas.focus_set();self.select(a)
    def double_click(self,e):
        a=self.hit(e)
        if a:self.select(a);self.place()
    def select(self,a):
        if a.id not in self.index:return
        self.selected_id=a.id;self.sync_selection(a);self.update_detail()
        for i in self.tiles:self.update_tile(i)
    def sync_selection(self,a):
        app=self.app;idx=next((i for i,x in enumerate(app.asset_matches) if x.id==a.id),None)
        if idx is None:return False
        gallery=app.gallery;app.gallery=None
        try:
            if app.asset_page!=idx//PAGE_SIZE:app.asset_page=idx//PAGE_SIZE;app.render_asset_page()
            app.assets.selection_clear(0,'end');app.assets.selection_set(idx%PAGE_SIZE);app.assets.see(idx%PAGE_SIZE);app.asset_selected()
        finally:app.gallery=gallery
        return True
    def context(self,e):
        a=self.hit(e)
        if not a:return
        self.select(a)
        if getattr(self,'menu',None):self.menu.destroy()
        m=self.menu=tk.Menu(self,tearoff=False,bg=PANEL,fg=FG,activebackground=SELECT,activeforeground=FG)
        m.add_command(label='Remove from favorites' if a.id in self.app.favorites else 'Add to favorites',command=self.toggle_selected)
        m.add_command(label='Open 3D preview',command=self.preview_selected);m.add_command(label=self.place_label,command=self.place)
        if self.allow_scatter:m.add_command(label='Add to scatter palette',command=self.scatter_selected)
        m.add_separator();m.add_command(label='Copy Editor ID',command=lambda:self.copy(a.edid));m.add_command(label='Copy FormID',command=lambda:self.copy(f'{a.id:08X}'));m.add_command(label='Copy model path',command=lambda:self.copy(a.model))
        try:m.tk_popup(e.x_root,e.y_root)
        finally:m.grab_release()
    def copy(self,text):self.clipboard_clear();self.clipboard_append(text)
    def toggle_selected(self):
        a=self.selected()
        if a and self.sync_selection(a):self.app.toggle_favorite();self.refresh()
    def preview_selected(self):
        a=self.selected()
        if a and self.sync_selection(a):return self.app.preview_link.open(a)
    def scatter_selected(self):
        a=self.selected()
        if a and self.sync_selection(a):self.app.add_scatter_asset()
    def place(self):
        a=self.selected()
        if a and self.sync_selection(a):self.app.place_mode();self.lower();self.app.lift();self.app.canvas.focus_set()
        return 'break'
    def keyboard(self,e):
        if not self.rows:return 'break'
        i=self.index.get(self.selected_id,0);page=max(1,int(self.canvas.winfo_height()/self.rh))*self.cols
        step={'Left':-1,'Right':1,'Up':-self.cols,'Down':self.cols,'Prior':-page,'Next':page}.get(e.keysym,0)
        j=0 if e.keysym=='Home' else len(self.rows)-1 if e.keysym=='End' else max(0,min(len(self.rows)-1,i+step))
        self.select(self.rows[j]);y=j//self.cols*self.rh;h=self.canvas.winfo_height();top=self.canvas.canvasy(0);total=max(h,math.ceil(len(self.rows)/self.cols)*self.rh+8)
        if y<top:self.canvas.yview_moveto(y/total)
        elif y+self.rh>top+h:self.canvas.yview_moveto(max(0,y+self.rh-h)/total)
        self.queue_layout();return 'break'
    def destroy(self):
        if self.closed:return
        self.closed=True
        for name in ('timer','layout_timer','search_timer'):
            value=getattr(self,name,None)
            if value is not None:self.after_cancel(value);setattr(self,name,None)
        self.tiles.clear();self.photos.clear()
        if self.app.gallery is self:self.app.gallery=None
        super().destroy()
        self.app.preview_link.asset=self.app.current_asset();self.app.preview_link.refresh_popup()
