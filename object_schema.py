"""FNV interactive/game object schemas. Variable unions are selected by source type.
Layouts: https://tes5edit.github.io/fopdoc/FalloutNV/Records/{TERM,NOTE,MESG,GMST,ACTI,PROJ,EXPL,REPU}.html
"""
import struct, json
from core import fields, string

TEXT_FIELDS={
 'TERM':{'DESC':'Welcome text'}, 'ACTI':{'XATO':'Activation prompt'},
 'NOTE':{'ICON':'Inventory icon','MICO':'Small inventory icon'},
 'MESG':{'DESC':'Message text'}, 'PROJ':{'NAM1':'Muzzle flash model'},
 'REPU':{'ICON':'Reputation icon','MICO':'Small reputation icon'},
}
MULTILINE={('TERM','DESC'),('NOTE','TNAM'),('MESG','DESC'),('GMST','DATA')}

def register_objects(schemas,scripts,Property,num,ref):
    def n(tag,size,offset,fmt,key,label,section,low,high):
        return num(tag,size,offset,fmt,key,label,section,low,high,'Documented game property; adjacent data is retained.')
    def e(tag,size,offset,fmt,key,label,section,choices):
        return Property(tag+'.'+key,label,section,'Select a documented game option.',tag,size,offset,fmt,min(x for x,_ in choices),max(x for x,_ in choices),choices=choices)
    def f(tag,size,offset,fmt,key,label,section,mask):
        return Property(tag+'.'+key,label,section,'Toggle this flag without changing adjacent flags.',tag,size,offset,fmt,mask=mask)
    def r(tag,size,off,key,label,types,section):
        return Property(tag+'.'+key,label,section,'Select a compatible game or project record.',tag,size,off,'I',types=types)
    schemas['TERM']=[e('DNAM',4,0,'B','difficulty','Hacking difficulty','Access',tuple(enumerate(('Very easy','Easy','Average','Hard','Very hard','Requires key')))),e('DNAM',4,2,'B','server','Server type','Access',tuple((i,f'Server {i+1}') for i in range(10))),ref('SNAM','Looping sound',('SOUN',),'Audio'),ref('PNAM','Password note',('NOTE',),'Access')]+[f('DNAM',4,1,'B',k,l,'Access',m) for k,l,m in [('leveled','Leveled difficulty',1),('unlocked','Unlocked',2),('colors','Alternate colors',4),('hide_welcome','Hide welcome text on result screens',8)]]
    schemas['ACTI']=[ref(k,l,t,'Interaction') for k,l,t in [('SNAM','Looping sound',('SOUN',)),('VNAM','Activation sound',('SOUN',)),('INAM','Radio template',('SOUN',)),('RNAM','Radio station',('TACT',)),('WNAM','Water type',('WATR',))]]
    scripts.update(('ACTI','TERM'))
    schemas['NOTE']=[ref('YNAM','Pickup sound',('SOUN',),'Audio'),ref('ZNAM','Drop sound',('SOUN',),'Audio')]
    schemas['MESG']=[ref('INAM','Message icon',('MICN',),'Message settings'),f('DNAM',4,0,'I','box','Message box','Message settings',1),f('DNAM',4,0,'I','auto','Auto display','Message settings',2),n('TNAM',4,0,'I','time','Display time (seconds)','Message settings',0,4294967295)]
    schemas['REPU']=[n('DATA',4,0,'f','value','Maximum fame / infamy','Reputation',0.0001,1e9)]
    schemas['PROJ']=[n('DATA',84,o,'f',k,l,'Projectile settings',lo,hi) for o,k,l,lo,hi in [(4,'gravity','Gravity',-1e6,1e6),(8,'speed','Speed',0,1e9),(12,'range','Range',0,1e9),(24,'tracer','Tracer chance',0,1),(28,'proximity','Alternate trigger proximity',0,1e9),(32,'timer','Alternate trigger timer',0,1e9),(44,'flash_duration','Muzzle flash duration',0,1e9),(48,'fade','Fade duration',0,1e9),(52,'impact','Impact force',0,1e9),(68,'rotation_x','X rotation',-1e6,1e6),(72,'rotation_y','Y rotation',-1e6,1e6),(76,'rotation_z','Z rotation',-1e6,1e6),(80,'bounce','Bounce multiplier',0,1e6)]]
    schemas['PROJ'] += [r('DATA',84,o,k,l,t,'Projectile references') for o,k,l,t in [(16,'light','Light',('LIGH',)),(20,'flash_light','Muzzle flash light',('LIGH',)),(36,'explosion','Explosion',('EXPL',)),(40,'sound','Sound',('SOUN',)),(56,'countdown','Countdown sound',('SOUN',)),(60,'disable','Disable sound',('SOUN',)),(64,'weapon','Default weapon',('WEAP',))]]
    # Projectile type is a coupled engine choice; retain the template's type.
    schemas['PROJ'] += [f('DATA',84,0,'H',k,l,'Projectile flags',m) for k,l,m in [('hitscan','Hitscan',1),('explosive','Explosion enabled',2),('alt','Alternate trigger',4),('flash','Muzzle flash',8),('disable','Can be disabled',32),('pickup','Can be picked up',64),('supersonic','Supersonic',128),('pins','Pins limbs',256),('transparent','Pass through small transparent objects',512),('detonates','Detonates',1024),('rotation','Rotation enabled',2048)]]
    schemas['EXPL']=[n('DATA',52,o,'f',k,l,'Explosion settings',0,1e9) for o,k,l in [(0,'force','Force'),(4,'damage','Damage'),(8,'radius','Radius'),(24,'image_radius','Image-space radius'),(36,'radiation','Radiation level'),(40,'dissipation','Radiation dissipation time'),(44,'radiation_radius','Radiation radius')]]
    schemas['EXPL'] += [r('DATA',52,o,k,l,t,'Explosion references') for o,k,l,t in [(12,'light','Light',('LIGH',)),(16,'sound1','Primary sound',('SOUN',)),(28,'impact','Impact data set',('IPDS',)),(32,'sound2','Secondary sound',('SOUN',))]]+[ref('EITM','Object effect',('ENCH','SPEL')),ref('MNAM','Image space modifier',('IMAD',)),ref('INAM','Placed impact object',('TREE','SOUN','ACTI','DOOR','STAT','FURN','CONT','ARMO','AMMO','LVLN','LVLC','MISC','WEAP','BOOK','KEYM','ALCH','LIGH','GRAS','ASPC','IDLM','ARMA','MSTT','NOTE','PWAT','SCOL','TACT','TERM','TXST','CHIP','CMNY','CCRD','IMOD'))]

