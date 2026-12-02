"""Read-only accounting of inline project payloads; no decoding or project writes."""
from collections import Counter
import hashlib


def payloads(value, path=()):
    if isinstance(value, dict):
        for k, v in value.items():
            p = path + (str(k),)
            if isinstance(v, str) and (k in ('bundle', 'archive') or (path and path[-1] in ('assets', 'outfit_assets','maps')) or len(v)>4096):
                yield p,v
            else:
                yield from payloads(v,p)
    elif isinstance(value,(list,tuple)):
        for i,v in enumerate(value):
            p=path+(str(i),)
            if isinstance(v,str) and (len(v)>4096 or (len(path)>=2 and path[-2]=='rows' and i==2 and len(value)==3)):
                yield p,v
            else:
                yield from payloads(v,p)


def analyze(world, control=None):
    groups=Counter(); sizes=Counter(); counts=Counter(); rows=[]; seen=set(); total=unique=0
    for i,(path,value) in enumerate(payloads(world)):
        if control and i%32==0:control.stage('Measuring embedded project assets…')
        h=hashlib.sha256()
        for offset in range(0,len(value),262144):h.update(value[offset:offset+262144].encode('utf-8'))
        digest=h.hexdigest(); n=len(value) # encoded characters, exact bytes for ASCII Base64
        duplicate=digest in seen
        if not duplicate:seen.add(digest);unique+=n
        total+=n; group='/'.join(path[:2]) if len(path)>1 else path[0]
        kind=next((k for k in ('outfit_assets','assets','maps','rows','face_paint_layers','bundle') if k in path),'other')
        groups[group]+=n;sizes[kind]+=n;counts[kind]+=1
        rows.append({'path':'/'.join(path),'encoded_characters':n,'sha256':digest,'duplicate':duplicate})
    return {'inline_payload_characters':total,'unique_payload_characters':unique,'duplicate_payload_characters':total-unique,
            'payload_count':len(rows),'unique_payload_count':len(seen),'by_owner':dict(groups.most_common(100)),
            'by_kind':dict(sizes),'counts_by_kind':dict(counts),'largest_payloads':sorted(rows,key=lambda r:r['encoded_characters'],reverse=True)[:100],
            'note':'Counts are encoded string lengths, not compressed disk size. Duplicate estimates use exact SHA-256 matches; other project metadata is not counted.'}
