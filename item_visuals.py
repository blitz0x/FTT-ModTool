"""Resolve inventory/quest item previews without pretending technical IDs are models."""
from dataclasses import dataclass
from core import Entry, string
from ftt.actors.npc_inventory import catalog, is_project, PROJECT_BASE
from picker_visual import texture_path

@dataclass
class ItemVisual(Entry):
    preview_texture:str|None=None


def item_visual(app, key, name=''):
    if key is None:return None
    master=app.game_master
    try:n=int(key)
    except (TypeError,ValueError):return ItemVisual(0,'MISC','',name or 'Project quest item',source='Project')
    changes={};source=None;template_id=n
    if is_project(n):
        edit=next((e for e in getattr(app.world,'record_registry',{}).get('patch',{}).get('edits',[]) if e.get('local')==n-PROJECT_BASE),None)
        if edit:
            changes=edit.get('changes',{});source='Project';ctx=edit.get('context',[]);original=edit.get('id',0)
            from dlc import SLOTS
            if edit.get('kind')=='duplicate' and original>>24<len(ctx):
                slot=SLOTS.get(ctx[original>>24].lower());template_id=(slot<<24)|(original&0xffffff) if slot is not None else n
    record=catalog(master).get(template_id)
    existing=getattr(master,'entries',{}).get(n)
    if record is None:
        if existing:return existing
        return ItemVisual(n,'ITEM','',name or 'Project item',source='Project' if is_project(n) else 'Game data')
    fields=record.fields();edid=string(fields.get('EDID',b''));label=changes.get('FULL') or string(fields.get('FULL',b'')) or edid or name
    model=changes.get('MODL',string(fields.get('MODL',b'')))
    icon=next((p for tag in ('ICON','MICO') if (p:=texture_path(string(fields.get(tag,b''))))),None)
    # Prefer a real model; inventory icon is the fallback for model-less records.
    return ItemVisual(n,record.typ,changes.get('EDID',edid),label,model,source or (existing.source if existing else 'Game / DLC'),None if model else icon)


def preview_app(owner):
    """Resolve the application for legacy quest pickers without changing their write path."""
    while owner is not None:
        for candidate in (owner,getattr(owner,'app',None),getattr(getattr(owner,'s',None),'app',None)):
            if candidate is not None and hasattr(candidate,'land_for') and hasattr(candidate,'game_master') and hasattr(candidate,'view'):return candidate
        owner=getattr(owner,'master',None)
    return None
