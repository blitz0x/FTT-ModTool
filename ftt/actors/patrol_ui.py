"""Inline route editor sharing the World Builder camera and picking tools."""
from copy import deepcopy
from tkinter import ttk
from ftt.actors.placed_population import resident
from narrative import state
from ftt.actors.patrol import updated


class PatrolPanel:
    def __init__(self, controller):
        self.ctrl = controller
        self.frame = ttk.Frame(controller.frame)
        self.actor = None
        self.mode = 'Add'
        self.points = []
        self.index = None
        self.title = ttk.Label(self.frame)
        self.title.pack(side='left',padx=4)
        for label,fn in [('Add stop',lambda:self.tool('Add')),('Move stop',lambda:self.tool('Move')),
                         ('Delete stop',self.delete),('Clear route',self.clear),('Save route',self.save),('Cancel',self.close)]:
            ttk.Button(self.frame,text=label,command=fn,style='Compact.TButton').pack(side='left',padx=2)

    def open(self):
        c = self.ctrl
        actor = resident(c.app.world,c.app.game_master,c.key)
        p = actor.get('placement') or {}
        if (p.get('world'),p.get('cell')) != c.workspace.active:
            return
        self.actor = c.key
        self.location = c.workspace.active
        self.original = deepcopy(actor.get('patrol'))
        self.points = deepcopy((self.original or {}).get('stops',[]))
        self.index = None
        self.frame.pack(fill='x')
        self.tool('Add')
        c.redraw()

    def valid(self):
        c = self.ctrl
        return self.actor is not None and self.actor == c.key and self.location == c.workspace.active and c.active()

    def tool(self, mode):
        self.mode = mode
        name=resident(self.ctrl.app.world,self.ctrl.app.game_master,self.actor)['name']
        self.title.configure(text=f'{name} · {len(self.points)} patrol stops')
        self.ctrl.label.set('Click the ground to add a stop. Click a numbered stop to select it.' if mode=='Add'
                            else 'Select a numbered stop, then click its new position.')

    def click(self, event, canvas, xyz=None):
        for item in reversed(canvas.find_overlapping(event.x-4,event.y-4,event.x+4,event.y+4)):
            tag = next((t for t in canvas.gettags(item) if t.startswith('patrol-stop:')),None)
            if tag:
                self.index=int(tag.split(':')[1])
                self.ctrl.redraw()
                return True
        if xyz is None:return False
        if self.mode=='Move':
            if self.index is None:raise ValueError('Select a numbered stop first.')
            self.points[self.index]['xyz']=list(xyz)
        else:
            if len(self.points)>=128:raise ValueError('This route already has 128 stops.')
            self.points.append({'xyz':list(xyz)})
            self.index=len(self.points)-1
        self.tool(self.mode)
        self.ctrl.redraw()
        return True

    def delete(self):
        if self.index is None:return
        self.points.pop(self.index)
        self.index=None
        self.tool(self.mode)
        self.ctrl.redraw()

    def clear(self):
        self.points=[]
        self.index=None
        self.tool('Add')
        self.ctrl.redraw()

    def draw(self, canvas, project, world):
        if not self.valid():return
        positions=[]
        for point in self.points:
            x,y,z=point['xyz']
            if self.location[0]>=0 and self.location[1]==-1:z+=world.height(x,y)
            positions.append(project(x,y,z)[:2])
        if len(positions)>1:
            for start,end in zip(positions,positions[1:]+positions[:1]):
                canvas.create_line(*start,*end,fill='#eac273',width=2,arrow='last')
        for i,(x,y) in enumerate(positions):
            tag=f'patrol-stop:{i}'
            canvas.create_oval(x-10,y-10,x+10,y+10,fill='#624317' if i==self.index else '#203039',outline='#eac273',tags=tag)
            canvas.create_text(x,y,text=str(i+1),fill='white',tags=tag)

    def save(self):
        c=self.ctrl
        if not self.valid():return self.close()
        if resident(c.app.world,c.app.game_master,self.actor).get('patrol')!=self.original:
            return c.app.error('The saved patrol changed. Cancel and reopen the route.')
        try:data=updated(c.app.world,self.actor,self.points,c.app.game_master)
        except (ValueError,KeyError) as exc:return c.app.error(exc)
        if data!=state(c.app.world):
            c.app.snapshot_fields('Edit NPC patrol',shared=('narrative',))
            c.app.world.narrative=data
            c.app.finish_edit()
            c.app.dirty=True
            c.app.queue_project_autosave()
        self.close()

    def close(self):
        self.actor=None
        self.frame.pack_forget()
        self.ctrl.hint()
        self.ctrl.redraw()
