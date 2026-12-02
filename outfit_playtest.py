"""Inspect actual published armor variants, not guessed FormIDs from the draft."""
from window_policy import EditorWindow
from pathlib import Path
import re, struct
from core import walk, fields, string
from ftt.characters.character_workshop import path_for
from ftt.projects.project_characters import dec
from mo2_resources import checked_path


def _inventory(npc):
    return {struct.unpack_from('<I',b)[0] for k,b in fields(npc.data()) if k=='CNTO' and len(b)==8 and struct.unpack_from('<i',b,4)[0]>0}


def _records(blob,identity,*,draft_base=None):
    rows=list(walk(blob));head=rows[0]
    ctx=tuple(string(b).casefold() for k,b in fields(head.data()) if k=='MAST')
    owner,local=identity.rsplit(':',1)
    if owner=='project':
        # Version 2 bundles use the clone's own identity; older drafts use the seed.
        target=(len(ctx)<<24)|int(local) if draft_base is None else (ctx.index('falloutnv.esm')<<24)|draft_base
    else:
        if owner.casefold() not in ctx:raise ValueError('NPC master missing from plugin')
        target=(ctx.index(owner.casefold())<<24)|int(local,16)
    npc=next((r for r in rows if r.typ=='NPC_' and r.id==target),None)
    return ctx,npc,[r for r in rows if r.typ=='ARMO' and r.id>>24==len(ctx)]


def profile_prefix(profile,plugin):
    from mo2 import profile_lists,read_lines
    _,plugins=profile_lists(profile);enabled={n.casefold() for n,on in plugins if on}
    p=Path(profile)/'loadorder.txt'
    if not p.is_file() or plugin.casefold() not in enabled:return None
    order=[s.strip().lstrip('*').casefold() for s in read_lines(p) if s.strip() and not s.lstrip().startswith('#')]
    order=[n for n in order if n in enabled]
    # No guess if the profile order is incomplete or ambiguous.
    if set(order)!=enabled or len(order)!=len(enabled) or not order or order[0]!='falloutnv.esm':return None
    i=order.index(plugin.casefold())
    return f'{i:02X}' if i<255 else None


class NativePublished:
    """Read-only view of the project's isolated native build."""
    def __init__(self,home):
        self.profile=Path(home)

    def status(self,world):
        import json
        from nvforever_playtest import DirectPlaytest
        from mo2 import profile_lists
        from multiworld import project_edid
        marker=checked_path(self.profile,'.ftt-playtest-home.json')
        if not marker.is_file():raise ValueError('Publish the full project with Playtest project first.')
        metadata=json.loads(marker.read_text(encoding='utf-8'))
        if metadata.get('schema')!=1 or not metadata.get('data'):raise ValueError('Invalid native test home ownership.')
        mods=checked_path(self.profile,'mods')
        backend=DirectPlaytest(self.profile,metadata['data'],'','')
        folder,plugin=backend.target(world,mods)
        owner_path=checked_path(folder,'.nvfmt-owner.json')
        if not owner_path.is_file():raise ValueError('Publish the full project with Playtest project first.')
        owner=json.loads(owner_path.read_text(encoding='utf-8'))
        if owner.get('world')!=project_edid(world) or owner.get('plugin')!=plugin:raise ValueError('Published native plugin identity differs. Republish.')
        for filename in ('modlist.txt','plugins.txt','loadorder.txt'):checked_path(self.profile,filename)
        enabled_mods,plugins=profile_lists(self.profile)
        return (any(n.casefold()==folder.name.casefold() and on for n,on in enabled_mods),
                any(n.casefold()==plugin.casefold() and on for n,on in plugins),folder,plugin)


def published_connection(app, allow_legacy=False):
    from nvforever_playtest import test_home
    from preferences import read_settings
    from mo2 import Connection
    if app.project:
        home=test_home(app.preferences_path,app.project)
        if home.exists():return NativePublished(home)
    if allow_legacy:
        saved=read_settings(app.preferences_path).get('mo2',{})
        if isinstance(saved,dict) and saved.get('executable'):
            return Connection(**{k:saved[k] for k in ('executable','mods','profile','instance','title') if k in saved})
    raise ValueError('Publish the full project with Playtest project first.')


