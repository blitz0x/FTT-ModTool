"""Application-owned modal dialogs, with native file browser escape hatch."""
import tkinter as tk
from tkinter import ttk, filedialog as native_files
from pathlib import Path
import os, fnmatch
from types import SimpleNamespace

BG='#171b22'; PANEL='#222831'; FG='#e3e8ef'; ACC='#79b7d6'; MUTED='#a4b2c0'

def modal(parent,title,build,default=None):
    parent=parent or tk._default_root
    if parent is None: raise RuntimeError('A Tk application is required')
    owner=parent.winfo_toplevel(); previous=owner.grab_current(); focus=owner.focus_get()
    d=tk.Toplevel(owner,bg=BG); d.withdraw(); d.title(title)
    if owner.winfo_viewable():d.transient(owner)
    result=[default]
    def finish(value=default):
        result[0]=value; d.destroy()
    d.protocol('WM_DELETE_WINDOW',finish); d.bind('<Escape>',lambda e:finish())
    # A scrollable natural-size form keeps the action buttons reachable on
    # small screens and with large system fonts, without shrinking text.
    canvas=tk.Canvas(d,bg=BG,highlightthickness=0,borderwidth=0,takefocus=False)
    vertical=ttk.Scrollbar(d,orient='vertical',command=canvas.yview)
    horizontal=ttk.Scrollbar(d,orient='horizontal',command=canvas.xview)
    canvas.configure(yscrollcommand=vertical.set,xscrollcommand=horizontal.set)
    canvas.grid(row=0,column=0,sticky='nsew');d.columnconfigure(0,weight=1);d.rowconfigure(0,weight=1)
    f=ttk.Frame(canvas,padding=18);canvas.create_window(0,0,window=f,anchor='nw')
    initial=build(d,f,finish)
    from window_policy import centered_position,monitor_work_area,dark_titlebar
    left,top,right,bottom=monitor_work_area(owner)
    max_w=max(100,right-left-64);max_h=max(100,bottom-top-100)
    d.maxsize(max_w+vertical.winfo_reqwidth(),max_h+horizontal.winfo_reqheight())
    def fit(event=None):
        w,h=f.winfo_reqwidth(),f.winfo_reqheight()
        vw=min(w,max_w);vh=min(h,max_h)
        canvas.configure(width=vw,height=vh,scrollregion=(0,0,w,h))
        if h>vh:vertical.grid(row=0,column=1,sticky='ns')
        else:vertical.grid_remove();canvas.yview_moveto(0)
        if w>vw:horizontal.grid(row=1,column=0,sticky='ew')
        else:horizontal.grid_remove();canvas.xview_moveto(0)
        # Explicit size prevents a window manager from choosing the uncapped form size.
        width=vw+(vertical.winfo_reqwidth() if h>vh else 0);height=vh+(horizontal.winfo_reqheight() if w>vw else 0)
        x,y=centered_position((left,top,right,bottom),width,height)
        d.geometry(f'{width}x{height}+{x}+{y}')
    def reveal(event):
        widget=event.widget
        if not str(widget).startswith(str(f)+'.'):return
        x=widget.winfo_rootx()-f.winfo_rootx();y=widget.winfo_rooty()-f.winfo_rooty()
        for start,length,visible,total,offset,move in ((x,widget.winfo_width(),canvas.winfo_width(),f.winfo_reqwidth(),canvas.canvasx(0),canvas.xview_moveto),(y,widget.winfo_height(),canvas.winfo_height(),f.winfo_reqheight(),canvas.canvasy(0),canvas.yview_moveto)):
            if total<=visible:continue
            if start<offset:move(start/total)
            elif start+length>offset+visible:move((start+length-visible)/total)
    def wheel(event):
        # Lists/text handle their own wheel scrolling; outer form handles labels.
        if event.widget.winfo_class() in ('Treeview','Text','Listbox'):return
        if f.winfo_reqheight()<=canvas.winfo_height():return
        direction=-1 if getattr(event,'num',0)==4 or getattr(event,'delta',0)>0 else 1
        canvas.yview_scroll(direction*3,'units');return 'break'
    f.bind('<Configure>',fit,add='+');d.bind('<FocusIn>',reveal,add='+')
    for seq in ('<MouseWheel>','<Button-4>','<Button-5>'):d.bind(seq,wheel,add='+')
    def keyboard_buttons(widget):
        for child in widget.winfo_children():
            if isinstance(child,ttk.Button):child.bind('<Return>',lambda e:(e.widget.invoke(),'break')[1])
            keyboard_buttons(child)
    keyboard_buttons(f)
    d.update_idletasks();fit();d.update_idletasks()
    d.deiconify(); d.update_idletasks()
    if not d.winfo_viewable():d.wait_visibility()
    dark_titlebar(d)
    d.grab_set()
    if initial is not None:initial.focus_set()
    else:d.focus_set()
    owner.wait_window(d)
    try:
        if previous is not None and previous.winfo_exists():previous.grab_set()
        if focus is not None and focus.winfo_exists():focus.focus_set()
    except tk.TclError:pass
    return result[0]

