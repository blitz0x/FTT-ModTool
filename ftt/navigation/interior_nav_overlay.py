"""View-only interior navmesh overlay shared by the inspector and World Builder."""
from meshes import Mesh
from ftt.navigation.interior_navigation import unpack_draft, signature

COLORS = ('#d96060', '#53cc87', '#edbe54', '#b489e8', '#ff8847')
CANVAS_COLORS = ('#784447', '#4b805d', '#b59345')
LIFT = 2.0  # game units above authored surface; never persisted/exported


def scene_window(app, world, slot):
    view = getattr(app, 'interior_window', None)
    if view is not None and view.winfo_exists() and app.world is world and view.cell_slot == slot:
        return view
    return None


def redraw_scene(app, world, slot, enable=False):
    view = scene_window(app, world, slot)
    if view is not None and hasattr(view, 'show_navmesh'):
        if enable:
            view.show_navmesh.set(True)
        if view.show_navmesh.get():
            view.schedule()


def overlay_rows(view, cell):
    """Cache decoded geometry; preview states are detached until stroke release."""
    raw = cell.get('navigation')
    if not raw or not view.show_navmesh.get():
        view._nav_overlay_cache = None
        return (), None
    win = getattr(view.app, 'interior_navigation_window', None)
    stroke = getattr(win, 'paint_stroke', None)
    if not (stroke and win.world is view.app.world and win.slot == cell['slot'] and stroke['raw'] is raw):
        stroke = None
    direct=getattr(view,'_nav_brush',None)
    if direct and direct['world'] is view.app.world and direct['slot']==cell['slot'] and direct['raw'] is raw:stroke=direct
    cache = getattr(view, '_nav_overlay_cache', None)
    if cache is None or cache['raw'] is not raw:
        data = unpack_draft(raw)
        triangles = [tuple((p[0], p[1], p[2] + LIFT) for p in f[:3]) for f in data['faces']]
        cache = dict(raw=raw, triangles=triangles, key=None, rows=(), meshes=None, revision=None)
        view._nav_overlay_cache = cache
    revision = getattr(view.app,'workspace_revision',0)
    if cache['revision'] != revision:
        cache['stale'] = raw['source'] != signature(cell)
        cache['revision'] = revision
    regions=getattr(view,'nav_regions',None);diagnose=bool(regions and regions.get() and not stroke)
    key = (stroke['token'], stroke['revision'],False) if stroke else (None, 0,diagnose)
    if key != cache['key']:
        states = stroke['states'] if stroke else raw['states']
        if diagnose:
            from ftt.navigation.interior_nav_brush import connectivity
            cache.pop('landing_warnings',None)
            labels,sizes,main,invalid=cache['diagnostics']=connectivity(raw)
            states=[4 if i in invalid else 3 if i in labels and labels[i]!=main else int(state) for i,state in enumerate(states)]
        else:cache['diagnostics']=None
        cache['rows'] = tuple((tri, int(state)) for tri, state in zip(cache['triangles'], states))
        cache['key'] = key
        cache['meshes'] = None
    return cache['rows'], cache


def meshes_for(cache):
    if cache['meshes'] is None:
        vertices, faces, colors = [], [], []
        for tri, state in cache['rows']:
            base = len(vertices)
            vertices.extend(tri)
            faces.append((base, base + 1, base + 2))
            color = COLORS[state]
            colors.extend([tuple(int(color[i:i+2], 16)/255 for i in (1, 3, 5))]*3)
        fill = Mesh(vertices, faces); fill.colors = colors; fill.alphas = [.48]*len(vertices)
        edge = Mesh(vertices, faces); edge.colors = colors; edge.alphas = [.95]*len(vertices)
        for m in (fill, edge):
            m.unlit = True; m.overlay = True
        cache['meshes'] = fill, edge
    return cache['meshes']


def draw_gl(renderer, cache, wire=False):
    if cache is None or not cache['rows']:
        return
    fill, edge = meshes_for(cache)
    # Use the existing depth-tested transparent terrain pass. Restore polygon
    # mode even on failure so the rest of the viewport keeps its own setting.
    try:
        renderer.PolygonMode(0x0408, 0x1B02)
        renderer.draw(fill, terrain=True)
        renderer.PolygonMode(0x0408, 0x1B01)
        renderer.draw(edge, terrain=True)
    finally:
        renderer.PolygonMode(0x0408, 0x1B01 if wire else 0x1B02)


def software_faces(rows, cam, cut_z):
    for tri, state in rows:
        tris=(tri,)
        if cut_z is not None and max(p[2] for p in tri)>cut_z:
            if min(p[2] for p in tri)>cut_z:continue
            from vanilla_interior import clip_triangles
            tris=clip_triangles(tri,[(0,1,2)],cut_z)
        for face in tris:
            pts = [cam.project(*p) for p in face]
            if max(p[0] for p in pts)<0 or min(p[0] for p in pts)>cam.width or max(p[1] for p in pts)<0 or min(p[1] for p in pts)>cam.height:
                continue
            yield sum(p[2] for p in pts)/3, pts, COLORS[state], None
