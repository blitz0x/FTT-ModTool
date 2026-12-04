"""Visual, searchable template gallery. Configuration remains an unsaved draft."""
import tkinter as tk
from tkinter import ttk
from design_ui import BG,PANEL,FG,MUTED,ACC,BORDER,SELECT,FONT
from window_policy import EditorWindow
from dark_dialogs import messagebox
from ftt.gameplay.gameplay_examples import EXAMPLES,build
from ftt.gameplay.target_guidance import guidance
from ftt.gameplay.gameplay_template_options import options,configure,trigger_label,uses_source,preview_model

COLORS={'trigger':'#79b7d6','condition':'#e5c18a','action':'#93c7a5','join':'#a4b2c0','end':'#a4b2c0'}
CATEGORY={'Player progression':'#79b7d6','Inventory':'#93c7a5','Timing':'#c3a4eb','Combat':'#e5a39a','Conditions':'#e5c18a','Survival':'#93c7a5','Scripted travel':'#82c9c9','Data connections':'#b5aedc','Native functions':'#b5aedc'}

class ScrollArea(ttk.Frame):
    def __init__(self,parent):
        super().__init__(parent);self.canvas=tk.Canvas(self,background=BG,highlightthickness=0);self.canvas.pack(side='left',fill='both',expand=True)
        sb=ttk.Scrollbar(self,orient='vertical',command=self.canvas.yview);sb.pack(side='right',fill='y');self.canvas.configure(yscrollcommand=sb.set)
        self.inner=ttk.Frame(self.canvas);self.item=self.canvas.create_window(0,0,window=self.inner,anchor='nw')
        self.inner.bind('<Configure>',lambda e:self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>',lambda e:self.canvas.itemconfigure(self.item,width=e.width))
        self.bind_wheel(self.canvas)
    def bind_wheel(self,widget):
        for event in ('<MouseWheel>','<Button-4>','<Button-5>'):
            widget.bind(event,self.wheel,add='+')
    def wheel(self,event):
        self.canvas.yview_scroll(-1 if getattr(event,'num',0)==4 or event.delta>0 else 1,'units');return 'break'

class FlowPreview(ttk.Frame):
    def __init__(self,parent):
        super().__init__(parent);self.canvas=tk.Canvas(self,bg='#11161d',highlightthickness=0,height=210);self.canvas.grid(row=0,column=0,sticky='nsew');self.rowconfigure(0,weight=1);self.columnconfigure(0,weight=1)
        sb=ttk.Scrollbar(self,orient='vertical',command=self.canvas.yview);sb.grid(row=0,column=1,sticky='ns');hs=ttk.Scrollbar(self,orient='horizontal',command=self.canvas.xview);hs.grid(row=1,column=0,sticky='ew');self.canvas.configure(yscrollcommand=sb.set,xscrollcommand=hs.set)
        self.example=None;self.canvas.bind('<Configure>',lambda e:self.draw());self.canvas.bind('<MouseWheel>',lambda e:self.canvas.yview_scroll(-1 if e.delta>0 else 1,'units'));self.canvas.bind('<Button-4>',lambda e:self.canvas.yview_scroll(-1,'units'));self.canvas.bind('<Button-5>',lambda e:self.canvas.yview_scroll(1,'units'))
    def show(self,e):
        self.example=e;self.draw();self.canvas.yview_moveto(0);self.canvas.xview_moveto(0)
    def draw(self):
        c=self.canvas;c.delete('all')
        if not self.example:return
        nodes,edges=preview_model(self.example);depth={'start':0}
        # The supported structured graph is acyclic, including its join nodes.
        for _ in nodes:
            for edge in edges:
                if edge.source in depth:depth[edge.target]=max(depth.get(edge.target,0),depth[edge.source]+1)
        levels={}
        for key in nodes:levels.setdefault(depth.get(key,0),[]).append(key)
        nw,nh,gap=190,67,20;w=max(c.winfo_width(),max(map(len,levels.values()))*(nw+gap)+gap);h=(max(levels)+1)*(nh+29)+12
        for x in range(0,w,24):
            for y in range(0,h,24):c.create_oval(x,y,x+1,y+1,fill='#2a3541',outline='')
        boxes={}
        for level,keys in levels.items():
            start=(w-(len(keys)*nw+(len(keys)-1)*gap))/2
            for j,key in enumerate(keys):
                x=start+j*(nw+gap);y=12+level*(nh+29);boxes[key]=(x,y,x+nw,y+nh)
        for edge in edges:
            a,b=boxes[edge.source],boxes[edge.target];x=(a[0]+a[2])/2;xx=(b[0]+b[2])/2;mid=a[3]+14
            # Long branches route outside the intervening node column.
            if b[1]-a[3]>35 and abs(x-xx)<2:
                rail=min(w-9,a[2]+12);points=(x,a[3],x,mid,rail,mid,rail,b[1]-12,xx,b[1]-12,xx,b[1])
            else:points=(x,a[3],x,mid,xx,mid,xx,b[1])
            color={'True':'#93c7a5','False':'#e5a39a'}.get(edge.label,'#748394');c.create_line(*points,fill=color,width=2,arrow='last')
            if edge.label:c.create_text((x+xx)/2+5,mid-3,text=edge.label,fill=color,anchor='s',font=(FONT,8))
        for key,(kind,title,detail) in nodes.items():
            x,y,r,b=boxes[key];color=COLORS[kind];c.create_rectangle(x,y,r,b,fill=PANEL,outline=color,width=1);c.create_rectangle(x,y,r,y+4,fill=color,outline='');c.create_text(x+9,y+11,text=title,fill=color,anchor='nw',width=nw-18,font=(FONT,9,'bold'));c.create_text(x+9,y+35,text=detail,fill=FG,anchor='nw',width=nw-18,font=(FONT,8))
        c.configure(scrollregion=(0,0,w,h))

class TemplateLibrary(EditorWindow):
    def __init__(self,studio):
        super().__init__(studio);self.studio=studio;self.title('Gameplay template library');self.geometry('1160x760');self.minsize(870,620)
        self.selected=None;self.fields={};self.cards={};self.columns=0;self.configured=None
        f=ttk.Frame(self,padding=14);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Gameplay template library',style='Title.TLabel').pack(anchor='w');ttk.Label(f,text='Choose a mechanic, customize its settings, and load an editable node graph. The graph stays a draft until you save it to the project.',style='Hint.TLabel',wraplength=830).pack(anchor='w',pady=(2,10))
        bar=ttk.Frame(f);bar.pack(fill='x',pady=(0,9));self.search=tk.StringVar(self);self.category=tk.StringVar(self,value='All categories');ttk.Label(bar,text='Search').pack(side='left');ttk.Entry(bar,textvariable=self.search).pack(side='left',fill='x',expand=True,padx=7);cb=ttk.Combobox(bar,textvariable=self.category,values=('All categories',*sorted({e.category for e in EXAMPLES})),state='readonly',width=24);cb.pack(side='left');self.count=tk.StringVar(self);ttk.Label(bar,textvariable=self.count,style='Hint.TLabel').pack(side='right',padx=8)
        foot=ttk.Frame(f);foot.pack(side='bottom',fill='x',pady=(9,0));self.error=tk.StringVar(self);ttk.Label(foot,textvariable=self.error,foreground='#e5a39a',wraplength=510).pack(side='left',fill='x',expand=True);ttk.Button(foot,text='Cancel',command=self.destroy).pack(side='right');self.load_button=ttk.Button(foot,text='Load editable graph',style='Accent.TButton',command=self.load);self.load_button.pack(side='right',padx=6)
        pane=ttk.Panedwindow(f,orient='horizontal');pane.pack(fill='both',expand=True);self.gallery=ScrollArea(pane);pane.add(self.gallery,weight=1);right=ttk.Frame(pane,padding=(12,0,0,0));pane.add(right,weight=2)
        self.title_var=tk.StringVar(self);self.desc=tk.StringVar(self);self.meta=tk.StringVar(self);self.test=tk.StringVar(self)
        ttk.Label(right,textvariable=self.title_var,style='Title.TLabel').pack(anchor='w');ttk.Label(right,textvariable=self.meta,foreground=ACC).pack(anchor='w',pady=(2,4));self.desc_label=ttk.Label(right,textvariable=self.desc,wraplength=440);self.desc_label.pack(fill='x',anchor='w',pady=(0,7))
        self.settings=ttk.LabelFrame(right,text='Customize mechanic',padding=7);self.settings.pack(fill='x',pady=(0,6));self.settings.columnconfigure(1,weight=1);self.settings.columnconfigure(3,weight=1)
        tabs=ttk.Notebook(right);tabs.pack(fill='both',expand=True);self.preview=FlowPreview(tabs);tabs.add(self.preview,text='Behavior flow');source=ttk.Frame(tabs);tabs.add(source,text='Generated source');self.code=tk.Text(source,bg=PANEL,fg=FG,font=('TkFixedFont',10),wrap='none',state='disabled',height=6);self.code.pack(side='left',fill='both',expand=True);sb=ttk.Scrollbar(source,command=self.code.yview);sb.pack(side='right',fill='y');self.code.configure(yscrollcommand=sb.set);testtab=ttk.Frame(tabs,padding=12);tabs.add(testtab,text='Test notes');self.test_label=ttk.Label(testtab,textvariable=self.test,wraplength=440);self.test_label.pack(anchor='nw',fill='x');ttk.Label(testtab,text='Use a disposable save. Templates are compiler-validated, not runtime-certified.',style='Hint.TLabel',wraplength=400).pack(anchor='nw',pady=10)
        right.bind('<Configure>',lambda e:(self.desc_label.configure(wraplength=max(180,e.width-24)),self.test_label.configure(wraplength=max(180,e.width-35))))
        self.gallery.canvas.bind('<Configure>',self.resize_gallery,add='+');self.search.trace_add('write',lambda *_:self.refresh_gallery());cb.bind('<<ComboboxSelected>>',lambda e:self.refresh_gallery());self.refresh_gallery();self.grab_set()
    def resize_gallery(self,event):
        cols=2 if event.width>=440 else 1
        if cols!=self.columns:self.refresh_gallery()
    def refresh_gallery(self):
        query=self.search.get().casefold().strip();cat=self.category.get();matches=[e for e in EXAMPLES if (cat=='All categories' or e.category==cat) and query in (e.name+' '+e.category+' '+e.description).casefold()];self.count.set(f'{len(matches)} templates')
        for child in self.gallery.inner.winfo_children():child.destroy()
        self.cards={};self.columns=2 if self.gallery.canvas.winfo_width()>=440 else 1
        for j in range(2):self.gallery.inner.columnconfigure(j,weight=1 if j<self.columns else 0,uniform='cards' if j<self.columns else '')
        for i,e in enumerate(matches):
            card=tk.Frame(self.gallery.inner,bg=PANEL,highlightthickness=1,highlightbackground=BORDER,cursor='hand2',takefocus=True);card.grid(row=i//self.columns,column=i%self.columns,sticky='nsew',padx=3,pady=4);color=CATEGORY.get(e.category,'#b5aedc');strip=tk.Frame(card,bg=color,height=3);strip.pack(fill='x');lab=tk.Label(card,text=e.category.upper(),fg=color,bg=PANEL,font=(FONT,8,'bold'),anchor='w');lab.pack(fill='x',padx=9,pady=(7,1));name=tk.Label(card,text=e.name,fg=FG,bg=PANEL,font=(FONT,10,'bold'),anchor='w',justify='left',wraplength=185);name.pack(fill='x',padx=9);mode=tk.Label(card,text=('Repeats' if e.recurring or e.mode=='timer' else 'Runs once')+('  ·  Experimental' if uses_source(e) or not e.start else ''),fg=MUTED,bg=PANEL,font=(FONT,8),anchor='w');mode.pack(fill='x',padx=9,pady=(4,8));self.cards[e.key]=card;card.bind('<Return>',lambda ev,v=e:self.select(v));card.bind('<space>',lambda ev,v=e:self.select(v));card.bind('<FocusIn>',lambda ev,c=card:c.configure(highlightcolor=ACC))
            for widget in (card,strip,lab,name,mode):widget.bind('<Button-1>',lambda ev,v=e:self.select(v));self.gallery.bind_wheel(widget)
        if not matches:
            ttk.Label(self.gallery.inner,text='No matching templates.',style='Hint.TLabel').grid(row=0,column=0,padx=10,pady=12);self.load_button.state(['disabled']);self.configured=None;self.preview.show(None);self.error.set('No matching templates.');self.code.configure(state='normal');self.code.delete('1.0','end');self.code.configure(state='disabled')
        elif self.selected not in matches:self.select(matches[0])
        else:self.mark();self.update_preview()
        self.gallery.canvas.yview_moveto(0)
    def mark(self):
        for key,card in self.cards.items():card.configure(highlightbackground=ACC if self.selected and key==self.selected.key else BORDER,highlightthickness=2 if self.selected and key==self.selected.key else 1)
    def select(self,e):
        if self.selected==e:self.mark();return
        self.selected=e;self.mark();self.title_var.set(e.name);self.desc.set(e.description);self.meta.set(e.category+'  •  '+('Repeats' if e.recurring or e.mode=='timer' else 'Runs once')+('  •  Experimental' if uses_source(e) or not e.start else '')+('  •  '+guidance(e.target_command or 'AddItem').title if '{actor}' in e.action else '')+('  •  New Game only; enabled by this project' if not e.start else ''));self.test.set('Default settings: '+e.test+'\n\nIf you customize the settings, expect the corresponding changed amounts or interval.');self.fields={}
        for c in self.settings.winfo_children():c.destroy()
        for i,o in enumerate(options(e)):
            row,col=divmod(i,2);col*=2;ttk.Label(self.settings,text=o.label).grid(row=row,column=col,sticky='w',padx=(0,5),pady=2);v=tk.StringVar(self,value=str(o.default));self.fields[o.key]=v;ttk.Entry(self.settings,textvariable=v,width=8).grid(row=row,column=col+1,sticky='ew',padx=(0,8),pady=2);v.trace_add('write',lambda *_:self.update_preview())
        if not self.fields:ttk.Label(self.settings,text='Further settings are editable in the loaded graph.',style='Hint.TLabel').grid(row=0,column=0,columnspan=4,sticky='w')
        if '{actor}' in e.action:
            g=guidance(e.target_command or 'AddItem');ttk.Label(self.settings,text=g.prompt,style='Hint.TLabel',wraplength=440).grid(row=(len(self.fields)+1)//2+1,column=0,columnspan=4,sticky='w',pady=(5,0))
        self.update_preview()
    def update_preview(self):
        self.configured=None;self.load_button.state(['disabled'])
        if not self.selected or self.selected.key not in self.cards:return
        try:
            e=configure(self.selected,{k:v.get() for k,v in self.fields.items()});d,b=build(e,'FTT_Npc_000000') if '{actor}' in e.action else build(e)
            self.configured=e;self.load_button.configure(text=('Choose destination & load' if e.target_command=='MoveTo' else 'Choose character & load') if '{actor}' in e.action else 'Load editable graph');self.preview.show(e);self.code.configure(state='normal');self.code.delete('1.0','end');self.code.insert('1.0',(d+'\n\n'+b).replace('FTT_Npc_000000','<selected reference>'));self.code.configure(state='disabled');self.error.set('');self.load_button.state(['!disabled'])
        except (ValueError,TypeError,KeyError) as exc:
            self.error.set(str(exc));self.preview.show(None);self.code.configure(state='normal');self.code.delete('1.0','end');self.code.configure(state='disabled')
    def load(self,actor=None):
        e=self.configured
        if not e:return
        if '{actor}' in e.action and actor is None:
            from ftt.gameplay.script_reference_picker import open_target_picker
            open_target_picker(self,self.studio.app,lambda target:self.after_idle(lambda:self.load(target)),command=e.target_command or 'AddItem',context=e.name);return
        try:
            if self.studio.load_example(e,actor):self.destroy()
        except (ValueError,KeyError,TypeError) as exc:self.error.set(str(exc));messagebox.showerror('Cannot load template',str(exc),parent=self)
