"""Beginner shop presets using verified loaded records and native clock conditions."""
from copy import deepcopy
from core import P
from ftt.actors.npc_roles import CATEGORIES
from ftt.actors.companion_setup import find_record, merge_kit
from ftt.actors.npc_inventory import catalog, MAX_COUNT

# EDIDs are candidates, never assumed to exist. Caps and stock are separate from carried gear.
PRESETS = {
    'General store': (('Food','Chems','Stimpaks','Miscellaneous','Books','Armor','Weapons'), (
        ('ALCH',('Stimpak','StimpakNV'),10), ('ALCH',('PurifiedWater','WaterPurified'),12),
        ('ALCH',('RadAway','RadAwayNV'),5), ('ALCH',('FoodCram','Cram'),8))),
    'Medical supplies': (('Chems','Stimpaks'), (
        ('ALCH',('Stimpak','StimpakNV'),20), ('ALCH',('RadAway','RadAwayNV'),10),
        ('ALCH',('RadX','RadXNV'),8), ('ALCH',('DoctorBag','DoctorsBag'),5))),
    'Weapons and ammunition': (('Weapons','Miscellaneous'), (
        ('WEAP',('WeapNV9mmPistol','WeapNV10mmPistol','Weap10mmPistol'),3),
        ('AMMO',('Ammo9mm','Ammo9mmRound'),100), ('AMMO',('Ammo10mm','Ammo10mmRound'),100),
        ('WEAP',('WeapNVCombatKnife','WeapCombatKnife','WeapNVKnife','WeapKnife'),3))),
    'Food and drink': (('Food','Alcohol'), (
        ('ALCH',('PurifiedWater','WaterPurified'),20), ('ALCH',('FoodCram','Cram'),12),
        ('ALCH',('NukaCola','NukaColaNV'),12), ('ALCH',('Beer','BeerNV'),10))),
    'Custom / keep existing': ((), ()),
}

def starter_stock(master, preset, funds):
    if preset not in PRESETS:raise ValueError('Choose a shop type.')
    if type(funds) is not int or not 0<=funds<=MAX_COUNT:raise ValueError('Shop funds must be a nonnegative integer.')
    categories, specs=PRESETS[preset];items=catalog(master);rows=[];notes=[]
    for typ,names,count in specs:
        n=find_record(items,typ,names)
        if n is None:notes.append('Unavailable: '+names[0]);continue
        rows=merge_kit(rows,[dict(item=n,count=count)])
    if funds:
        n=find_record(items,'MISC',('Caps001',))
        if n is None:notes.append('Caps001 not loaded; add shop funds manually.')
        else:rows=merge_kit(rows,[dict(item=n,count=funds)])
    return rows, sum(CATEGORIES[k] for k in categories), notes

def merge_stock(existing, additions):
    rows=merge_kit(existing,additions)
    if len(rows)>256:raise ValueError('Maximum 256 stock entries.')
    return rows

def validate_hours(hours):
    if not isinstance(hours,list) or len(hours)!=2 or any(type(h) is not int or not 0<=h<24 for h in hours) or hours[0]==hours[1]:
        raise ValueError('Choose different opening and closing hours (00–23).')

def clock_conditions(hours):
    """GetCurrentTime CTDA index 18; overnight uses OR, not AND.
    Format: https://tes5edit.github.io/fopdoc/FalloutNV/Records/Subrecords/CTDA.html
    """
    if hours is None:return []
    validate_hours(hours);a,b=hours
    return [('CTDA',P('<B3xfIIIII',0x60 | int(a>b),float(a),18,0,0,0,0)),
            ('CTDA',P('<B3xfIIIII',0x80,float(b),18,0,0,0,0))]

def business_schedule(hours):
    """At-spawn daily shop activity; other hours remain available for ordinary sandbox."""
    if hours is None:windows=[(-1,24,True)]
    else:
        validate_hours(hours);a,b=hours;windows=[(a,(b-a)%24,True),(b,(a-b)%24,False)]
    return [dict(id=None,type='Work (sandbox)' if offer else 'Sandbox',day=-1,hour=h,duration=n,target=['spawn'],radius=256,services=offer,quest=None,stage=None) for h,n,offer in windows]
