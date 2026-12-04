"""Read-only, player-facing quest diagrams over existing native data.

No inferred links from stage numbers; unknown script sources remain unknown.
"""
from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk
from ftt.narrative.quest_stage_graph import nodes, edges, positions

COLORS={'Start':'#80b9e5','Task':'#80b9e5','Complete':'#79c99a','Fail':'#e98b8b','Choice':'#e2b777','Internal':'#a5b0be','Reward':'#79c99a'}

@dataclass(frozen=True)
class Card:
    key: object
    kind: str
    title: str
    detail: str = ''


def stage_card(q, index):
    r=nodes(q)[index]
    if index==0 and not any(x['index']==0 for x in q['stages']):
        return Card(index,'Start','Before the quest begins','Stage 0')
    objective=next((o['text'] for o in q['objectives'] if o['index']==index),None)
    kind={1:'Complete',2:'Fail'}.get(r['flag'],'Task' if objective else 'Internal')
    return Card(index,kind,objective or r['text'] or 'No player objective',f'Stage {index}')


def stage_label(q,index):
    c=stage_card(q,index)
    return f'{index} — {c.title}'


def transition_label(s,key,e):
    if e.kind=='Dialogue':
        d=s['quests'][key]['topics'].get(e.owner,{})
        who=s['npcs'].get(d.get('speaker'),{}).get('name','Unknown character')
        return f'Talk to {who}: {e.label}'
    return {'Quest script':'Automatic quest logic','Stage action':'When a quest step begins','Event':'World or character event','Other quest':'Another quest'}.get(e.kind,e.kind)+': '+e.label


def native_diagram(s,key):
    q=s['quests'][key]; ns=nodes(q); es=edges(s,key)
    return ([stage_card(q,i) for i in ns],[(e.source,e.target) for e in es if e.source in ns and e.target in ns],{i:(round((x-35)/270),round((y-45)/150)) for i,(x,y) in positions(s,key).items()})


def linear_diagram(cards):
    return cards,[(a.key,b.key) for a,b in zip(cards,cards[1:])],{c.key:(i,0) for i,c in enumerate(cards)}


def template_diagram(row):
    from ftt.narrative.quest_starters import STARTERS
    from ftt.narrative.quest_journeys import JOURNEYS
    from ftt.narrative.quest_branch_templates import TEMPLATES
    start=Card('start','Start','Accept quest'); finish=Card('finish','Complete','Finish quest','Receive any configured rewards')
    if row.kind=='branch':
        data=TEMPLATES[row.name]; cards=[start,Card('choice','Choice',data[3]),Card('a','Choice',data[4][0]),Card('b','Choice',data[5][0]),*[Card(f'a{i}','Task',t[1],t[0]) for i,t in enumerate(data[6])],*[Card(f'b{i}','Task',t[1],t[0]) for i,t in enumerate(data[7])],Card('report','Task',data[8][1]),finish]
        return cards,[('start','choice'),('choice','a'),('choice','b'),('a','a0'),('a0','a1'),('a1','report'),('b','b0'),('b0','b1'),('b1','report'),('report','finish')],{'start':(0,0),'choice':(1,0),'a':(2,0),'b':(2,1),'a0':(3,0),'a1':(4,0),'b0':(3,1),'b1':(4,1),'report':(5,0),'finish':(6,0)}
    if row.kind=='sequence':
        return linear_diagram([start,*[Card(i,'Task',task[2],task[0]) for i,task in enumerate(JOURNEYS[row.name][3])],finish])
    if row.kind=='basic':
        task=Card('task','Task',STARTERS[row.name][1]);report=Card('report','Task','Speak to the completion character')
        return linear_diagram([start,task,*([report] if row.name!='Conversation / introduction' else []),finish])
    if row.kind=='custom':return linear_diagram([start,Card('task','Task','Add your own tasks'),finish])
    return [Card('blank','Internal','No steps yet','Build your own quest flow')],[],{'blank':(0,0)}


