"""Editable structured control-flow canvas. The script draft remains authoritative."""
from dataclasses import dataclass
import math
import hashlib
import tkinter as tk
from tkinter import ttk
from design_ui import FG,MUTED,ACC,BORDER,PANEL


def source_digest(source):
    return hashlib.sha256(source.encode('utf-8')).hexdigest()


def valid_layout(value):
    if not isinstance(value,dict) or set(value)!= {'source','positions'}:return False
    digest=value['source'];positions=value['positions']
    if not isinstance(digest,str) or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest):return False
    if not isinstance(positions,dict) or len(positions)>102:return False
    for key,point in positions.items():
        if not isinstance(key,str) or (key not in ('start','end') and (not key.isascii() or not key.isdigit() or len(key)>3 or int(key)>99)):return False
        if not isinstance(point,list) or len(point)!=2 or any(type(x) not in (int,float) or abs(x)>1_000_000 or not math.isfinite(x) for x in point):return False
    return True

@dataclass(frozen=True)
class Edge:
    source: object
    target: object
    label: str=''
    slot: int|None=None
    add_else: bool=False


def execution_bounds(lines,guarded=False):
    if isinstance(guarded,tuple):return guarded[0],len(lines)-guarded[1]
    return (2,len(lines)-1) if guarded else (0,len(lines))


def flow(lines,guarded=False):
    """Map source rows to execution edges, including true/false and branch joins.

    A slot is an insertion point in the original source. False with no Else
    can introduce an Else immediately before the matching EndIf.
    """
    from ftt.gameplay.visual_gameplay import token
    start,end=execution_bounds(lines,guarded)
    indices=list(range(start,end));stack=[];groups={};boundary={};kinds={i:token(lines[i]) for i in indices}
    for i in indices:
        t=kinds[i]
        if t=='if':stack.append([i])
        elif t in ('else','elseif'):
            if not stack:raise ValueError('Unmatched branch; repair in Scripts.')
            stack[-1].append(i)
        elif t=='endif':
            if not stack:raise ValueError('Unmatched EndIf; repair in Scripts.')
            branches=stack.pop()
            for j,b in enumerate(branches):
                nxt=branches[j+1] if j+1<len(branches) else i
                groups[b]=(nxt,i);boundary[nxt]=i
    if stack:raise ValueError('Missing EndIf; repair in Scripts.')
    def next_node(i):
        n=i+1
        if n>=end:return 'end'
        if kinds[n] in ('else','elseif'):return boundary[n]
        return n
    edges=[Edge('start',start if indices else 'end','',start)]
    for i in indices:
        t=kinds[i]
        if t in ('if','elseif'):
            nxt,join=groups[i]
            edges.append(Edge(i,next_node(i),'True',i+1))
            # For ElseIf, false insertion is only offered at its final branch.
            if nxt==join:edges.append(Edge(i,join,'False',join,True))
            elif kinds[nxt]=='else':edges.append(Edge(i,nxt,'False',nxt+1))
            else:edges.append(Edge(i,nxt,'False'))
        elif t=='return':edges.append(Edge(i,'end',''))
        else:edges.append(Edge(i,next_node(i),'',i+1))
    return indices,edges


def relocate(lines,index,slot,add_else=False,guarded=False):
    """Move one complete source node/subtree, never splitting a condition."""
    from ftt.gameplay.visual_gameplay import token,block_end,depth_at
    lines=list(lines);lo,hi=execution_bounds(lines,guarded)
    if not lo<=index<hi or not lo<=slot<=hi:raise ValueError('Cannot move the protected execution guard.')
    if token(lines[index]) in ('else','elseif','endif',''):raise ValueError('Only actions and complete If blocks can be moved.')
    end=block_end(lines,index)
    if index<=slot<=end+1:
        if slot in (index,end+1) and not add_else:return lines,index
        if slot<=end:raise ValueError('Cannot connect a node inside its own block.')
    block=lines[index:end+1];old_depth=depth_at(lines,index);del lines[index:end+1]
    if slot>end:slot-=len(block)
    if add_else:
        if slot>=len(lines) or token(lines[slot])!='endif':raise ValueError('False branch target changed.')
        lines.insert(slot,'    '*max(0,depth_at(lines,slot)-1)+'Else');slot+=1
    new_depth=depth_at(lines,slot)
    result=[]
    for offset,line in enumerate(block):
        # Preserve source content; compute structural indentation rather than trusting pasted whitespace.
        t=token(line);depth=depth_at(block,offset)-(t in ('else','elseif','endif'))
        result.append('    '*max(0,new_depth+depth)+line.strip() if line.strip() else '')
    lines[slot:slot]=result
    return lines,slot