def inspect_published(world,connection,identity):
    saved=world.project_characters.get(identity)
    if not saved:raise ValueError('Save this character to the project first.')
    if saved.get('error'):raise ValueError('Saved character export is blocked: '+saved['error'])
    if not saved.get('bundle'):raise ValueError('No NPC appearance bundle saved. Save the body or outfit edits first.')
    from ftt.projects.project_npc_characters import is_project,verify
    project=is_project(identity)
    current=verify(world,identity,saved) if project else None
    draft_blob=dec(saved['bundle'])
    _,draft_npc,originals=_records(draft_blob,identity,draft_base=current['base'] if project and saved.get('clone_bundle_version')!=2 else None)
    if not draft_npc:raise ValueError('Saved appearance bundle lacks the expected NPC template record. Re-save the character.')
    prefix='NVFMT_'+saved['token']+'_Outfit_'
    wanted={string(r.fields().get('EDID',b'')):r for r in originals if string(r.fields().get('EDID',b'')).startswith(prefix)}
    if not wanted:raise ValueError('No fitted inventory outfits were generated in the saved draft. Reopen the NPC, check body sliders or outfit corrections, and Save to project again. Assign the armor directly in NPC Design > Inventory or Clothing, then reopen Character Workshop and re-save. Try-on outfits, leveled lists and DLC inventory armor are not currently fitted for new project NPCs.')
    on,enabled,folder,plugin=connection.status(world)
    path=checked_path(folder,plugin)
    if not path.is_file():raise ValueError('No published project plugin. Publish the project and enable it first.')
    published_blob=path.read_bytes()
    from original_npcs import override,source_key
    ctx,npc,armors=_records(published_blob,source_key(current) if project and override(current) else identity)
    if not npc:raise ValueError('Published plugin has no record for this NPC. Republish the project.')
    if project and string(npc.fields().get('EDID',b''))!=current['edid']:raise ValueError('Published NPC identity differs from the project. Republish.')
    # Verify the individual race and its private mesh paths, not the global body.
    from ftt.characters.character_variants import race_slots
    rows=list(walk(published_blob));draft_rows=list(walk(draft_blob))
    def race_for(actor,records):
        raw=actor.fields().get('RNAM',b'')
        return next((r for r in records if r.typ=='RACE' and len(raw)==4 and r.id==struct.unpack('<I',raw)[0]),None)
    old_race=race_for(draft_npc,draft_rows);new_race=race_for(npc,rows);body_paths=[]
    if old_race:
        if not new_race or new_race.fields().get('EDID')!=old_race.fields().get('EDID'):raise ValueError('Published NPC is not using its saved private race. Republish.')
        female=bool(npc.fields().get('ACBS',b'\0')[0]&1)
        old_slots={(section,part):path_for(b,'model') for _,section,part,tag,b in race_slots(list(fields(old_race.data())),female) if tag=='MODL'}
        new_slots={(section,part):path_for(b,'model') for _,section,part,tag,b in race_slots(list(fields(new_race.data())),female) if tag=='MODL'}
        for key,model in old_slots.items():
            if not model.startswith('meshes/characters/nvfmt_variants/'+saved['token']+'/'):continue
            if new_slots.get(key)!=model or model not in saved['assets']:raise ValueError('Published private mesh path differs from saved draft: '+model)
            file=checked_path(folder,model)
            if not file.is_file() or file.read_bytes()!=dec(saved['assets'][model]):raise ValueError('Published private mesh is missing or stale: '+model+'. Republish the project.')
            if key[0]=='body':body_paths.append(model)
    refs=[r.id&0xffffff for r in rows if r.typ=='ACHR' and r.id>>24==len(ctx) and r.fields().get('NAME')==struct.pack('<I',npc.id)] if project and not override(current) else []
    found={string(r.fields().get('EDID',b'')):r for r in armors}
    inv=_inventory(npc);draft_inv=_inventory(draft_npc);female=bool(npc.fields().get('ACBS',b'\0')[0]&1);tag='MOD3' if female else 'MODL';results=[]
    for eid,expected in wanted.items():
        r=found.get(eid)
        if not r:raise ValueError('Published plugin lacks '+eid+'. Republish the project.')
        if r.id not in inv or expected.id not in draft_inv:raise ValueError('Fitted armor is not assigned to the NPC base inventory: '+eid)
        d=r.fields();model=path_for(d.get(tag,b''),'model');expected_model=path_for(expected.fields().get(tag,b''),'model')
        if not model or model!=expected_model or model not in saved['assets']:raise ValueError('Published fitted model does not match the saved draft: '+eid)
        file=checked_path(folder,model)
        if not file.is_file() or file.read_bytes()!=dec(saved['assets'][model]):raise ValueError('Published fitted mesh is missing or stale: '+model+'. Republish the project.')
        results.append((string(d.get('FULL',b'')) or eid,r.id&0xffffff,model))
    return {'name':current['name'] if project else saved['name'],'plugin':plugin,'folder':str(folder),'enabled':on and enabled,'prefix':profile_prefix(connection.profile,plugin),'outfits':results,'body_paths':body_paths,'reference_local':refs[0] if len(refs)==1 else None,'project_npc':project}


