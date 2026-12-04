"""Manual runtime evidence, separate from static validation and exported records."""
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
import hashlib
import json

STATUSES = ('Pass', 'Fail', 'Blocked', 'Not applicable')
MAX_RESULTS = 2000

@dataclass(frozen=True)
class Case:
    id: str
    area: str
    title: str
    steps: str
    expected: str


def fingerprint(world):
    """Location-tab invariant; evidence itself must not invalidate the revision."""
    from multiworld import project_content
    content = project_content(vars(world))
    content['shared'].pop('runtime_results', None)
    h = hashlib.sha256()
    for chunk in json.JSONEncoder(sort_keys=True, separators=(',', ':'), ensure_ascii=True).iterencode(content):
        h.update(chunk.encode('ascii'))
    return h.hexdigest()


def cases(source, selected):
    from narrative import state
    from ftt.narrative.quest_rewards import payment
    from export_selection import excluded
    from multiworld import worlds
    from world_gates import gates
    from ftt.travel.door_network import name as location_name
    rows = []
    def add(key, area, title, steps, expected):
        rows.append(Case(key, area, title, steps, expected))
    add('launch','Deployment','Publish and load disposable save',
        'Back up your save. Publish through NVForever, note the plugin/test home and NVForever version, then load a disposable save. Record the actual installed build and save used.',
        'The intended plugin is enabled, the save loads and the intended project content is present.')
    add('selection','Deployment','Selective publishing and dependencies',
        'On a disposable copy, exclude independent content, publish, and check the installed selection. Then attempt to omit a required dependency. Re-enable content and republish.',
        'Independent content is omitted without changing included content; missing dependencies block publication; re-enabled content works.')
    for key, q in sorted(state(selected)['quests'].items()):
        name = q['name']; pay = payment(q,key)
        from narrative import is_background_script
        if is_background_script(q):
            add('script:'+key,'Scripts',name,'Activate the script as configured; observe its intended effects, then save and reload.','Authored behavior executes and persistent state behaves as intended; one-time actions do not repeat.')
            continue
        add('quest:'+key,'Quest',name,
            'Record the starting stage/objectives. Accept the quest, follow each available path, and test completion/failure and save/reload.',
            'Intended dialogue, stages and objectives advance; completed/failed paths remain consistent after reload.')
        if pay is not None:
            xp,caps=pay
            add('reward:'+key,'Rewards',name+' — XP and caps',
                'Record exact XP and caps before and immediately after completion. Repeat the completion dialogue and save/reload; record both deltas again. Avoid unrelated XP or purchases.',
                f'First completion adds exactly {xp} XP and {caps} caps; repeated completion adds neither.')
        else:
            add('reward:'+key,'Rewards',name+' — configured rewards',
                'Check authored reward actions. Record inventory, XP and caps before/after completion and after attempting completion again.',
                'Configured rewards match the authored actions and are not paid again unless intentionally repeatable.')
        if any(o.get('targets') for o in q.get('objectives',[])):
            add('markers:'+key,'Quest',name+' — markers','Activate each marked objective and follow the compass/Pip-Boy marker. Complete the objective.', 'Markers lead to the intended reference or location and clear/advance appropriately.')
    for key,d in sorted(state(selected)['npcs'].items()):
        name=d['name']
        if d.get('clone') and d.get('placement'):
            add('npc:'+key,'NPC',name,'Visit the configured location, inspect appearance and equipment, speak to the NPC, then save/reload.','Independent actor appears in the intended location with configured equipment and dialogue.')
        if d.get('companion'):
            add('companion:'+key,'Companion',name,'Test recruitment before and after any requirements, follow through linked doors, wait and reload while waiting, fight alongside the player, trade, dismiss, reload and recruit again.','Requirements are enforced; waiting, combat, follower commands, inventory and persistent state work without breaking other companions.')
        if d.get('merchant'):
            add('merchant:'+key,'Merchant',name,'Record stock and caps, buy and sell an item, save/reload and reopen barter. If hours are configured, test before opening, during business hours and after closing (including midnight for overnight shops).','Trade availability follows configured hours; stock, prices, caps and persistence match the design. Automatic restocking is not implemented.')
        if d.get('services'):
            add('services:'+key,'Services',name,'Exercise each configured service with sufficient and insufficient caps/requirements. Record balances and effects.','Eligible services apply intended effects and payment once; ineligible attempts are rejected.')
    from ftt.actors.npc_role_voice import topics as role_topics
    for key,q in sorted(state(selected)['quests'].items()):
        if any('voice_audio' in d for d in q['topics'].values()):
            add('voice:quest:'+key,'Audio',q['name']+' — recorded dialogue',
                'Play every recorded line, compare the spoken take to the intended subtitle, inspect lip movement, then save/reload and repeat.',
                'Each intended recording plays for its speaker, with matching lip movement; changed subtitles are reviewed rather than silently replacing recordings.')
    for key,d in sorted(state(selected)['npcs'].items()):
        if list(role_topics(d,key)) or d.get('inherited_voice') or d.get('private_voice'):
            add('voice:npc:'+key,'Audio',d['name']+' — recorded role or inherited lines',
                'Exercise each recorded role or inherited line, inspect speaker, audio and lip movement, then save/reload and repeat.',
                'The intended recorded lines play on the intended NPC with lip movement; other actors remain unaffected.')
    for key,d in sorted(source.project_characters.items()):
        name=d.get('name',key)
        off=excluded(source,'npc:'+key)
        if key.startswith('project:') and off:continue
        add('appearance:'+key,'Appearance',name+(' — restoration' if off else ' — individual appearance'),
            'Load the same backed-up disposable save before and after publishing. Inspect face, body and equipped armor. Save/reload and check again.',
            'Original appearance and default equipment are restored, with enabled global fitted meshes inherited; other NPCs are unaffected.' if off else 'Individual sliders, textures and fitted armor appear correctly and remain after reload.')
        if not key.startswith('project:'):
            add('toggle:'+key,'Restoration',name+' — include/exclude cycle',
                'Use a disposable project copy and ongoing save. Publish included, equip/inspect, exclude and republish, then re-enable and republish. Keep the global body selection fixed. Recovery may reset inventory.',
                'Exclusion removes individual modifications and restores default equipment with enabled global proportions; re-inclusion restores the individual design without losing armor or changing other NPCs.')
    for sex,d in sorted(selected.shared_bodies.items()):
        add('global:'+sex,'Appearance',sex.title()+' — global body and fitted outfits',
            'Inspect multiple ordinary NPCs with different outfits and an individually customized NPC. Change equipped outfits and save/reload.',
            'Ordinary NPCs inherit global proportions and matching fitted armor; isolated individual appearances remain independent.')
    ws=worlds(selected)
    if selected.navi_export and any((w.navigation.get('export') and w.navigation.get('cells')) or any(c.get('navigation_export') or (selected.auto_navigation and c.get('navigation')) for c in w.interiors) for w in ws.values()):
        add('navi-merge','Navigation','NAVI map merging and persistence',
            'Use a disposable profile and save. Publish with experimental NAVI enabled. Test NPC movement in two new cells, an interior and a vanilla location known to have working NPC pathing. Travel away, save/reload, return and repeat. Repeat with another known-good navigation mod enabled. Record plugin order and ESP/ESM status.',
            'New navigation works across tested cells after reload, and existing vanilla and unrelated mod navigation still functions. Any regression blocks runtime acceptance.')
    for slot,w in sorted(ws.items()):
        if w.navigation.get('export') and w.navigation.get('cells'):
            add(f'nav:{slot}','Navigation',f'{w.name} — exterior pathfinding', 'Use a disposable save. Observe an NPC following an authored route across neighboring meshed cells and around obstacles; save/reload and repeat. If testing door-triangle metadata, observe a follower crossing the linked door and returning. Record each tested segment and any stuck actors. Mark door tests blocked if the destination lacks finalized navigation.', 'NPC traverses the tested walkable surface without crossing blocked obstacles; shared borders work. Door traversal requires navigation on both sides and runtime verification.')
        for cell in w.interiors:
            if not (cell.get('navigation_export') or (selected.auto_navigation and cell.get('navigation'))):continue
            add(f'nav-interior:{slot}:{cell["slot"]}','Navigation',f'{cell["name"]} — interior pathfinding',
                'Use a disposable save. Observe an NPC traverse each intended room, ramp and floor transition. If door metadata is enabled, test follower travel through each linked door in both directions and after reload. Mark traversal blocked if either endpoint lacks usable finalized navigation.',
                'NPCs use intended connected walkable surfaces without crossing blocked geometry. Door travel is only accepted after observing both directions in the game.')
        for i,link in enumerate(w.door_links):
            add(f'door:{slot}:{link["a"]}:{link["b"]}','Travel',f'{location_name(w,link["a"][0])} ↔ {location_name(w,link["b"][0])} (doors {link["a"][1]}/{link["b"][1]})', 'Use both connected doors in-game; inspect landing position and facing, then save/reload and return.', 'Both doors lead to the correct locations and safe arrival poses.')
        for g,_,_ in gates(w):
            add(f'gate:{slot}:{g}','Travel',f'{w.name} — original-world entrance {g}', 'Enter from the original world, inspect arrival, and return through the exit. Repeat after reload.', 'Correct reciprocal travel and arrival poses; unrelated original scenery remains intact.')
    for i,link in enumerate(selected.cross_links):
        add(f'cross:{link["a"]}:{link["b"]}','Travel',f'{location_name(ws[link["a"][0]],link["a"][1])} ↔ {location_name(ws[link["b"][0]],link["b"][1])} (doors {link["a"][2]}/{link["b"][2]})', 'Use the linked doors in both directions, check arrival orientation, save/reload and return.', 'Independent locations connect without exterior hierarchy or incorrect arrival.')
    add('travel','Travel','Project-wide door network','Travel through every authored connection, including generated doors and independently published interiors. Record each tested route; mark not applicable if none exist.', 'Every tested door reaches its intended destination, returns correctly and remains usable after reload.')
    return [asdict(c) for c in rows]


