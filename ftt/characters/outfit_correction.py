"""NPC-local outfit correction fields in undeformed NIF/world reference coordinates.
A continuous field preserves coincident seams and can be baked by shape_nif.rewrite.
No changes to shared meshes or separate body pieces.
"""
from meshes import normalize
from sculpt import Field, validate as validate_strokes, LIMIT

TOOLS=('Grab','Inflate','Deflate')


def validated(data):
    if not isinstance(data,dict) or len(data)>128:raise ValueError('Invalid outfit correction collection')
    result={}
    for path,strokes in data.items():
        if not isinstance(path,str) or normalize(path)!=path or not path.startswith('meshes/') or not path.endswith('.nif'):raise ValueError('Invalid outfit correction path')
        clean=validate_strokes(strokes)
        if any(s[0]!='Body' or s[1] not in TOOLS for s in clean):raise ValueError('Invalid outfit correction brush')
        if clean:result[path]=clean
    if sum(map(len,result.values()))>2048:raise ValueError('Too many outfit correction dabs (maximum 2048 per NPC)')
    return result


def corrections(c):return getattr(c,'outfit_corrections',{})


def field_for(c,path,cx):
    return Field(corrections(c).get(path,[]),'Body',cx)


def deform(field,reference,base):
    if not field.ops:return base
    return [field.apply(p,q,1.) for p,q in zip(reference,base)]


def carried_paths(c):
    from ftt.characters.outfit_fit import inventory_body_rows
    from ftt.characters.character_preview import outfit_for
    return {o.path for row in inventory_body_rows(c) if (o:=outfit_for(c,row))}
