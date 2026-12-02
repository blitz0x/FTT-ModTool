"""Visual, non-mutating diagnostics for the currently open graph draft."""
import tkinter as tk
from tkinter import ttk
from copy import deepcopy
from design_ui import BG,PANEL,FG,MUTED,ACC,WARNING,SUCCESS,FONT
from window_policy import EditorWindow
from ftt.gameplay.gameplay_debugger import analyze,Walkthrough
from ftt.gameplay.visual_gameplay import identify,token


def open_debugger(editor):
    if not editor.graph.commit_inline():return
    s=editor.s
    existing=getattr(editor,'debugger',None)
    if existing is not None and existing.winfo_exists():existing.lift();return existing
    editor.debugger=Debugger(editor);return editor.debugger

class Debugger(EditorWindow):
    def __init__(self,editor):
        s=editor.s;super().__init__(s);self.editor=editor;self.s=s;self.previous_grab=self.grab_current();self.title('Gameplay debugger • Draft preview');self.geometry('1180x760');self.minsize(840,690)
        self.decl=s.text_value(s.decl);self.body=s.text_value(s.body);self.attached=getattr(editor,'attachment_mode',False)
        self.rows,self.indices,self.edges,self.trigger,self.issues=analyze(self.decl,self.body,self.attached)
        self.walk=Walkthrough(self.rows,self.edges);self.valid=False
        if self.attached:
            try:
                from ftt.narrative.quest_actions import parse_source,compile_topic
                from ftt.gameplay.script_references import validate_interactions
                base=deepcopy(s.baseline);base.setdefault('script_items',{}).update(s.registered)
                actions=parse_source(self.body,base,attached=True);compile_topic({'actions':actions},base,attached=True);validate_interactions(s.world,actions,s.app.game_master);self.valid=True;result='Native event compiler passed.'
            except (ValueError,KeyError,TypeError,UnicodeError) as exc:result=str(exc)
        else:
            self.valid=s.check() is not None;result=s.status.get()
        if not self.edges:self.valid=False
        self.protocol('WM_DELETE_WINDOW',self.close)
        f=ttk.Frame(self,padding=14);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Gameplay debugger',style='Title.TLabel').pack(anchor='w');ttk.Label(f,text='Inspect the current unsaved draft. No game state or project records are changed.',style='Hint.TLabel').pack(anchor='w',pady=(2,8))
        summary=ttk.Frame(f);summary.pack(fill='x',pady=(0,8))
        for label,value,color in [('SOURCE CHECK' if 'runtime compilation required' in result else 'COMPILER','Passed' if self.valid else 'Needs attention',SUCCESS if self.valid else '#e69b99'),('TRIGGER',self.trigger,ACC),('FINDINGS',str(len(self.issues)),WARNING if self.issues else SUCCESS)]:
            card=tk.Frame(summary,bg=PANEL,highlightbackground='#424c59',highlightthickness=1);card.pack(side='left',fill='both',expand=True,padx=(0,5));tk.Frame(card,bg=color,height=3).pack(fill='x');tk.Label(card,text=label,bg=PANEL,fg=MUTED,font=(FONT,9,'bold')).pack(anchor='w',padx=9,pady=(6,0));tk.Label(card,text=value,bg=PANEL,fg=color,font=(FONT,11,'bold'),wraplength=265,justify='left').pack(anchor='w',padx=9,pady=(1,8))
        self.compiler=ttk.Label(f,text=result,foreground=SUCCESS if self.valid else '#e69b99',wraplength=850);self.compiler.pack(anchor='w',fill='x',pady=(0,8));f.bind('<Configure>',lambda e:self.compiler.configure(wraplength=max(300,e.width-30)))
        footer=ttk.Frame(f);footer.pack(side='bottom',fill='x',pady=(9,0));ttk.Button(footer,text='Close',command=self.close).pack(side='right');self.locate_button=ttk.Button(footer,text='Locate selected node in graph',command=self.locate);self.locate_button.pack(side='left')
        tabs=ttk.Notebook(f);tabs.pack(fill='both',expand=True);walk=ttk.Frame(tabs,padding=8);find=ttk.Frame(tabs,padding=8);tabs.add(walk,text='Execution walkthrough');tabs.add(find,text=f'Validation findings ({len(self.issues)})');self.tabs=tabs;self.walk_tab=walk
        ttk.Label(walk,text='One eligible invocation: assume the trigger fires. Choose True or False when a condition is reached. Actions are traced, not executed.',wraplength=690,style='Hint.TLabel').pack(anchor='w',fill='x',pady=(0,8))
        panel=tk.Frame(walk,bg=PANEL,highlightbackground=ACC,highlightthickness=1);panel.pack(fill='x',pady=(0,7));self.current=tk.StringVar(self);self.detail=tk.StringVar(self);tk.Label(panel,textvariable=self.current,bg=PANEL,fg=ACC,font=(FONT,13,'bold'),anchor='w').pack(fill='x',padx=12,pady=(8,2));self.detail_label=tk.Label(panel,textvariable=self.detail,bg=PANEL,fg=FG,font=(FONT,10),anchor='w',justify='left',wraplength=690);self.detail_label.pack(fill='x',padx=12,pady=(0,9));panel.bind('<Configure>',lambda e:self.detail_label.configure(wraplength=max(200,e.width-25)))
        controls=ttk.Frame(walk);controls.pack(fill='x',pady=(0,7));self.step_button=ttk.Button(controls,text='Step',command=lambda:self.advance());self.step_button.pack(side='left');self.run_button=ttk.Button(controls,text='Run to decision',command=lambda:self.advance(run=True));self.run_button.pack(side='left',padx=4);self.true_button=ttk.Button(controls,text='True branch',command=lambda:self.advance('True'));self.true_button.pack(side='left',padx=4);self.false_button=ttk.Button(controls,text='False branch',command=lambda:self.advance('False'));self.false_button.pack(side='left');ttk.Button(controls,text='Restart',command=self.restart).pack(side='right')
        pane=ttk.Panedwindow(walk,orient='horizontal');pane.pack(fill='both',expand=True)
        graph_frame=ttk.Frame(pane);pane.add(graph_frame,weight=3);trace_frame=ttk.Frame(pane,padding=(7,0,0,0));pane.add(trace_frame,weight=2)
        graph_tools=ttk.Frame(graph_frame);graph_tools.pack(fill='x',pady=(0,4));ttk.Label(graph_tools,text='Graph',style='Section.TLabel').pack(side='left');ttk.Button(graph_tools,text='Fit',style='Compact.TButton',command=self.fit_preview).pack(side='right');self.follow=tk.BooleanVar(self,value=True);ttk.Checkbutton(graph_tools,text='Follow',variable=self.follow,command=lambda:self.focus_current() if self.follow.get() else None).pack(side='right',padx=3)
        from ftt.gameplay.gameplay_graph import GraphCanvas
        self.preview_graph=GraphCanvas(graph_frame,editor);self.preview_graph.pack(fill='both',expand=True)
        for binding in ('<Button-1>','<B1-Motion>','<ButtonRelease-1>','<Double-1>','<Button-3>','<Delete>','<Escape>'):self.preview_graph.unbind(binding)
        self.preview_graph.rebuild(self.rows,editor.protection(),'start',('debug-preview',id(self)))
        ttk.Label(trace_frame,text='Execution trace',style='Section.TLabel').pack(anchor='w',pady=(0,5))
        self.trace=self.table(trace_frame,('step','node','state'),('Step','Graph node','Status'),(46,180,105));self.trace.tag_configure('current',foreground=ACC);self.trace.tag_configure('true',foreground=SUCCESS);self.trace.tag_configure('false',foreground='#e5a39a');self.trace.tag_configure('done',foreground=MUTED)
        self.findings=self.table(find,('severity','node','issue'),('Severity','Node','Finding'),(95,115,390));self.findings.tag_configure('warning',foreground=WARNING);self.findings.tag_configure('error',foreground='#e69b99');self.findings.tag_configure('info',foreground=ACC)
        self.finding_detail=tk.StringVar(self,value='Select a finding for details.' if self.issues else 'No findings from these static checks. This does not establish in-game correctness.');ttk.Label(find,textvariable=self.finding_detail,wraplength=680,justify='left').pack(anchor='w',fill='x',pady=10)
        for i,issue in enumerate(self.issues):self.findings.insert('','end',iid=str(i),values=(issue.severity.title(),self.node_label(issue.node),issue.title),tags=(issue.severity,))
        self.findings.bind('<<TreeviewSelect>>',self.finding_selected);self.findings.bind('<Double-1>',lambda e:self.locate());self.trace.bind('<Double-1>',lambda e:self.locate());self.refresh();self.grab_set()
    def table(self,parent,cols,labels,widths):
        f=ttk.Frame(parent);f.pack(fill='both',expand=True);t=ttk.Treeview(f,columns=cols,show='headings',selectmode='browse');t.pack(side='left',fill='both',expand=True);sb=ttk.Scrollbar(f,command=t.yview);sb.pack(side='right',fill='y');t.configure(yscrollcommand=sb.set)
        for col,label,width in zip(cols,labels,widths):t.heading(col,text=label);t.column(col,width=width,minwidth=45,stretch=col==cols[1] or col==cols[-1])
        return t
    def node_label(self,k):return 'Trigger' if k=='start' else 'End of pass' if k=='end' else f'Line {k+1}'
    def title_for(self,k):
        if not isinstance(k,int):return self.node_label(k)
        form,_=identify(self.rows[k].split(';',1)[0]);return form or {'elseif':'Otherwise if','else':'Otherwise','endif':'Join branches','':'Comment'}.get(token(self.rows[k]),'Source node')
    def refresh(self):
        k=self.walk.current;decision=len(self.walk.choices)>1;active=self.valid and k!='end'
        self.current.set(self.node_label(k)+'  •  '+self.title_for(k) if isinstance(k,int) else self.title_for(k));self.detail.set(self.rows[k].strip()+'\nChoose a branch; no condition is evaluated.' if decision else self.rows[k].strip() if isinstance(k,int) else 'Assume an eligible trigger invocation.' if k=='start' else 'Walkthrough complete. No actual game actions were executed.')
        for button,on in [(self.step_button,active and not decision),(self.run_button,active and not decision),(self.true_button,active and decision),(self.false_button,active and decision)]:button.state(['!disabled'] if on else ['disabled'])
        self.trace.delete(*self.trace.get_children());self.trace_nodes={}
        for i,(node,branch) in enumerate(self.walk.trace):
            iid=str(i);self.trace_nodes[iid]=node;self.trace.insert('','end',iid=iid,values=(i+1,self.node_label(node)+' • '+self.title_for(node) if isinstance(node,int) else self.node_label(node),branch+' selected' if branch else 'Visited'),tags=(branch.lower() if branch else 'done',))
        self.preview_graph.selection=k;self.preview_graph.debug_visited=set(n for n,_ in self.walk.trace);self.preview_graph.debug_edges=set(self.walk.trace);self.preview_graph.draw()
        self.trace_nodes['current']=k;self.trace.insert('','end',iid='current',values=(len(self.walk.trace)+1,self.node_label(k)+' • '+self.title_for(k) if isinstance(k,int) else self.node_label(k),'Finished' if k=='end' else 'Awaiting choice' if decision else 'Next'),tags=('current',));self.trace.see('current');self.trace.selection_set('current')
    def fit_preview(self):
        self.follow.set(False);self.preview_graph.fit()
    def focus_current(self):
        g=self.preview_graph;k=self.walk.current
        if k in g.positions:
            x,y=g.positions[k];g.auto_fit=False;g.scale_factor=max(.5,min(1.0,(g.winfo_height()-20)/g.node_height(k),(g.winfo_width()-25)/g.W));g.offset=[g.winfo_width()/2-(x+g.W/2)*g.scale_factor,g.winfo_height()/2-(y+g.node_height(k)/2)*g.scale_factor];g.draw()
    def advance(self,choice=None,run=False):
        if not self.valid:return
        if run:self.walk.run()
        else:self.walk.step(choice)
        self.refresh()
        if self.follow.get():self.focus_current()
    def restart(self):
        self.walk.reset();self.refresh()
        if self.follow.get():self.focus_current()
    def finding_selected(self,event=None):
        sel=self.findings.selection()
        if sel:self.finding_detail.set(self.issues[int(sel[0])].detail)
    def locate(self):
        if self.tabs.select()==str(self.walk_tab):
            sel=self.trace.selection();node=self.trace_nodes.get(sel[0],self.walk.current) if sel else self.walk.current
        else:
            sel=self.findings.selection()
            if not sel:return
            node=self.issues[int(sel[0])].node
        editor=self.editor;self.close()
        if self.s.text_value(self.s.body)!=self.body or self.s.text_value(self.s.decl)!=self.decl:return
        if getattr(editor,'list_mode',False):editor.toggle_view()
        editor.graph.select(node)
        if node in editor.graph.positions:
            g=editor.graph;x,y=g.positions[node];g.auto_fit=False;g.offset=[g.winfo_width()/2-(x+g.W/2)*g.scale_factor,g.winfo_height()/2-(y+g.node_height(node)/2)*g.scale_factor];g.draw()
    def close(self):
        previous=self.previous_grab;self.destroy()
        if previous is not None and previous.winfo_exists():previous.grab_set()
