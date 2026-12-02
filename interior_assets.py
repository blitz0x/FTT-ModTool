"""Interior-specific categories and indexed searching. Names are heuristic, not metadata."""
from asset_browser import helper, classify
from core import BASE_TYPES
import re

INTERIOR_CATEGORIES=('Search all','Custom objects','Floors','Walls','Ceilings & roofs','Doors','Doorways & windows','Stairs & ramps','Rooms & building kits','Pillars & trim','Furniture','Containers','Lights','Clutter & props','Interactive','Actors & encounters','Other assets','Favorites','Recently used')
RULES=(
 ('Doorways & windows',('doorframe','doorway','doorjamb','window','archway','doortrim')),
 ('Stairs & ramps',('stair','ramp','ladder','steps')),
 ('Ceilings & roofs',('ceiling','ceil','roof')),
 ('Floors',('floor','flr','foundation','walkway','catwalk','platform','groundtile')),
 ('Walls',('wall','partition','bulkhead')),
 ('Pillars & trim',('pillar','column','beam','trim','molding','railing','railings')),
 ('Rooms & building kits',('room','hallway','corridor','corner','alcove','interior','vault','bunker','architecture','kit','shack','building','house','tunnel')),
)

def interior_category(e):
    if e.typ in ('NPC_','CREA','LVLN','LVLC'):return 'Actors & encounters'
    if e.typ=='DOOR':return 'Doors'
    if e.typ=='LIGH':return 'Lights'
    if e.typ=='CONT':return 'Containers'
    if e.typ=='FURN':return 'Furniture'
    if e.typ in ('ACTI','TERM'):return 'Interactive'
    text=(e.edid+' '+e.name+' '+e.model.replace('\\','/').split('/')[-1]).casefold()
    # Prefer specific structural piece names over the containing kit/folder.
    for cat,words in RULES:
        if any(w in text for w in words):return cat
    if 'door' in text:return 'Doors'
    if any(w in text for w in ('chair','desk','table','bed','sofa','couch','bench','shelf','cabinet','dresser','furniture','bathtub','toilet')):return 'Furniture'
    cat=classify(e)
    return {'Buildings & structures':'Rooms & building kits','Clutter & props':'Clutter & props','Furniture':'Furniture'}.get(cat,'Other assets')

class InteriorCatalog:
    @classmethod
    def cached(cls,master):
        # Master entries are immutable after indexing. Custom assets get a new
        # attached master, so this cache cannot cross an asset definition change.
        catalog=getattr(master,'_interior_catalog',None)
        if catalog is None or catalog.source_entries is not master.entries:
            catalog=cls(master);master._interior_catalog=catalog
        return catalog
    def __init__(self, master):
        self.source_entries=master.entries;self.rows=[]
        for e in master.entries.values():
            from ftt.actors.actor_placement import placeable
            if not placeable(e):continue
            self.rows.append((e,interior_category(e),helper(e),(e.edid+' '+e.name+' '+e.model+' '+getattr(e,'source','')+f' {e.typ} {e.id:08X}').casefold()))
        self.rows.sort(key=lambda r:(r[0].edid.casefold(),r[0].id))
    def search(self,query,category,favorites=(),recent=(),show_helpers=False):
        q=query.strip().casefold();words=re.sub(r'\b0x(?=[0-9a-f]{8}\b)','',q).split()
        if category=='Search all' and not q:return []
        fav=set(favorites);order={v:i for i,v in enumerate(recent)}
        out=[e for e,cat,hidden,hay in self.rows if (show_helpers or not hidden) and (category=='Search all' or category=='Custom objects' and e.source=='Custom project objects' or category=='Favorites' and e.id in fav or category=='Recently used' and e.id in order or category==cat) and all(w in hay for w in words)]
        if q:out.sort(key=lambda e:(0 if q in (e.edid.casefold(),e.name.casefold(),f'{e.id:08x}',f'0x{e.id:08x}') else 1 if e.edid.casefold().startswith(q) or e.name.casefold().startswith(q) else 2,e.edid.casefold(),e.id))
        elif category=='Recently used':out.sort(key=lambda e:order[e.id])
        return out
