"""Independent project MISC records using a base-game visual template."""
from core import P, string
from records import valid_name,textbytes
from ftt.actors.npc_inventory import catalog


def create(s,name,template,m):
    from narrative import allocate
    name=name.strip();textbytes(name)
    if not name:raise ValueError('Enter a custom item name')
    template_parts(template,m)
    key=allocate(s);s.setdefault('quest_items',{})[key]={'edid':'FTT_QuestItem_'+format(int(key),'06X'),'name':name,'template':template}
    return key


def validate(d):
    if type(d.get('template'))!=int or not 0<d['template']<0x1000000:raise ValueError('Custom quest items need a base-game miscellaneous template')
    valid_name(d['edid']);textbytes(d['name'])


def template_parts(n,m):
    r=catalog(m).get(n)
    if type(n)!=int or not 0<n<0x1000000 or r is None or r.typ!='MISC':raise ValueError('Select a base-game miscellaneous item as the visual template')
    d=r.fields()
    if not d.get('MODL'):raise ValueError('Choose a miscellaneous template with a model')
    return d


def parts(d,m):
    validate(d);t=template_parts(d['template'],m)
    return [('EDID',textbytes(d['edid'])),('OBND',t.get('OBND',bytes(12))),('FULL',textbytes(d['name'])),('MODL',t['MODL']),*[(k,t[k]) for k in ('MODT','ICON','MICO') if k in t],('DATA',P('<if',0,0.))]