def validate_results(rows):
    if not isinstance(rows,list) or len(rows)>MAX_RESULTS:raise ValueError('Invalid runtime evidence collection')
    for r in rows:
        if not isinstance(r,dict) or not isinstance(r.get('case'),dict):raise ValueError('Invalid runtime evidence entry')
        if r.get('status') not in STATUSES:raise ValueError('Invalid runtime evidence outcome')
        for key in ('revision','version','build','actual','utc'):
            if not isinstance(r.get(key),str) or not r[key]:raise ValueError('Invalid runtime evidence '+key)
        for key in ('id','area','title','steps','expected'):
            if not isinstance(r['case'].get(key),str) or not r['case'][key]:raise ValueError('Invalid runtime test case '+key)


def record_result(world, case, revision, version, build, status, actual):
    build=build.strip();actual=actual.strip()
    if not build or len(build)>300:raise ValueError('Enter a test build/profile/save label (1–300 characters).')
    if status not in STATUSES:raise ValueError('Select a runtime outcome.')
    if not actual or len(actual)>4000:raise ValueError('Record the actual observed result or reason (1–4000 characters).')
    if len(world.runtime_results)>=MAX_RESULTS:raise ValueError('Runtime evidence limit reached; retain a backup before removing historical results.')
    entry=dict(case=dict(case), revision=revision, version=version, build=build, status=status, actual=actual,
               utc=datetime.now(timezone.utc).isoformat(timespec='seconds'))
    world.runtime_results=[*world.runtime_results,entry]
    return entry


def latest(results, revision, version, build):
    return {r['case']['id']:r for r in results if r['revision']==revision and r['version']==version and r['build']==build.strip()}


def history_text(results):
    return '\n\n'.join(f"{r['utc']} | {r['status']} | ModTool {r['version']} | {r['build']}\nRevision {r['revision']}\n{r['case']['area']} / {r['case']['title']}\nExpected: {r['case']['expected']}\nObserved: {r['actual']}" for r in reversed(results)) or 'No manual runtime evidence recorded.'
