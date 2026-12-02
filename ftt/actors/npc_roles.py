"""Project-owned merchant configuration. Native FNV AIDT, ACBS, CONT, ACHR/XMRC.
Stock is not actor inventory. Generated dialogue is scoped to this actor.
References: fopdoc FalloutNV AIDT/ACBS/ACHR/CONT; mod.gib.me/fonv/functions.html;
GECK wiki ShowBarterMenu and Creating a new vendor (format reference only).
"""
from core import P,U,fid,record,PERSIST
from records import textbytes
from copy import deepcopy

CATEGORIES={'Weapons':1,'Armor':2,'Alcohol':4,'Books':8,'Food':16,'Chems':32,'Stimpaks':64,'Miscellaneous':1024}
MASK=sum(CATEGORIES.values())

def validate(d,identity=None):
    r=d.get('merchant')
    if r is None:return
    if not d.get('clone') or not isinstance(r,dict) or set(r)-{'hours'}!={'stock','flags','prompt','response','container','quest','topic'}:raise ValueError('Merchant configuration requires a new project NPC')
    if 'hours' in r:
        from ftt.actors.merchant_setup import validate_hours
        validate_hours(r['hours'])
    if type(r['flags']) is not int or r['flags']<=0 or r['flags']&~MASK:raise ValueError('Select at least one supported merchandise category')
    for f in ('prompt','response'):
        if not isinstance(r[f],str) or not r[f].strip():raise ValueError('Enter merchant dialogue text')
        textbytes(r[f])
    if not isinstance(r['stock'],list):raise ValueError('Merchant stock must be a list')
    from ftt.actors.npc_inventory import validate as inv
    inv({'clone':True,'inventory':r['stock']},allow_project=True)
    if len(r['stock'])>256:raise ValueError('Maximum 256 stock entries')
    for k in ('container','quest','topic'):
        if not isinstance(r[k],str) or not r[k].isdecimal():raise ValueError('Invalid merchant record identity')
        if identity:identity(r[k])

def configure(d,s,config):
    from narrative import allocate
    old=d.get('merchant',{})
    if config is None:d.pop('merchant',None);return
    r=deepcopy(config)
    for k in ('container','quest','topic'):r[k]=old[k] if k in old else allocate(s)
    d['merchant']=r;validate(d)

def apply(parts,d):
    r=d.get('merchant')
    if r is None:return parts
    out=[];seen=set()
    for k,b in parts:
        if k=='ACBS':
            if len(b)!=24:raise ValueError('Merchant requires supported ACBS data')
            b=P('<I',U('<I',b)[0]&~0x00800000)+b[4:6]+b'\0\0'+b[8:];seen.add(k)
        elif k=='AIDT':
            if len(b)!=20:raise ValueError('Merchant requires supported AIDT data')
            b=b[:8]+P('<I',r['flags'])+b[12:];seen.add(k)
        out.append((k,b))
    if seen!={'ACBS','AIDT'}:raise ValueError('Merchant requires native actor AI data')
    return out

def stock_parts(r,m,lookup,project_slot=None):
    from ftt.actors.npc_inventory import catalog,is_project
    out=[]
    for row in r['stock']:
        n=row['item'];q=row['count']
        if is_project(n):
            if project_slot is None:raise ValueError('Project merchant stock requires full project publishing')
            resolved=project_slot<<24|n&0xffffff
        else:
            if n not in catalog(m) or n>>24 not in lookup:raise ValueError(f'Missing merchant stock item {n:08X}')
            resolved=lookup[n>>24]<<24|n&0xffffff
        out.append(('CNTO',P('<Ii',resolved,q)))
    return out

def prefix(r):return 'FTT_Merchant_'+format(int(r['container']),'06X')

def barter_script():
    # Explicit zero discount, implicit dialogue speaker. Native command 4467.
    from ftt.gameplay.native_script import CompiledResult
    body=P('<Hci',1,b'n',0);code=P('<HH',0x1173,len(body))+body
    result=CompiledResult(code,())
    return [('SCHR',result.header),('SCDA',code),('SCTX',b'ShowBarterMenu 0')]

def emit(r,d,actor_form,form,m,lookup,add,add_name,target,cid,x,y,zz):
    from multiworld_export import Group
    from narrative import condition,empty_script
    ver=getattr(m,'version',15);pre=prefix(r);base=form(r['container']);ref=form(int(r['container'])+1);qid=form(r['quest']);tid=form(r['topic']);iid=form(int(r['topic'])+1)
    for suffix in ('_Stock','_StockREF','_Quest','_Trade'):add_name({'edid':pre+suffix})
    # Model-less, non-respawning stock held below the actor in the same interior.
    add('CONT',[record('CONT',base,[('EDID',textbytes(pre+'_Stock')),('OBND',bytes(12)),('FULL',textbytes(d['name']+' stock')),*stock_parts(r,m,lookup,actor_form>>24),('DATA',P('<Bf',0,0.))],0,ver)])
    per=next((g for g in target.children if isinstance(g,Group) and g.kind==8),None)
    if per is None:per=Group(8,fid(cid));target.children.insert(0,per)
    per.children.append(record('REFR',ref,[('EDID',textbytes(pre+'_StockREF')),('NAME',fid(base)),('XOWN',fid(actor_form)),('DATA',P('<6f',x,y,zz-2048,0,0,0))],PERSIST,ver))
    add('QUST',[record('QUST',qid,[('EDID',textbytes(pre+'_Quest')),('DATA',P('<BB2xf',1,25,0.))],0,ver)])
    dial=record('DIAL',tid,[('EDID',textbytes(pre+'_Trade')),('QSTI',fid(qid)),('FULL',textbytes(r['prompt'])),('PNAM',P('<f',25.)),('DATA',bytes((0,2)))],0,ver)
    from ftt.actors.merchant_setup import clock_conditions
    info=[('DATA',P('<BBH',0,0,0)),('QSTI',fid(qid)),('TPIC',fid(tid)),('PNAM',fid(0)),('TRDT',P('<Ii4xB3xIB3x',0,0,1,0,0)),('NAM1',textbytes(r['response'])),('NAM2',b'\0'),('CTDA',condition(72,actor_form,1)),*clock_conditions(r.get('hours')),*barter_script(),('NEXT',b''),*empty_script(),('ANAM',fid(actor_form))]
    add('DIAL',[dial,Group(7,fid(tid),[record('INFO',iid,info,0,ver)])])
    return ref
