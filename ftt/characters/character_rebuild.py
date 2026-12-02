"""Rebuild a saved appearance without opening the workshop or touching game files.

A detached input is prepared on Tk's thread. The worker only reads source files
and builds bytes; the caller must recheck the live draft before committing.
"""
from copy import copy, deepcopy
from concurrent.futures import Future
from threading import Thread
from pathlib import Path
from ftt.projects.project_characters import capture, restore, validate, dec
from ftt.projects.project_npc_characters import is_project, row_for, configure, verify
from core import walk, fields, string


def prepare(world, key):
    saved = world.project_characters.get(key)
    if saved is None:
        raise ValueError('Select a saved character appearance to rebuild.')
    from ftt.projects.project_characters import retired_model
    if retired_model(saved):raise ValueError('This experimental appearance was retired. Remove it or save a normal appearance in Character Studio.')
    # Strings holding encoded assets are immutable; copy only the draft and NPC.
    saved = deepcopy(saved)
    detached = copy(world)
    detached.project_characters = {key: saved}
    from narrative import state
    detached.narrative = {'npcs': deepcopy(state(world)['npcs'])}
    if is_project(key):
        verify(world, key, saved)
    return detached, saved


def variants(draft):
    if not draft.get('bundle'):
        return {}
    records = list(walk(dec(draft['bundle'])))
    context = [string(b) for k, b in fields(records[0].data()) if k == 'MAST']
    return {r.id & 0xffffff: (r.typ, string(r.fields().get('EDID', b'')).casefold())
            for r in records[1:] if r.id >> 24 == len(context) and r.typ != 'NPC_'}


def rebuild(detached, key, saved, index, master, root):
    from ftt.characters.character_workshop import Character
    from meshes import MeshLibrary
    if is_project(key):
        row = row_for(index, detached, key)
    else:
        owner, local = key.rsplit(':', 1)
        row = index.winners.get((owner, int(local, 16)))
    if not row or row.typ != 'NPC_' or row.source != saved['source']:
        raise ValueError('Saved NPC source no longer resolves to the same record. Reload its original source configuration.')
    c = Character(index, row, MeshLibrary(root), project_template=is_project(key))
    if is_project(key):
        configure(c, detached, master, key)
    restore(c, saved)
    result = capture(c)
    if result.get('error'):
        raise ValueError(result['error'])
    if result['token'] != saved['token']:
        raise ValueError('Rebuild changed the character token.')
    old, new = variants(saved), variants(result)
    # A different type/EDID at an existing local ID could corrupt a live save.
    # Refuse retirements as well: this maintenance operation is not a migration.
    if any(new.get(i) != v for i, v in old.items()):
        raise ValueError('Rebuild would retire or change existing appearance FormIDs. Saved draft retained; review the character in Workshop before publishing to an ongoing save.')
    detached.project_characters = {key: result}
    validate(detached)
    return result


def start(detached, key, saved, index, master, root):
    future = Future()
    def work():
        if not future.set_running_or_notify_cancel():
            return
        try:
            future.set_result(rebuild(detached, key, saved, index, master, root))
        except Exception as exc:
            future.set_exception(exc)
    Thread(target=work, name='CharacterRebuild', daemon=True).start()
    return future


def commit(app, world, master, key, saved, result):
    if app.world is not world or app.game_master is not master or world.project_characters.get(key) != saved:
        raise ValueError('Project, game data or saved appearance changed during rebuild. No changes applied.')
    if is_project(key):
        current = verify(world, key, result)
        result = dict(result, name=current['name'])
    # Source stamps must still match when the worker result is applied.
    paths = {Path(p).name.casefold(): Path(p) for p in list(getattr(master, 'sources', {0: master.path}).values()) + [p for p, _ in getattr(master, 'location_sources', [])]}
    for name, stamp in result.get('sources', {}).items():
        p = paths.get(name)
        if p is None or not p.is_file() or [p.stat().st_mtime_ns, p.stat().st_size] != stamp:
            raise ValueError('Game source changed during rebuild: ' + name)
    candidate = copy(world)
    candidate.project_characters = {key: result}
    validate(candidate)
    return app.commit_character_entry('project_characters', key, result, 'Rebuild character assets')
