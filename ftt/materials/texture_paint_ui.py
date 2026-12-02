"""2D character texture painting with a resolution-aware brush and live ghost."""
import io, math, tkinter as tk
from tkinter import ttk
from dark_dialogs import colorchooser, messagebox
from PIL import Image, ImageTk
from ftt.materials.texture_import import encode_dds
from window_policy import EditorWindow
from ftt.materials.texture_paint import TextureStrokeDocument, brush_limit, brush_box

BG='#10151b'


class TexturePaintStudio(EditorWindow):
    def __init__(self, parent, raw, apply, title='Texture Paint Studio'):
        super().__init__(parent)
        self.parent=parent;self.apply_callback=apply
        self.title(title);self.geometry('1180x820');self.minsize(860,620)
        self.configure(bg='#171b22');self.protocol('WM_DELETE_WINDOW',self.close)
        with Image.open(io.BytesIO(raw)) as im:self.doc=TextureStrokeDocument(im)
        self.photo=None;self.ghost_photo=None;self.last_point=None;self.hover=None
        self.offset=(0,0);self.scale=1.;self.render_job=None
        self.color='#202020';self.max_brush=brush_limit(self.image.size)
        self.size=tk.DoubleVar(self,value=min(self.max_brush,max(1,round(min(self.image.size)/48))))
        self.opacity=tk.DoubleVar(self,value=100)
        self.zoom=tk.StringVar(self,value='Fit')
        self.status=tk.StringVar(self,value=f'{self.image.width:,} × {self.image.height:,} texture')
        outer=ttk.Frame(self,padding=10);outer.pack(fill='both',expand=True)
        heading=ttk.Frame(outer);heading.pack(fill='x',pady=(0,5))
        ttk.Label(heading,text=title,style='Section.TLabel').pack(side='left')
        self.redo_btn=ttk.Button(heading,text='Redo',command=self.redo);self.redo_btn.pack(side='right')
        self.undo_btn=ttk.Button(heading,text='Undo',command=self.undo);self.undo_btn.pack(side='right',padx=4)
        top=ttk.Frame(outer);top.pack(fill='x',pady=(0,6));top.columnconfigure((3,6),weight=1)
        ttk.Button(top,text='Choose color…',command=self.choose_color).grid(row=0,column=0,sticky='w')
        self.color_swatch=tk.Label(top,bg=self.color,width=3,relief='solid',bd=1);self.color_swatch.grid(row=0,column=1,padx=(4,10))
        ttk.Label(top,text='Brush diameter').grid(row=0,column=2,sticky='w',padx=(0,4))
        self.size_scale=ttk.Scale(top,from_=1,to=self.max_brush,orient='horizontal',variable=self.size);self.size_scale.grid(row=0,column=3,sticky='ew')
        self.size_label=ttk.Label(top,width=8,anchor='center');self.size_label.grid(row=0,column=4,padx=(2,8))
        ttk.Label(top,text='Opacity').grid(row=0,column=5,padx=(0,4))
        self.opacity_scale=ttk.Scale(top,from_=0,to=100,orient='horizontal',variable=self.opacity);self.opacity_scale.grid(row=0,column=6,sticky='ew')
        self.opacity_label=ttk.Label(top,width=5,anchor='center');self.opacity_label.grid(row=0,column=7,padx=(2,8))
        ttk.Label(top,text='Zoom').grid(row=0,column=8,padx=(2,4))
        self.zoom_box=ttk.Combobox(top,textvariable=self.zoom,values=('Fit','25%','50%','100%','200%','400%','800%','1600%'),state='readonly',width=7);self.zoom_box.grid(row=0,column=9)
        self.zoom_box.bind('<<ComboboxSelected>>',self.change_zoom)
        for widget in (self.zoom_box,self.size_scale,self.opacity_scale):
            for event in ('<MouseWheel>','<Button-4>','<Button-5>'):widget.bind(event,lambda e:'break')
        for widget,var in ((self.size_scale,self.size),(self.opacity_scale,self.opacity)):
            for key,delta in (('Left',-1),('Right',1),('Down',-1),('Up',1)):
                widget.bind('<'+key+'>',lambda e,v=var,d=delta:self.nudge(v,d))
        bottom=ttk.Frame(outer);bottom.pack(side='bottom',fill='x',pady=(6,0))
        hint=ttk.Label(bottom,textvariable=self.status,style='Hint.TLabel',wraplength=820,justify='left');hint.pack(fill='x',pady=(0,2));bottom.bind('<Configure>',lambda e:hint.configure(wraplength=max(200,e.width-8)))
        footer=ttk.Frame(bottom);footer.pack(fill='x')
        ttk.Button(footer,text='Cancel',command=self.close).pack(side='right')
        ttk.Button(footer,text='Apply texture',style='Accent.TButton',command=self.commit).pack(side='right',padx=(0,4))
        body=ttk.Frame(outer);body.pack(fill='both',expand=True)
        self.canvas=tk.Canvas(body,bg=BG,highlightthickness=0,cursor='crosshair')
        self.hbar=ttk.Scrollbar(body,orient='horizontal',command=lambda *a:self.scroll('x',*a))
        self.vbar=ttk.Scrollbar(body,orient='vertical',command=lambda *a:self.scroll('y',*a))
        self.canvas.configure(xscrollcommand=self.hbar.set,yscrollcommand=self.vbar.set)
        self.canvas.grid(row=0,column=0,sticky='nsew');self.vbar.grid(row=0,column=1,sticky='ns');self.hbar.grid(row=1,column=0,sticky='ew')
        body.rowconfigure(0,weight=1);body.columnconfigure(0,weight=1)
        self.canvas.bind('<ButtonPress-1>',self.start_paint);self.canvas.bind('<B1-Motion>',self.paint);self.canvas.bind('<ButtonRelease-1>',self.finish_paint)
        self.canvas.bind('<Motion>',self.motion);self.canvas.bind('<Leave>',self.leave)
        self.canvas.bind('<Configure>',self.resize);self.canvas.bind('<MouseWheel>',self.wheel_zoom)
        self.canvas.bind('<Button-4>',lambda e:self.wheel_zoom(e,delta=120));self.canvas.bind('<Button-5>',lambda e:self.wheel_zoom(e,delta=-120))
        self.bind('<Control-z>',lambda e:self.undo());self.bind('<Control-y>',lambda e:self.redo())
        self.size.trace_add('write',self.update_brush);self.opacity.trace_add('write',self.update_brush)
        self.bind('<Destroy>',self.destroyed,add='+')
        self.update_brush();self.update_buttons();self.refresh()

    @property
    def image(self):return self.doc.image
    @property
    def diameter(self):return max(1,min(self.max_brush,round(self.size.get())))
    @property
    def strength(self):return max(0,min(100,round(self.opacity.get())))
    @property
    def rgb(self):return tuple(int(self.color[i:i+2],16) for i in (1,3,5))
    @property
    def dirty(self):return bool(self.doc.revision or self.doc.pending)

    def nudge(self,var,delta):
        lo,hi=(1,self.max_brush) if var is self.size else (0,100)
        var.set(max(lo,min(hi,round(var.get())+delta)));return 'break'

    def update_brush(self,*_):
        self.size_label.configure(text=f'{self.diameter} px');self.opacity_label.configure(text=f'{self.strength}%')
        self.draw_ghost()

    def choose_color(self):
        value=colorchooser.askcolor(self.color,parent=self)
        if value and value[1]:self.color=value[1];self.color_swatch.configure(bg=self.color);self.draw_ghost()

    def current_scale(self):
        if self.zoom.get()=='Fit':return max(.001,min(max(1,self.canvas.winfo_width()-24)/self.image.width,max(1,self.canvas.winfo_height()-24)/self.image.height))
        return float(self.zoom.get().rstrip('%'))/100

    def resize(self,e=None):self.finish_paint();self.schedule_refresh()
    def scroll(self,axis,*args):
        self.finish_paint();self.hover=None;getattr(self.canvas,axis+'view')(*args);self.refresh()
    def change_zoom(self,e=None):
        self.finish_paint();self.hover=None;self.refresh();self.canvas.xview_moveto(0);self.canvas.yview_moveto(0);self.refresh()

    def schedule_refresh(self):
        if self.render_job is None:self.render_job=self.after(16,self.refresh)

    def destroyed(self,e):
        if e.widget is self and self.render_job is not None:
            try:self.after_cancel(self.render_job)
            except tk.TclError:pass
            self.render_job=None

    def visible_rect(self):
        c=self.canvas;x=c.canvasx(0);y=c.canvasy(0)
        return x,y,x+c.winfo_width(),y+c.winfo_height()

    def display_patch(self,im,source_box,display_box):
        # Sample only the visible pixels, not a potentially huge upscaled texture.
        a,b,r,t=display_box;ox,oy=self.offset;sl,st=source_box[:2]
        extent=((a-ox)/self.sx-sl,(b-oy)/self.sy-st,(r-ox)/self.sx-sl,(t-oy)/self.sy-st)
        patch=im.transform((r-a,t-b),Image.Transform.EXTENT,extent,Image.Resampling.NEAREST if self.scale>=1 else Image.Resampling.BILINEAR)
        background=Image.new('RGBA',patch.size,BG);return Image.alpha_composite(background,patch).convert('RGB')

    def display_box(self,box):
        x,y=self.offset;v=self.visible_rect();a,b,r,t=box
        out=(max(math.ceil(v[0]),round(x+a*self.sx)),max(math.ceil(v[1]),round(y+b*self.sy)),min(math.floor(v[2]),round(x+r*self.sx)),min(math.floor(v[3]),round(y+t*self.sy)))
        return out if out[2]>out[0] and out[3]>out[1] else None

    def refresh(self):
        if self.render_job is not None:self.after_cancel(self.render_job);self.render_job=None
        c=self.canvas;cw,ch=max(1,c.winfo_width()),max(1,c.winfo_height());self.scale=self.current_scale()
        dw,dh=max(1,round(self.image.width*self.scale)),max(1,round(self.image.height*self.scale));self.sx,self.sy=dw/self.image.width,dh/self.image.height
        self.offset=(max(12,(cw-dw)//2),max(12,(ch-dh)//2));x,y=self.offset
        c.configure(scrollregion=(0,0,max(cw,dw+24),max(ch,dh+24)))
        c.delete('all');box=self.display_box((0,0,*self.image.size))
        if box:
            self.photo=ImageTk.PhotoImage(self.display_patch(self.image,(0,0),box),master=self)
            c.create_image(box[0],box[1],image=self.photo,anchor='nw',tags='texture')
        c.create_rectangle(x-1,y-1,x+dw+1,y+dh+1,outline='#46515f')
        self.status.set(f'{self.image.width:,} × {self.image.height:,} texture · {self.scale*100:.0f}% zoom · Left drag to paint · Wheel to zoom')
        self.draw_ghost()

    def wheel_zoom(self,event,delta=None):
        self.finish_paint();point=self.image_point(event,clamp=True);old=self.current_scale()
        factor=1.25 if (delta if delta is not None else getattr(event,'delta',0))>0 else .8
        percent=max(5,min(6400,round(old*100*factor)));self.zoom.set(f'{percent}%');self.refresh()
        # Keep the point under the cursor when the image is scrollable.
        x,y=self.offset;w,h=self.image.size;cw,ch=self.canvas.winfo_width(),self.canvas.winfo_height()
        self.canvas.xview_moveto((x+point[0]*self.sx-event.x)/max(cw,w*self.sx+24));self.canvas.yview_moveto((y+point[1]*self.sy-event.y)/max(ch,h*self.sy+24))
        self.hover=(event.x,event.y);self.refresh();return 'break'

    def image_point(self,event,clamp=False):
        x=(self.canvas.canvasx(event.x)-self.offset[0])/self.sx;y=(self.canvas.canvasy(event.y)-self.offset[1])/self.sy
        w,h=self.image.size
        if clamp:return max(0,min(w-1e-6,x)),max(0,min(h-1e-6,y))
        return (x,y) if 0<=x<w and 0<=y<h else None

    def motion(self,event):self.hover=(event.x,event.y);self.draw_ghost()
    def leave(self,event=None):self.hover=None;self.draw_ghost()
    def draw_ghost(self):
        if not hasattr(self,'canvas'):return
        c=self.canvas;c.delete('brush_cursor');self.ghost_photo=None
        if self.hover is None or not hasattr(self,'sx'):return
        from types import SimpleNamespace
        p=self.image_point(SimpleNamespace(x=self.hover[0],y=self.hover[1]))
        if p is None:return
        d=self.doc.diameter if self.doc.active else self.diameter
        if not self.doc.active:
            preview=self.doc.preview_dab(p,d,self.rgb,self.strength)
            if preview:
                src,im=preview;box=self.display_box(src)
                if box:
                    self.ghost_photo=ImageTk.PhotoImage(self.display_patch(im,src,box),master=self)
                    c.create_image(box[0],box[1],image=self.ghost_photo,anchor='nw',tags='brush_cursor')
        l,t,r,b=brush_box(p,d);x,y=self.offset;coords=(x+l*self.sx,y+t*self.sy,x+r*self.sx,y+b*self.sy)
        outline=c.create_rectangle if d<=2 else c.create_oval
        outline(*coords,outline='#10151b',width=3,tags='brush_cursor');outline(*coords,outline='#ffffff',width=1,tags='brush_cursor')

    def start_paint(self,event):
        self.finish_paint();p=self.image_point(event);self.hover=(event.x,event.y)
        if p is None:return 'break'
        self.canvas.focus_set();self.doc.begin(self.diameter,self.rgb,self.strength);self.last_point=p
        self.doc.segment(p,p);self.refresh();return 'break'

    def paint(self,event):
        if not self.doc.active:return 'break'
        p=self.image_point(event);self.hover=(event.x,event.y)
        if p is None:self.last_point=None;self.draw_ghost();return 'break'
        self.doc.segment(self.last_point or p,p);self.last_point=p;self.schedule_refresh();self.draw_ghost();return 'break'

    def finish_paint(self,event=None):
        if self.doc.active:
            if event is not None:self.paint(event)
            self.doc.finish();self.last_point=None;self.refresh();self.update_buttons()
        return 'break'

    def update_buttons(self):
        self.undo_btn.state(['!disabled'] if self.doc.undo_stack else ['disabled']);self.redo_btn.state(['!disabled'] if self.doc.redo_stack else ['disabled'])
    def undo(self):
        self.finish_paint();self.doc.undo();self.refresh();self.update_buttons();return 'break'
    def redo(self):
        self.finish_paint();self.doc.redo();self.refresh();self.update_buttons();return 'break'
    def commit(self):
        try:
            self.finish_paint()
            if self.dirty:self.apply_callback(encode_dds(self.image))
            self.destroy()
        except Exception as exc:messagebox.showerror('Texture painting',str(exc),parent=self)
    def close(self):
        self.finish_paint()
        if self.dirty and not messagebox.askyesno('Discard texture painting?','Discard unapplied painting changes?',parent=self):return False
        self.destroy();return True
