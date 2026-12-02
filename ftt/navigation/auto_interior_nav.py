"""Seed editable navigation for new furnished rooms, never overwrite an existing draft."""
from time import monotonic
from pathlib import Path
from ftt.navigation.interior_navigation import generate,pack_draft,DEFAULT_CLEARANCE,navigation_category


def connected_slots(cell,world):
    if world is None:return ()
    slot=cell['slot'];local=getattr(world,'world_slot',0)
    return tuple({k[1] for l in getattr(world,'door_links',[]) for k in (l['a'],l['b']) if k[0]==slot} |
                 {k[2] for l in getattr(world,'cross_links',[]) for k in (l['a'],l['b']) if tuple(k[:2])==(local,slot)})


def seed(cell,master,world=None,*,load=None,budget=12):
    if cell.get('navigation') or not cell.get('objects') or master is None:
        return 'Existing navigation preserved.' if cell.get('navigation') else 'No furnished geometry to generate navigation from.'
    start=monotonic()
    def expired():return monotonic()-start>=budget
    try:
        if load is None:
            from meshes import MeshLibrary,parse_nif,model_path
            root=getattr(master,'data_dir',None) or Path(master.path).parent
            library=MeshLibrary(root,getattr(world,'variant_assets',None),getattr(world,'pbr_materials',None))
            def load(base):
                e=master.entries.get(base)
                return parse_nif(library.read_asset(model_path(e.model))) if e and e.model else None
        cache={}
        def cached(base):
            if base not in cache:
                try:cache[base]=load(base)
                except (ValueError,OSError,KeyError,EOFError,TypeError):cache[base]=None
            return cache[base]
        def category(base):
            e=master.entries.get(base)
            return navigation_category(e)
        best=None;best_report={}
        for step in (32,64,128):
            # Reserve time for a coarser retry if fine geometry is expensive.
            limit=budget*(.55 if step==32 else .85 if step==64 else 1)
            report={}
            try:draft=generate(cell,cached,category,step=step,clearance=DEFAULT_CLEARANCE,kit_floors=True,report=report,linked_slots=connected_slots(cell,world),cancel=lambda:monotonic()-start>=limit)
            except (InterruptedError,ValueError):
                if best is not None:break
                if expired():raise
                continue
            if best is None or any(f[3] for f in draft['faces']):best=draft;best_report=report
            if any(f[3] for f in draft['faces']):break
        if best is None:return 'Automatic navigation could not be generated. Open Navigation to generate it manually.'
        cell['navigation']=pack_draft(best)
        count=sum(bool(f[3]) for f in best['faces'])
        if not count:return 'No walkable navigation found. Open Navigation to inspect the draft.'
        if best['missing']:return f'Navigation draft created ({count:,} walkable triangles); some models were unavailable. Review before enabling export.'
        # Only opt into native output when the existing native writer accepts the draft.
        from ftt.navigation.interior_nav_export import build
        try:build(cell,getattr(master,'nav_version',12),cancel=expired)
        except (ValueError,InterruptedError,OverflowError):return f'Navigation draft created ({count:,} walkable triangles). Review before enabling export.'
        cell['navigation_export']=True
        cell['navigation_door_links']=getattr(world,'auto_navigation',True)
        return f'Navigation generated ({count:,} walkable triangles) and enabled for publishing. Door links will be finalized automatically when publishing.'+(' Arrival marker is outside walkable coverage; inspect Navigation before playtesting.' if best_report.get('arrival_covered') is False else '')
    except (OSError,ValueError,KeyError,TypeError,InterruptedError,OverflowError):
        return 'Automatic navigation unavailable for this layout. Open Navigation to generate it manually.'
