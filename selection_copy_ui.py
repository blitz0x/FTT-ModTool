"""Arm a geometry-only placement from the current scene selection.

Use the existing reference-copy pipeline so the destination, source validation,
preview transform and undo rules remain identical to reference browsing.
"""
from reference_scene import arm_copy, copy_shape
from dark_dialogs import messagebox


def selected_source(editor):
    items=editor.selected_items()
    if len(items)!=1:return None
    o=items[0]
    if 'ref' in o and (not o.get('movable') or o.get('disabled')):return None
    return o


def available(editor):
    app=getattr(editor,'app',editor);o=selected_source(editor)
    if getattr(editor,'embedded',True) is False or not o or not app.game_master:return False
    try:copy_shape(o,app.game_master)
    except (ValueError,TypeError,KeyError):return False
    return True


def place_copy(editor):
    app=getattr(editor,'app',editor);ws=app.locations
    active=ws.original_editor.scene if ws.visible_original() else app.interior_window if ws.visible_interior() else app
    if active is not editor or not available(editor):return False
    try:
        source=dict(selected_source(editor));arm_copy(ws,source)
        asset=app.game_master.entries[source['base']]
        editor.asset_detail.set(f'Placement copy · {asset.edid} [{asset.id:08X}]')
        message=f'Place copy: {asset.name or asset.edid} · click to commit · R rotates · Esc cancels'
        (editor.status if editor is app else editor.note if getattr(editor,'assembly_original',False) else editor.info).set(message)
        return True
    except ValueError as exc:
        messagebox.showerror('Place copy',str(exc),parent=editor)
        return False


def build(editor,parent):
    app=getattr(editor,'app',editor)
    b=app.button(parent,'Place copy at cursor',lambda:place_copy(editor));b.pack(fill='x',pady=2)
    app.tooltips.attach(b,'Place another copy with the selected object’s rotation and scale. Click the viewport to commit; door links and reference identity are not copied. Esc cancels.')
    b.state(['disabled']);return b


def refresh(editor):
    if hasattr(editor,'place_copy_button'):
        editor.place_copy_button.state(['!disabled'] if available(editor) else ['disabled'])


def name(master,obj):
    e=master.entries.get(obj['base']) if master and obj else None
    return (e.name or e.edid) if e else f"Asset {obj['base']:08X}" if obj else 'No object selected'
