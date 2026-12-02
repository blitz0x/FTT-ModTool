"""Fallout NV record capabilities and human-readable browsing categories.

Adding a type here enables only the declared authoring operations. Binary
field support lives in record_schema; never enable a type merely because it
is listed in the browser.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class RecordType:
    signature: str
    label: str
    category: str
    override: bool=False
    duplicate: bool=False

# Explicit capabilities, conservative until codecs and tests exist.
ROWS=(
    ('STAT','Static objects','World objects',True,True),('MSTT','Movable statics','World objects',True,True),
    ('ACTI','Activators','World objects',True,True),('CONT','Containers','Loot & crafting',True,True),
    ('FURN','Furniture','World objects',True,True),('DOOR','Doors','World objects',True,True),('LIGH','Lights','World objects',True,True),
    ('MISC','Miscellaneous items','Items & equipment',True,True),('KEYM','Keys','Items & equipment',True,True),
    ('WEAP','Weapons','Items & equipment',True,True),('ARMO','Armor','Items & equipment',True,True),('AMMO','Ammunition','Items & equipment',True,True),
    ('ALCH','Consumables','Items & equipment',True,True),('BOOK','Books','Items & equipment',True,True),('NOTE','Notes','Items & equipment',True,True),
    ('NPC_','NPCs','Characters & creatures',True),('CREA','Creatures','Characters & creatures',True,True),('FACT','Factions','Characters & creatures',True,True),('CLAS','Classes','Characters & creatures',True,True),
    ('RACE','Races','Characters & creatures',True,True),('PACK','AI packages','Characters & creatures',True,True),('CSTY','Combat styles','Characters & creatures',True,True),
    ('GLOB','Global variables','Gameplay',True,True),('GMST','Game settings','Gameplay',True),('SCPT','Scripts','Gameplay'),('PERK','Perks & traits','Gameplay',True,True),('MGEF','Base effects','Gameplay',True,True),('SPEL','Actor effects & abilities','Gameplay',True,True),('ENCH','Object effects','Gameplay',True,True),('MESG','Messages','Gameplay',True,True),('PROJ','Projectiles','Gameplay',True,True),('EXPL','Explosions','Gameplay',True,True),('REPU','Reputations','Gameplay',True,True),('AMEF','Ammo effects','Items & equipment',True,True),
    ('FLST','Form lists','Loot & crafting',True,True),('LVLI','Leveled items','Loot & crafting',True,True),('LVLN','Leveled NPCs','Loot & crafting',True,True),('LVLC','Leveled creatures','Loot & crafting',True,True),('RCPE','Recipes','Loot & crafting',True,True),('RCCT','Recipe categories','Loot & crafting',True,True),('IMOD','Weapon modifications','Loot & crafting',True,True),
    ('QUST','Quests','Narrative',True),('DIAL','Dialogue','Narrative',True),('INFO','Dialogue responses','Narrative',True),('VTYP','Voice types','Narrative'),
    ('WTHR','Weather','Environment',True,True),('CLMT','Climates','Environment',True,True),('WATR','Water','Environment',True,True),('REGN','Regions','Environment',True),('ECZN','Encounter zones','Environment',True,True),('ASPC','Acoustic spaces','Environment',True,True),('SOUN','Sounds','Environment',True,True),('MUSC','Music','Environment',True,True),('LGTM','Lighting templates','Environment',True,True),
    ('CELL','Cells','Locations'),('WRLD','Worldspaces','Locations'),('NAVM','Navigation meshes','Locations'),('LAND','Landscapes','Locations'),
    ('LTEX','Landscape textures','Textures & materials'),('TXST','Texture sets','Textures & materials'),
    ('SCOL','Static collections','World objects'),('TACT','Talking activators','World objects'),('TERM','Terminals','World objects',True,True),('GRAS','Grass','World objects'),('TREE','Trees','World objects'),
)
TYPES={r.signature:r for r in map(lambda row:RecordType(*row),ROWS)}
EDITABLE={k for k,v in TYPES.items() if v.override}
DUPLICABLE={k for k,v in TYPES.items() if v.duplicate}
CATEGORIES={name:{k for k,v in TYPES.items() if v.category==name} for name in dict.fromkeys(v.category for v in TYPES.values())}