def commands(local,prefix,reference_local=None):
    if not re.fullmatch(r'[0-9a-fA-F]{2}',prefix or '') or int(prefix,16)==255:raise ValueError('Enter the two-digit plugin load index (00–FE).')
    form=f'{prefix.upper()}{local:06X}'
    select=f'prid {prefix.upper()}{reference_local:06X}\n' if reference_local is not None else ''
    return select+f'getequipped {form}\ngetitemcount {form}\n\nadditem {form} 1\nequipitem {form}\ngetequipped {form}'


def runtime_commands(local,prefix,reference_local=None,mode='inspect'):
    # Reuse strict prefix validation. Never mutate live inventory automatically.
    commands(local,prefix,reference_local)
    form=f'{prefix.upper()}{local:06X}'
    select=f'prid {prefix.upper()}{reference_local:06X}\n' if reference_local is not None else ''
    if mode=='inspect':return select+f'showinventory\ngetitemcount {form}\ngetequipped {form}'
    if mode=='add':return select+f'additem {form} 1\ngetitemcount {form}'
    if mode=='equip':return select+f'equipitem {form}\ngetequipped {form}\nshowinventory'
    if mode=='reset':return select+f'resetinventory\nshowinventory\ngetitemcount {form}\ngetequipped {form}'
    raise ValueError('Unknown diagnostic mode')


