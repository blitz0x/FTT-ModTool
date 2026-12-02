"""Companion authoring presets. Resolve equipment against loaded game records;
never fabricate FormIDs or change saved companions without an explicit action."""
from copy import deepcopy
from core import string, U
from ftt.actors.npc_inventory import catalog, item_label, MAX_COUNT

PROFILES = {
    'Friendly traveler': (dict(aggression=0,confidence=2,energy=60,responsibility=70,mood=5,assistance=2), None, 256),
    'Ranged protector': (dict(aggression=0,confidence=3,energy=80,responsibility=80,mood=0,assistance=2), 'FollowersCombatStyleRanged', 384),
    'Close combat protector': (dict(aggression=0,confidence=3,energy=80,responsibility=80,mood=0,assistance=2), 'FollowersCombatStyleMelee', 192),
    'Cautious scout': (dict(aggression=0,confidence=1,energy=65,responsibility=75,mood=0,assistance=2), None, 384),
}
KITS = ('Sidearm + supplies', 'Melee + supplies', 'Healing supplies')

def find_record(records, typ, names):
    for name in names:
        for n,r in records.items():
            if n>>24==0 and r.typ==typ and string(r.fields().get('EDID',b'')).casefold()==name.casefold():
                return n
    return None

def profile(name, styles):
    behavior, style, distance = PROFILES[name]
    n=find_record(styles,'CSTY',(style,)) if style else None
    return dict(behavior),n,distance, bool(style and n is None)

def kit(master,name):
    """Return available rows and notes. Guns only included with verified ammo."""
    items=catalog(master);rows=[];notes=[]
    def add(n,count):
        if n is not None:rows.append(dict(item=n,count=count))
    if name=='Sidearm + supplies':
        n=find_record(items,'WEAP',('WeapNV9mmPistol','WeapNV10mmPistol','Weap10mmPistol'))
        raw=items[n].fields().get('AMMO',b'') if n is not None else b''
        ammo=U('<I',raw)[0] if len(raw)==4 else None
        if ammo in items and items[ammo].typ=='AMMO':add(n,1);add(ammo,120)
        else:notes.append('No supported sidearm with verified ammunition found; choose a weapon and ammo manually.')
    elif name=='Melee + supplies':
        n=find_record(items,'WEAP',('WeapNVCombatKnife','WeapCombatKnife','WeapNVKnife','WeapKnife','WeapNVBaseballBat','WeapBaseballBat'))
        add(n,1)
        if n is None:notes.append('No supported melee weapon found; choose one manually.')
    n=find_record(items,'ALCH',('Stimpak','StimpakNV'))
    add(n,5)
    if n is None:notes.append('Stimpak record not found.')
    return rows,notes

def merge_kit(existing, additions):
    """Keep existing clothing and supplies, ensure minimum kit quantities.
    Reapplying is idempotent, never lowers quantities or duplicates items."""
    rows=deepcopy(existing);by_id={r['item']:r for r in rows}
    for row in additions:
        n=row['item'];count=min(MAX_COUNT,row['count'])
        if n in by_id:by_id[n]['count']=max(by_id[n]['count'],count)
        else:
            r=dict(item=n,count=count);rows.append(r);by_id[n]=r
    return rows

def describe_kit(master,rows,notes):
    items=catalog(master)
    return '\n'.join([*(f"{r['count']} × {item_label(r['item'],items[r['item']]).split(' | ')[0]}" for r in rows),*notes])