class GraphCanvas(tk.Canvas):
    W=234;H=116;FIELD_Y=112;FIELD_STEP=29
    def __init__(self,parent,editor):
        super().__init__(parent,bg='#11161d',highlightthickness=0,takefocus=True)
        self.editor=editor;self.scale_factor=1.;self.offset=[30.,40.];self.positions={};self.nodes={};self.edges=[];self.signature=None;self.selection=None;self.drag=None;self.ports=[];self.data_ports=[];self.data_sockets=[];self.data_links=[];self.boxes={};self.layout_context=None;self.layouts={};self.layout_dirty=False;self.fields={};self.field_boxes=[];self.inline=None;self.auto_fit=True;self._resize_job=None
        self.bind('<Configure>',self.resize);self.bind('<Map>',lambda e:self.schedule_resize());self.bind('<Destroy>',self.cancel_resize,add='+');self.bind('<Button-1>',self.press);self.bind('<B1-Motion>',self.motion);self.bind('<ButtonRelease-1>',self.release);self.bind('<Double-1>',self.double);self.bind('<Button-3>',self.menu);self.bind('<Button-2>',self.pan_start);self.bind('<B2-Motion>',self.pan_move);self.bind('<ButtonRelease-2>',lambda e:self.end_pan());self.bind('<MouseWheel>',self.wheel);self.bind('<Button-4>',self.wheel);self.bind('<Button-5>',self.wheel);self.bind('<Delete>',lambda e:self.remove_selected());self.bind('<Escape>',lambda e:self.cancel());self.bind('<Home>',lambda e:self.fit())
    def rebuild(self,lines,guarded,selection,context):
        from ftt.gameplay.visual_gameplay import identify,token,depth_at,FORMS
        sig=(context,tuple(lines),guarded);self.selection=selection
        self.fields={}
        try:indices,edges=flow(lines,guarded)
        except ValueError as e:
            self.nodes={};self.edges=[];self.data_sockets=[];self.data_links=[];self.positions={};self.error=str(e);self.draw();return
        self.error=None;self.edges=edges
        from ftt.gameplay.gameplay_debugger import analyze
        findings=analyze(self.editor.s.text_value(self.editor.s.decl),'\n'.join(lines),getattr(self.editor,'attachment_mode',False))[-1]
        self.debug_warnings={issue.node for issue in findings if issue.severity=='warning'}
        from ftt.gameplay.gameplay_dataflow import sockets,links
        self.data_sockets=sockets(lines,self.editor.s.text_value(self.editor.s.decl),indices)
        self.data_links=links(lines,edges,self.data_sockets)
        nodes={'start':(getattr(self.editor,'trigger_title','When active'),self.editor.trigger_label()+('\nAuto-start enabled' if self.editor.s.start.get() else '\nManual start') if not getattr(self.editor,'attachment_mode',False) else self.editor.trigger_label(),'trigger')}
        for i in indices:
            t=token(lines[i]);form,args=identify(lines[i].split(';',1)[0]);kind='condition' if t in ('if','elseif') else 'join' if t in ('else','endif') else 'action' if form else 'source'
            detail=lines[i].strip()
            if form:
                fields=FORMS[form][0]
                self.fields[i]=list(zip(fields,args))
                detail='\n'.join(f'{field}: {arg}' for field,arg in zip(fields,args)) or 'End current execution pass'
            elif t=='endif':detail='Continue after condition'
            elif t=='else':detail='When condition is false'
            nodes[i]=(form or {'endif':'Join branches','else':'Otherwise','elseif':'Otherwise if'}.get(t,'Source / comment'),detail,kind)
        nodes['end']=('End of pass','No more actions in this pass','join');self.nodes=nodes
        if sig!=self.signature:
            prior=self.signature
            if prior is not None:
                self.layouts[prior]=dict(self.positions)
                if len(self.layouts)>32:self.layouts.pop(next(iter(self.layouts)))
            self.signature=sig
            if sig in self.layouts:self.positions=dict(self.layouts[sig])
            elif prior is not None and prior[0]==context and prior[2]==sig[2] and len(prior[1])==len(sig[1]) and set(self.positions)==set(nodes) and all(token(a)==token(b) for a,b in zip(prior[1],sig[1])):
                # Editing parameters without changing the control structure keeps positions.
                pass
            else:self.auto_layout(redraw=False)
        self.draw()
    def saved_layout(self,canonical,raw):
        if self.signature is None or self.signature[1]!=tuple(raw.splitlines()) or len(canonical.splitlines())!=len(raw.splitlines()):return None
        value={'source':source_digest(canonical),'positions':{str(k):[round(x,2),round(y,2)] for k,(x,y) in self.positions.items()}}
        return value if valid_layout(value) else None
    def restore_layout(self,value,source):
        self.auto_layout(redraw=False)
        if valid_layout(value) and value['source']==source_digest(source):
            for key,point in value['positions'].items():
                k=int(key) if key.isdigit() else key
                if k in self.nodes:self.positions[k]=tuple(point)
        self.layout_dirty=False;self.draw()
        self.request_fit()
    def auto_layout(self,redraw=True):
        # Rank by forward flow, and split false branches into a separate lane.
        rank={'start':0};lane={'start':0};incoming={}
        for e in self.edges:incoming.setdefault(e.target,[]).append(e)
        for k in self.nodes:
            if k=='start':continue
            ins=incoming.get(k,[]);rank[k]=max((rank.get(e.source,0)+1 for e in ins),default=max(rank.values(),default=0)+1)
            lane[k]=min((lane.get(e.source,0)+(1 if e.label=='False' else 0) for e in ins),default=0)
        occupied=set();self.positions={}
        for k in self.nodes:
            r,y=rank[k],lane[k]
            while (r,y) in occupied:y+=1
            occupied.add((r,y));self.positions[k]=(r*320,y*max(245,max(map(self.node_height,self.nodes))+45))
        if redraw:self.layout_dirty=True;self.fit();self.editor.s.status.set("Graph layout changed. Save to project to retain it.")
    def xy(self,x,y):return x*self.scale_factor+self.offset[0],y*self.scale_factor+self.offset[1]
    def world(self,x,y):return (x-self.offset[0])/self.scale_factor,(y-self.offset[1])/self.scale_factor
    def node_height(self,k):
        fields=self.fields.get(k,());ports=[p for p in self.data_sockets if p.node==k]
        if not fields and not ports:return self.H
        return self.FIELD_Y+len(fields)*self.FIELD_STEP+12+22*len(ports)
    def port_y(self,p,j):
        base=self.FIELD_Y+len(self.fields.get(p.node,()))*self.FIELD_STEP+12
        return base+j*22+(22*sum(1 for v in self.data_sockets if v.node==p.node and not v.output) if p.output else 0)
    def resize(self,event=None):
        if self.auto_fit:self.fit()
        else:self.draw()
    def cancel_resize(self,event=None):
        if event is not None and event.widget is not self:return
        if self._resize_job is not None:self.after_cancel(self._resize_job);self._resize_job=None
    def schedule_resize(self):
        if self._resize_job is None:self._resize_job=self.after_idle(self.run_resize)
    def run_resize(self):
        self._resize_job=None;self.resize()
    def request_fit(self):
        self.auto_fit=True;self.schedule_resize()
    def fit(self):
        self.auto_fit=True
        if not self.positions or not self.winfo_ismapped() or self.winfo_width()<120 or self.winfo_height()<120:return
        x0=min(x for x,y in self.positions.values());y0=min(y for x,y in self.positions.values());x1=max(x+self.W for x,y in self.positions.values());y1=max(y+self.node_height(k) for k,(x,y) in self.positions.items());w=max(100,self.winfo_width());h=max(100,self.winfo_height());self.scale_factor=max(.02,min(1.15,(w-40)/(x1-x0),(h-40)/(y1-y0)));self.offset=[(w-(x1-x0)*self.scale_factor)/2-x0*self.scale_factor,(h-(y1-y0)*self.scale_factor)/2-y0*self.scale_factor];self.draw()
    def draw(self):
        self.delete('all');self.ports=[];self.data_ports=[];self.boxes={};self.field_boxes=[];
        if getattr(self,'error',None):self.create_text(20,20,text=self.error,anchor='nw',fill=FG);return
        s=self.scale_factor;w=self.winfo_width();h=self.winfo_height();step=max(12,32*s)
        for x in range(int(self.offset[0]%step),w,int(step)):self.create_line(x,0,x,h,fill='#202833')
        for y in range(int(self.offset[1]%step),h,int(step)):self.create_line(0,y,w,y,fill='#202833')
        for k,(x,y) in self.positions.items():
            if k in self.nodes:self.boxes[k]=(*self.xy(x,y),*self.xy(x+self.W,y+self.node_height(k)))
        for e in self.edges:
            if e.source not in self.boxes or e.target not in self.boxes:continue
            x0,y0,x1,y1=self.boxes[e.source];a,b,c,d=self.boxes[e.target];y=y0+(98 if e.label=='False' else 78 if e.label=='True' else 62)*s;ty=b+62*s;dx=max(28*s,abs(a-x1)*.45);color={'True':'#83c5a1','False':'#e6ae79'}.get(e.label,'#87a9c5');visited=(e.source,e.label) in getattr(self,'debug_edges',());self.create_line(x1,y,x1+dx,y,a-dx,ty,a,ty,smooth=True,splinesteps=20,width=max(1,(4 if visited else 2)*s),fill='#93e0b2' if visited else color);self.ports.append((x1,y,e))
        from ftt.gameplay.gameplay_dataflow import COLORS
        locations={};counts={}
        for p in self.data_sockets:
            if p.node not in self.boxes:continue
            x,y,r,b=self.boxes[p.node];j=counts.get((p.node,p.output),0);counts[p.node,p.output]=j+1
            locations[p]=(r if p.output else x,y+self.port_y(p,j)*s)
        for src,dst in self.data_links:
            if src not in locations or dst not in locations:continue
            x,y=locations[src];a,b=locations[dst];dx=max(30*s,abs(a-x)*.45)
            self.create_line(x,y,x+dx,y,a-dx,b,a,b,smooth=True,splinesteps=20,width=max(1,2*s),fill=COLORS[src.kind],dash=(4,3))
        palette={'trigger' :'#315c72','condition':'#665330','action':'#355d4b','source':'#514861','join':'#424b5c'}
        ref_index=None
        for k,box in self.boxes.items():
            x,y,r,b=box;title,detail,kind=self.nodes[k];sel=k==self.selection;col=palette[kind];self.create_rectangle(x,y,r,b,fill='#242c36',outline=ACC if sel else '#e5c18a' if k in getattr(self,'debug_warnings',()) else '#93e0b2' if k in getattr(self,'debug_visited',()) else '#4b5765',width=2 if sel or k in getattr(self,'debug_visited',()) else 1);self.create_rectangle(x,y,r,y+29*s,fill=col,outline='');self.create_text(x+10*s,y+14*s,text=title if len(title)<=27 else title[:25]+'…',anchor='w',font=('Segoe UI',-max(7,int(14*s)),'bold'),fill=FG,width=max(10,int((self.W-20)*s)));self.create_text(x+10*s,y+38*s,text=('Parameters' if k in self.fields and self.fields[k] else detail if len(detail)<=82 else detail[:79]+'…'),anchor='nw',font=('Segoe UI',-max(7,int(13*s))),fill=MUTED,width=max(10,int((self.W-20)*s)))
            for j,(field,value) in enumerate(self.fields.get(k,())):
                fy=y+(self.FIELD_Y+j*self.FIELD_STEP)*s;left=x+9*s;right=r-9*s
                label={'Value / expression':'Value','Integers (comma-separated)':'Integers','Native query':'Query','Native action':'Action'}.get(field,field)
                split=x+100*s
                self.create_text(left,fy+11*s,text=label,anchor='w',fill=MUTED,font=('Segoe UI',-max(7,int(12*s))))
                linked=next((p for src,p in self.data_links if p.node==k and p.field==field),None)
                self.create_rectangle(split,fy,right,fy+23*s,fill='#151b23',outline=COLORS[linked.kind] if linked else '#586b7c')
                # Avoid overflowing the card at any zoom level.
                shown=value
                if field=='Target':
                    from ftt.gameplay.script_references import display,index
                    try:
                        if ref_index is None:ref_index=index(self.editor.s.world)
                        shown=display(self.editor.s.world,self.editor.s.app.game_master,value,ref_index)
                    except (ValueError,OSError):shown='Invalid target'
                txt=shown if len(shown)<=17 else shown[:15]+'…'
                self.create_text(split+5*s,fy+11*s,text=txt,anchor='w',fill=COLORS[linked.kind] if linked else FG,font=('Segoe UI',-max(7,int(12*s))))
                self.field_boxes.append((split,fy,right,fy+23*s,k,field,value))
            if k in getattr(self,'debug_warnings',()):self.create_text(r-8*s,b-8*s,text='!',anchor='se',fill='#e5c18a',font=('Segoe UI',-max(8,int(15*s)),'bold'))
            if k!='start':self.create_oval(x-5*s,y+57*s,x+5*s,y+67*s,fill='#a6b7ca',outline='#11161d')
        for p,(x,y) in locations.items():
            color=COLORS[p.kind];rr=max(4,6*s);self.create_oval(x-rr,y-rr,x+rr,y+rr,fill=color,outline='#11161d');self.data_ports.append((x,y,p))
            label=(p.value if p.output else p.label+': '+p.value)
            if len(label)>26:label=label[:24]+'…'
            self.create_text(x+(-10 if p.output else 10)*s,y,text=label,anchor='e' if p.output else 'w',fill=color,font=('Segoe UI',-max(7,int(11*s))))
        for x,y,e in self.ports:
            color={'True':'#83c5a1','False':'#e6ae79'}.get(e.label,'#87a9c5');rr=max(4,6*s);self.create_oval(x-rr,y-rr,x+rr,y+rr,fill=color if e.slot is not None else '#242c36',outline=color if e.slot is None else '#11161d');
            if e.label:self.create_text(x-9*s,y,text=e.label,anchor='e',fill=color,font=('Segoe UI',-max(7,int(11*s)),'bold'))
        self.position_inline()
    def field_hit(self,x,y):
        for a,b,c,d,k,field,value in reversed(self.field_boxes):
            if a<=x<=c and b<=y<=d:return k,field,value
        return None
    def begin_inline(self,k,field,value):
        if self.inline and not self.commit_inline():return
        from ftt.gameplay.visual_gameplay import field_choices
        self.select(k)
        if field=='Target':self.editor.edit();return
        choices,readonly=field_choices(field,self.editor.s.text_value(self.editor.s.decl),self.editor.s.baseline)
        frame=ttk.Frame(self,padding=3,relief='solid');var=tk.StringVar(frame,value=value)
        entry=ttk.Combobox(frame,textvariable=var,values=choices,state='readonly' if readonly else 'normal') if choices else ttk.Entry(frame,textvariable=var)
        entry.pack(side='left',fill='x',expand=True)
        ttk.Button(frame,text='Apply',style='Compact.TButton',width=6,command=self.commit_inline).pack(side='left');ttk.Button(frame,text='Cancel',style='Compact.TButton',width=7,command=self.cancel_inline).pack(side='left')
        self.inline=(frame,var,k,field,value,self.editor.s.draft(),entry)
        entry.bind('<Return>',lambda e:self.commit_inline_event());entry.bind('<Escape>',lambda e:self.cancel_inline_event())
        self.position_inline();entry.focus_set()
        if not readonly:entry.selection_range(0,'end')
        self.editor.s.status.set(f'Editing {field}. Enter / Apply commits; Escape / Cancel discards.')
    def position_inline(self):
        if not self.inline:return
        frame,var,k,field,value,snapshot,entry=self.inline
        match=next((b for b in self.field_boxes if b[4:6]==(k,field)),None)
        if match is None:frame.place_forget();return
        a,b,c,d=match[:4];w=min(max(310,int(c-a)),max(100,self.winfo_width()-4));x=max(0,min(int(a),self.winfo_width()-w));y=max(0,min(int(b),self.winfo_height()-32));frame.place(x=x,y=y,width=w);frame.lift()
    def pending_inline(self):
        return bool(self.inline and self.inline[1].get()!=self.inline[4])
    def cancel_inline(self):
        if self.inline:
            frame=self.inline[0];self.inline=None;frame.destroy()
    def cancel_inline_event(self):
        self.cancel_inline();self.focus_set();self.editor.s.status.set('Parameter edit cancelled.');return 'break'
    def commit_inline_event(self):
        self.commit_inline();return 'break'
    def commit_inline(self):
        if not self.inline:return True
        frame,var,k,field,value,snapshot,entry=self.inline
        new=var.get()
        if new==value:self.cancel_inline();return True
        # Detach the overlay before the draft refresh, restore it if validation fails.
        saved=self.inline;self.inline=None
        try:self.editor.graph_edit_field(k,field,new,snapshot)
        except (ValueError,KeyError,TypeError,UnicodeError) as e:
            self.inline=saved;self.editor.s.status.set('Cannot apply parameter: '+str(e));entry.focus_set();return False
        frame.destroy();self.focus_set();self.editor.s.status.set(f'Updated {field}. Save to project to retain the change.');return True
    def remove_selected(self):
        if self.commit_inline():self.editor.remove()
    def hit(self,x,y):
        for k,(a,b,c,d) in reversed(list(self.boxes.items())):
            if a-7<=x<=c+7 and b<=y<=d:return k
        return None
    def output(self,x,y):
        for a,b,e in reversed(self.ports):
            if math.hypot(a-x,b-y)<=max(9,9*self.scale_factor):return e
        return None
    def data_hit(self,x,y):
        for a,b,p in reversed(self.data_ports):
            if math.hypot(a-x,b-y)<=max(8,8*self.scale_factor):return p
        return None
    def select(self,k):
        self.selection=k;self.editor.graph_select(k);self.draw()
    def press(self,e):
        if self.inline:
            self.commit_inline();return
        field=self.field_hit(e.x,e.y)
        if field:self.drag=None;self.begin_inline(*field);return
        self.focus_set();data=self.data_hit(e.x,e.y)
        if data:
            if data.output:self.drag=('data',data,e.x,e.y)
            else:self.select(data.node);self.editor.s.status.set('Drag a matching result socket here, or double-click the node to edit the input.')
            return
        port=self.output(e.x,e.y)
        if port:
            self.drag=('wire',port,e.x,e.y);return
        k=self.hit(e.x,e.y)
        if k is not None:
            self.select(k);x,y=self.positions[k];self.drag=('node',k,e.x,e.y,x,y)
        else:self.select(None);self.pan_start(e)
    def motion(self,e):
        if not self.drag:return
        if self.drag[0] in ('wire','data'):
            self.draw();_,port,x,y=self.drag;self.create_line(x,y,e.x,e.y,fill=ACC,width=2,dash=(4,3))
        elif self.drag[0]=='node':
            self.auto_fit=False
            _,k,x,y,a,b=self.drag;self.positions[k]=(a+(e.x-x)/self.scale_factor,b+(e.y-y)/self.scale_factor);self.draw()
        else:self.pan_move(e)
    def release(self,e):
        drag=self.drag;self.drag=None;self.draw()
        if drag and drag[0]=='node':
            _,k,x,y,_,_=drag
            if math.hypot(e.x-x,e.y-y)>3:
                self.layout_dirty=True;self.editor.s.status.set('Graph layout changed. Save to project to retain it.')
            return
        if drag and drag[0]=='data':
            _,source,x,y=drag;target=self.data_hit(e.x,e.y)
            if target and not target.output:self.editor.graph_bind(source,target)
            else:self.editor.s.status.set('Drop the result onto a matching typed input socket.')
            return
        if not drag or drag[0]!='wire':return
        _,port,x,y=drag
        if port.slot is None:self.editor.s.status.set('This connection is managed by the source structure. Edit in Scripts if needed.');return
        k=self.hit(e.x,e.y)
        if isinstance(k,int) and math.hypot(e.x-x,e.y-y)>8:
            self.editor.graph_move(k,port);return
        if k is None or math.hypot(e.x-x,e.y-y)<=8:self.editor.graph_add(port)
    def double(self,e):
        field=self.field_hit(e.x,e.y)
        if field:
            if not self.inline:self.begin_inline(*field)
            return 'break'
        if self.inline or self.output(e.x,e.y) or self.data_hit(e.x,e.y):return 'break'
        k=self.hit(e.x,e.y)
        if isinstance(k,int):self.select(k);self.editor.edit()
        elif k is None:self.editor.add()
        return 'break'
    def menu(self,e):
        if not self.commit_inline():return
        data=self.data_hit(e.x,e.y);k=data.node if data else self.hit(e.x,e.y);port=self.output(e.x,e.y);self.select(k);m=tk.Menu(self,tearoff=False)
        if data:m.add_command(label=f'Edit {data.kind.lower()} parameter…',command=self.editor.edit)
        if port and port.slot is not None:m.add_command(label='Add node on connection…',command=lambda:self.editor.graph_add(port))
        m.add_command(label='Add node…',command=self.editor.add)
        if isinstance(k,int):m.add_command(label='Edit selected node…',command=self.editor.edit);m.add_command(label='Remove selected node…',command=self.editor.remove)
        m.add_separator();m.add_command(label='Auto arrange',command=self.auto_layout);m.add_command(label='Fit graph',command=self.fit);m.tk_popup(e.x_root,e.y_root)
    def end_pan(self):
        self.drag=None;self.draw()
    def pan_start(self,e):self.auto_fit=False;self.drag=('pan',e.x,e.y,*self.offset)
    def pan_move(self,e):
        if self.drag and self.drag[0]=='pan':_,x,y,a,b=self.drag;self.offset=[a+e.x-x,b+e.y-y];self.draw()
    def wheel(self,e):
        self.auto_fit=False
        x,y=self.world(e.x,e.y);up=getattr(e,'num',0)==4 or getattr(e,'delta',0)>0;self.scale_factor=max(.02,min(2.,self.scale_factor*(1.13 if up else 1/1.13)));self.offset=[e.x-x*self.scale_factor,e.y-y*self.scale_factor];self.draw();return 'break'
    def cancel(self):self.drag=None;self.cancel_inline();self.draw()