class QuestDiagram(ttk.Frame):
    """Scrollable readable cards, with optional click-through by stable key."""
    def __init__(self,parent,height=112,on_select=None,vertical=False):
        super().__init__(parent);self.on_select=on_select;self.vertical=vertical
        self.canvas=tk.Canvas(self,bg='#10151c',highlightthickness=0,height=height,width=100)
        self.canvas.grid(row=0,column=0,sticky='nsew');self.columnconfigure(0,weight=1);self.rowconfigure(0,weight=1)
        for orient,rc in [('horizontal',(1,0)),('vertical',(0,1))]:
            axis='y' if orient=='vertical' else 'x'
            bar=ttk.Scrollbar(self,orient=orient,command=getattr(self.canvas,axis+'view'));bar.grid(row=rc[0],column=rc[1],sticky='ew' if axis=='x' else 'ns');self.canvas.configure(**{axis+'scrollcommand':bar.set})
        self.canvas.bind('<Button-1>',self.click);self.canvas.bind('<MouseWheel>',lambda e:self.canvas.yview_scroll(-1 if e.delta>0 else 1,'units'));self.keys={}
    def show(self,diagram=None,empty='Select a quest to see its player journey.'):
        c=self.canvas;c.delete('all');self.keys={}
        if not diagram:
            c.create_text(12,15,text=empty,fill='#b9c4d0',anchor='nw',width=220);c.configure(scrollregion=(0,0,240,80));return
        cards,links,layout=diagram; w,h=190,92
        loc={k:((y if self.vertical else x)*(w+34)+10,(x if self.vertical else y)*(h+28)+10) for k,(x,y) in layout.items()}
        for a,b in links:
            if a not in loc or b not in loc:continue
            x,y=loc[a];u,v=loc[b]
            if a==b:
                points=(x+w,y+h/2,x+w+18,y+h/2,x+w+18,y-8,x+w/2,y-8,x+w/2,y)
            elif self.vertical:
                mid=(y+h+v)/2;points=(x+w/2,y+h,x+w/2,mid,u+w/2,mid,u+w/2,v)
            else:
                mid=(x+w+u)/2;points=(x+w,y+h/2,mid,y+h/2,mid,v+h/2,u,v+h/2)
            c.create_line(*points,fill='#8195aa',arrow='last',width=2)
        for i,card in enumerate(cards):
            x,y=loc[card.key];tag=f'card{i}';self.keys[tag]=card.key;color=COLORS[card.kind];tags=(tag,)
            c.create_rectangle(x,y,x+w,y+h,fill='#202c38',outline=color,tags=tags);c.create_text(x+8,y+7,text=card.kind.upper(),fill=color,anchor='nw',font=('TkDefaultFont',9,'bold'),tags=tags)
            title=card.title.replace('\n',' ');c.create_text(x+8,y+25,text=title[:76]+('…' if len(title)>76 else ''),width=w-16,fill='#edf1f5',anchor='nw',font=('TkDefaultFont',10),tags=tags)
            c.create_text(x+8,y+h-8,text=card.detail[:29],fill='#b9c4d0',anchor='sw',font=('TkDefaultFont',8),tags=tags)
        bounds=c.bbox('all');c.configure(scrollregion=(0,0,bounds[2]+12,bounds[3]+12));c.xview_moveto(0);c.yview_moveto(0)
    def click(self,event):
        if self.on_select is None:return
        for item in reversed(self.canvas.find_overlapping(self.canvas.canvasx(event.x),self.canvas.canvasy(event.y),self.canvas.canvasx(event.x),self.canvas.canvasy(event.y))):
            for tag in self.canvas.gettags(item):
                if tag in self.keys:self.on_select(self.keys[tag]);return


def open_diagram(parent,title,diagram,description):
    from window_policy import EditorWindow
    win=EditorWindow(parent);win.title(title);win.geometry('980x490');win.minsize(520,320)
    box=ttk.Frame(win,padding=12);box.pack(fill='both',expand=True)
    ttk.Label(box,text=title,style='Title.TLabel').pack(anchor='w')
    ttk.Label(box,text=description,style='Hint.TLabel',wraplength=700).pack(anchor='w',pady=(4,8))
    ttk.Button(box,text='Close',command=win.destroy).pack(side='bottom',anchor='e',pady=(8,0))
    view=QuestDiagram(box,height=300);view.pack(fill='both',expand=True);view.show(diagram)
    previous=parent.grab_current();win.transient(parent);win.grab_set()
    def restore(e):
        if e.widget is win and previous is not None and previous.winfo_exists():previous.grab_set()
    win.bind('<Destroy>',restore,add='+');return win
