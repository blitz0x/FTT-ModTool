"""Detached in-memory history. Never serialize/compress an interactive edit.
Immutable strings (including embedded assets) are shared; mutable data is detached.
"""
from dataclasses import dataclass
from copy import deepcopy


def clone(value):
    # Project data is JSON-shaped. Fast paths for the large terrain containers.
    if type(value) is dict:
        return {k:clone(v) for k,v in value.items()}
    if type(value) is list:
        if not value or all(type(v) is int for v in value):return value.copy()
        return [clone(v) for v in value]
    if type(value) in (str,int,float,bool,type(None)):return value
    return deepcopy(value)


def clone_field(key,value):
    # Valid world terrain rows contain immutable ints, paint weights are flat dicts.
    # Avoid a Python recursion/type-check for every vertex when detaching autosaves.
    if key=='heights':
        from paged_terrain import PagedTerrain
        if isinstance(value,PagedTerrain):return value.snapshot()
    if key=='heights' and isinstance(value,list):return [row.copy() if type(row) is list and all(type(v) is int for v in row[:1]) else clone(row) for row in value]
    if key=='paint' and isinstance(value,dict):return {k:v.copy() if type(v) is dict else clone(v) for k,v in value.items()}
    return clone(value)


def clone_world(data):
    return {k:({slot:clone_world(v) for slot,v in value.items()} if k=='other_worlds' else clone_field(k,value)) for k,value in data.items()}


def clone_session(data):
    return {k:clone_world(v) if k=='world' else clone(v) for k,v in data.items()}


def local(world,slot):
    return vars(world) if slot==world.world_slot else world.other_worlds[str(slot)]

@dataclass(frozen=True)
class FieldHistory:
    slot: int
    fields: dict
    shared: dict

    @classmethod
    def capture(cls,w,slot,fields,shared=()):
        data=local(w,slot)
        return cls(slot,{k:clone_field(k,data[k]) for k in fields},{k:clone(getattr(w,k)) for k in shared})

    def changed(self,w):
        data=local(w,self.slot)
        return any(data[k]!=v for k,v in self.fields.items()) or any(getattr(w,k)!=v for k,v in self.shared.items())

    def swap(self,w):
        current=self.capture(w,self.slot,self.fields,self.shared)
        local(w,self.slot).update({k:clone_field(k,v) for k,v in self.fields.items()})
        vars(w).update(clone(self.shared))
        return current

@dataclass
class TerrainStrokeHistory:
    """Sparse first-touch journal, one entry per gesture; no landscape copy at click."""
    slot: int
    field: str
    before: dict

    def remember(self,key,value):
        if key not in self.before:self.before[key]=clone(value)

    def get(self,data,key):
        return data[key[0]][key[1]] if self.field=='heights' else data.get(key)

    def finish(self,w):
        data=local(w,self.slot)[self.field]
        self.before={k:v for k,v in self.before.items() if self.get(data,k)!=v}
        return bool(self.before)

    def swap(self,w):
        data=local(w,self.slot)[self.field];reverse=TerrainStrokeHistory(self.slot,self.field,{})
        for k,v in self.before.items():
            reverse.remember(k,self.get(data,k))
            if self.field=='heights':data[k[0]][k[1]]=v
            elif v is None:data.pop(k,None)
            else:data[k]=clone(v)
        return reverse

@dataclass(frozen=True)
class RecordRegistryHistory:
    registry: dict
    catalogs: dict

    @classmethod
    def capture(cls,w):
        from multiworld import worlds
        return cls(clone(w.record_registry),{slot:clone(v.custom_records) for slot,v in worlds(w).items()})

    def swap(self,w):
        current=self.capture(w)
        if set(current.catalogs)!=set(self.catalogs):raise ValueError('Project locations changed since record transaction')
        for slot,catalog in self.catalogs.items():local(w,slot)['custom_records']=clone(catalog)
        w.record_registry=clone(self.registry)
        return current

@dataclass(frozen=True)
class ProjectFieldsHistory:
    """Multi-location transaction journal; captures only affected fields."""
    locations: dict
    shared: dict

    @classmethod
    def capture(cls,w,locations,shared):
        return cls({slot:{key:clone_field(key,local(w,slot)[key]) for key in keys} for slot,keys in locations.items()}, {key:clone(getattr(w,key)) for key in shared})

    @classmethod
    def difference(cls,w,candidate):
        from multiworld import META
        slots={w.world_slot,*map(int,w.other_worlds)}
        if w.world_slot!=candidate.world_slot or slots!={candidate.world_slot,*map(int,candidate.other_worlds)}:raise ValueError('Scoped edit cannot change the exterior structure.')
        fields={slot:[key for key,value in local(w,slot).items() if key not in META and value!=local(candidate,slot)[key]] for slot in slots}
        shared=[key for key in META-{'world_slot','other_worlds','world_allocations'} if getattr(w,key)!=getattr(candidate,key)]
        return cls.capture(w,{slot:keys for slot,keys in fields.items() if keys},shared)

    def changed(self,w):
        return any(local(w,slot)[key]!=value for slot,fields in self.locations.items() for key,value in fields.items()) or any(getattr(w,key)!=value for key,value in self.shared.items())

    def swap(self,w):
        current=self.capture(w,self.locations,self.shared)
        for slot,fields in self.locations.items():local(w,slot).update({key:clone_field(key,value) for key,value in fields.items()})
        vars(w).update(clone(self.shared))
        return current
