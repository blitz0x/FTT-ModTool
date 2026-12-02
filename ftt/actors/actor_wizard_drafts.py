"""Project-local checkpoints for new NPC, merchant and companion forms.

Capture the authoring fields, not a partially validated NPC record. Voice
controls retain their dictionary identities so resumed recordings stay playable.
"""
from copy import deepcopy
import hashlib
import tkinter as tk
from tkinter import ttk
from wizard_drafts import DraftControls, canonical
from narrative import state


def values(group):
    return {k:v.get() for k,v in group.items()}


def apply(group, saved):
    if set(group)!=set(saved):raise ValueError('Draft fields do not match this editor version.')
    for k,v in group.items():v.set(saved[k])


def no_recording(d):
    if any(c.recorder is not None for p in (d.roles_panel,d.services_panel) for c in p.voice_controls.values()):
        raise ValueError('Stop recording before saving or resuming a draft.')


def capture(d):
    no_recording(d)
    r,s=d.roles_panel,d.services_panel
    return deepcopy(dict(fields=values(d.vars),location=d.locations.get(d.get('location')),confirmed_location=getattr(d,'confirmed_visual_location',None),pending_location=getattr(d,'pending_location_choice',None),outfit=d.outfit_ids,
        inventory=dict(mode=d.inventory_panel.mode.get(),rows=d.inventory_panel.rows),
        stats=dict(mode=d.stats_panel.mode.get(),fields=values(d.stats_panel.vars)),
        behavior=dict(mode=d.behavior_panel.mode.get(),fields=values(d.behavior_panel.vars)),
        factions=d.faction_panel.rows,replace_factions=d.replace_factions.get(),schedule=d.schedule_panel.rows,
        links=d.actor_links_panel.data,
        roles=dict(enabled=r.enabled.get(),companion=r.companion_enabled.get(),prompt=r.prompt.get(),response=r.response.get(),flags=values(r.flags),rows=r.rows,hours=r.hours,distance=r.distance.get(),lines={k:[v.get() for v in vs] for k,vs in r.companion_lines.items()},conditions=r.recruit_conditions,recordings=r.recordings),
        services=dict(enabled=values(s.enabled),entries={k:values(v) for k,v in s.entries.items()},recordings=s.recordings,custom_rows=s.custom_rows,custom_prompt=s.custom_prompt.get(),custom_response=s.custom_response.get(),custom_audio=s.custom_audio),
        detailed=d.detailed.get() if hasattr(d,'detailed') else None))


def restore(d, data):
    no_recording(d)
    loc=data['location'];loc=tuple(loc) if loc is not None else None
    if loc is not None and loc not in d.project_locations.values() and not (loc[0]==-1 and loc[1] in d.original_catalog):
        raise ValueError('The saved placement location is no longer available.')
    fields=dict(data['fields']);fields['location']='Not placed'
    # Restore identity first. Its refresh deliberately resets inherited defaults.
    if not d.guided:d.toggle_guide()
    d.guide_show(0)
    apply(d.vars,fields);d.update_npc_origin()
    d.outfit_ids=deepcopy(data['outfit']);d.vars['outfit_mode'].set(fields['outfit_mode'])
    if loc is not None and loc not in d.locations.values():
        label,typ,*_=d.original_catalog[loc[1]]
        d.locations[f'Original {typ.lower()} · {label} [{loc[1]:08X}]']=loc
        d.placement_widgets[0].configure(values=list(d.locations))
    d.vars['location'].set(next(k for k,v in d.locations.items() if v==loc))
    d.confirmed_visual_location=tuple(data['confirmed_location']) if data.get('confirmed_location') else None
    pending=data.get('pending_location');d.pending_location_choice=(tuple(pending[0]),tuple(pending[1])) if pending else None
    d.inventory_panel.rows=deepcopy(data['inventory']['rows']);d.inventory_panel.mode.set(data['inventory']['mode']);d.inventory_panel.refresh()
    for panel,key in ((d.stats_panel,'stats'),(d.behavior_panel,'behavior')):
        panel.mode.set(data[key]['mode']);apply(panel.vars,data[key]['fields'])
        if key=='stats':panel.last_scaled=panel.vars['scaled'].get()
        panel.update_controls()
    d.faction_panel.rows=deepcopy(data['factions']);d.replace_factions.set(data['replace_factions']);d.faction_panel.refresh()
    d.schedule_panel.rows=deepcopy(data['schedule']);d.schedule_panel.refresh()
    d.actor_links_panel.data=deepcopy(data['links']);d.actor_links_panel.change()
    r,s=d.roles_panel,d.services_panel;v=data['roles']
    for attr,key in [('enabled','enabled'),('companion_enabled','companion'),('prompt','prompt'),('response','response'),('distance','distance')]:getattr(r,attr).set(v[key])
    apply(r.flags,v['flags']);r.rows=deepcopy(v['rows']);r.hours=deepcopy(v['hours']);r.recruit_conditions=deepcopy(v['conditions'])
    for k,vs in r.companion_lines.items():
        for var,text in zip(vs,v['lines'][k]):var.set(text)
    r.recordings.clear();r.recordings.update(deepcopy(v['recordings']));r.refresh_recruitment();r.refresh()
    v=data['services'];apply(s.enabled,v['enabled'])
    for k,vs in s.entries.items():apply(vs,v['entries'][k])
    s.recordings.clear();s.recordings.update(deepcopy(v['recordings']));s.custom_audio.clear();s.custom_audio.update(deepcopy(v['custom_audio']))
    s.custom_prompt.set(v['custom_prompt']);s.custom_response.set(v['custom_response']);s.custom_rows=deepcopy(v['custom_rows']);s.custom_list.delete(0,'end')
    for row in s.custom_rows:s.custom_list.insert('end',row['name']+(' · voice recorded' if 'voice_audio' in row else ''))
    for panel in (r,s):
        for control in panel.voice_controls.values():control.refresh()
    if data['detailed'] is not None:d.detailed.set(data['detailed'])
    d.refresh_outfit();d.update_visual_original();d.guide_show(0)
    if hasattr(d,'refresh_personality'):d.refresh_personality();d.refresh_life_summary()


def context(d):
    # Reject incompatible project changes instead of mapping stale quest or
    # record references to unrelated content. Original cell selections are
    # checked independently when restoring.
    from multiworld import worlds
    from pathlib import Path
    master=Path(d.app.game_master.path)
    stat=master.stat()
    w=d.app.world
    if state(w)!=d.s:raise ValueError("Project characters or quests changed while this wizard was open. Reopen the wizard first.")
    locations=[(i,v.name,v.edid,[(c["slot"],c["name"],c.get("edid")) for c in v.interiors]) for i,v in sorted(worlds(w).items())]
    return dict(narrative=hashlib.sha256(canonical(state(w)).encode()).hexdigest(),
                locations=locations,records=hashlib.sha256(canonical(w.record_registry).encode()).hexdigest(),
                master=[str(master.resolve()),stat.st_size,stat.st_mtime_ns])


def install(d,kind):
    if d.key is not None:return
    d.status=tk.StringVar(d)
    panel=ttk.Frame(d,padding=(10,0,10,4));panel.pack(side='bottom',fill='x',before=d.f)
    d.draft_controls=DraftControls(d,panel,kind,lambda:capture(d),lambda data:restore(d,data),lambda:context(d),subject='character')
    ttk.Label(panel,textvariable=d.status,style='Hint.TLabel',wraplength=710).pack(anchor='w',fill='x')
