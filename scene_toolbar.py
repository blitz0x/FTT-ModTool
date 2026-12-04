"""Shared icon toolbar for construction viewports."""
import tkinter as tk
from tkinter import ttk, Menu
from weakref import WeakSet
from ui_icons import icon
from hotkeys import tool_tip, BY_TOOL

TOOLS = [('Select','Select an object'),('Move','Drag XYZ handles or move on the horizontal plane'),('Rotate','Drag the rotation ring or selected object'),('Scale','Resize selected object'),('Place','Place an object'),('Arrival','Place the player arrival point')]

def tool_label(name):
    binding=BY_TOOL.get(name)
    return f'{name} ({binding.key})' if binding else name


def tool_button(parent,app,variable,command,name,tip,disabled=False,large=True):
    btn=ttk.Radiobutton(parent,text=tool_label(name),image=icon(app,name,18 if large else 17),compound='left',variable=variable,value=name,style='Large.Tool.TRadiobutton' if large else 'Tool.TRadiobutton',command=command)
    btn.pack(side='left',padx=1)
    if disabled:btn.state(['disabled'])
    app.tooltips.attach(btn,tool_tip(name,('Not supported in this location. ' if disabled else '')+tip),title=name)
    return btn


def add_tool_groups(flow,app,variable,command,tools=TOOLS,disabled=(),large=True):
    # Each tool can wrap independently. A five-button fixed-width group would
    # otherwise clip after visible labels are enabled on narrow viewports.
    return {name:tool_button(flow.group(),app,variable,command,name,tip,name in disabled,large) for name,tip in tools}


def build_toolbar(parent, app, variable, command, tools=TOOLS, disabled=(), *, show_name=True, large=False):
    bar=ttk.Frame(parent);buttons={}
    for name,tip in tools:
        buttons[name]=tool_button(bar,app,variable,command,name,tip,name in disabled,large)
    if show_name:ttk.Label(bar,textvariable=variable,style='Hint.TLabel').pack(side='left',padx=6)
    return bar,buttons


