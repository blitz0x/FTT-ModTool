"""Audit direct NPC appearance exclusions without mutating game saves or base files."""
import re
from core import walk, fields, string
from export_selection import excluded


def direct_exclusions(w):
    from ftt.projects.project_characters import active_drafts
    drafts={k:d for k,d in active_drafts(w).items()
            if not k.startswith('project:') and excluded(w,'npc:'+k)}
    for d in drafts.values():
        if not re.fullmatch(r'[a-f0-9]{12}',d.get('token','')):raise ValueError('Invalid excluded character token')
    return drafts


def selection_stamp(w):
    from export_selection import canonical
    return sorted({canonical(k) for k in w.export_exclusions})


def audit(w,blob,assets):
    """Check the final plugin and resource names, rather than just draft filtering."""
    drafts=direct_exclusions(w)
    if not drafts:return []
    rows=list(walk(blob));ctx=[string(b).casefold() for k,b in fields(rows[0].data()) if k=='MAST']
    npcs={r.id for r in rows if r.typ=='NPC_'}
    variants={string(r.fields().get('EDID',b'')).casefold() for r in rows if r.typ in ('RACE','ARMO','HAIR','EYES')}
    paths={p.casefold() for p in assets};result=[]
    for identity,d in drafts.items():
        owner,local=identity.rsplit(':',1);token=d['token'].casefold()
        if owner.casefold() in ctx and ((ctx.index(owner.casefold())<<24)|int(local,16)) in npcs:
            raise ValueError(f"{d['name']}: excluded NPC override is still in the built plugin.")
        if any(e.startswith('nvfmt_'+token+'_') for e in variants) or any('/nvfmt_variants/'+token+'/' in p for p in paths):
            raise ValueError(f"{d['name']}: excluded private appearance resources are still in the built mod.")
        result.append(d['name'])
    return result


def describe(w,m=None):
    """Explain expected fallback. Official base inventory is not live save inventory."""
    from ftt.actors.npc_inventory import rows_from_parts, catalog
    from ftt.characters.character_workshop import path_for
    out=[]
    for identity,d in direct_exclusions(w).items():
        owner,local=identity.rsplit(':',1)
        r=getattr(m,'npc_records',{}).get(int(local,16)) if owner.casefold()=='falloutnv.esm' else None
        line=f"{d['name']}: individual appearance and fitted armor omitted."
        if r is not None:
            flags=r.fields().get('ACBS',b'');sex='female' if flags and flags[0]&1 else 'male'
            preset=w.shared_bodies.get(sex,{}) if not excluded(w,'shared:'+sex) else {}
            line+=f" Global {sex} body {'included (applies to shared mesh paths)' if preset.get('assets') else 'not included'}."
            armor=[]
            for row in rows_from_parts(fields(r.data())):
                a=catalog(m).get(row['item'])
                if not a or a.typ!='ARMO':continue
                tags=a.fields();label=string(tags.get('FULL',b'')) or string(tags.get('EDID',b'')) or f"{row['item']:08X}"
                try:
                    path=path_for(tags.get('MOD3' if sex=='female' else 'MODL',b''),'model')
                    if not path and sex=='female':path=path_for(tags.get('MODL',b''),'model')
                except ValueError:path=None
                armor.append(label+(' (global fitted mesh)' if path in preset.get('outfit_assets',{}) else ' (source mesh unless another mod replaces it)'))
            if armor:line+=' Official base armor: '+', '.join(armor)+'.'
            if int(local,16) in getattr(m,'npc_override_sources',{}):line+=' A later loaded NPC override also exists; official base inventory is not necessarily the winner.'
        else:line+=' Shared body/outfit resources may still apply; source inventory not available in this index.'
        out.append(line)
    if out:out.append('Publish & launch through MO2 to restore default appearance and inventory in ongoing saves. MO2 updates preserve neutral compatibility IDs and install per-save recovery quests for resolved original actor references. The recovery resets the affected NPC inventory once when encountered, so items given to that NPC can be lost. Back up the save first. Global bodies and other mods remain active. Standalone archives omit overrides but do not migrate an installed save.')
    return out


def private_files(w,folder):
    from mo2_resources import checked_path
    result=set()
    for d in direct_exclusions(w).values():
        for root in ('meshes','textures'):
            directory=checked_path(folder,f'{root}/characters/nvfmt_variants/{d["token"]}')
            if directory.is_dir():
                for x in directory.rglob('*'):
                    name=x.relative_to(folder).as_posix()
                    if x.is_file() or x.is_symlink():
                        checked_path(folder,name);result.add(name)
    return result


def check_untracked(w,folder,owner):
    from mo2_resources import owned_assets
    stale=private_files(w,folder)-set(owned_assets(owner))
    if stale:raise ValueError('Untracked private appearance files for an excluded character remain in the development mod. Back up and remove these manually; they are not owned by this build: '+', '.join(sorted(stale)))


def inspect_install(w,connection):
    """Check the actual owned installation, never the live game or its save."""
    import json
    from mo2_resources import checked_path,digest,verify_assets,owned_assets
    on,active,folder,plugin=connection.status(w)
    checked_path(folder.parent,folder.name)
    p=checked_path(folder,plugin);marker=checked_path(folder,'.nvfmt-owner.json')
    if not p.is_file() or not marker.is_file():raise ValueError('No owned published build found. Publish & enable first.')
    owner=json.loads(marker.read_text(encoding='utf8'))
    if owner.get('plugin')!=plugin or digest(p)!=owner.get('sha256'):raise ValueError('Published plugin ownership or hash check failed.')
    verify_assets(folder,owner)
    # Include untracked private files in the audit, without deleting them.
    actual=set(owned_assets(owner))
    actual.update(private_files(w,folder))
    names=audit(w,p.read_bytes(),actual)
    if owner.get('export_selection')!=selection_stamp(w):raise ValueError('The last published selection differs from the current checkboxes or predates selection tracking. Republish to verify it.')
    recovery=''
    for item in owner.get('character_restorations',[]):
        recovery+=f"\n{item['name']}: {item['mode']} • {item['aliases']} default compatibility forms • {item['references']} retained actor recovery quests (revision {item['epoch']}; completion is save-specific)."
        for warning in item.get('warnings',[]):recovery+='\n  '+warning
    return f'{plugin} ({owner.get("scope","unknown")} build): published selection matches; mod {"enabled" if on else "disabled"}, plugin {"enabled" if active else "disabled"}.'+ ('\nVerified omitted: '+', '.join(names)+'.' if names else '')+recovery+'\nThis verifies the owned mod only, not the runtime save or other MO2 mods.'