def message(title,message,*,parent=None,kind='info',choices=(('OK','ok'),),default='ok',cancel=None,**kw):
    def build(d,f,finish):
        from ui_icons import icon
        image=icon(d._root(),{'info':'Info','warning':'Warning','error':'Warning','question':'Question'}[kind])
        ttk.Label(f,text=title,image=image,compound='left',style='Title.TLabel').pack(anchor='w',pady=(0,10))
        if len(str(message))>1700 or str(message).count('\n')>18:
            content=ttk.Frame(f);content.pack(fill='both',expand=True);text=tk.Text(content,width=75,height=14,wrap='word',bg=BG,fg=FG);scroll=ttk.Scrollbar(content,command=text.yview);text.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');text.pack(side='left',fill='both',expand=True);text.insert('1.0',str(message));text.configure(state='disabled')
        else:ttk.Label(f,text=message,wraplength=590,justify='left').pack(fill='x')
        if kw.get('detail'):ttk.Label(f,text=kw['detail'],style='Hint.TLabel',wraplength=590).pack(fill='x',pady=6)
        bar=ttk.Frame(f);bar.pack(anchor='e',pady=(18,0)); active=None
        for label,value in choices:
            b=ttk.Button(bar,text=label,command=lambda v=value:finish(v),style='Accent.TButton' if value==default else 'TButton');b.pack(side='left',padx=(6,0))
            if value==default:active=b
        def enter(event):
            # Keyboard focus on a choice must take precedence over the default.
            if isinstance(event.widget,ttk.Button):event.widget.invoke()
            else:finish(default)
            return 'break'
        d.bind('<Return>',enter);return active
    return modal(parent,title,build,cancel)

def askyesno(title,message,**kw):return message_dialog(title,message,kind='question',choices=(('Yes',True),('No',False)),default=False,cancel=False,**kw)
def askyesnocancel(title,message,**kw):return message_dialog(title,message,kind='question',choices=(('Yes',True),('No',False),('Cancel',None)),default=None,cancel=None,**kw)
message_dialog=message
messagebox=SimpleNamespace(askyesno=askyesno,askyesnocancel=askyesnocancel,showinfo=lambda t,m,**kw:message(t,m,**kw),showerror=lambda t,m,**kw:message(t,m,kind='error',**kw),showwarning=lambda t,m,**kw:message(t,m,kind='warning',**kw))

