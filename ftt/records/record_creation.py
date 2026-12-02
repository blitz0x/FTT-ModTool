"""Guided creation from existing top-level base records; never invent layouts."""
import re
from records import valid_name, editable_fields

from ftt.records.record_types import TYPES
TEMPLATE_TYPES={k:v.label for k,v in TYPES.items() if v.duplicate}

def occupied(index,patch,exclude=None):
    if not hasattr(index,'_creation_names'):index._creation_names=frozenset(r.edid.casefold() for r in index.winners.values() if r.edid)
    staged={(e.get('edid') or e.get('changes',{}).get('EDID','')).casefold() for e in patch.data['edits'] if e.get('local')!=exclude or exclude is None}
    return index._creation_names,staged

def suggest_id(index,patch,row):
    if row.offset<0:
        from ftt.records.record_defaults import PRESETS
        stem='FTT_'+re.sub(r'[^A-Za-z0-9_]','',PRESETS[row.typ][0].title())
    else:stem='NVFMT_'+re.sub(r'[^A-Za-z0-9_]','_',row.edid or row.typ).strip('_')
    used=occupied(index,patch);candidate=stem[:64];i=2
    while any(candidate.casefold() in names for names in used):
        suffix='_'+str(i);candidate=stem[:64-len(suffix)]+suffix;i+=1
    return candidate

def check_id(index,patch,name,exclude=None):
    valid_name(name)
    if any(name.casefold() in names for names in occupied(index,patch,exclude)):raise ValueError('Editor ID already exists: '+name)

def template_rows(index,typ,query='',source=''):
    if typ not in TEMPLATE_TYPES:return []
    return sorted((r for r in index.search(query,typ,source) if index.editable(r,True) and r.edid),key=lambda r:(r.edid.casefold(),r.source,r.id))
