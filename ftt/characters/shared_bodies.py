"""Project-wide body shape presets. Shared NIF paths, not NPC or race overrides."""
from ftt.characters.body_studio import SLIDERS, preset, shape_frames, is_body
from ftt.projects.project_characters import enc, dec, key
from meshes import MeshLibrary, normalize

SEXES=('male','female')

def settings(c):
    return preset({k:v for k,v in c.shape_values.items() if k in SLIDERS},
                  {k:v for k,v in c.shape_regions.items() if k in SLIDERS},
                  [m for m in c.shape_masks if m[0]=='Body'])

def resources(c):
    return [r for r in c.resources if c.body_mesh_allowed(r) and r.label.split(' mesh')[0] in ('Upper body','Left hand','Right hand')]

def reference(index,root,sex,saved=None):
    from ftt.characters.character_workshop import Character
    if sex not in SEXES:raise ValueError('Unknown body type')
    female=sex=='female';lib=MeshLibrary(root)
    def usable(row):
        if not row or row.typ!='NPC_' or not index.editable(row):return None
        c=Character(index,row,lib)
        if c.female!=female or c.templated or not any(r.label.startswith('Upper body mesh') for r in resources(c)):return None
        return c
    if saved:
        owner,local=saved['reference'].rsplit(':',1)
        c=usable(index.winners.get((owner,int(local,16))))
        if c and sorted({r.path for r in resources(c)})==saved['paths']:return c.row
        raise ValueError('Shared body reference or mesh paths changed. Reset this shared preset before selecting a new reference.')
    # Named vanilla humans with normal race body resources, not arbitrary creatures.
    names=('Sunny Smiles','Trudy','Cass') if female else ('Chet','Joe Cobb','Easy Pete','Doc Mitchell')
    rows=[r for r in index.winners.values() if r.typ=='NPC_' and r.owner=='falloutnv.esm']
    def compact(name):return ''.join(c for c in name.casefold() if c.isalnum())
    for n in names:
        c=usable(next((r for r in rows if compact(n) in (compact(r.name),compact(r.edid))),None))
        if c:return c.row
    raise ValueError('No supported vanilla human reference NPC found for '+sex+'. Load FalloutNV.esm in Game Assets.')

def restore(c,d):
    c.shape_values=dict(d['sliders']);c.shape_regions=dict(d['regions']);c.shape_masks=list(d['masks'])

def capture(c,pieces):
    from shape_nif import rewrite
    d=settings(c);paths=sorted({r.path for r in resources(c)});d.update(reference=key(c),name=c.row.name or c.row.edid,paths=paths,assets={})
    if not d['sliders']:return d
    frames=shape_frames(pieces,d['regions'],d['masks']);frame=frames[0]
    if not frame or not frames[1]:raise ValueError('Reference body and head must both load to calibrate body shape.')
    loaded={p.model_resource.path for p in pieces if p.model_resource and is_body(p)}
    if not paths or not set(paths)<=loaded:raise ValueError('One or more shared body meshes could not be loaded: '+', '.join(set(paths)-loaded))
    for path in paths:
        raw=c.library.read_asset(path);out,n=rewrite(raw,lambda v:frame.deform(v,d['sliders']))
        if n:d['assets'][path]=enc(out)
    if not d['assets']:raise ValueError('No vertices changed. Adjust the sliders or influence regions.')
    return d