def askstring(title,prompt,*,parent=None,initialvalue='',show=None,**kw):
    def build(d,f,finish):
        ttk.Label(f,text=title,style='Title.TLabel').pack(anchor='w');ttk.Label(f,text=prompt,wraplength=540,justify='left').pack(fill='x',pady=8)
        v=tk.StringVar(d,value=initialvalue or '');e=ttk.Entry(f,textvariable=v,width=55,show=show or '');e.pack(fill='x');e.selection_range(0,'end')
        bar=ttk.Frame(f);bar.pack(anchor='e',pady=(14,0));ttk.Button(bar,text='Cancel',command=finish).pack(side='left');ttk.Button(bar,text='OK',style='Accent.TButton',command=lambda:finish(v.get())).pack(side='left',padx=(6,0));d.bind('<Return>',lambda e:finish(v.get()));return e
    return modal(parent,title,build)
simpledialog=SimpleNamespace(askstring=askstring)

HAIR_PALETTE=(
    ('Natural hair',(
        ('Jet black','#141214'),('Soft black','#292525'),('Dark brown','#3b251e'),
        ('Chestnut','#67432f'),('Medium brown','#896046'),('Light brown','#a57e5c'),
        ('Dark blonde','#ad925e'),('Golden blonde','#d5b46c'),('Light blonde','#e5ce98'),
        ('Platinum','#e9dfc8'),('Copper','#b65729'),('Auburn','#783627'),
        ('Ginger','#d47937'),('Strawberry','#d9a077'),('Silver','#aaa9ad'),
        ('White','#f1eee6'),('Ash brown','#81746a'),('Ash blonde','#b8aa92'),
    )),
    ('Creative colors',(
        ('Red','#ca2838'),('Orange','#f07c24'),('Yellow','#eacb44'),
        ('Green','#3d9d58'),('Teal','#239a99'),('Blue','#416dc4'),
        ('Navy','#283d80'),('Violet','#7951b6'),('Purple','#a34db7'),
        ('Pink','#e77ca7'),('Rose','#bb4b79'),('Pastel blue','#8bc5e6'),
    )),
)
GENERAL_PALETTE=(
    ('Neutrals & skin tones',(
        ('Black','#000000'),('Charcoal','#303238'),('Gray','#808080'),
        ('Silver','#b9bec5'),('White','#ffffff'),('Cream','#f2e3cb'),
        ('Deep brown','#503126'),('Brown','#88563e'),('Tan','#bd8965'),
        ('Peach','#e4b295'),('Light skin','#f0c9b2'),('Rose','#bb716f'),
    )),
    ('Colors',(
        ('Red','#e21f35'),('Orange','#ef862b'),('Yellow','#f2d33b'),
        ('Lime','#90c33b'),('Green','#319a57'),('Teal','#259c98'),
        ('Cyan','#46cbe5'),('Blue','#386bc8'),('Indigo','#4747a0'),
        ('Purple','#8b4fba'),('Pink','#ec80b2'),('Magenta','#c33389'),
    )),
)