class FlowBar(ttk.Frame):
    """Wrap direct child groups at their natural sizes without stacking overlays.

    A single measured layout owns both positions and requested height.  No
    sibling row frames, pack-in redirection or unused rows are involved.
    """
    def __init__(self,parent,**kw):
        super().__init__(parent,**kw)
        self.groups=[];self.hidden=set();self.breaks={};self.section_gaps={};self.job=None;self.positions={}
        self.bind('<Configure>',self.schedule,add='+')
        self.bind('<Destroy>',self._destroy,add='+')
    def group(self):
        group=ttk.Frame(self);self.groups.append(group)
        group.bind('<Configure>',self.schedule,add='+')
        group.place(x=0,y=0)  # track natural size even before first layout
        self.schedule()
        return group
    def break_before(self,group,min_width=0,spacing=0):
        self.breaks[group]=min_width;self.section_gaps[group]=spacing;self.schedule()
    def visible(self,group,value):
        if bool(value)==(group not in self.hidden):return
        if value:
            self.hidden.discard(group)
            if not group.winfo_manager():group.place(x=0,y=0)
        else:
            self.hidden.add(group);group.place_forget();self.positions.pop(group,None)
        self.schedule()
    def schedule(self,event=None):
        if self.job is None:self.job=self.after_idle(self._layout)
    def _destroy(self,event):
        if event.widget is self and self.job is not None:
            self.after_cancel(self.job);self.job=None
    def _layout(self):
        self.job=None
        pad=3;gap=3;vgap=1
        width=self.winfo_width()-2*pad
        if width<=1:return
        rows=[];row=[];used=0
        for group in self.groups:
            if group in self.hidden:continue
            w,h=group.winfo_reqwidth(),group.winfo_reqheight()
            if row and ((group in self.breaks and width>=self.breaks[group]) or used+gap+w>width):
                rows.append(row);row=[];used=0
            if row:used+=gap
            row.append((group,used,w,h));used+=w
        if row:rows.append(row)
        y=1
        for index,row in enumerate(rows):
            first=row[0][0]
            if index and first in self.breaks and width>=self.breaks[first]:y+=self.section_gaps.get(first,0)
            height=max(h for _,_,_,h in row)
            for group,x,w,h in row:
                # Place uses the direct parent's content box. Natural dimensions
                # remain live when a label, theme or DPI changes.
                pos=(pad+x,y+(height-h)//2)
                if self.positions.get(group)!=pos or not group.winfo_manager():
                    group.place_configure(x=pos[0],y=pos[1]);self.positions[group]=pos
            y+=height+vgap
        height=max(1,y)
        if int(self.cget('height'))!=height:self.configure(height=height)


from terrain_sculpt import BRUSH_TOOLS, ADVANCED_TOOLS
TERRAIN_TOOLS=BRUSH_TOOLS+('Road',)


class ToolDrawer:
    """Collapsible groups in the existing wrapping toolbar, not a new row/window."""
    def __init__(self,flow,app,title,tip,on_close=None):
        self.flow=flow;self.title=title;self.opened=False;self.groups={};self.on_close=on_close
        self.button=app.button(flow.group(),title+' ▸',self.toggle,width=0,style='Compact.TButton')
        self.button.pack(side='left',padx=1);app.tooltips.attach(self.button,tip)
    def group(self,visible=True):
        g=self.flow.group();self.add(g,visible);return g
    def add(self,group,visible=True):
        self.groups[group]=bool(visible);self.flow.visible(group,self.opened and visible);return group
    def visible(self,group,value):
        self.groups[group]=bool(value);self.flow.visible(group,self.opened and value)
    def set_open(self,value):
        value=bool(value)
        if value==self.opened:return True
        if not value and self.on_close and self.on_close() is False:return False
        self.opened=value;self.button.configure(text=self.title+(' ▾' if value else ' ▸'))
        for group,visible in self.groups.items():self.flow.visible(group,value and visible)
        return True
    def toggle(self):return self.set_open(not self.opened)


def build_world_toolbar(parent,app,variable,command,descriptions,disabled=(),*,on_terrain_close=None):
    bar=ttk.Frame(parent);flow=FlowBar(bar);flow.pack(fill='x')
    names=('Select','Move','Rotate','Scale','Place')
    buttons=add_tool_groups(flow,app,variable,command,tuple((name,descriptions.get(name,name+' tool')) for name in names),disabled)
    # Scatter is a prop-placement workflow, not a terrain-editing tool.
    buttons['Scatter']=app.button(flow.group(),tool_label('Scatter'),app.scatter_dialog,width=0,style='Compact.TButton',image=icon(app,'Scatter',18),compound='left')
    buttons['Scatter'].pack(side='left',padx=1)
    if 'Scatter' in disabled:buttons['Scatter'].state(['disabled'])
    app.tooltips.attach(buttons['Scatter'],'Choose props, configure a brush, then paint objects into the world (0).')
    def close():
        if variable.get() in TERRAIN_TOOLS:
            if getattr(app,'stroke',False) or getattr(app,'road_drag_index',None) is not None:return False
            variable.set('Select')
            if hasattr(app,'clear_brush'):app.clear_brush()
        if on_terrain_close:on_terrain_close()
        return True
    drawer=flow.terrain_drawer=ToolDrawer(flow,app,'Terrain','Show terrain sculpting, painting and roads.',close)
    for name in TERRAIN_TOOLS:
        if name in ADVANCED_TOOLS:continue
        buttons[name]=tool_button(drawer.group(),app,variable,command,name,descriptions.get(name,name+' tool'),name in disabled)
    advanced=tuple(name for name in ADVANCED_TOOLS if name not in disabled)
    if advanced:
        group=drawer.group();choice=tk.StringVar(group,value='Advanced…')
        combo=ttk.Combobox(group,textvariable=choice,values=advanced,state='readonly',width=11)
        combo.pack(side='left',padx=2);flow.advanced_sculpt=combo
        def select_advanced(_event):
            if choice.get() in advanced:variable.set(choice.get());command()
        combo.bind('<<ComboboxSelected>>',select_advanced)
        app.tooltips.attach(combo,'Choose an advanced sculpting brush: erosion, noise, ramp or terrace.')
    def changed(*_):
        if advanced:choice.set(variable.get() if variable.get() in advanced else 'Advanced…')
        if variable.get() in TERRAIN_TOOLS and variable.get() not in disabled:drawer.set_open(True)
    trace=variable.trace_add('write',changed)
    def cleanup(event):
        if event.widget is bar:
            try:variable.trace_remove('write',trace)
            except Exception:pass
    bar.bind('<Destroy>',cleanup,add='+');changed()
    return bar,buttons,flow


def add_actions(flow,app,actions):
    """Wrap each action individually; share labels and styles across scenes."""
    buttons={}
    for text,fn in actions:
        button=app.button(flow.group(),text,fn,width=0,style='Compact.TButton')
        button.pack(side='left',padx=1);buttons[text]=button
    return buttons


def add_scene_actions(flow,app,travel,navigation):
    actions=add_actions(flow,app,[('Travel & connections',travel),('Navigation meshes',navigation)])
    groups=[b.master for b in actions.values()]
    compact=flow.group()
    menu_button=ttk.Menubutton(compact,text='Scene…')
    menu=Menu(menu_button,tearoff=False)
    menu.add_command(label='Travel & connections',command=travel)
    menu.add_command(label='Navigation meshes',command=navigation)
    menu_button.configure(menu=menu);menu_button.pack(side='left',padx=1)
    app.tooltips.attach(menu_button,'Travel & connections and Navigation meshes')
    flow.scene_menu=menu;flow.visible(compact,False)
    def reflow(event):
        narrow=event.width<600
        for group in groups:flow.visible(group,not narrow)
        flow.visible(compact,narrow)
    flow.bind('<Configure>',reflow,add='+')
    return actions


def build_view_controls(flow,app,preview,visibility,undo,redo,*,mode=None,mode_changed=None):
    """Identical view and history slots in every editable World Builder scene."""
    group=flow.group();ttk.Label(group,text='View',style='Hint.TLabel').pack(side='left',padx=(0,5))
    if mode is None:
        selector=ttk.Combobox(group,values=('3D scene',),state='disabled',width=10);selector.set('3D scene')
    else:
        selector=ttk.Combobox(group,textvariable=mode,values=('Map','3D terrain'),state='readonly',width=10)
        if mode_changed:selector.bind('<<ComboboxSelected>>',mode_changed)
    selector.pack(side='left',padx=2)
    add_actions(flow,app,[('Game Preview',preview)])
    # Keep all five slots stable; interiors cannot render roads or exterior night.
    items={item[0]:item for item in visibility}
    ordered=[items.get(label,(label,tk.BooleanVar(flow,value=False),None,'Not available in this location.')) for label in ('Roads','Lighting','Night','Wireframe','Doors')]
    checks=build_visibility(flow,app,ordered)
    history=flow.group();buttons=[]
    # Undo and redo fit beside the view selector at compact widths.
    flow.groups.remove(history);flow.groups.insert(flow.groups.index(next(iter(checks.values())).master),history)
    for title,command in (('Undo',undo),('Redo',redo)):
        b=app.button(history,title,command,width=0,style='Compact.TButton');b.pack(side='left',padx=2);buttons.append(b)
    if not hasattr(app,'_scene_history_buttons'):app._scene_history_buttons=(WeakSet(),WeakSet())
    for bucket,b,stack in zip(app._scene_history_buttons,buttons,(app.undo,app.redo)):
        bucket.add(b);b.state(['!disabled'] if stack else ['disabled'])
        b.bind('<Destroy>',lambda e,b=b,bucket=bucket:bucket.discard(b) if e.widget is b else None,add='+')
    return checks,buttons


def refresh_history_controls(app):
    for bucket,stack in zip(getattr(app,'_scene_history_buttons',()),(app.undo,app.redo)):
        for button in tuple(bucket):
            if button.winfo_exists():button.state(['!disabled'] if stack else ['disabled'])


def add_pitch_control(flow,app,camera,redraw):
    if not hasattr(app,'free_orbit'):app.free_orbit=tk.BooleanVar(app,value=False)
    group=flow.group();var=app.free_orbit
    toggle=ttk.Checkbutton(group,text='Free orbit',variable=var);toggle.pack(side='left',padx=2)
    app.tooltips.attach(toggle,'Unlock vertical camera orbit to look upward and underneath objects. Turn off to restore the normal downward angle. View only.')
    camera().set_free_pitch(var.get())
    def changed(*_):
        camera().set_free_pitch(var.get());redraw()
    token=var.trace_add('write',changed)
    def cleanup(event):
        if event.widget is group:
            try:var.trace_remove('write',token)
            except tk.TclError:pass
    group.bind('<Destroy>',cleanup,add='+')
    return toggle


def build_camera_controls(flow,app,fit,focus,arrival,top,travel,navigation,*,new_row=False,camera=None,redraw=None):
    actions=add_actions(flow,app,[('Fit location',fit),('Focus object (C)',focus),('Focus arrival',arrival),('Top (T)',top)])
    if new_row:flow.break_before(actions['Fit location'].master,spacing=2)
    if camera is not None:add_pitch_control(flow,app,camera,redraw)
    add_scene_actions(flow,app,travel,navigation)
    return actions


def build_visibility(flow,app,items):
    """One consistent visibility group. None means deliberately unavailable."""
    group=flow.group();buttons={}
    for label,var,action,tip in items:
        b=ttk.Checkbutton(group,text=label,variable=var,command=action or (lambda:None));b.pack(side='left',padx=2)
        if action is None:b.state(['disabled'])
        app.tooltips.attach(b,tip);buttons[label]=b
    return buttons

def build_cutaway_controls(flow,app,enabled,height,redraw,change_height):
    group=flow.group()
    toggle=ttk.Checkbutton(group,text='Ceiling cutaway',variable=enabled,command=redraw);toggle.pack(side='left',padx=2)
    app.tooltips.attach(toggle,'Hide geometry above the placement plane plus Height. View only; never exported.')
    ttk.Label(group,text='Height').pack(side='left',padx=3)
    entry=ttk.Entry(group,textvariable=height,width=5);entry.pack(side='left');app.tooltips.attach(entry,'Cutaway height above Placement Z, in game units')
    for text,delta in [('−',-64),('+',64)]:
        b=ttk.Button(group,text=text,width=2,style='Compact.TButton',command=lambda d=delta:change_height(d));b.pack(side='left',padx=1);app.tooltips.attach(b,('Lower' if delta<0 else 'Raise')+' cutaway height by 64 game units')
    return group


def build_construction(flow,app,axis,grid,grid_step,angle,angle_step,redraw,save):
    group=flow.group();ttk.Label(group,text='Rotation axis').pack(side='left',padx=3)
    for v in 'XYZ':ttk.Radiobutton(group,text=v,value=v,variable=axis,command=redraw).pack(side='left')
    for name,var,step,choices,width,pad in [('Grid',grid,grid_step,('8','16','32','64','128','256','512'),4,3),('Angle',angle,angle_step,('5','10','15','30','45','90'),3,6)]:
        group=flow.group();ttk.Checkbutton(group,text=name,variable=var,command=save).pack(side='left',padx=(pad,0));b=ttk.Combobox(group,textvariable=step,values=choices,state='readonly',width=width);b.pack(side='left');b.bind('<<ComboboxSelected>>',save);b.bind('<MouseWheel>',lambda e:'break')


def add_edge_snap(flow,app,enabled,step,changed):
    from ftt.construction.interior_snap import EDGE_STEPS
    group=flow.group();b=ttk.Checkbutton(group,text='Edge snap',variable=enabled,command=changed);b.pack(side='left',padx=2)
    app.tooltips.attach(b,'Align nearby upright cardinal model edges; Alt bypasses snapping. Uses loaded model bounds.')
    size=ttk.Combobox(group,textvariable=step,values=EDGE_STEPS,state='readonly',width=4);size.pack(side='left');size.bind('<<ComboboxSelected>>',changed);size.bind('<MouseWheel>',lambda e:'break')
    if hasattr(flow,'scene_menu'):
        menu=flow.scene_menu;menu.add_separator();menu.add_checkbutton(label='Edge snap',variable=enabled,command=changed)
        sub=Menu(menu,tearoff=False)
        for value in EDGE_STEPS:sub.add_radiobutton(label=str(value),variable=step,value=str(value),command=changed)
        menu.add_cascade(label='Edge range',menu=sub)
        flow.bind('<Configure>',lambda e:flow.visible(group,e.width>=600),add='+')
    return group

