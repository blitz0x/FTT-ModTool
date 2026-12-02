"""Shared stable routes to project content; no duplicate project state or disk writes."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Target:
    route: tuple
    title: str
    kind: str
    detail: str = ''

    def matches(self, query):
        return all(word in f'{self.title} {self.kind} {self.detail}'.casefold() for word in query.casefold().split())


def targets(app):
    from narrative import state, is_background_script
    from ftt.projects.project_npc_characters import entries, is_project
    from ftt.projects.project_asset_contents import rows
    from ftt.records.record_usage import labels
    w=app.world; result=[]
    for key,label in app.locations.labels().items():
        kind,title=label.split(' · ',1)
        result.append(Target(('location',*key),title,kind,'World Builder'))
    s=state(w)
    for key,d in s['npcs'].items():
        result.append(Target(('narrative','npcs',key),d['name'],'NPC',d['edid']))
    for key,d in s.get('factions',{}).items():
        result.append(Target(('narrative','factions',key),d['name'],'Faction',d['edid']))
    for key,q in s['quests'].items():
        script=is_background_script(q)
        result.append(Target(('script',key) if script else ('narrative','quests',key),q['name'],'Gameplay script' if script else 'Quest',q['edid']))
        for t,d in q['topics'].items():
            result.append(Target(('narrative','topics',key+':'+t),d['name'],'Dialogue',q['name']))
    for key,d in w.project_characters.items():
        if not is_project(key):result.append(Target(('contents','npc:'+key),d['name'],'Appearance','Character Studio'))
    for key,d in entries(w):result.append(Target(('contents','npc:'+key),d['name'],'Appearance','Character Studio'))
    for key,title,kind,detail in rows(w)[0]:result.append(Target(('contents',key),title,kind,detail))
    for key,name,typ,kind in labels(w.record_registry):result.append(Target(('record',*key),name,'Record',typ+' · '+kind))
    return sorted(result,key=lambda t:(t.title.casefold(),t.kind,t.route))


def open_target(app,route,*,edit=True):
    """Resolve against current content; respect existing editor switch/dirty guards."""
    kind,*key=route
    if kind=='location':return app.locations.open(tuple(key))
    if kind=='record':
        from ftt.projects.project_record_ui import open_record
        return open_record(app,tuple(key))
    if kind=='script':
        from narrative import state
        if key[0] not in state(app.world)['quests']:return False
        from ftt.gameplay.gameplay_studio import open_studio
        return open_studio(app,quest_key=key[0])
    if kind=='narrative':
        category,identity=key
        from narrative import state,is_background_script
        s=state(app.world)
        if category=='quests' and is_background_script(s['quests'].get(identity,{})):
            return open_target(app,('script',identity))
        if not app.select_workflow('NPCs & Quests'):return False
        panel=app.workflows.narrative_panel;panel.refresh();tree=panel.trees.get(category)
        if tree is None or not tree.exists(identity):return False
        panel.tabs.select(('npcs','quests','topics','factions').index(category));tree.selection_set(identity);tree.see(identity);tree.focus_set()
        return panel.edit(category,identity) if edit else True
    if kind=='contents':
        panel=app.workflows.explorer('Contents')
        if panel is None or not panel.tree.exists(key[0]):return False
        panel.tree.selection_set(key[0]);panel.tree.focus(key[0]);panel.tree.see(key[0]);return panel.open_selected()
    if kind=='object_event':
        from ftt.gameplay.gameplay_studio import open_studio
        studio=open_studio(app);studio.show('Script attachments')
        if studio.object_tree.exists(key[0]):studio.object_tree.selection_set(key[0]);return studio.open_object_events()
    if kind=='setup':
        from game_setup_ui import open_setup
        return open_setup(app)
    return False


def issue_route(issue):
    kind,key=issue.get('kind'),issue.get('key')
    if kind=='scripts' and key:return ('script',key)
    if kind in ('npcs','quests','topics','factions') and key:return ('narrative',kind,key)
    if kind=='location' and key:return ('location',*key)
    if issue.get('area')=='Game data' and issue.get('name')=='Masters':return ('setup',)
    return None


def related_targets(app,route,catalog=None):
    """Known direct authoring relationships only; no binary compilation or full-game scan."""
    from narrative import state
    from ftt.actors.npc_record_links import edges
    from ftt.actors.npc_inventory import PROJECT_BASE
    w=app.world;s=state(w);catalog=catalog if catalog is not None else {t.route:t for t in targets(app)}
    result=set()
    def edge(a,b,reason,reverse):
        if a==route and b in catalog and b!=route:result.add((b,reason))
        if b==route and a in catalog and a!=route:result.add((a,reverse))
    for k,d in s['npcs'].items():
        actor=('narrative','npcs',k);p=d.get('placement')
        if p:edge(actor,('location',p['world'],p['cell']),'Placed in','NPC placed here')
        edge(actor,('contents','npc:project:'+k),'Appearance','NPC definition')
        for r in d.get('factions',[]):edge(actor,('narrative','factions',r['faction']),'Faction member','Member')
        for local,label in edges(d):edge(actor,('record','project',local),label,'Assigned to NPC')
        for rows,desc in ((d.get('inventory') or [],'Inventory'),((d.get('merchant') or {}).get('stock',[]),'Merchant stock')):
            for row in rows:edge(actor,('record','project',row['item']-PROJECT_BASE),desc,'Used by NPC')
    for q,d in s['quests'].items():
        quest=('narrative','quests',q)
        for t,topic in d['topics'].items():
            dialogue=('narrative','topics',q+':'+t);actor=('narrative','npcs',topic['speaker'])
            edge(quest,dialogue,'Dialogue','Parent quest');edge(dialogue,actor,'Speaker','Speaks dialogue');edge(quest,actor,'Dialogue participant','Participates in quest')
    # Read the local scene dictionaries directly; avoid copying/decoding terrain.
    for slot,v in [(w.world_slot,vars(w)),*((int(k),v) for k,v in w.other_worlds.items())]:
        for link in v.get('door_links',[]):edge(('location',slot,link['a'][0]),('location',slot,link['b'][0]),'Connected by door','Connected by door')
    for link in w.cross_links:edge(('location',*link['a'][:2]),('location',*link['b'][:2]),'Connected by door','Connected by door')
    return sorted(((catalog[r],reason) for r,reason in result),key=lambda x:(x[1],x[0].title.casefold(),str(x[0].route)))


def open_location_navigation(app,key):
    """Route to the correct navigation editor, never the hidden exterior anchor."""
    key=tuple(key)
    if key[0]<0 or not app.locations.open(key):return False
    if key[1]==-1:return app.open_navigation()
    editor=app.interior_window
    if editor is None or editor.cell_slot!=key[1]:return False
    return editor.open_interior_navigation()
