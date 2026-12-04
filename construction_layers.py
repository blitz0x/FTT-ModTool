"""Editor-only construction organization. Never alters game record identity."""
DEFAULT = 'Unassigned'
KEY = 'construction_layers'


def definitions(location):
    return location.get(KEY, {}) if isinstance(location, dict) else getattr(location, KEY, {})


def objects(location):
    return location['objects'] if isinstance(location, dict) else location.objects


def name(obj):
    return obj.get('construction_layer', DEFAULT)


def state(location, layer):
    return definitions(location).get(layer, {})


def visible(location, obj):
    return state(location, name(obj)).get('visible', True)


def editable(location, obj):
    s = state(location, name(obj))
    return s.get('visible', True) and not s.get('locked', False)


def rows(location):
    return [(i, o) for i, o in enumerate(objects(location)) if visible(location, o)]


def inventory(location):
    counts = {DEFAULT: 0, **{k: 0 for k in definitions(location)}}
    for o in objects(location):
        layer = name(o)
        counts[layer] = counts.get(layer, 0) + 1
    return counts


def clean_name(value):
    value = value.strip()
    if not value or len(value) > 64 or any(ord(c)<32 for c in value):
        raise ValueError('Enter a layer name of 1–64 printable characters.')
    return value


def _write(location, value):
    if isinstance(location, dict): location[KEY] = value
    else: location.construction_layers = value


def add(location, layer):
    layer = clean_name(layer)
    if layer.casefold() in {k.casefold() for k in inventory(location)}:
        raise ValueError('A layer with that name already exists.')
    _write(location, {**definitions(location), layer: {}})
    return layer


def set_state(location, layer, **changes):
    if layer not in inventory(location): raise ValueError('Unknown layer.')
    _write(location, {**definitions(location), layer: {**state(location, layer), **changes}})


def assign(location, items, layer):
    if layer not in inventory(location): raise ValueError('Unknown layer.')
    dest = state(location, layer)
    if dest.get('locked', False) or not dest.get('visible', True):
        raise ValueError('Show and unlock the destination layer first.')
    items = list(items)
    if any(not editable(location, o) for o in items): raise ValueError('Show and unlock selected objects first.')
    for o in items:
        if layer == DEFAULT: o.pop('construction_layer', None)
        else: o['construction_layer'] = layer


def rename(location, old, new):
    if old == DEFAULT: raise ValueError('The Unassigned layer cannot be renamed.')
    new = clean_name(new)
    if new == old: return old
    if new.casefold() in {k.casefold() for k in inventory(location) if k != old}: raise ValueError('A layer with that name already exists.')
    d = dict(definitions(location)); d[new] = d.pop(old, {})
    for o in objects(location):
        if name(o) == old: o['construction_layer'] = new
    _write(location, d)
    return new


def remove(location, layer):
    if layer == DEFAULT: raise ValueError('The Unassigned layer cannot be removed.')
    d = dict(definitions(location)); d.pop(layer, None)
    for o in objects(location):
        if name(o) == layer: o.pop('construction_layer', None)
    _write(location, d)


def validate(location):
    d = definitions(location)
    if not isinstance(d, dict): raise ValueError('Invalid construction layers.')
    for k, s in d.items():
        if not isinstance(k, str) or clean_name(k) != k or not isinstance(s, dict) or set(s)-{'visible','locked'} or any(type(v) is not bool for v in s.values()):
            raise ValueError('Invalid construction layer settings.')
    for o in objects(location):
        n = name(o)
        if not isinstance(n, str) or clean_name(n) != n: raise ValueError('Invalid construction layer assignment.')
