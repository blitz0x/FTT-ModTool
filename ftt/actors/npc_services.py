"""Standalone NPC service topics. Native FNV menus and paid skill lessons.
References: mod.gib.me/fonv/functions.html, fopdoc CTDA/AIDT, NVForever
spec-notes/scripts.md §2.1–2.4 (enum arguments use bare u16).
"""
from copy import deepcopy
from core import P,U,fid,record,z
from records import textbytes
from ftt.actors.npc_stats import SKILLS
from ftt.narrative.dialogue_conditions import AV
from ftt.gameplay.native_script import ProgramCompiler,CompiledResult

MENUS={'repair':(4474,'ShowRepairMenu','Can you repair my equipment?','Let me see what needs fixing.'),
       'barber':(4593,'ShowBarberMenu','Can you cut my hair?','Take a seat.'),
       'surgeon':(4594,'ShowPlasticSurgeonMenu','Can you change my appearance?','Let us see what we can do.')}
KINDS=(*MENUS,'training')
REPAIR=0x20000
CAPS=0xF

def defaults(kind):
    if kind=='training':return dict(prompt='Can you teach me?',response='Pay attention.',skill='Repair',gain=1,limit=75,price=100)
    _,_,prompt,response=MENUS[kind];return dict(prompt=prompt,response=response)

def validate(d,identity=None):
    r=d.get('services')
    if r is None:return
    if not d.get('clone') or not isinstance(r,dict) or set(r)!={'quest','entries'}:raise ValueError('Services require an independent project NPC')
    entries=r['entries']
    if not isinstance(entries,dict) or not entries or not set(entries)<=set(KINDS):raise ValueError('Invalid NPC service entries')
    def check_id(n):
        if not isinstance(n,str) or not n.isdecimal():raise ValueError('Invalid service identity')
        if identity:identity(n)
    check_id(r['quest'])
    for kind,v in entries.items():
        if not isinstance(v,dict) or set(v)!=set(defaults(kind))|{'topic'}:raise ValueError('Invalid '+kind+' service')
        check_id(v['topic'])
        for f in ('prompt','response'):
            if not isinstance(v[f],str) or not v[f].strip():raise ValueError('Enter service dialogue text')
            textbytes(v[f])
        if kind=='training':
            if v['skill'] not in SKILLS:raise ValueError('Choose a trainable skill')
            for f,lo,hi in [('gain',1,10),('limit',1,100),('price',0,1000000)]:
                if type(v[f]) is not int or not lo<=v[f]<=hi:raise ValueError(f'Training {f} must be {lo}–{hi}')
            if v['gain']>v['limit']:raise ValueError('Lesson gain exceeds training limit')
            textbytes(prompt(kind,v))

def configure(d,s,config):
    from narrative import allocate
    old=d.get('services',{})
    if not config:d.pop('services',None);return
    entries=deepcopy(config)
    for k,v in entries.items():
        prior=old.get('entries',{}).get(k,{})
        v['topic']=prior['topic'] if 'topic' in prior else allocate(s)
    d['services']=dict(quest=old['quest'] if 'quest' in old else allocate(s),entries=entries);validate(d)

def apply(parts,d):
    if 'repair' not in d.get('services',{}).get('entries',{}):return parts
    out=[];seen=set()
    for k,b in parts:
        if k=='ACBS':
            if len(b)!=24:raise ValueError('Repair service requires native ACBS')
            b=P('<I',U('<I',b)[0]&~0x00800000)+b[4:];seen.add(k)
        elif k=='AIDT':
            if len(b)!=20:raise ValueError('Repair service requires native AIDT')
            b=b[:8]+P('<I',U('<I',b,8)[0]|REPAIR)+b[12:];seen.add(k)
        out.append((k,b))
    if seen!={'ACBS','AIDT'}:raise ValueError('Repair service requires native actor AI data')
    return out

def prompt(kind,v):
    return v['prompt'] if kind!='training' else f"{v['prompt']} [{v['skill']} +{v['gain']}; {v['price']} caps]"

