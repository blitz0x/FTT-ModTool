"""User-facing terminology for the shared gameplay target selector."""
from dataclasses import dataclass
from reference_script import INTERACTIONS

OBJECTS='Project objects'
ACTORS='Project NPCs'
ORIGINAL='Original game / DLC'

@dataclass(frozen=True)
class Guidance:
    title:str
    prompt:str
    confirm:str
    scopes:tuple
    noun:str
    empty:str


def guidance(command=None):
    if command=='MoveTo':
        return Guidance('Choose where the player arrives','Choose a location on the map or from your project, then click a safe arrival point in 3D. Advanced selection can reuse an existing persistent reference.','Use this destination',(OBJECTS,ORIGINAL),'destinations','Place a suitable landmark in World Builder, or browse Original game / DLC for an existing destination. A location name alone is not a landing position.')
    if INTERACTIONS.get(command)==frozenset(('NPC_','CREA')):
        return Guidance('Choose the character affected','Choose the specific placed character whose inventory, health, attributes or behavior this action or condition uses.','Use this character',(ACTORS,ORIGINAL),'characters','Create and place an NPC first, or browse Original game / DLC for an existing supported character.')
    if command in INTERACTIONS:
        types=INTERACTIONS[command]
        names=', '.join(n for t,n in [('DOOR','doors'),('CONT','containers'),('TERM','terminals'),('ACTI','interactive objects')] if t in types)
        return Guidance('Choose the object affected',f'Choose the individual placed object this action or condition uses. Eligible objects: {names}. Other copies of the same asset are unaffected.','Use this object',(OBJECTS,ORIGINAL),'objects',f'Place one of these objects in World Builder ({names}), or browse Original game / DLC.')
    return Guidance('Choose the object or character affected','Choose the individual placed object or character this step uses, rather than every copy of its model or base record.','Use this target',(OBJECTS,ACTORS,ORIGINAL),'targets','Place an object or NPC in World Builder, or browse Original game / DLC.')


def empty_message(g,scope,query,has_game):
    if query.strip():return 'No matches. Clear the search or try a different name or location.'
    if scope==ORIGINAL:
        return ('No eligible original-game targets were found. Only supported persistent references can be used; choose a project-owned target instead.' if has_game else 'Game data is not connected. Use Game setup to load the game, or choose a project-owned target.')
    return 'No eligible '+g.noun+' in this project. '+g.empty