def askcolor(color=None,*,parent=None,title='Choose color',palette=None,**kw):
    """Swatch-first color chooser; exact RGB/hex entry is optional."""
    groups=HAIR_PALETTE if palette=='hair' or title=='NPC hair color' else GENERAL_PALETTE
    def build(d,f,finish):
        ttk.Label(f,text=title,style='Title.TLabel').pack(anchor='w')
        ttk.Label(f,text='Choose a swatch, or customize an exact shade below.',style='Hint.TLabel').pack(anchor='w',pady=(4,10))
        def canonical(value):
            return '#%02x%02x%02x'%tuple(round(i/257) for i in d.winfo_rgb(value))
        original=canonical(color or '#ffffff'); selected=[original]; syncing=[False]
        preview=ttk.Frame(f);preview.pack(fill='x',pady=(0,10))
        names={h:n for _,items in groups for n,h in items}; current=tk.StringVar(d); status=tk.StringVar(d)
        for col,label,h in ((0,'Original',original),(1,'Selected',original)):
            preview.columnconfigure(col,weight=1,uniform='colors')
            cell=ttk.Frame(preview);cell.grid(row=0,column=col,sticky='ew',padx=(0,5) if col==0 else (5,0))
            ttk.Label(cell,text=label).pack(anchor='w');sample=tk.Label(cell,bg=h,height=2,relief='solid',bd=1);sample.pack(fill='x',pady=(3,2))
            ttk.Label(cell,text=names.get(original,'Custom shade') if col==0 else '',textvariable=current if col==1 else '',style='Hint.TLabel').pack(anchor='w')
            if col==1:sw=sample
        hexv=tk.StringVar(d,value=original); values=[tk.StringVar(d,value=str(int(original[i:i+2],16))) for i in (1,3,5)]
        buttons=[]
        def choose(h):
            h=canonical(h);selected[0]=h;syncing[0]=True
            try:
                hexv.set(h)
                for v,i in zip(values,(1,3,5)):v.set(str(int(h[i:i+2],16)))
                sw.configure(bg=h);current.set(names.get(h,'Custom shade'));status.set('')
                for button,shade in buttons:button.configure(style='Accent.TButton' if h==shade else 'Compact.TButton')
            finally:syncing[0]=False
        for heading,items in groups:
            ttk.Label(f,text=heading,style='Section.TLabel').pack(anchor='w',pady=(2,4))
            grid=ttk.Frame(f);grid.pack(fill='x',pady=(0,8))
            for i,(name,h) in enumerate(items):
                grid.columnconfigure(i%6,weight=1,uniform='swatch')
                photo=tk.PhotoImage(master=d,width=48,height=24);photo.put(h,to=(0,0,48,24))
                b=ttk.Button(grid,text=name,image=photo,compound='top',style='Compact.TButton',command=lambda shade=h:choose(shade));b.swatch_image=photo
                b.grid(row=i//6,column=i%6,sticky='nsew',padx=2,pady=2);buttons.append((b,h))
                tips=getattr(d._root(),'tooltips',None)
                if tips:tips.attach(b,'Select '+name.lower()+' ('+h.upper()+').',title=name)
        options=ttk.Frame(f);options.pack(fill='x',pady=(2,0));advanced=ttk.Frame(f);expanded=tk.BooleanVar(d,value=False)
        def toggle():
            if expanded.get():advanced.pack(fill='x',before=feedback,pady=(4,2))
            else:
                advanced.pack_forget();choose(selected[0])
        ttk.Checkbutton(options,text='Custom color (advanced)',variable=expanded,command=toggle).pack(side='left')
        ttk.Button(options,text='Reset to original',style='Compact.TButton',command=lambda:choose(original)).pack(side='right')
        def hex_changed(*_):
            if syncing[0]:return
            try:
                h=hexv.get().strip()
                if len(h)!=7 or not h.startswith('#'):raise ValueError
                int(h[1:],16);choose(h)
            except (ValueError,tk.TclError):status.set('Enter a six-digit hex color, such as #79b7d6.')
        def rgb_changed(*_):
            if syncing[0]:return
            try:
                rgb=tuple(int(v.get()) for v in values)
                if any(not 0<=i<=255 for i in rgb):raise ValueError
                choose('#%02x%02x%02x'%rgb)
            except (ValueError,tk.TclError):status.set('RGB values must be whole numbers from 0 to 255.')
        row=ttk.Frame(advanced);row.pack(fill='x');ttk.Label(row,text='Hex').pack(side='left');ttk.Entry(row,textvariable=hexv,width=12).pack(side='left',padx=(4,12))
        for label,v in zip(('R','G','B'),values):
            ttk.Label(row,text=label).pack(side='left',padx=(5,2));ttk.Spinbox(row,from_=0,to=255,textvariable=v,width=5).pack(side='left')
        hexv.trace_add('write',hex_changed)
        for v in values:v.trace_add('write',rgb_changed)
        feedback=ttk.Label(f,textvariable=status,style='Hint.TLabel',wraplength=480);feedback.pack(fill='x',pady=3)
        def accept():
            if status.get():return
            h=selected[0];finish((tuple(int(h[i:i+2],16) for i in (1,3,5)),h))
        bar=ttk.Frame(f);bar.pack(anchor='e',pady=(4,0));ttk.Button(bar,text='Cancel',command=finish).pack(side='left');use=ttk.Button(bar,text='Use color',style='Accent.TButton',command=accept);use.pack(side='left',padx=(6,0))
        # Enter and Space on focused swatches activate those buttons, not the dialog.
        for b,_ in buttons:b.bind('<Return>',lambda e:(e.widget.invoke(),'break')[1])
        d.bind('<Return>',lambda e:accept());choose(original);return use
    return modal(parent,title,build,(None,None))
colorchooser=SimpleNamespace(askcolor=askcolor)

# Native shell picker remains accessible for libraries, network locations,
# and other Windows-specific integrations. Default is the dark project picker.
_last_directory=None

def choose_file(mode,*,parent=None,title=None,initialdir=None,initialfile='',filetypes=(),defaultextension='',**kw):
    global _last_directory
    title=title or {'open':'Open file','save':'Save file','directory':'Choose folder'}[mode]
    initial=Path(initialdir or _last_directory or Path.home()).expanduser()
    if not initial.is_dir():initial=Path.home()
    filters=list(filetypes) or [('All files','*')]
    if not any(x[1] in ('*','*.*') for x in filters):filters.append(('All files','*'))
    def build(d,f,finish):
        from ui_icons import icon
        ttk.Label(f,text=title,image=icon(d._root(),'Folder'),compound='left',style='Title.TLabel').pack(anchor='w')
        path=tk.StringVar(d,value=str(initial)); filename=tk.StringVar(d,value=initialfile); filterv=tk.StringVar(d,value=filters[0][0]); status=tk.StringVar(d); current=[initial]; entries={}
        toolbar=ttk.Frame(f);toolbar.pack(fill='x',pady=(10,6)); pe=ttk.Entry(toolbar,textvariable=path,width=65);pe.pack(side='left',fill='x',expand=True)
        ttk.Button(toolbar,text='Go',command=lambda:load(path.get())).pack(side='left',padx=3);ttk.Button(toolbar,text='Up',command=lambda:load(current[0].parent)).pack(side='left')
        roots=[str(Path.home())];
        if os.name=='nt':
            import ctypes
            mask=ctypes.windll.kernel32.GetLogicalDrives();roots.extend(chr(65+i)+':\\' for i in range(26) if mask&(1<<i))
        else:roots.append('/')
        shortcuts=ttk.Frame(f);shortcuts.pack(fill='x',pady=(0,6)); locations=ttk.Combobox(shortcuts,state='readonly',values=roots,width=32);locations.set(roots[0]);locations.pack(side='left');locations.bind('<<ComboboxSelected>>',lambda e:load(locations.get()))
        def native():
            opts=dict(parent=d,title=title,initialdir=str(current[0]),**kw)
            if mode!='directory':opts.update(filetypes=filetypes,initialfile=filename.get())
            if mode=='save':opts['defaultextension']=defaultextension
            result={'open':native_files.askopenfilename,'save':native_files.asksaveasfilename,'directory':native_files.askdirectory}[mode](**opts)
            if result:finish(result)
        ttk.Button(shortcuts,text='Windows / system browser…',command=native).pack(side='right')
        area=ttk.Frame(f);area.pack(fill='both',expand=True);tree=ttk.Treeview(area,columns=('type',),show='tree headings',height=14,selectmode='browse');tree.heading('#0',text='Name');tree.heading('type',text='Type');tree.column('#0',width=460);tree.column('type',width=100);scroll=ttk.Scrollbar(area,command=tree.yview);tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');tree.pack(fill='both',expand=True)
        def load(raw):
            try:
                dest=Path(raw).expanduser()
                if not dest.is_absolute():dest=current[0]/dest
                dest=dest.resolve()
                if not dest.is_dir():raise ValueError('Not a folder: '+str(dest))
                pattern=next((p for n,p in filters if n==filterv.get()),'*');patterns=pattern.split() if isinstance(pattern,str) else pattern
                dirs=[];files=[]
                for entry in dest.iterdir():
                    try:
                        if entry.is_dir():dirs.append(entry)
                        elif mode!='directory' and any(p in ('*','*.*') or fnmatch.fnmatch(entry.name.casefold(),p.casefold()) for p in patterns):files.append(entry)
                    except OSError:continue
                current[0]=dest;path.set(str(dest));tree.delete(*tree.get_children());entries.clear()
                for entry,folder in [(e,True) for e in sorted(dirs,key=lambda p:p.name.casefold())]+[(e,False) for e in sorted(files,key=lambda p:p.name.casefold())]:
                     iid=tree.insert('','end',text=entry.name,image=icon(d._root(),'Folder' if folder else 'New'),values=('Folder' if folder else entry.suffix or 'File',));entries[iid]=(entry,folder)
                status.set('')
            except (OSError,ValueError) as exc:status.set(str(exc))
        def selected():
            sel=tree.selection();return entries.get(sel[0]) if sel else None
        def select(event=None):
            item=selected()
            if item and not item[1]:filename.set(item[0].name)
        def activate(event=None):
            item=selected()
            if item:
                if item[1]:load(item[0])
                else:filename.set(item[0].name);accept()
        def accept():
            try:
                if mode=='directory':
                    item=selected();dest=item[0] if item and item[1] else Path(path.get()).expanduser()
                    if not dest.is_dir():raise ValueError('Choose an existing folder.')
                else:
                    raw=filename.get().strip()
                    if not raw:raise ValueError('Enter or select a file name.')
                    dest=Path(raw).expanduser()
                    if not dest.is_absolute():dest=current[0]/dest
                    if dest.is_dir():load(dest);return
                    if mode=='open' and not dest.is_file():raise ValueError('Choose an existing file.')
                    if mode=='save':
                        if defaultextension and not dest.suffix:dest=Path(str(dest)+defaultextension)
                        if not dest.parent.is_dir():raise ValueError('The destination folder does not exist.')
                        if dest.exists() and not askyesno('Replace file?',str(dest)+' already exists. Replace it?',parent=d):return
                finish(str(dest.resolve()))
            except (OSError,ValueError) as exc:status.set(str(exc))
        tree.bind('<<TreeviewSelect>>',select);tree.bind('<Double-Button-1>',activate);tree.bind('<Return>',activate);pe.bind('<Return>',lambda e:(load(path.get()),'break')[1])
        if mode!='directory':
            row=ttk.Frame(f);row.pack(fill='x',pady=(8,0));ttk.Label(row,text='File name',width=10).pack(side='left');fe=ttk.Entry(row,textvariable=filename);fe.pack(side='left',fill='x',expand=True);fe.bind('<Return>',lambda e:accept())
            row=ttk.Frame(f);row.pack(fill='x',pady=(4,0));ttk.Label(row,text='File type',width=10).pack(side='left');cb=ttk.Combobox(row,textvariable=filterv,values=[n for n,_ in filters],state='readonly');cb.pack(side='left',fill='x',expand=True);cb.bind('<<ComboboxSelected>>',lambda e:load(current[0]))
        ttk.Label(f,textvariable=status,style='Hint.TLabel',wraplength=570).pack(fill='x',pady=5)
        bar=ttk.Frame(f);bar.pack(anchor='e');ttk.Button(bar,text='Cancel',command=finish).pack(side='left');ttk.Button(bar,text={'open':'Open','save':'Save','directory':'Select folder'}[mode],style='Accent.TButton',command=accept).pack(side='left',padx=(6,0))
        load(initial);return pe
    result=modal(parent,title,build,'')
    if result:_last_directory=Path(result) if mode=='directory' else Path(result).parent
    return result

filedialog=SimpleNamespace(askopenfilename=lambda **kw:choose_file('open',**kw),asksaveasfilename=lambda **kw:choose_file('save',**kw),askdirectory=lambda **kw:choose_file('directory',**kw))
