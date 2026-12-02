"""Searchable vanilla placement catalog. Categories are inferred, not game metadata."""
from core import BASE_TYPES
import re

CATEGORIES = ('Search all', 'Custom objects', 'Buildings & structures', 'Roads & bridges', 'Rocks & terrain',
              'Trees & plants', 'Doors', 'Furniture', 'Containers', 'Lights', 'Interactive',
              'Clutter & props', 'Actors & encounters', 'Other statics', 'Favorites', 'Recently used')
PAGE_SIZE = 60
RULES = (
    ('Roads & bridges', ('road','highway','bridge','sidewalk','pavement','asphalt','railroad','traintrack','overpass','street')),
    ('Trees & plants', ('tree','bush','shrub','cactus','yucca','plant','grass','fern','vegetation','flower','sagebrush')),
    ('Rocks & terrain', ('rock','boulder','cliff','canyon','landscape','mountain','crater','rubble','stalag','terrain')),
    ('Buildings & structures', ('building','architecture','house','shack','wall','roof','floor','ceiling','stairs','stair','fence','gate','bunker','vault','warehouse','hut','tent','pillar','column','window','foundation','platform','structure','facade','doorframe','room','industrial','interior','exterior')),
    ('Clutter & props', ('clutter','prop','debris','junk','barrel','crate','vehicle','carwreck','truck','sign','poster','bottle','desk','table','chair','bench','shelf','shelves','cabinet','appliance','machine','equipment','bed','sofa','couch','pipe','vent')),
)


def classify(e):
    if e.typ in ('NPC_','CREA','LVLN','LVLC'):return 'Actors & encounters'
    fixed = {'DOOR':'Doors','TREE':'Trees & plants','FURN':'Furniture','CONT':'Containers','LIGH':'Lights','ACTI':'Interactive','TERM':'Interactive'}
    if e.typ in fixed: return fixed[e.typ]
    text = (e.edid+' '+e.name+' '+e.model).lower()
    for category, words in RULES:
        if any(w in text for w in words): return category
    return 'Other statics'


def helper(e):
    text = (e.edid+' '+e.model).lower().replace('\\','/')
    return (e.edid.lower().startswith(('1stperson','firstperson','3rdperson','thirdperson','xmarker','cocmarker','editor','testmarker'))
            or any(w in text for w in ('/1stperson','/firstperson','/markers/','/editor/','invisiblewall','collisionmarker','navmeshmarker')))


class Catalog:
    def __init__(self, master):
        self.rows = []
        for e in master.entries.values():
            from ftt.actors.actor_placement import placeable
            if not placeable(e): continue
            self.rows.append((e, classify(e), helper(e), (e.edid+' '+e.name+' '+e.model+' '+getattr(e,'source','')+f' {e.typ} {e.id:08X}').lower()))
        self.rows.sort(key=lambda r:(r[0].edid.lower(),r[0].id))

    def search(self, query='', category='Search all', show_helpers=False, favorites=(), recent=()):
        q=query.strip().lower(); words=re.sub(r'\b0x(?=[0-9a-f]{8}\b)', '', q).split()
        if category=='Search all' and not q: return []
        fav=set(favorites); order={v:i for i,v in enumerate(recent)}
        result=[]
        for e,cat,hidden,hay in self.rows:
            if hidden and not show_helpers: continue
            if category=='Favorites' and e.id not in fav: continue
            if category=='Recently used' and e.id not in order: continue
            if category=='Custom objects' and e.source!='Custom project objects':continue
            if category not in ('Search all','Favorites','Recently used','Custom objects') and cat!=category: continue
            if all(w in hay for w in words): result.append(e)
        if q:
            def rank(e):
                ed=e.edid.lower(); name=e.name.lower(); fid=f'{e.id:08x}'
                return (0 if q in (ed,name,fid,'0x'+fid) else 1 if ed.startswith(q) or name.startswith(q) else 2 if q in ed or q in name else 3,ed,e.id)
            result.sort(key=rank)
        elif category=='Recently used': result.sort(key=lambda e:order[e.id])
        return result
