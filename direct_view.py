"""Windows WGL child drawable. Presents the existing scene framebuffer entirely in GL.
Tk retains the input bindings and overlay geometry; only the drawing is replaced.
The child is hit-test transparent, so the original Tk canvas receives mouse events.
"""
import ctypes as C
import math, sys, time
import tkinter as tk
from diagnostics import log, sample
from native_gl import bind, U, I, F, D, P

class DirectView:
    def __init__(self, canvas, renderer, redraw):
        if sys.platform != 'win32':raise RuntimeError('Native presentation is Windows-only')
        from ctypes import wintypes as W
        self.label = type(canvas.winfo_toplevel()).__name__
        log.info('Native surface init: %s', self.label)
        self.canvas=canvas;self.r=renderer;self.redraw=redraw;self.hwnd=None;self.dc=None;self.visible=False;self.font=0;self.colors={};self.closed=False;self.size=None;self.repaint_pending=False;self.repaint_job=None
        self.u=u=renderer.context.u;self.g=g=renderer.context.g;self.gl=gl=renderer.context.gl
        self.instance=bind(C.WinDLL('kernel32'),'GetModuleHandleW',P,C.c_wchar_p)(None)
        self.class_name='NVFViewport_'+str(id(self));self.atom=0
        L=C.c_ssize_t; WP=C.c_size_t
        WNDPROC=C.WINFUNCTYPE(L,P,U,WP,L)
        default=bind(u,'DefWindowProcW',L,P,U,WP,L)
        validate=bind(u,'ValidateRect',I,P,P)
        post=bind(u,'PostMessageW',I,P,U,WP,L)
        parent=canvas.winfo_id();focus_parent=bind(u,'SetFocus',P,P)
        @WNDPROC
        def procedure(hwnd,msg,wp,lp):
            if msg==0x84:return -1 # HTTRANSPARENT: underlying Tk canvas gets input
            if msg==0x14:return 1 # no background erase
            if msg==0x0F:
                validate(hwnd,None)
                if self.visible and not self.closed:
                    self.repaint_pending=True
                return 0
            # Keep keyboard accelerators in Tk, even if the child receives focus.
            if msg==0x0007:focus_parent(parent);return 0
            if 0x0100<=msg<=0x0109:post(parent,msg,wp,lp);return 0
            # Safety net if Windows delivers an input message to this child.
            if 0x200<=msg<=0x20e or msg in (0x2a3,0x2a1):post(parent,msg,wp,lp);return 0
            return default(hwnd,msg,wp,lp)
        self.procedure=procedure # keep callback alive until window is destroyed
        class WC(C.Structure):
            _fields_=[('style',U),('proc',WNDPROC),('clsExtra',I),('wndExtra',I),('instance',P),('icon',P),('cursor',P),('brush',P),('menu',C.c_wchar_p),('name',C.c_wchar_p)]
        try:
            log.info('Native stage: register/create child window')
            self.atom=bind(u,'RegisterClassW',C.c_ushort,P)(C.byref(WC(0x20,procedure,0,0,self.instance,None,None,None,None,self.class_name)))
            if not self.atom:raise RuntimeError('Cannot register native viewport window')
            self.hwnd=bind(u,'CreateWindowExW',P,U,C.c_wchar_p,C.c_wchar_p,U,I,I,I,I,P,P,P,P)(0,self.class_name,'',0x40000000|0x04000000|0x02000000,0,0,1,1,parent,None,self.instance,None)
            if not self.hwnd:raise RuntimeError('Cannot create native viewport window')
            self.dc=bind(u,'GetDC',P,P)(self.hwnd)
            if not self.dc:raise RuntimeError('Cannot acquire native viewport DC')
            # WGL context can be rebound only to a drawable with the identical pixel format.
            log.info('Native stage: pixel format / WGL binding')
            fmt=bind(g,'GetPixelFormat',I,P)(renderer.context.dc)
            pfd=C.create_string_buffer(40)
            if not fmt or not bind(g,'DescribePixelFormat',I,P,I,U,P)(self.dc,fmt,len(pfd),pfd):raise RuntimeError('Native drawable pixel format unavailable')
            if not bind(g,'SetPixelFormat',I,P,I,P)(self.dc,fmt,pfd):raise RuntimeError('Cannot set native drawable pixel format')
            self.make_current=bind(gl,'wglMakeCurrent',I,P,P);self.swap=bind(g,'SwapBuffers',I,P)
            addr=renderer.context.getproc(b'glBlitFramebuffer')
            if not addr or addr in (1,2,3,P(-1).value):raise RuntimeError('GPU framebuffer blitting unavailable')
            self.blit=renderer.context.fn(None,I,I,I,I,I,I,I,I,U,U)(addr)
            self.bind_fb=renderer.BindFramebuffer
            for name,ret,args in [('DrawBuffer',None,(U,)),('Begin',None,(U,)),('End',None,()),('Vertex2f',None,(F,F)),('LineWidth',None,(F,)),('RasterPos2f',None,(F,F)),('GenLists',U,(I,)),('DeleteLists',None,(U,I)),('ListBase',None,(U,)),('CallLists',None,(I,U,P))]:setattr(self,name,bind(gl,'gl'+name,ret,*args))
            log.info('Native stage: overlay font setup | pixel format=%s',fmt)
            self.font=self.GenLists(95)
            if self.font:
                stock=bind(g,'GetStockObject',P,I)(17);select=bind(g,'SelectObject',P,P,P);old=select(renderer.context.dc,stock)
                ok=bind(gl,'wglUseFontBitmapsW',I,P,U,U,U)(renderer.context.dc,32,95,self.font)
                if old:select(renderer.context.dc,old)
                if not ok:self.DeleteLists(self.font,95);self.font=0
            self.show_window=bind(u,'ShowWindow',I,P,I);self.position=bind(u,'SetWindowPos',I,P,P,I,I,I,I,U)
        except Exception:
            log.exception('Native surface initialization failed')
            self.close();raise
        self.repaint_job=canvas.after(50,self.poll_repaint)
        log.info('Native surface ready: %s',self.label)
    def poll_repaint(self):
        self.repaint_job=None
        if self.closed:return
        try:
            if self.repaint_pending:
                self.repaint_pending=False
                if self.visible:self.redraw()
        except tk.TclError:pass
        finally:
            if not self.closed:self.repaint_job=self.canvas.after(50,self.poll_repaint)
    def hide(self):
        if self.visible and self.hwnd:self.visible=False;self.show_window(self.hwnd,0)
    def close(self):
        if self.closed:return
        self.closed=True;self.visible=False
        if self.repaint_job is not None:
            try:self.canvas.after_cancel(self.repaint_job)
            except tk.TclError:pass
            self.repaint_job=None
        log.info('Native surface close: %s',getattr(self,'label','unknown'))
        if self.font:
            try:self.DeleteLists(self.font,95)
            except Exception:pass
            self.font=0
        if self.dc and self.hwnd:bind(self.u,'ReleaseDC',I,P,P)(self.hwnd,self.dc);self.dc=None
        if self.hwnd:bind(self.u,'DestroyWindow',I,P)(self.hwnd);self.hwnd=None
        if self.atom:bind(self.u,'UnregisterClassW',I,C.c_wchar_p,P)(self.class_name,self.instance);self.atom=0
    def present(self,w,h):
        r=self.r
        trace=sample(('native-frame',id(self)))
        started=time.perf_counter() if trace else 0
        if trace:log.info('Native frame: %s %sx%s | bind',self.label,w,h)
        if self.closed:raise RuntimeError('Native drawable is closed')
        if self.size!=(w,h) or not self.visible:
            if not self.position(self.hwnd,P(1),0,0,w,h,0x0010|0x0040):raise RuntimeError('Cannot resize native viewport')
            self.size=(w,h);self.visible=True
            log.info('Native surface resized: %sx%s',w,h)
        if not self.make_current(self.dc,r.context.rc):raise RuntimeError('Cannot bind OpenGL to native viewport')
        try:
            # FBO is shared because this is the same WGL rendering context.
            if trace:log.info('Native frame: framebuffer blit')
            self.bind_fb(0x8CA8,r.framebuffer.value);self.bind_fb(0x8CA9,0)
            r.ReadBuffer(0x8CE0);self.DrawBuffer(0x0405) # GL_BACK
            r.Disable(0x0C11)
            self.blit(0,0,w,h,0,0,w,h,0x4000,0x2600)
            if r.GetError():raise RuntimeError('Native GPU blit failed')
            self.bind_fb(0x8D40,0)
            if trace:log.info('Native frame: overlays')
            self.draw_overlays(w,h)
            if trace:log.info('Native frame: SwapBuffers')
            if not self.swap(self.dc):raise RuntimeError('SwapBuffers failed')
        finally:
            # Preview images, thumbnail renders and click picking still use the private FBO.
            if trace:log.info('Native frame: restore offscreen context')
            if not self.make_current(r.context.dc,r.context.rc):raise RuntimeError('Cannot restore offscreen OpenGL context')
            self.bind_fb(0x8D40,r.framebuffer.value);r.ReadBuffer(0x8CE0);r.Enable(0x0B71)
        if trace:log.info('Native frame complete: %.1f ms',(time.perf_counter()-started)*1000)
    def color(self,value):
        if value not in self.colors:self.colors[value]=tuple(v/65535 for v in self.canvas.winfo_rgb(value))
        self.r.Color3f(*self.colors[value])
    def primitive(self,mode,points,color,width=1):
        if not color or not points:return
        self.color(color);self.LineWidth(max(1,width));self.Begin(mode)
        for x,y in points:self.Vertex2f(x,y)
        self.End()
    def draw_overlays(self,w,h):
        r=self.r;c=self.canvas;r.Viewport(0,0,w,h);r.Disable(0x0B71);r.Disable(0x0DE1);r.Disable(0x0BC0);r.PolygonMode(0x0408,0x1B02)
        r.MatrixMode(0x1701);r.LoadIdentity();r.Ortho(0,w,h,0,-1,1);r.MatrixMode(0x1700);r.LoadIdentity()
        for item in c.find_all():
            typ=c.type(item)
            if c.itemcget(item,'state')=='hidden':continue
            if typ not in ('line','oval','rectangle','polygon','text'):continue
            vals=c.coords(item);pts=list(zip(vals[::2],vals[1::2]));fill=c.itemcget(item,'fill')
            if typ=='text':
                if not self.font or not fill:continue
                text=c.itemcget(item,'text').replace('×','x').replace('•','|').replace('…','...').replace('–','-').replace('↔','<->').replace('°',' deg').encode('ascii','replace');x,y=pts[0];anchor=c.itemcget(item,'anchor');width=len(text)*6
                if 'e' in anchor:x-=width
                elif 'w' not in anchor:x-=width/2
                if 'n' in anchor:y+=12
                elif 's' not in anchor:y+=5
                self.color(fill);self.RasterPos2f(x,y);self.ListBase(self.font-32);self.CallLists(len(text),0x1401,text)
                continue
            width=float(c.itemcget(item,'width') or 1)
            if typ=='line':
                if 'selection_bounds' in c.gettags(item):
                    r.Enable(0x0BE2);r.BlendFunc(0x0302,0x0303)
                    self.color(fill);rgb=self.colors[fill];r.Color4f(*rgb,.55);self.LineWidth(1);self.Begin(0x0003)
                    for px,py in pts:self.Vertex2f(px,py)
                    self.End();r.Disable(0x0BE2)
                else:self.primitive(0x0003,pts,fill,width)
                if c.itemcget(item,'arrow')=='last' and len(pts)>1:
                    (a,b),(x,y)=pts[-2:];length=max(.001,math.hypot(x-a,y-b));dx,dy=(x-a)/length,(y-b)/length
                    arrow=tuple(map(float,c.itemcget(item,'arrowshape').split()))
                    length,half=arrow[1],arrow[2]
                    self.primitive(4,[(x,y),(x-length*dx+half*dy,y-length*dy-half*dx),(x-length*dx-half*dy,y-length*dy+half*dx)],fill)
                continue
            if typ=='oval':
                (a,b),(x,y)=pts;pts=[((a+x)/2+(x-a)/2*math.cos(i*math.tau/32),(b+y)/2+(y-b)/2*math.sin(i*math.tau/32)) for i in range(32)]
            elif typ=='rectangle':
                (a,b),(x,y)=pts;pts=[(a,b),(x,b),(x,y),(a,y)]
            self.primitive(0x0009,pts,fill);self.primitive(0x0002,pts,c.itemcget(item,'outline'),width)
        self.LineWidth(1)
