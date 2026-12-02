"""Read-only original-area gate discovery and stable endpoint identities."""
import math
from types import SimpleNamespace
from world_gates import gates
from original_locations import catalog


def local_gates(world, master, cid):
    entry = catalog(master).get(cid)
    if entry is None:
        return []
    xy = entry[2]
    locations=[(world.world_slot,world),*((int(k),SimpleNamespace(name=v["name"],route=v.get("route"),extra_gates=v.get("extra_gates",[]),arrival=v.get("arrival",{}))) for k,v in world.other_worlds.items())]
    return [(slot, gate, w.name, route, arrival)
            for slot, w in sorted(locations)
            for gate, route, arrival in gates(w)
            if (route.get('kind') == 'mojave' and xy is not None and
                (math.floor(route['x']/4096), math.floor(route['y']/4096)) == xy)
            or (route.get('kind') != 'mojave' and xy is None and route['cell'] == cid)]


def gate_label(row):
    slot, gate, name, route, _ = row
    return f'{name} · Entrance {gate+1} [world {slot}]'


def original_cell(master,route):
    if route.get('kind')!='mojave':
        cid=route['cell'];return cid if cid in catalog(master) else None
    xy=(math.floor(route['x']/4096),math.floor(route['y']/4096))
    record=getattr(master,'mojave_cells',{}).get(xy)
    return record.id if record else None