def note_type(parts):
    vals=[b for k,b in parts if k=='DATA']
    return vals[0][0] if len(vals)==1 and len(vals[0])==1 and vals[0][0]<=3 else None

def dynamic_text(rec,Property):
    parts=list(fields(rec.data()));out={}
    def add(k,l,section='Content'):out[k]=Property(k,l,section,'Edit text; original record structure is retained.')
    if rec.typ=='NOTE':
        typ=note_type(parts)
        if typ==1:add('TNAM','Note / holotape text')
        if typ==2:add('XNAM','Image texture path')
    if rec.typ=='GMST' and gmst_kind(parts)=='s':add('DATA','String setting value','Game setting')
    return out

def gmst_kind(parts):
    ids=[b for k,b in parts if k=='EDID']
    return string(ids[0])[:1].lower() if len(ids)==1 and ids[0].endswith(b'\0') else ''

def dynamic_properties(rec,parts,Property,num,ref):
    if rec.typ=='GMST':
        k=gmst_kind(parts)
        if k=='f':return [num('DATA',4,0,'f','value','Float setting value','Game setting',-3.4028234e38,3.4028234e38,'Original setting name determines the value type.')]
        if k=='i':return [num('DATA',4,0,'i','value','Integer setting value','Game setting',-2147483648,2147483647,'Original setting name determines the value type.')]
        if k=='b':return [Property('DATA.value','Boolean setting value','Game setting','Boolean game setting.','DATA',4,0,'i',0,1,choices=((0,'False'),(1,'True')))]
    if rec.typ=='NOTE':
        k=note_type(parts)
        if k==0:return [ref('SNAM','Audio recording',('SOUN',),'Content')]
        if k==3:return [ref('SNAM','Speaking actor',('NPC_','CREA'),'Content'),ref('TNAM','Dialogue topic',('DIAL',),'Content')]
    return []

def reference_layout(rec,tag,b):
    # Return None for unknown layouts; preserve original master order.
    if rec.typ=='NOTE':
        k=note_type(list(fields(rec.data())))
        if tag=='ONAM' and len(b)==4:return [(0,('QUST',))]
        if tag=='SNAM' and len(b)==4 and k in (0,3):return [(0,('SOUN',) if k==0 else ('NPC_','CREA'))]
        if tag=='TNAM' and len(b)==4 and k==3:return [(0,('DIAL',))]
    if rec.typ=='TERM':
        if tag=='INAM' and len(b)==4:return [(0,('NOTE',))]
        if tag=='TNAM' and len(b)==4:return [(0,('TERM',))]
        # Embedded scripts can contain other opaque data; do not mark it safe.
    if rec.typ=='PROJ' and tag=='DATA' and len(b)==84:return [(16,('LIGH',)),(20,('LIGH',)),(36,('EXPL',)),(40,('SOUN',)),(56,('SOUN',)),(60,('SOUN',)),(64,('WEAP',))]
    if rec.typ=='EXPL' and tag=='DATA' and len(b)==52:return [(12,('LIGH',)),(16,('SOUN',)),(28,('IPDS',)),(32,('SOUN',))]
    if rec.typ=='GMST' and tag=='DATA':
        k=gmst_kind(list(fields(rec.data())))
        if (k in ('i','f','b') and len(b)==4) or (k=='s' and b.endswith(b'\0') and b'\0' not in b[:-1]):return []
    return None

