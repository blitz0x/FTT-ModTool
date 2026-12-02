"""Search installed third-person KF assets without loading their geometry."""
import tkinter as tk
from tkinter import ttk
from pathlib import PurePosixPath
from meshes import MeshLibrary
from native_animation import animation_paths
from window_policy import EditorWindow
from processing import track_future

CATEGORIES=('All','Idle / standing','Walk / run','Combat / weapons','Other / special')

def category(path):
    name=PurePosixPath(path).stem.lower()
    if '/specialanims/' in path:return CATEGORIES[4]
    if any(x in name for x in ('attack','aim','reload','equip','block','hit','fire','death','weapon')) or name.startswith(('1ha','1hp','2ha','2hr','h2h','2hl','1hm')):return CATEGORIES[3]
    if 'idle' in name:return CATEGORIES[1]
    if any(x in name for x in ('walk','run','sneak','sprint','turn','strafe','forward','backward','fastforward','fastbackward')):return CATEGORIES[2]
    return CATEGORIES[4]

def filtered(paths,group='All',query=''):
    terms=query.casefold().split()
    return [p for p in paths if (group=='All' or category(p)==group) and all(t in p.casefold() for t in terms)]

def open_library(player):
    if player.browser is not None and player.browser.winfo_exists():player.browser.lift();return player.browser
    owner=player.owner;d=EditorWindow(owner);player.browser=d;d.title('Installed character animations');d.geometry('760x570');d.minsize(540,360)
    f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
    ttk.Label(f,text='Native third-person animations',style='Section.TLabel').pack(anchor='w')
    ttk.Label(f,text='Installed loose and BSA KF files. Some require unsupported game controllers; incompatible clips stop safely.',wraplength=650).pack(anchor='w',pady=4)
    filters=ttk.Frame(f);filters.pack(fill='x',pady=5);q=tk.StringVar(d);group=tk.StringVar(d,value='All')
    ttk.Entry(filters,textvariable=q).pack(side='left',fill='x',expand=True);cb=ttk.Combobox(filters,textvariable=group,values=CATEGORIES,state='readonly',width=20);cb.pack(side='left',padx=4)
    for event in ('<MouseWheel>','<Button-4>','<Button-5>'):cb.bind(event,lambda e:'break')
    body=ttk.Frame(f);body.pack(fill='both',expand=True);tree=ttk.Treeview(body,columns=('category','path'),show='headings',selectmode='browse');tree.heading('category',text='Category');tree.heading('path',text='Animation asset');tree.column('category',width=145,stretch=False);tree.column('path',width=470);tree.pack(side='left',fill='both',expand=True);scroll=ttk.Scrollbar(body,command=tree.yview);scroll.pack(side='right',fill='y');tree.configure(yscrollcommand=scroll.set)
    footer=ttk.Frame(f);footer.pack(fill='x',pady=(6,0));status=tk.StringVar(d,value='Indexing installed KF files…');ttk.Label(footer,textvariable=status,wraplength=380).pack(side='left',fill='x',expand=True)
    paths=[];shown=[];pending=[None];future=track_future(d,'Indexing animation assets…',owner.studio.app.mesh_executor.submit(animation_paths,MeshLibrary(owner.character.library.root)))
    def refresh(*_):
        if not future.done():return
        chosen=tree.selection();previous=shown[int(chosen[0])] if chosen and int(chosen[0])<len(shown) else player.asset_path
        shown[:]=filtered(paths,group.get(),q.get());tree.delete(*tree.get_children())
        for i,p in enumerate(shown):tree.insert('','end',iid=str(i),values=(category(p),p.removeprefix('meshes/characters/_male/')))
        if previous in shown:tree.selection_set(str(shown.index(previous)));tree.see(str(shown.index(previous)))
        status.set(f'{len(shown):,} / {len(paths):,} installed animations')
    def play(*_):
        selected=tree.selection()
        if not selected:return
        if player.select_asset(shown[int(selected[0])]):status.set('Selected '+PurePosixPath(shown[int(selected[0])]).name+' — see playback status in Character Workshop')
        else:status.set('Character model is loading. Select again when ready.')
    ttk.Button(footer,text='Close',command=d.destroy).pack(side='right');ttk.Button(footer,text='Play selected',style='Accent.TButton',command=play).pack(side='right',padx=5)
    tree.bind('<Double-1>',play);tree.bind('<Return>',play);q.trace_add('write',refresh);cb.bind('<<ComboboxSelected>>',refresh)
    def poll():
        pending[0]=None
        if not future.done():pending[0]=d.after(80,poll);return
        try:paths[:]=future.result();refresh()
        except Exception as e:status.set('Animation index failed: '+str(e))
    def close(event):
        if event.widget is not d:return
        if pending[0] is not None:d.after_cancel(pending[0]);pending[0]=None
        future.cancel();player.browser=None
    d.animation_tree=tree;d.animation_status=status;d.animation_query=q;d.animation_category=group;d.play_selected=play
    d.bind('<Destroy>',close,add='+');poll();return d