class LessonCompiler(ProgramCompiler):
    def expression(self,node):
        if node[0]=='permanent_skill':
            player=self.ref(0x14);body=P('<HH',1,node[1]);return b' '+player+b'X'+P('<HH',4591,len(body))+body
        return super().expression(node)
    def improve(self,skill,gain):
        player=self.ref(0x14);body=P('<HHci',2,skill,b'n',gain);i=self.emit(0x1010,body);self.prefixes[i]=P('<H',0x1c)+player[1:]

def result(kind,v,ref=None,edid=None):
    if kind in MENUS:
        op,command,_,_=MENUS[kind]
        if kind=='repair':
            if ref is None:raise ValueError('Repair requires a placed actor reference')
            return CompiledResult(P('<HHHH',0x1c,1,op,0),(ref,)),edid+'.'+command
        return CompiledResult(P('<HH',op,0),()),command
    av=AV[v['skill']];max_before=v['limit']-v['gain'];price=v['price'];gain=v['gain'];skill=v['skill'].replace(' ','')
    c=LessonCompiler();expr=('binary','<=',('permanent_skill',av),('number',str(max_before)))
    src=[f'If Player.GetPermanentActorValue {skill} <= {max_before}']
    c.control('If',expr)
    if price:
        c.control('If',('binary','>=',('item_count',CAPS),('number',str(price))))
        src.extend([f'If Player.GetItemCount Caps001 >= {price}',f'Player.RemoveItem Caps001 {price}']);c.inventory('RemoveItem',CAPS,price)
    c.improve(av,gain);src.append(f'Player.ModActorValue {skill} {gain}')
    if price:c.control('EndIf');src.append('EndIf')
    c.control('EndIf');src.append('EndIf')
    return c.finish(),'\r\n'.join(src)

def emit(d,key,form,m,add,add_name):
    from multiworld_export import Group
    from narrative import condition,empty_script
    from ftt.gameplay.script_inventory import check
    r=d['services'];pre='FTT_Service_'+format(int(key),'06X');ver=getattr(m,'version',15);actor=form(key);qid=form(r['quest']);ed=pre+'_Quest'
    if not d.get('placement'):raise ValueError('Place service NPC '+d['name']+' before publishing.')
    add_name({'edid':ed});add('QUST',[record('QUST',qid,[('EDID',z(ed)),('DATA',P('<BB2xf',1,30,0.))],0,ver)])
    for kind,v in r['entries'].items():
        tid=form(v['topic']);iid=form(int(v['topic'])+1);ed=pre+'_'+kind;add_name({'edid':ed})
        dial=record('DIAL',tid,[('EDID',z(ed)),('QSTI',fid(qid)),('FULL',textbytes(prompt(kind,v))),('PNAM',P('<f',30.)),('DATA',bytes((0,2)))],0,ver)
        info=[('DATA',P('<BBH',0,0,0)),('QSTI',fid(qid)),('TPIC',fid(tid)),('PNAM',fid(0)),('TRDT',P('<Ii4xB3xIB3x',0,0,1,0,0)),('NAM1',textbytes(v['response'])),('NAM2',b'\0'),('CTDA',condition(72,actor,1))]
        from ftt.actors.merchant_setup import clock_conditions
        info.extend(clock_conditions(d.get('merchant',{}).get('hours')))
        if kind=='training':
            # Run on explicit player reference; permanent rather than buffed skill.
            info.append(('CTDA',P('<B3xfIIIII',0xA0,float(v['limit']-v['gain']),495,AV[v['skill']],0,2,0x14)))
            if v['price']:
                check({},CAPS,m);info.append(('CTDA',P('<B3xfIIIII',0x60,float(v['price']),47,CAPS,0,2,0x14)))
        compiled,source=result(kind,v,form(int(key)+1),d['edid']+'_REF')
        info.extend([*empty_script(),('NEXT',b''),('SCHR',compiled.header),('SCDA',compiled.code),('SCTX',source.encode('ascii')),*[('SCRO',fid(n)) for n in compiled.refs],('ANAM',fid(actor))])
        add('DIAL',[dial,Group(7,fid(tid),[record('INFO',iid,info,0,ver)])])
