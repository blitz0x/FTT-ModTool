"""Shared focus layout for original and constructed interior workspaces."""
import tkinter as tk
from tkinter import ttk
from focus_view import FocusView

class LocationFocus(FocusView):
    """Adapter for packed original scenes and paned interior scenes.

    The existing renderer, canvas, tabs and control variables survive every
    transition. Only layout and the containing window's chrome change.
    """
    def __init__(self, app, workspace, scene=None, *, embedded=True, paned=False):
        self.workspace=workspace;self.app=app;self.host=app if embedded else workspace
        self.fixed_scene=scene;self.paned=paned;self.active=False
        self.timer=self.animation=self.restore_job=None;self.inspector_overlay=None
        self.pinned=tk.BooleanVar(workspace,False)
    def busy(self):
        s=self.fixed_scene
        return bool(s.drag) if s is not None else self.workspace.busy()
    def toggle(self,event=None):
        if self.blocked(event) or self.busy():return 'break'
        if self.active:self.exit()
        else:self.enter()
        return 'break'
    def enter(self):
        if self.active:return
        a=self.app;host=self.host;s=self.fixed_scene or self.workspace.scene
        if s is None:return
        self.scene=s;self.viewport=s.canvas;self.center=s.canvas.master
        self.pan=self.center.master;self.left=s.inspector.master if self.paned else s.inspector
        self.right=s.right_tabs.master if hasattr(s,'right_tabs') else None
        self.chain=[]
        # Hide siblings along the packed ancestry, not the active viewport.
        child=self.pan
        while child is not host:
            parent=child.master;layout=self.layout(parent);self.chain.append(layout)
            for w,_ in layout:
                if w is not child:w.pack_forget()
            if child.winfo_manager()=='pack':child.pack_configure(padx=0,pady=0)
            child=parent
        self.center_layout=self.layout(self.center)
        self.menu=host.cget('menu');self.old_fullscreen=bool(host.attributes('-fullscreen'));self.old_state=host.state();self.old_geometry=host.geometry()
        self.panel_width=max(300,self.right.winfo_width(),self.right.winfo_reqwidth()) if self.right else 300
        self.active=True;self.toolbar_visible=True;self.pinned.set(False);self.open=False;self.progress=0.;self.outside_since=None;self.edge_armed=True
        if hasattr(s,'fullscreen'):s.fullscreen=True
        a.tooltips.hide();s.camera_keys.stop()
        self.start_inspector()
        if self.paned:
            if self.restore_job is not None:self.app.after_cancel(self.restore_job);self.restore_job=None;self.restore_sashes()
            self.sashes=[self.pan.sashpos(i) for i in range(2)]
            self.pan.forget(self.left);self.pan.forget(self.right)
        else:
            self.body_layout=self.layout(self.pan)
            for w,_ in self.body_layout:
                if w is not self.center:w.pack_forget()
        self.make_controls()
        if self.right:
            self.header=ttk.Frame(self.right);self.header.pack(fill='x',before=s.right_tabs)
            ttk.Label(self.header,text='Editor panels',style='Section.TLabel').pack(side='left')
            ttk.Button(self.header,text='Close',command=self.dismiss).pack(side='right');ttk.Checkbutton(self.header,text='Pin',variable=self.pinned,command=self.pin_changed).pack(side='right',padx=5)
            self.edge=ttk.Button(self.pan,text='◀',width=2,command=self.reveal);self.edge.place(relx=1,rely=.5,anchor='e',height=68,width=22);self.edge.lift()
            a.tooltips.attach(self.edge,'Open editor panels. Hover the right edge to reveal them. F11 exits; F2 toggles tools.')
        host.configure(menu='');host.attributes('-fullscreen',True);s.canvas.focus_set();s.schedule();self.poll()
    def set_open(self,value):
        if self.right:super().set_open(value)
    def toggle_tools(self,event=None):
        if not self.active:return
        if self.blocked(event) or self.busy():return 'break'
        self.toolbar_visible=not self.toolbar_visible
        if self.toolbar_visible:self.restore(self.center_layout);self.controls.pack_configure(before=self.scene.canvas)
        else:
            for w,_ in self.center_layout:
                if w is not self.scene.canvas:w.pack_forget()
        self.tool_button.configure(text='Hide tools (F2)' if self.toolbar_visible else 'Show tools (F2)')
        self.scene.canvas.focus_set();self.scene.schedule();return 'break'
    def exit(self):
        if not self.active:return
        a=self.app;s=self.scene;host=self.host;self.active=False;self.cancel_jobs();self.stop_inspector();a.tooltips.hide();s.camera_keys.stop()
        if hasattr(s,'fullscreen'):s.fullscreen=False
        if self.right:self.right.place_forget();self.header.destroy();self.edge.destroy()
        self.controls.destroy()
        if self.paned:
            self.pan.insert(0,self.left,weight=0);self.pan.add(self.right,weight=0)
        else:self.restore(self.body_layout)
        self.restore(self.center_layout)
        for layout in self.chain:self.restore(layout)
        host.configure(menu=self.menu);host.attributes('-fullscreen',self.old_fullscreen)
        if not self.old_fullscreen:
            if self.old_state=='zoomed':host.state('zoomed')
            elif self.old_state=='normal':host.geometry(self.old_geometry)
        if self.paned:self.restore_job=a.after(120,self.restore_sashes)
        s.canvas.focus_set();s.schedule()

class OriginalFocus(LocationFocus):
    def __init__(self,workspace):super().__init__(workspace.app,workspace)
    def enter(self):
        scene=self.workspace.scene
        if scene is not None:self.paned=isinstance(scene.canvas.master.master,ttk.Panedwindow)
        super().enter()