# Menu editing preserves condition and embedded-script association by editing
# existing slots in place. Plain message boxes can additionally add/reorder buttons.
def text_slots(rec):
    parts=list(fields(rec.data()));out={}
    if rec.typ in ('QUST','INFO'):
        from narrative_schema import slots
        return slots(rec)
    if rec.typ not in ('TERM','MESG'):return out
    if rec.typ=='MESG':
        pos=[i for i,(k,b) in enumerate(parts) if k=='ITXT']
        # Only offer replacement of a whole tail if it is a plain button list.
        if not any(k=='CTDA' for k,b in parts) and (not pos or pos==list(range(pos[0],len(parts)))) and all(valid_text(parts[i][1]) and not any(x in parts[i][1] for x in (b'\r',b'\n')) for i in pos):
            out['menu.buttons']=('Button labels (one per line)', '\n'.join(string(parts[i][1]) for i in pos),None)
            return out
    if rec.typ=='TERM':
        menu=plain_terminal_menu(parts)
        if menu is not None:
            _,rows=menu;out['menu.terminal']=('Terminal menu entries',json.dumps(rows,ensure_ascii=False),None)
            return out
    tags=('ITXT','RNAM') if rec.typ=='TERM' else ('ITXT',)
    counts={t:0 for t in tags}
    for i,(tag,b) in enumerate(parts):
        if tag not in counts:continue
        counts[tag]+=1
        if valid_text(b):out[f'menu.{tag}.{counts[tag]}']=(f"{'Menu option' if tag=='ITXT' else 'Result text'} {counts[tag]}",string(b),i)
    return out

def valid_text(b):return bool(b) and b.endswith(b'\0') and b'\0' not in b[:-1]

def apply_slots(rec,parts,changes):
    edits={k:v for k,v in changes.items() if k.startswith('menu.')}
    if not edits:return parts
    slots=text_slots(rec);out=list(parts)
    for k,v in edits.items():
        if k not in slots:raise ValueError('Unsupported menu slot.')
        if k=='menu.terminal':
            start,_=plain_terminal_menu(out)
            rows=terminal_rows(v)
            from narrative import empty_script
            out=out[:start]+[(tag,b) for label,result in rows for tag,b in [('ITXT',encode_text(label,512)),('RNAM',encode_text(result)),('ANAM',b'\0'),*empty_script()]]
        elif k=='menu.buttons':
            labels=v.splitlines();flags=next((b for t,b in out if t=='DNAM'),b'')
            if labels and (len(flags)!=4 or not struct.unpack('<I',flags)[0]&1):raise ValueError('Enable Message box before adding buttons.')
            if len(labels)>10 or any(not label.strip() for label in labels):raise ValueError('Use at most ten non-empty button labels.')
            out=[(t,b) for t,b in out if t!='ITXT']+[('ITXT',encode_text(label,512)) for label in labels]
        else:
            pos=slots[k][2];out[pos]=(out[pos][0],encode_text(v,4096 if rec.typ in ('QUST','INFO') or out[pos][0]=='RNAM' else 512))
    return out

def encode_text(v,limit=4096):
    if not isinstance(v,str) or '\0' in v:raise ValueError('Text must not contain null characters.')
    try:b=v.encode('cp1252')
    except UnicodeEncodeError:raise ValueError('Text must be Windows-1252.') from None
    if len(b)>limit:raise ValueError(f'Text must be at most {limit} bytes.')
    return b+b'\0'

def multiline(typ,key):return (typ,key) in MULTILINE or key=='menu.buttons' or key.startswith('menu.RNAM.') or (typ in ('QUST','INFO') and key.startswith('menu.'))


def plain_terminal_menu(parts):
    """Only script-free, unconditional menu tails can be structurally rewritten."""
    from narrative import empty_script
    header=[i for i,(k,b) in enumerate(parts) if k=='DNAM' and len(b)==4]
    if len(header)!=1:return None
    start=header[0]+1;tail=parts[start:];rows=[];empty=empty_script()
    if len(tail)%6:return None
    for i in range(0,len(tail),6):
        a,b,c,*script=tail[i:i+6]
        if a[0]!='ITXT' or b[0]!='RNAM' or c!=('ANAM',b'\0') or script!=empty or not valid_text(a[1]) or not valid_text(b[1]):return None
        rows.append([string(a[1]),string(b[1])])
    return start,rows

def terminal_rows(value):
    try:rows=json.loads(value)
    except (TypeError,ValueError):raise ValueError('Invalid terminal menu data.') from None
    if not isinstance(rows,list) or len(rows)>128:raise ValueError('Terminal menu supports up to 128 entries.')
    for row in rows:
        if not isinstance(row,list) or len(row)!=2 or not isinstance(row[0],str) or not row[0].strip():raise ValueError('Each terminal entry needs a label and result text.')
        encode_text(row[0],512);encode_text(row[1])
    return rows
