"""Read-only project checks and isolated full archive rehearsal (no GECK/MO2 changes)."""
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
from narrative import state,is_background_script


def inspect(world, master=None, *, rehearse=False):
    """Return issues and build evidence; a successful build is not a runtime test."""
    from runtime_verification import fingerprint,cases
    result={'issues':[], 'build':None, 'checklist':[], 'runtime_cases':[], 'revision':fingerprint(world)}
    def issue(level, area, name, message, kind=None, key=None):
        result['issues'].append(dict(level=level,area=area,name=name,message=str(message),kind=kind,key=key))
    def check(area,name,fn,kind=None,key=None):
        try:return fn()
        except Exception as e:
            issue('Error',area,name,e,kind,key)
            return None
    source=world
    if world.export_exclusions:
        from export_selection import plan
        world,warnings,errors=plan(world,master)
        for msg in warnings:issue('Warning','Export selection','Selected content',msg)
        for msg in errors:issue('Error','Export selection','Dependency',msg)
        if errors:return result
    try:world.validate()
    except Exception as e:
        issue('Error','Project','Structure',e)
        return result
    from ftt.projects.project_characters import retired_model
    for identity,d in world.project_characters.items():
        if retired_model(d):issue('Warning','Appearance',d['name'],'Retired experimental appearance is ignored on publish. Remove the saved appearance or save a normal one in Character Studio.')
    for key,a in world.original_areas.items():
        if a.get('landscape',{}).get('vertices'):
            issue('Warning','Landscape',a['name'],'Original terrain height changed. Original navigation meshes, object elevations and distant LOD are not rebuilt; inspect traversal, clipping and seams in NVForever.','location',[-1,int(key)])
            result['checklist'].append(a['name']+': verify original NPC pathfinding, terrain/object alignment and distant terrain.')
        elif a.get('landscape',{}).get('textures'):
            issue('Warning','Landscape',a['name'],'Original base textures changed; distant LOD textures are not regenerated.','location',[-1,int(key)])
    from mod_doctor import terrain_issues,travel_issues,navigation_issues
    result['issues'].extend(terrain_issues(world,master))
    result['issues'].extend(travel_issues(world))
    result['issues'].extend(navigation_issues(world))
    s=state(world);npcs=s['npcs'];quests=s['quests']
    if master is None:issue('Warning','Game data','Masters','Load game data to verify dependencies and rehearse publishing.')
    from ftt.actors.npc_factions import warnings as faction_warnings
    from ftt.actors.npc_inventory import conflicts
    from ftt.actors.npc_schedule import warnings as schedule_warnings
    from ftt.narrative.dialogue_graph import warnings as graph_warnings
    from ftt.narrative.quest_rewards import payment,plan
    streams=[r for q in quests.values() for d in q['topics'].values() for r in d.get('actions',[])]
    streams += [r for q in quests.values() for row in q.get('stages',[]) for r in row.get('actions',[])]
    streams += [r for q in quests.values() for r in q.get('script',{}).get('actions',[])]
    streams += [r for d in npcs.values() for rows in d.get('events',{}).values() for r in rows]
    streams += [r for d in s.get('object_events',{}).values() for rows in d['events'].values() for r in rows]
    if s.get('object_events'):
        from object_events import objects,label
        from multiworld import worlds
        from world_records import entries_used
        placed={n for a in worlds(world).values() for n in entries_used(a)} | {o['base'] for a in world.original_areas.values() for o in a.get('objects',{}).values()}
        for key,d in s['object_events'].items():
            title=label(objects(world)[key])
            if int(key) not in placed:issue('Warning','Placement',title,'Scripted custom activator has no placed reference. Place it before testing.')
            result['checklist'].append(f'{title}: exercise each attached event ({", ".join(d["events"])}); verify intended repetition and quest effects.')
    from ftt.gameplay.gameplay_safety import warnings as reward_warnings
    for kind,key,name,lines in reward_warnings(s):
        if kind=='quests' and is_background_script(quests[key]):kind='scripts'
        issue('Warning','Rewards',name,'Unconditional reward in a repeating GameMode script (action '+', '.join(map(str,lines))+'). Use Once per saved game, a managed trigger, or an explicit persistent guard if repetition is unintended.','scripts' if kind=='scripts' else kind,key)
    from ftt.actors.npc_placement import height_warning
    placement_terrain_cache={}
    for key,d in npcs.items():
        name=d['name']; location=d.get('placement')
        warning=height_warning(world,location,master,placement_terrain_cache)
        if warning:issue('Warning','Placement',name,warning,'npcs',key)
        if d['clone'] and not location:issue('Warning','Placement',name,'Independent NPC has no placed reference. Place before in-game testing.','npcs',key)
        if master is not None:
            if d['base'] not in getattr(master,'npc_records',{}):issue('Error','Game data',name,'Starting actor record is missing.','npcs',key)
            for msg in check('Factions',name,lambda:faction_warnings(d.get('factions',[]),s,master),'npcs',key) or []:issue('Warning','Factions',name,msg,'npcs',key)
            if d.get('inventory') is not None:
                for msg in check('Equipment',name,lambda:conflicts(d['inventory'],master),'npcs',key) or []:issue('Warning','Equipment',name,'Overlapping armor slots: '+msg,'npcs',key)
        if d.get('schedule'):
            for msg in check('Schedule',name,lambda:schedule_warnings(d,world,master),'npcs',key) or []:issue('Warning','Schedule',name,msg,'npcs',key)
        if d['clone'] and location:result['checklist'].append(f'{name}: locate, confirm appearance/equipment, talk and test behavior.')
        if d.get('merchant'):
            result['checklist'].append(f'{name}: open barter; verify stock, prices, buy/sell and caps.')
            if d['merchant'].get('hours'):
                a,b=d['merchant']['hours'];result['checklist'].append(f'{name}: test trade and generated service topics inside and outside {a:02}:00–{b:02}:00.')
        if d.get('companion'):
            result['checklist'].append(f'{name}: recruit, follow across doors, wait, trade and dismiss.')
            if d['companion'].get('conditions'):
                result['checklist'].append(f'{name}: verify recruitment is unavailable before requirements are met and available afterward; repeat after dismissal.')
                if master is not None:
                    from ftt.narrative.dialogue_conditions import warnings as condition_warnings
                    for msg in condition_warnings(dict(name=name,conditions=d['companion']['conditions']),s,master):issue('Error','Recruitment',name,msg,'npcs',key)
        if d.get('services'):result['checklist'].append(f'{name}: exercise each enabled service and confirm payment/skill limits.')
    for key,q in quests.items():
        name=q['name'];topics=q['topics']
        from native_quest_source import is_native
        background=is_background_script(q)
        if is_native(q):issue('Warning','Scripts',name,'NVForever source compilation required. Validate on the installed engine; fallback does nothing.','scripts' if background else 'quests',key)
        if background:
            result['checklist'].append(f'{name}: verify background behavior, activation and persistent state after save/reload.')
            continue
        for msg in graph_warnings(topics):issue('Warning','Dialogue',name,msg,'quests',key)
        if not topics:issue('Info','Dialogue',name,'No authored dialogue. Verify intended alternate quest entry.','quests',key)
        if topics and not q['start'] and not any(r.get('kind')=='Start quest' and r.get('quest')==key for r in streams):issue('Warning','Quest',name,'Not start-enabled and no authored Start quest action found. External activation not analyzed.','quests',key)
        endings=[r['index'] for r in q['stages'] if r['flag']==1]
        if not endings:issue('Info','Quest',name,'No completion stage defined. This may be intentional for persistent quests.','quests',key)
        for i in endings:
            if not any(r.get('kind')=='Set stage' and r.get('quest')==key and r.get('index')==i for r in streams):issue('Info','Quest',name,f'Completion stage {i} has no authored Set stage action. External triggers not analyzed.','quests',key)
        pay=payment(q,key)
        if pay is not None:
            xp,caps=pay
            stages,_=plan(q,key,s)
            issue('Info','Rewards',name,f'Guided completion: {xp} XP / {caps} caps. '+('Stage-script payment.' if stages else 'Payment remains in guarded dialogue (or no payment configured); inspect alternate completion routes.'),'quests',key)
            result['checklist'].append(f'{name}: record XP/caps before and after completion (configured: {xp} XP / {caps} caps); verify reward cannot be repeated.')
        else:result['checklist'].append(f'{name}: verify acceptance, objectives, completion/failure paths and configured rewards.')
        from ftt.narrative.dialogue_voice import stale
        for t,d in topics.items():
            if 'voice_audio' in d and stale(d):issue('Warning','Audio',name,'Recorded take differs from the current subtitle or speaker. The existing recording will be retained; review or replace it before publishing.','topics',key+':'+t)
            if npcs[d['speaker']]['clone'] and not npcs[d['speaker']].get('placement'):issue('Warning','Dialogue',name,'Speaker is unplaced: '+npcs[d['speaker']]['name'],'topics',key+':'+t)
        if any(o.get('targets') for o in q['objectives']):result['checklist'].append(f'{name}: confirm compass and Pip-Boy objective markers.')
    result['runtime_cases']=cases(source,world)
    if rehearse and master is not None and not any(x['level']=='Error' for x in result['issues']):
        def build():
            from core import export_archive
            # Same full ZIP path as normal publishing, isolated from game/profile and project.
            with TemporaryDirectory(prefix='ftt-readiness-') as tmp:
                return export_archive(deepcopy(source),master,Path(tmp)/'rehearsal.zip')
        report=check('Publish','Full project rehearsal',build)
        if report is not None:
            result['build']=report
            if report.get('navigation_preflight',{}).get('meshes'):
                from ftt.navigation.nav_finalize import format_preflight
                issue('Warning','Navigation','Finalization preflight',format_preflight(report['navigation_preflight']))
            for row in report.get('interior_navigation',[]):
                issue('Warning','Navigation',row['cell'],f"{row['regions']} exact connected regions; {row['triangles']:,} triangles. NAVI and door traversal unverified."+(' Step-compatible draft seams are disconnected in native geometry.' if row['step_seam_warning'] else ''))
            for msg in report.get('navigation_door_warnings',[]):issue('Warning','Navigation','Door landings',msg)
            for msg in report.get('original_navigation_warnings',[]):issue('Warning','Navigation','Original-game arrivals',msg)
            for msg in report.get('map_marker_warnings',[]):issue('Warning','Navigation','Fast travel destinations',msg)
            for msg in report.get('voice_warnings',[]):issue('Warning','Audio','Published assets',msg)
            for msg in report.get('export_warnings',[]):issue('Warning','Export selection','Exported content',msg)
    if result['checklist']:result['checklist'].insert(0,'Use a disposable NVForever save before accepting a quest or changing an existing actor. Publish the full project normally.')
    return result


def format_report(result):
    rows=result['issues'];lines=['FTT ModTool — Project readiness',f"{sum(r['level']=='Error' for r in rows)} errors | {sum(r['level']=='Warning' for r in rows)} warnings | {sum(r['level']=='Info' for r in rows)} notes"]
    build=result['build']
    lines.append('Full archive rehearsal: '+(f"passed — {build['plugin']} ({build['archive_bytes']:,} bytes)" if build else 'not passed / not run'))
    if build and build.get('package_manifest'):
        package=build['package_manifest']
        lines.append('Verified package members: '+str(len(package['files'])))
        lines.append('Required masters: '+', '.join(package['required_masters']))
    lines.append('No runtime behavior is certified by these checks.')
    lines.extend(f"[{r['level']}] {r['area']} / {r['name']}: {r['message']}" for r in rows)
    lines.extend(['','NVForever playtest checklist',*['[ ] '+x for x in result['checklist']]])
    return '\n'.join(lines)
