"""Quest-owned variables and SCPT records. Standard bytecode or NVForever source.
Encoding references: NVForever docs/spec-notes/scripts.md §§1.2,2.2,2.5;
script-functions.md §3.3; fopdoc QUST and Script subrecords.
"""
import re
import struct
from records import valid_name
from core import fid,z


def variables(q):
    script=q.get('script',{})
    if not isinstance(script,dict):raise ValueError('Invalid quest script')
    rows=script.get('variables',[])
    if not isinstance(rows,list) or len(rows)>256:raise ValueError('Maximum 256 quest variables')
    seen=set()
    for row in rows:
        if not isinstance(row,dict) or row.get('type') not in ('short','long','float','string_var','array_var'):raise ValueError('Invalid quest variable type')
        name=valid_name(row.get('name','')).casefold()
        from ftt.gameplay.native_script import QUERIES
        if name in {n.casefold() for n in QUERIES}:raise ValueError('Variable name is a reserved query: '+name)
        if any(isinstance(r,dict) and r.get('type') in ('string_var','array_var') for r in rows) and name in {'let','ar_list','ar_size','sv_length','if','endif','else','elseif','set','return'}:raise ValueError('Variable name is reserved for NVForever source: '+name)
        if name in seen:raise ValueError('Duplicate quest variable: '+name)
        seen.add(name)
    return rows


def variable(s,key,index):
    from ftt.narrative.quest_actions import quest
    q,ed=quest(key,s);rows=variables(q)
    if type(index) is not int or not 1<=index<=len(rows):raise ValueError('Quest variable is missing')
    return ed,rows[index-1]


def resolve(s,token,scope=None):
    from ftt.narrative.quest_actions import lookup
    if '.' in token:
        name,var=token.split('.',1);key=lookup(name,s)
    elif scope is not None:key,var=scope,token
    else:raise ValueError('Use QuestEditorID.VariableName for quest variables')
    q=s['quests'][key]
    for index,row in enumerate(variables(q),1):
        if row['name'].casefold()==var.casefold():return ['variable',key,index]
    raise ValueError('Unknown quest variable: '+token)


def symbol(s,node,scope=None):
    if not isinstance(node,list) or len(node)!=3 or node[0]!='variable':raise ValueError('Invalid variable reference')
    ed,row=variable(s,node[1],node[2]);return row['name'] if node[1]==scope else ed+'.'+row['name']


def encode_variable(s,node,compiler):
    _,row=variable(s,node[1],node[2]);
    if row['type'] in ('string_var','array_var'):raise ValueError('Use supported Let operations for string and array variables')
    token=struct.pack('<cH',b'f' if row['type']=='float' else b's',node[2])
    return token if node[1]==compiler.scope else compiler.ref(node[1])+token


def script_name(key):return 'FTT_QuestScript_'+format(int(key),'06X')


def compile_script(key,s):
    from ftt.narrative.quest_actions import compile_topic
    q=s['quests'][key];d=q.get('script')
    if not isinstance(d,dict):raise ValueError('Invalid quest script')
    rows=variables(q);source,result=compile_topic(d,s,scope=key)
    # The shared compiler returns a whole-body inert fallback for source scripts,
    # retaining the stable references and declaration slots for the engine compiler.
    name=script_name(key);body=result.code+struct.pack('<HH',0x11,0)
    code=struct.pack('<HH',0x1d,0)
    pre=[]
    from ftt.gameplay.alternate_start import is_start,opening_guard
    if is_start(q) and not result.engine_source and (guard:=opening_guard(source)):
        from ftt.narrative.quest_actions import parse_source
        early,compiled=compile_topic({'actions':parse_source(guard,s,scope=key)},s,scope=key,refs=result.refs)
        if compiled.refs!=result.refs:raise ValueError('New Game guard introduced unexpected references')
        block=compiled.code+struct.pack('<HH',0x11,0)
        code+=struct.pack('<HHHI',0x10,6,1,len(block))+block
        pre=['Begin MenuMode',*['    '+line for line in early.splitlines()],'End']
    code+=struct.pack('<HHHI',0x10,6,0,len(body))+body
    if len(code)>65535:raise ValueError('Quest script exceeds native size limit')
    src='\r\n'.join(['scn '+name,*[r['type']+' '+r['name'] for r in rows],*pre,'Begin GameMode',*['    '+line for line in source.splitlines()],'End'])
    header=struct.pack('<4sIIIHH',b'\0'*4,len(result.refs),len(code),len(rows),1,1)
    return [('EDID',z(name)),('SCHR',header),('SCDA',code),('SCTX',src.encode('ascii')),*[part for i,r in enumerate(rows,1) for part in [('SLSD',struct.pack('<I12xB7x',i,{'float':0,'short':1,'long':1,'string_var':2,'array_var':3}[r['type']])),('SCVR',z(r['name']))]],*[( 'SCRO',ref) for ref in result.refs]]


def parts(key,s,form):return [(t,fid(form(b)) if t=='SCRO' else b) for t,b in compile_script(key,s)]


def update_script(s,key,declarations,source):
    """Append-only variable slots prevent invalidating published saves or other scripts."""
    from ftt.narrative.quest_actions import parse_source
    q=s['quests'][key];old=variables(q);rows=[]
    for line in declarations.splitlines():
        line=line.split(';',1)[0].strip()
        if not line:continue
        m=re.fullmatch(r'(short|long|float|string_var|array_var)\s+([A-Za-z][A-Za-z0-9_]*)',line,re.I)
        if not m:raise ValueError('Use one declaration per line: short / long / float / string_var / array_var Name')
        rows.append({'type':m[1].lower(),'name':m[2]})
    if rows[:len(old)]!=old:raise ValueError('Existing variable names, types and order must stay unchanged. Append new variables below them.')
    previous=q.get('script');q['script']={'variables':rows,'actions':[]}
    try:
        variables(q);q['script']['actions']=parse_source(source,s,scope=key);compile_script(key,s)
    except Exception:
        if previous is None:q.pop('script',None)
        else:q['script']=previous
        raise
    return q['script']
