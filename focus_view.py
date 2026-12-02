"""Shared World Builder focus mode. Keep the original canvas, toolbar and notebook alive.

Only their geometry management changes; no project or renderer state is replaced.
"""
import time
import tkinter as tk
from tkinter import ttk
from diagnostics import log
from hotkeys import shortcut_modified


class FocusView:
    EDGE = 14
    CLOSE_DELAY = .40
    TICK = 35

    def __init__(self, app, pan, left, center, right, tools, brush):
        self.app, self.pan, self.left, self.center, self.right = app, pan, left, center, right
        self.host = app; self.viewport = app.canvas
        self.inspector_overlay = None
        self.tools, self.brush = tools, brush
        self.active = False
        self.toolbar_visible = True
        self.more = tk.BooleanVar(app, False)
        self.pinned = tk.BooleanVar(app, False)
        self.open = False
        self.progress = 0.
        self.timer = self.animation = self.restore_job = None
        self.outside_since = None
        self.edge_armed = True
        self.panel_width = 400
        self.root_layout = self.center_layout = []
        self.header = ttk.Frame(right)
        ttk.Label(self.header, text='Editor panels', style='Section.TLabel').pack(side='left')
        ttk.Button(self.header, text='Close', command=self.dismiss).pack(side='right')
        ttk.Checkbutton(self.header, text='Pin', variable=self.pinned, command=self.pin_changed).pack(side='right', padx=5)
        self.edge = ttk.Button(pan, text='◀', width=2, command=self.reveal)
        app.tooltips.attach(self.edge, 'Open editor panels. Hover the right edge to reveal them. F11 exits full screen; F2 toggles tools.')
        app.bind('<F11>', self.toggle, add='+')
        app.bind('<F2>', self.toggle_tools, add='+')

    @staticmethod
    def layout(parent):
        return [(w, {k:v for k,v in w.pack_info().items() if k != 'in'}) for w in parent.pack_slaves()]

    @staticmethod
    def restore(layout):
        # Insert hidden widgets in their original order without unmapping the canvas.
        following = None
        for w, info in reversed(layout):
            if w.winfo_manager() != 'pack':
                opts = dict(info)
                if following is not None: opts['before'] = following
                w.pack(**opts)
            else:
                w.pack_configure(**info)
            following = w

    def blocked(self, event=None):
        if event is not None and (event.widget.winfo_toplevel() is not self.host or shortcut_modified(event.state)):
            return True
        grab = self.app.grab_current()
        if grab is not None and grab.winfo_toplevel() is not self.host:
            return True
        return False

    def busy(self):
        a = self.app
        return a.camera_keyboard_busy() or bool(a.group_drag or a.transform_drag)

    def toggle(self, event=None):
        if getattr(getattr(self.app,'workflows',None),'active','World Builder')!='World Builder':return 'break'
        if self.blocked(event):return 'break'
        if getattr(self.app,'locations',None) and self.app.locations.visible_original():
            editor=self.app.locations.original_editor
            return editor.focus.toggle(event) if editor else 'break'
        if self.busy(): return 'break'
        if getattr(self.app,'locations',None) and self.app.locations.visible_interior():
            self.app.interior_window.toggle_fullscreen();return 'break'
        if self.active: self.exit()
        else: self.enter()
        return 'break'

    def enter(self):
        if self.active: return
        a = self.app
        if self.restore_job is not None:
            a.after_cancel(self.restore_job); self.restore_job = None
            self.restore_sashes()
        self.root_layout = self.layout(a)
        self.center_layout = self.layout(self.center)
        self.sashes = [self.pan.sashpos(i) for i in range(2)]
        self.panel_width = max(380, self.right.winfo_width(), self.right.winfo_reqwidth())
        self.menu = a.cget('menu')
        self.old_fullscreen = bool(a.attributes('-fullscreen'))
        self.old_state, self.old_geometry = a.state(), a.geometry()
        a.camera_keys.stop()
        a.tooltips.hide()
        self.active = True
        self.toolbar_visible = True
        self.more.set(True); self.pinned.set(False)
        self.start_inspector()
        self.open = False; self.progress = 0.; self.outside_since = None; self.edge_armed = True
        for w, _ in self.root_layout:
            if w is not self.pan: w.pack_forget()
        a.configure(menu='')
        self.pan.pack_configure(padx=0, pady=0)
        self.pan.forget(self.left); self.pan.forget(self.right)
        self.header.pack(fill='x', before=a.right_tabs, pady=(0,6))
        self.make_controls()
        ttk.Checkbutton(self.controls,text='Options',variable=self.more,command=self.apply_tools).pack(side='right',padx=3)
        self.apply_tools()
        self.edge.place(relx=1, rely=.5, anchor='e', height=68, width=22)
        self.edge.lift()
        a.attributes('-fullscreen', True)
        a.canvas.focus_set(); a.request_redraw()
        log.info('Exterior focus mode entered')
        self.poll()

    def apply_tools(self):
        if not self.active: return
        a = self.app
        self.restore(self.center_layout)
        # Keep the ordinary shared construction toolbar and brush controls;
        # optional camera/render/snap settings use their existing widgets.
        for w, _ in self.center_layout:
            if w is a.canvas: continue
            if not self.toolbar_visible or (not self.more.get() and w not in (self.tools, self.brush)):
                w.pack_forget()
        self.controls.pack_configure(before=self.viewport)
        self.tool_button.configure(text='Hide tools (F2)' if self.toolbar_visible else 'Show tools (F2)')
        a.request_redraw()

    def toggle_tools(self, event=None):
        if getattr(self.app,"locations",None) and self.app.locations.visible_original():
            editor=self.app.locations.original_editor
            if editor and editor.focus.active:return editor.focus.toggle_tools(event)
        if getattr(self.app,'locations',None) and self.app.locations.visible_interior():
            return self.app.interior_window.focus_mode.toggle_tools(event)
        if not self.active: return
        if self.blocked(event) or self.busy(): return 'break'
        self.toolbar_visible = not self.toolbar_visible
        self.apply_tools(); self.app.canvas.focus_set()
        return 'break'

    def width(self):
        return min(self.panel_width, max(1, self.pan.winfo_width()//2-12))

    def reveal(self):
        self.set_open(True)

    def dismiss(self):
        self.pinned.set(False)
        # Do not immediately reopen while the pointer is still over Close.
        self.edge_armed = False
        self.set_open(False)
        self.outside_since = None

    def pin_changed(self):
        if self.pinned.get(): self.reveal()
        self.outside_since = None

    def set_open(self, value):
        if not self.active or self.open == value: return
        self.open = value
        self.outside_since = None
        if self.animation is not None:
            self.app.after_cancel(self.animation); self.animation = None
        if value:
            self.edge.place_forget()
        else:
            focus = self.host.focus_get()
            if focus is not None and str(focus).startswith(str(self.right)+'.'):
                self.viewport.focus_set()
        self.animate()

    def animate(self):
        self.animation = None
        if not self.active: return
        self.progress = min(1., self.progress+.25) if self.open else max(0.,self.progress-.25)
        if self.progress == 0.:
            self.right.place_forget()
            self.edge.place(relx=1, rely=.5, anchor='e', height=68, width=22); self.edge.lift()
        else:
            width = self.width()
            self.right.place(relx=1, x=round(width*(1-self.progress)), y=0, anchor='ne', width=width, relheight=1)
            self.right.lift()
        if self.progress != float(self.open): self.animation = self.app.after(16,self.animate)

    def poll(self):
        self.timer = None
        if not self.active: return
        a = self.app
        # Poll the screen pointer so native and readback use identical edge
        # behavior; never reparent or replace the Windows drawable.
        x,y = self.pan.winfo_pointerxy(); x -= self.pan.winfo_rootx(); y -= self.pan.winfo_rooty()
        w,h = self.pan.winfo_width(), self.pan.winfo_height()
        inside = 0 <= x < w and 0 <= y < h
        focus = a.focus_get(); grab = a.grab_current()
        owner = focus is not None and focus.winfo_toplevel() is self.host
        # While a popup/menu is active, don't move its parent or steal focus.
        if not grab and owner and not self.busy():
            if self.inspector_overlay: self.inspector_overlay.poll(x, y, w, h, inside)
            if not inside or x < w-self.EDGE: self.edge_armed = True
            if self.right is None: pass
            elif not self.open:
                if self.edge_armed and inside and x >= w-self.EDGE: self.reveal()
            elif self.pinned.get() or (inside and x >= w-self.width()-10):
                self.outside_since = None
            else:
                now=time.monotonic()
                if self.outside_since is None: self.outside_since=now
                elif now-self.outside_since >= self.CLOSE_DELAY: self.set_open(False)
        else:
            self.outside_since = None
            if self.inspector_overlay:self.inspector_overlay.outside_since=None
        self.timer = a.after(self.TICK,self.poll)

    def make_controls(self):
        self.controls=ttk.Frame(self.center);self.controls.pack(fill='x',before=self.viewport)
        ttk.Button(self.controls,text='Exit full screen (F11)',command=self.toggle).pack(side='right',padx=2)
        self.tool_button=ttk.Button(self.controls,text='Hide tools (F2)',command=self.toggle_tools);self.tool_button.pack(side='right',padx=2)
        ttk.Button(self.controls,text='Inspector',command=self.toggle_inspector).pack(side='left',padx=2)
        if self.right:ttk.Button(self.controls,text='Asset panels',command=self.toggle_panels).pack(side='left',padx=2)

    def toggle_panels(self):
        if not self.busy():
            if self.open:self.dismiss()
            else:self.reveal()

    def start_inspector(self):
        self.inspector_overlay = InspectorOverlay(self)

    def toggle_inspector(self):
        if self.inspector_overlay and not self.busy():
            if self.inspector_overlay.open:self.inspector_overlay.dismiss()
            else:self.inspector_overlay.set_open(True)

    def stop_inspector(self):
        if self.inspector_overlay:
            self.inspector_overlay.close();self.inspector_overlay=None

    def cancel_jobs(self):
        for name in ('timer','animation','restore_job'):
            job=getattr(self,name)
            if job is not None:
                self.app.after_cancel(job); setattr(self,name,None)

    def exit(self):
        if not self.active: return
        a=self.app
        self.active=False; self.cancel_jobs(); a.tooltips.hide(); a.camera_keys.stop()
        self.stop_inspector()
        self.right.place_forget(); self.edge.place_forget(); self.header.pack_forget()
        self.controls.destroy()
        self.pan.insert(0,self.left,weight=0); self.pan.add(self.right,weight=0)
        self.restore(self.center_layout); self.restore(self.root_layout)
        a.configure(menu=self.menu); a.attributes('-fullscreen',self.old_fullscreen)
        if not self.old_fullscreen:
            if self.old_state == 'zoomed': a.state('zoomed')
            elif self.old_state == 'normal': a.geometry(self.old_geometry)
        self.restore_job=a.after(120,self.restore_sashes)
        a.canvas.focus_set(); a.request_redraw()
        log.info('Exterior focus mode exited')

    def restore_sashes(self):
        self.restore_job=None
        if not self.active and len(self.pan.panes())==3:
            for i,pos in enumerate(self.sashes): self.pan.sashpos(i,pos)

    def close(self):
        self.active=False; self.cancel_jobs();self.stop_inspector()


class InspectorOverlay:
    """Left-side overlay. Uses the existing inspector, never a second editor."""
    def __init__(self, focus):
        self.focus=focus;self.panel=focus.left;self.pan=focus.pan;self.open=False
        self.pinned=tk.BooleanVar(self.panel,False);self.outside_since=None;self.armed=True
        self.preferred=max(280,self.panel.winfo_width(),self.panel.winfo_reqwidth())
        self.header=ttk.Frame(self.panel)
        ttk.Label(self.header,text='Inspector',style='Section.TLabel').pack(side='left')
        ttk.Button(self.header,text='Close',command=self.dismiss).pack(side='right')
        ttk.Checkbutton(self.header,text='Pin',variable=self.pinned,command=self.pin_changed).pack(side='right',padx=3)
        self.edge=ttk.Button(self.pan,text='▶',width=2,command=lambda:self.set_open(True))
        focus.app.tooltips.attach(self.edge,'Open inspector. Hover the left edge to reveal it. F11 exits full screen; F2 toggles tools.')
        self.show_edge()
    def width(self):return min(self.preferred,max(1,self.pan.winfo_width()//2-12))
    def show_edge(self):
        self.edge.place(relx=0,rely=.5,anchor='w',height=68,width=22);self.edge.lift()
    def pin_changed(self):
        if self.pinned.get():self.set_open(True)
        self.outside_since=None
    def dismiss(self):
        self.pinned.set(False);self.armed=False;self.set_open(False)
    def set_open(self,value):
        if not self.focus.active or self.open==value:return
        self.open=value;self.outside_since=None
        if value:
            children=self.panel.pack_slaves();opts={'before':children[0]} if children else {}
            self.header.pack(fill='x',pady=(0,4),**opts)
            self.edge.place_forget();self.panel.place(x=0,y=0,relheight=1,width=self.width());self.panel.lift()
        else:
            widget=self.focus.host.focus_get()
            if widget and str(widget).startswith(str(self.panel)+'.'):self.focus.viewport.focus_set()
            self.header.pack_forget();self.panel.place_forget();self.show_edge()
    def poll(self,x,y,w,h,inside):
        if not inside or x>=self.focus.EDGE:self.armed=True
        if not self.open:
            if self.armed and inside and x<self.focus.EDGE:self.set_open(True)
        elif self.pinned.get() or (inside and x<self.width()+10):self.outside_since=None
        else:
            now=time.monotonic()
            if self.outside_since is None:self.outside_since=now
            elif now-self.outside_since>=self.focus.CLOSE_DELAY:self.set_open(False)
    def close(self):
        if self.panel.winfo_manager()=='place':self.panel.place_forget()
        self.header.destroy();self.edge.destroy()