def validate(w):
    bodies=w.shared_bodies
    if not isinstance(bodies,dict) or not set(bodies)<=set(SEXES):raise ValueError('Invalid shared body collection')
    for sex,d in bodies.items():
        if not isinstance(d,dict):raise ValueError('Invalid shared body draft')
        p=preset(d['sliders'],d['regions'],d['masks'])
        if not set(p['sliders'])<=set(SLIDERS) or not set(p['regions'])<=set(SLIDERS) or any(m[0]!='Body' for m in p['masks']):raise ValueError('Only body settings are permitted in shared body presets')
        if not isinstance(d.get('paths'),list) or not d['paths'] or len(d['paths'])>3 or not isinstance(d.get('assets'),dict) or not set(d['assets'])<=set(d['paths']):raise ValueError('Invalid shared body mesh list')
        for path in d['paths']:
            if normalize(path)!=path or not path.startswith('meshes/') or not path.endswith('.nif'):raise ValueError('Invalid shared body mesh path')
        if not isinstance(d.get('reference'),str) or not isinstance(d.get('name'),str):raise ValueError('Invalid shared body reference')
        if any(not isinstance(v,str) for v in d['assets'].values()):raise ValueError('Invalid shared body mesh data')
        if bool(p['sliders'])!=bool(d['assets']):raise ValueError('Shared body preset has missing or stale mesh data')
        fits=d.get('outfit_assets',{});report=d.get('outfit_report',{})
        if not isinstance(fits,dict) or len(fits)>MAX_OUTFITS or set(fits)&set(d['paths']) or (fits and not p['sliders']):raise ValueError('Invalid shared outfit collection')
        from mo2_resources import asset_name
        for path,data in fits.items():
            asset_name(path)
            if not path.startswith('meshes/') or not path.endswith('.nif') or not isinstance(data,str):raise ValueError('Invalid shared outfit mesh')
        if sum(len(v) for v in fits.values())>4*((MAX_OUTFIT_BYTES+2)//3)+4*MAX_OUTFITS:raise ValueError('Shared outfit budget exceeded')
        if not isinstance(report,dict) or (report and (not isinstance(report.get('scanned'),int) or not isinstance(report.get('unchanged'),int) or not isinstance(report.get('skipped'),dict) or len(report['skipped'])>MAX_OUTFITS)):raise ValueError('Invalid shared outfit report')
    if len(bodies)==2:
        a,b=(bodies[s] for s in SEXES)
        if (set(a['assets'])|set(a.get('outfit_assets',{})))&(set(b['paths'])|set(b.get('outfit_assets',{}))) or (set(b['assets'])|set(b.get('outfit_assets',{})))&(set(a['paths'])|set(a.get('outfit_assets',{}))):raise ValueError('Male and female reference bodies share a mesh path; independent replacement would affect both. Remove one preset.')

def merge_assets(w,assets):
    validate(w)
    for sex,d in w.shared_bodies.items():
        for path,data in (d['assets']|d.get('outfit_assets',{})).items():
            raw=dec(data)
            if path in assets and assets[path]!=raw:raise ValueError('Shared body conflicts with another character resource: '+path)
            assets[path]=raw
    return assets

# Keep batch resources bounded: the project currently embeds its NIF bytes.
MAX_OUTFIT_BYTES=128*1024*1024
MAX_OUTFITS=4096

def fit_outfits(c,saved,cancel=None,progress=None,*,only_paths=None):
    """Bake shared body-slot equipped models at their existing resource paths.

    No ARMO or NPC records are changed. Skip paths used by both sexes, missing
    files and unsupported meshes; never replace an asset with a failed bake.
    The reference and outfit frames use the same calibration as the preview.
    """
    from copy import deepcopy
    import struct
    from ftt.characters.character_workshop import path_for
    from ftt.characters.character_preview import load_pieces,Piece
    from shape_nif import rewrite
    from meshes import parse_nif
    from mo2_resources import asset_name
    d=deepcopy(saved);d['outfit_assets']={};d['outfit_report']={'scanned':0,'unchanged':0,'skipped':{}}
    if not d['sliders']:return d
    report=d['outfit_report'];skipped=report['skipped'];own=set();other=set();head_flags={};lib=MeshLibrary(c.library.root)
    def check():
        if cancel is not None and cancel.is_set():raise InterruptedError('Outfit fitting canceled; saved project unchanged.')
    for row in c.index.winners.values():
        if row.typ!='ARMO' or not row.top or row.flags&0x20:continue
        check()
        # Source changes are fatal, not a per-asset skip.
        fields=c.index.read(row).fields();flags=fields.get('BMDT',b'')
        try:
            male=path_for(fields.get('MODL',b''),'model');female=path_for(fields.get('MOD3',b''),'model')
        except ValueError:continue
        # Missing female models can fall back to the male path. Treat as ambiguous.
        female=female or male
        if len(flags)<4 or not struct.unpack_from('<I',flags)[0]&4:
            other.update(p for p in (male,female) if p);continue
        selected,opposite=(female,male) if c.female else (male,female)
        if selected:
            own.add(selected);head_flags.setdefault(selected,set()).add(bool(struct.unpack_from('<I',flags)[0]&1))
        if opposite:other.add(opposite)
    if only_paths is not None:own.intersection_update(only_paths)
    if len(own)>MAX_OUTFITS:raise ValueError('Too many shared outfit paths; limit is '+str(MAX_OUTFITS))
    head=[p for p in load_pieces(c)[0] if p.label=='Head']
    if not head:raise ValueError('Reference head is unavailable for outfit calibration.')
    total=0;report['scanned']=len(own)
    for i,path in enumerate(sorted(own),1):
        check()
        if progress:progress(i,len(own),path)
        if path in other or path in d['paths']:
            skipped[path]='Shared between sexes or non-body equipment / reference body; not overwritten';continue
        if len(head_flags[path])>1:
            skipped[path]='Conflicting equipped head-slot usage; cannot calibrate a single preview shape';continue
        try:
            asset_name(path);raw=lib.read_asset(path)
            mesh=parse_nif(raw,character_preview=True)
            frame=shape_frames([Piece('Inventory outfit: shared',mesh)]+([] if True in head_flags[path] else head),d['regions'],d['masks'])[0]
            out,n=rewrite(raw,lambda v:frame.deform(v,d['sliders']))
            if not n:report['unchanged']+=1;continue
            if total+len(out)>MAX_OUTFIT_BYTES:
                skipped[path]='Project outfit resource budget exceeded (128 MiB per sex)';continue
            d['outfit_assets'][path]=enc(out);total+=len(out)
        except (OSError,ValueError,IndexError,struct.error,OverflowError) as exc:skipped[path]=str(exc)[:400]
    check();return d


def retain_outfits(saved,previous):
    """Keep a completed batch only if the body settings and source bytes match."""
    if previous and all(saved.get(k)==previous.get(k) for k in ('sliders','regions','masks','reference','paths','assets')):
        for k in ('outfit_assets','outfit_report'):
            if k in previous:saved[k]=previous[k]
    return saved