def show(app,parent,identity):
    import tkinter as tk
    from tkinter import ttk
    from dark_dialogs import messagebox
    from preferences import read_settings
    from mo2 import Connection
    try:
        try:connection=published_connection(app)
        except ValueError:
            saved=read_settings(app.preferences_path).get('mo2',{})
            if not isinstance(saved,dict) or not saved.get('executable') or not messagebox.askyesno('Optional MO2 compatibility','No native test home exists. Inspect the previously configured MO2 build instead?',parent=parent):raise
            connection=published_connection(app,allow_legacy=True)
        report=inspect_published(app.world,connection,identity)
    except Exception as exc:messagebox.showerror('Outfit playtest',str(exc),parent=parent);return
    d=EditorWindow(parent);d.title('Outfit playtest — '+report['name']);d.geometry('780x640');d.minsize(570,440)
    f=ttk.Frame(d,padding=12);f.pack(fill='both',expand=True)
    ttk.Label(f,text='Saved & published outfit verification',style='Section.TLabel').pack(anchor='w')
    ttk.Label(f,text=f"{report['plugin']} • fitted model files and NPC base inventory verified"+(' • profile enabled' if report['enabled'] else ' • WARNING: mod or plugin not enabled'),wraplength=680,style='Hint.TLabel').pack(fill='x',pady=5)
    ttk.Label(f,text='Use a disposable test save. Existing saves can retain old equipped items. '+('The prid command selects the published project actor reference; confirm the selected NPC.' if report['reference_local'] is not None else 'Open the console and click this NPC (not the player).')+' Start with Inspect. If count is zero, use Add missing. If present but not equipped, use Equip fitted. Reset inventory is optional and discards runtime inventory changes; use only on a disposable save. Run each line separately and confirm the selected actor.',wraplength=680).pack(fill='x',pady=5)
    row=ttk.Frame(f);row.pack(fill='x',pady=4);ttk.Label(row,text='Outfit').pack(side='left');opts=report['outfits'];selection=tk.StringVar(d,value=f'{opts[0][0]} [{opts[0][1]:06X}]');combo=ttk.Combobox(row,state='readonly',textvariable=selection,values=[f'{n} [{i:06X}]' for n,i,p in opts]);combo.current(0);combo.pack(side='left',fill='x',expand=True,padx=6);combo.bind('<MouseWheel>',lambda e:'break')
    row=ttk.Frame(f);row.pack(fill='x',pady=4);ttk.Label(row,text='Plugin load index (hex)').pack(side='left');v=tk.StringVar(d,value=report['prefix'] or '');ttk.Entry(row,textvariable=v,width=5).pack(side='left',padx=6);ttk.Label(row,text='Confirm against the active game load order before use.',style='Hint.TLabel').pack(side='left')
    mode=tk.StringVar(d,value='inspect');modebar=ttk.Frame(f);modebar.pack(fill='x',pady=4)
    for value,label in [('inspect','Inspect'),('add','Add missing (count 0)'),('equip','Equip fitted'),('reset','Reset inventory (test save only)')]:ttk.Radiobutton(modebar,text=label,value=value,variable=mode).pack(side='left',padx=4)
    detail=tk.StringVar(d);ttk.Label(f,textvariable=detail,wraplength=680,style='Hint.TLabel').pack(fill='x',pady=4)
    t=tk.Text(f,height=8,bg='#10151b',fg='#dce4ed',insertbackground='#dce4ed',wrap='word');t.pack(fill='both',expand=True)
    def refresh(*_):
        i=max(0,combo.current());name,local,model=opts[i];detail.set(model+f" • {len(report['body_paths'])} individual reference-body mesh(es) verified")
        try:result=runtime_commands(local,v.get().strip(),report['reference_local'],mode.get())
        except ValueError as e:result=str(e)
        t.configure(state='normal');t.delete('1.0','end');t.insert('1.0',result);t.configure(state='disabled')
    combo.bind('<<ComboboxSelected>>',refresh);v.trace_add('write',refresh);mode.trace_add('write',refresh);refresh()
    footer=ttk.Frame(f);footer.pack(fill='x',pady=(6,0));ttk.Button(footer,text='Close',command=d.destroy).pack(side='right');
    def copy_report():
        name,local,model=opts[max(0,combo.current())];data=f"{report['name']}\n{report['plugin']} • {name} • local {local:06X}\n{report['folder']}\n{model}\nPrivate body meshes: "+(', '.join(report['body_paths']) or 'none')+'\n'+t.get('1.0','end-1c');d.clipboard_clear();d.clipboard_append(data)
    ttk.Button(footer,text='Copy report',command=copy_report).pack(side='right',padx=4)
    def export_diagnostics():
        from tkinter import filedialog
        from outfit_diagnostics import collect,write_bundle
        try:
            data,files=collect(app.world,connection,identity,getattr(parent,'character',None))
            target=filedialog.asksaveasfilename(parent=d,title='Export outfit diagnostic bundle',defaultextension='.zip',filetypes=[('ZIP archive','*.zip')],initialfile='outfit_diagnostics.zip')
            if target:write_bundle(target,data,files);messagebox.showinfo('Outfit diagnostics','Diagnostic archive saved. It contains the published ESP, generated meshes and geometry comparison report, not the whole project.',parent=d)
        except Exception as e:messagebox.showerror('Outfit diagnostics',str(e),parent=d)
    ttk.Button(footer,text='Export diagnostics…',command=export_diagnostics).pack(side='right',padx=4)
    ttk.Label(footer,text='If fitted armor is equipped but looks unchanged, export diagnostics and capture the console results.',style='Hint.TLabel',wraplength=270).pack(side='left')
