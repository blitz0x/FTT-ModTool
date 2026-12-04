"""Non-modal, location-scoped construction layer manager."""
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
import construction_layers as layers


def open_layers(editor, interior=False):
    app = editor.app if interior else editor
    old = getattr(editor, 'construction_layer_window', None)
    if old is not None and old.winfo_exists():
        old.lift(); return old
    win = tk.Toplevel(editor)
    editor.construction_layer_window = win
    win.title('Construction layers'); win.geometry('650x420'); win.minsize(520, 350)
    world_slot = app.world.world_slot
    cell_slot = editor.cell_slot if interior else None
    project = getattr(app, "project", None)
    editor_id = editor.cell()["edid"] if interior and editor.cell() else app.world.edid
    selected_layer = [layers.DEFAULT]
    def location():
        if app.world.world_slot != world_slot or (interior and editor.cell_slot != cell_slot): return None
        if getattr(app, "project", None) != project: return None
        loc = editor.cell() if interior else app.world
        if loc is None or (loc["edid"] if interior else loc.edid) != editor_id: return None
        return loc
    def busy():
        return bool(getattr(editor, 'drag', None) if interior else getattr(app, 'stroke', False))
    frame = ttk.Frame(win, padding=12); frame.pack(fill='both', expand=True)
    title = tk.StringVar(win)
    ttk.Label(frame, textvariable=title, style='Section.TLabel').pack(anchor='w')
    ttk.Label(frame, text='Organize placed objects. Hidden and locked layers are editor-only; all objects still publish.', wraplength=580).pack(anchor='w', pady=(4,10))
    listframe = ttk.Frame(frame); listframe.pack(fill='both',expand=True)
    tree = ttk.Treeview(listframe, columns=('name','count','visible','locked'), show='headings', selectmode='browse')
    for k, label, width in [('name','Layer',230),('count','Objects',75),('visible','Visibility',90),('locked','Edit state',90)]:
        tree.heading(k,text=label);tree.column(k,width=width,stretch=k=='name')
    scroll = ttk.Scrollbar(listframe,command=tree.yview);scroll.pack(side='right',fill='y');tree.configure(yscrollcommand=scroll.set);tree.pack(side='left',fill='both',expand=True)
    ids = {}; status = tk.StringVar(win)
    def refresh():
        loc = location()
        if loc is None:
            win.destroy(); return
        title.set(('Interior: '+loc['name']) if interior else ('Exterior: '+loc.name))
        counts = layers.inventory(loc)
        if selected_layer[0] not in counts:selected_layer[0]=layers.DEFAULT
        tree.delete(*tree.get_children()); ids.clear()
        for i, (n,count) in enumerate(sorted(counts.items(), key=lambda kv:(kv[0]!=layers.DEFAULT,kv[0].casefold()))):
            key=str(i);ids[key]=n;s=layers.state(loc,n)
            tree.insert('', 'end', iid=key, values=(n,count,'Shown' if s.get('visible',True) else 'Hidden','Locked' if s.get('locked',False) else 'Editable'))
            if n==selected_layer[0]:tree.selection_set(key)
        status.set(f'{len(editor.selected_items())} selected objects · {sum(counts.values()):,} total')
    def chosen(_=None):
        sel=tree.selection()
        if sel and sel[0] in ids:selected_layer[0]=ids[sel[0]]
    tree.bind('<<TreeviewSelect>>', chosen)
    def redraw():
        if interior:
            editor.select_many(editor.selection_keys(),editor.obj_slot);editor.refresh()
        else:
            app.select_many(app.selected_indices(),app.selected);app.refresh_objects();app.request_redraw()
    def change(label, fn):
        loc=location()
        if loc is None:win.destroy();return
        if busy():status.set('Finish the current gesture first.');return
        # Use the location editor’s ordinary undo journal.
        try:
            if interior:
                if not editor.commit(label,lambda:fn(loc)):return
            else:
                app.snapshot_fields(label,('objects',layers.KEY))
                try:fn(loc)
                except (ValueError,TypeError):app.history_pending=None;raise
                app.finish_edit();app.dirty=True
            redraw();refresh()
        except (ValueError,TypeError) as exc:messagebox.showerror('Construction layers',str(exc),parent=win)
    def create():
        n=simpledialog.askstring('New layer','Layer name:',parent=win)
        if n is not None:change('Create construction layer',lambda loc:selected_layer.__setitem__(0,layers.add(loc,n)))
    def rename():
        old=selected_layer[0];n=simpledialog.askstring('Rename layer','Layer name:',initialvalue=old,parent=win)
        if n is not None:change('Rename construction layer',lambda loc:selected_layer.__setitem__(0,layers.rename(loc,old,n)))
    def delete():
        n=selected_layer[0]
        if n==layers.DEFAULT:return
        if messagebox.askyesno('Remove layer',f'Remove {n}? Objects will remain in Unassigned.',parent=win):
            change('Remove construction layer',lambda loc:(layers.remove(loc,n),selected_layer.__setitem__(0,layers.DEFAULT)))
    def toggle(k):
        n=selected_layer[0]
        change('Change layer '+k,lambda loc:layers.set_state(loc,n,**{k:not layers.state(loc,n).get(k,k=='visible')}))
    def assign():
        n=selected_layer[0];change('Assign construction layer',lambda loc:layers.assign(loc,editor.selected_items(),n))
    def select():
        loc=location()
        if loc is None or busy():return
        keys=[o['slot'] if interior else i for i,o in enumerate(layers.objects(loc)) if layers.name(o)==selected_layer[0] and layers.editable(loc,o)]
        editor.select_many(keys);redraw();refresh()
    for actions in [[('New layer',create),('Rename',rename),('Remove',delete)],[('Show / hide',lambda:toggle('visible')),('Lock / unlock',lambda:toggle('locked')),('Assign selection',assign),('Select layer objects',select)]]:
        bar=ttk.Frame(frame);bar.pack(fill='x',pady=(6,0))
        for label,fn in actions:ttk.Button(bar,text=label,command=fn).pack(side='left',padx=(0,4),expand=True,fill='x')
    ttk.Label(frame,textvariable=status).pack(anchor='w',pady=(8,0))
    ttk.Button(frame,text='Refresh from editor',command=refresh).pack(anchor='e')
    win.bind('<FocusIn>',lambda e:refresh() if e.widget==win else None)
    refresh();return win
