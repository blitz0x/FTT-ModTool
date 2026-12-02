"""One asset-library layout for all four World Builder location editors.
Catalog selection, placement and persistence remain owned by the editor.
"""
import tkinter as tk
from tkinter import ttk
from design_ui import BG,FG,MUTED,ACC
from mesh_view import Preview
from preview_link import PreviewLink


def build_library(owner,parent,app,categories,renderer,*,interior=False,allow_scatter=False):
    category=owner.category if interior else owner.kind
    refresh=owner.search_reset if interior else owner.refresh_assets
    place=owner.place_selected if interior else owner.place_mode
    select=owner.select_asset if interior else owner.asset_selected
    page=owner.change_page if interior else owner.turn_page
    # Stable, compact layout: the category selector and Options own secondary actions.
    category_row=ttk.Frame(parent);category_row.pack(fill='x',pady=(0,3))
    owner.category_box=ttk.Combobox(category_row,textvariable=category,values=categories,state='readonly',width=16)
    owner.category_box.pack(side='left',fill='x',expand=True)
    options=ttk.Menubutton(category_row,text='Options');options.pack(side='right',padx=(3,0))
    menu=tk.Menu(options,tearoff=False);options.configure(menu=menu)
    menu.add_checkbutton(label='Include editor / first-person helpers',variable=owner.show_helpers,command=refresh)
    if allow_scatter:menu.add_command(label='Add to scatter palette',command=owner.add_scatter_asset)
    app.tooltips.attach(options,'Catalog filters and additional asset actions.')
    searchrow=ttk.Frame(parent);searchrow.pack(fill='x',pady=(0,3))
    owner.search_entry=ttk.Entry(searchrow,textvariable=owner.query,width=12);owner.search_entry.pack(side='left',fill='x',expand=True)
    app.button(searchrow,'Clear',lambda:owner.query.set(''),width=0,style='Compact.TButton').pack(side='right',padx=(3,0))
    app.tooltips.attach(owner.search_entry,'Search by name, model path or FormID')
    app.tooltips.attach(owner.category_box,'Asset category, including lights, doors and favorites.')
    if interior:owner.asset_count=tk.StringVar(parent,value='Choose a category or search')
    result_row=ttk.Frame(parent);result_row.pack(fill='x',pady=(0,2))
    gallery=app.button(result_row,'Gallery',owner.open_gallery,width=0,style='Compact.TButton');gallery.pack(side='right')
    app.tooltips.attach(gallery,'Open the visual asset gallery.')
    count=ttk.Label(result_row,textvariable=owner.asset_count,foreground=ACC,width=1,anchor='w');count.pack(side='left',fill='x',expand=True)
    app.tooltips.attach(count,owner.asset_count.get())
    def count_changed(*_):count.tooltip_text=owner.asset_count.get()
    count_trace=owner.asset_count.trace_add('write',count_changed)
    count.bind('<Destroy>',lambda e:owner.asset_count.trace_remove('write',count_trace),add='+')
    # The footer is reserved before the list. Long asset names/paths cannot resize it.
    footer=ttk.Frame(parent);footer.pack(side='bottom',fill='x')
    if not hasattr(owner,'asset_detail'):owner.asset_detail=tk.StringVar(parent,value='Select an asset to see its details')
    preview_row=ttk.Frame(footer);preview_row.pack(fill='x',pady=(3,2))
    owner.preview_canvas=tk.Canvas(preview_row,bg='#10151b',width=96,height=76,highlightthickness=1,highlightbackground='#424c59')
    actions=ttk.Frame(preview_row);actions.pack(side='right',fill='y',padx=(4,0))
    owner.preview_canvas.pack(side='left',fill='both',expand=True);owner.preview=Preview(owner.preview_canvas,renderer);owner.preview_link=PreviewLink(owner,app)
    owner.preview_canvas.bind('<Double-Button-1>',lambda e:owner.large_preview())
    owner.favorite_button=app.button(actions,'Add to favorites',owner.toggle_favorite,width=0,style='Compact.TButton');owner.favorite_button.pack(fill='x',pady=(0,2))
    app.button(actions,'Enlarge preview',owner.large_preview,width=0,style='Compact.TButton').pack(fill='x')
    summary=tk.StringVar(parent)
    detail=ttk.Label(footer,textvariable=summary,foreground=MUTED,width=1,anchor='w');detail.pack(fill='x',pady=(0,2))
    def detail_changed(*_):
        value=owner.asset_detail.get();line=value.split('\n',1)[0]
        summary.set(line if len(line)<=39 else line[:36]+'…')
        app.tooltips.attach(detail,value,title='Selected asset details')
        app.tooltips.attach(owner.preview_canvas,value+'\nDouble-click to enlarge the model preview.',title='Selected asset details')
    trace=owner.asset_detail.trace_add('write',detail_changed);detail_changed()
    def remove_trace(e):
        if e.widget is detail:owner.asset_detail.trace_remove('write',trace)
    detail.bind('<Destroy>',remove_trace,add='+')
    owner.place_button=app.button(footer,'Place selected asset',place,style='Accent.TButton');owner.place_button.pack(fill='x',pady=(0,2))
    pages=ttk.Frame(parent);pages.pack(side='bottom',fill='x',pady=3)
    owner.prev_page=app.button(pages,'Previous',lambda:page(-1),width=0,style='Compact.TButton');owner.prev_page.pack(side='left')
    owner.next_page=app.button(pages,'Next',lambda:page(1),width=0,style='Compact.TButton');owner.next_page.pack(side='right')
    owner.page_label=ttk.Label(pages,text='');owner.page_label.pack(side='left',expand=True)
    if interior:owner.count=owner.page_label # legacy callback alias; adapters update the same controls
    frame=ttk.Frame(parent);frame.pack(fill='both',expand=True)
    owner.assets=tk.Listbox(frame,bg=BG,fg=FG,selectbackground='#385b74',selectforeground=FG,highlightthickness=0,activestyle='none',width=28,height=3,exportselection=False,font=('Segoe UI',9))
    v=ttk.Scrollbar(frame,orient='vertical',command=owner.assets.yview);h=ttk.Scrollbar(frame,orient='horizontal',command=owner.assets.xview)
    owner.assets.configure(yscrollcommand=v.set,xscrollcommand=h.set);h.pack(side='bottom',fill='x');v.pack(side='right',fill='y');owner.assets.pack(side='left',fill='both',expand=True)
    def place_from_list(e):
        if e.type==tk.EventType.ButtonPress:
            i=owner.assets.nearest(e.y);bounds=owner.assets.bbox(i)
            if not bounds or not bounds[1]<=e.y<bounds[1]+bounds[3]:return 'break'
            owner.assets.selection_clear(0,'end');owner.assets.selection_set(i);select()
        owner.place_button.invoke();return 'break'
    owner.assets.bind('<Double-Button-1>',place_from_list);owner.assets.bind('<Return>',place_from_list);owner.assets.bind('<<ListboxSelect>>',select)
    app.tooltips.attach(owner.place_button,'Enter or double-click an asset to start placement. Click the viewport to commit; Esc cancels.')
    def context(e):
        if not owner.assets.size():return
        i=owner.assets.nearest(e.y);b=owner.assets.bbox(i)
        if not b or not b[1]<=e.y<b[1]+b[3]:return
        if hasattr(owner,'asset_context'):return owner.asset_context(e)
        owner.assets.selection_clear(0,'end');owner.assets.selection_set(i);select()
        a=owner.current_asset()
        if a:return __import__('world_asset_edit').menu(owner,e,a.id)
    owner.assets.bind('<Button-3>',context)
    def resize(e):
        # At short heights the full asset metadata remains on the preview tooltip.
        if e.height<340:
            if detail.winfo_manager():detail.pack_forget()
        elif not detail.winfo_manager():detail.pack(fill='x',pady=(0,2),before=owner.place_button)
        height=max(42,min(144,int(e.height*.16)))
        if int(owner.preview_canvas.cget('height'))!=height:owner.preview_canvas.configure(height=height)
    parent.bind('<Configure>',resize,add='+')


def build_world_library(self,right,app,categories,renderer,allow_scatter=True):
    build_library(self,right,app,categories,renderer,allow_scatter=allow_scatter)


def update_interior_pages(owner,total,pages):
    owner.asset_count.set(f'{total:,} assets' if total else 'No matching assets.')
    owner.page_label.configure(text=f'{owner.page+1} / {pages}' if total else '')
    owner.prev_page.state(['!disabled'] if owner.page>0 else ['disabled'])
    owner.next_page.state(['!disabled'] if owner.page+1<pages else ['disabled'])


def update_interior_details(owner):
    a=owner.asset
    owner.asset_detail.set(f'{a.edid} [{a.typ} {a.id:08X}]\n{a.model}' if a else 'Select an asset to see its details')
    owner.favorite_button.configure(text='Remove from favorites' if a and a.id in owner.favorites else 'Add to favorites')
