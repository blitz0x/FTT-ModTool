"""Project-owned dialogue result actions and stable-ID conditional expressions."""
import re
from core import fid
from records import valid_name
from ftt.gameplay.native_script import ProgramCompiler, CompiledResult, FUNCTIONS, QUERIES, PRECEDENCE

KINDS=('Start quest','Set stage','Show objective','Hide objective','Complete objective','Reopen objective','Stop quest','Complete all objectives')
COMMANDS={'Start quest':('StartQuest',None),'Set stage':('SetStage','stages'),'Show objective':('SetObjectiveDisplayed','objectives',1),'Hide objective':('SetObjectiveDisplayed','objectives',0),'Complete objective':('SetObjectiveCompleted','objectives',1),'Reopen objective':('SetObjectiveCompleted','objectives',0),'Stop quest':('StopQuest',None),'Complete all objectives':('CompleteAllObjectives',None)}
CONTROL=('If','ElseIf','Else','EndIf','Return')
SOURCE_ONLY=CONTROL+('Award XP','Set variable','Reference action','Project record action')
NUM=r'(?:[0-9]{1,10}(?:\.[0-9]{0,10})?|\.[0-9]{1,10})'
TOKEN=re.compile(r'\s*('+NUM+r'|[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?|==|!=|<=|>=|&&|\|\||[()+*/%<>\-])')

def names(s):
    result={}
    for k,q in s['quests'].items():result.setdefault(q['edid'].casefold(),[]).append(k)
    return result

def lookup(name,s):
    keys=names(s).get(name.casefold(),[])
    if len(keys)!=1:raise ValueError('Unknown or ambiguous project quest: '+name)
    return keys[0]

def quest(key,s):
    if not isinstance(key,str) or key not in s['quests']:raise ValueError('Quest action target is missing')
    q=s['quests'][key];ed=valid_name(q['edid'])
    if names(s).get(ed.casefold())!=[key]:raise ValueError('Ambiguous project quest: '+ed)
    return q,ed

def check_index(index,q,collection):
    if type(index) is not int or index not in {x['index'] for x in q[collection]}:raise ValueError('Quest action target '+collection+' index does not exist')
    if not 0<=index<=(32767 if collection=='stages' else 2147483647):raise ValueError('Quest action index is out of range')

class ExpressionParser:
    def __init__(self,text,s,scope=None):
        self.tokens=[];self.i=0;self.s=s;self.scope=scope
        while text.strip():
            m=TOKEN.match(text)
            if not m:raise ValueError('Invalid expression near '+text[:30])
            self.tokens.append(m[1]);text=text[m.end():]
            if len(self.tokens)>500:raise ValueError('Expression exceeds 500 tokens')
    def peek(self):return self.tokens[self.i] if self.i<len(self.tokens) else ''
    def take(self):
        t=self.peek()
        if not t:raise ValueError('Incomplete expression')
        self.i+=1;return t
    def parse(self):
        expr=self.expr(1)
        if self.peek():raise ValueError('Unexpected expression token: '+self.peek())
        return expr
    def expr(self,minimum):
        t=self.take()
        if t=='-':left=['neg',self.expr(7)]
        elif t=='(':
            left=self.expr(1)
            if self.take()!=')':raise ValueError('Expected closing parenthesis')
        elif re.fullmatch(NUM,t):left=['number',t]
        elif (formcmd:=__import__('ftt.gameplay.script_record_calls', fromlist=["*"]).match(t,True)):
            left=['project_record_query',formcmd,__import__('ftt.gameplay.script_record_calls', fromlist=["*"]).parse(formcmd,self.take(),self.s)]
        elif t.casefold()=='getbuttonpressed':left=['button_pressed']
        elif t.casefold()=='player.getincell':
            from ftt.narrative.quest_targets import resolve
            left=['in_cell',resolve(self.s,self.take())]
        elif t.casefold() in ('player.getlevel','player.isincombat'):
            left=['player_state',{'player.getlevel':'GetLevel','player.isincombat':'IsInCombat'}[t.casefold()]]
        elif t.casefold()=='player.getequipped':
            from ftt.gameplay.script_inventory import resolve
            left=['equipped',resolve(self.s,self.take())]
        elif t.casefold()=='player.getitemcount':
            from ftt.gameplay.script_inventory import resolve
            left=['item_count',resolve(self.s,self.take())]
        elif (cmd:=__import__('reference_script').match(t.split('.')[-1],__import__('reference_script').QUERIES)) and ('.' not in t or t.lower().startswith('player.') or __import__('ftt.gameplay.script_references', fromlist=["*"]).PAT.fullmatch(t.split('.')[0])):
            from reference_script import QUERIES as RQ,query_arg
            left=['reference_query',('player' if t.lower().startswith('player.') else __import__('ftt.gameplay.script_references', fromlist=["*"]).token(t.split('.')[0])) if '.' in t else 'self',cmd,[query_arg(cmd,self.take())] if RQ[cmd][1] else []]
        else:
            cmd=next((k for k in QUERIES if k.casefold()==t.casefold()),None)
            if not cmd:
                from ftt.narrative.persistent_quests import resolve
                left=resolve(self.s,t,self.scope)
                return self.infix(left,minimum)
            name=self.take()
            if cmd=="GetQuestCompleted" and name.casefold()=="vcg01":
                left=["intro_completed"]
                return self.infix(left,minimum)
            key=lookup(name,self.s);args=[]
            if QUERIES[cmd][1]:
                arg=self.take()
                if not re.fullmatch(r'[0-9]{1,10}',arg):raise ValueError('Expected literal stage/objective index')
                args=[int(arg)]
            left=['query',cmd,key,args]
        return self.infix(left,minimum)
    def infix(self,left,minimum):
        while PRECEDENCE.get(self.peek(),0)>=minimum:
            op=self.take();left=['binary',op,left,self.expr(PRECEDENCE[op]+1)]
        return left

def expression_source(n,s,depth=0,budget=None,scope=None):
    if budget is None:budget=[150]
    budget[0]-=1
    if budget[0]<0 or depth>80 or not isinstance(n,list) or not n:raise ValueError('Invalid or oversized expression')
    def sub(x):return expression_source(x,s,depth+1,budget,scope)
    if n==['button_pressed']:return 'GetButtonPressed'
    if n==['intro_completed']:return 'GetQuestCompleted VCG01'
    if n[0]=='project_record_query' and len(n)==3:
        return __import__('ftt.gameplay.script_record_calls', fromlist=["*"]).source(n[1],n[2],s,True)
    if n[0]=='reference_query':
        from reference_script import query_source
        return query_source(n,s)
    if n[0]=='in_cell' and len(n)==2:
        from ftt.narrative.quest_targets import label
        return 'Player.GetInCell '+label(s,n[1])
    if n[0]=='player_state' and len(n)==2 and n[1] in ('GetLevel','IsInCombat'):
        return 'Player.'+n[1]
    if n[0]=='equipped' and len(n)==2:
        from ftt.gameplay.script_inventory import label,resolve
        ed=label(s,n[1])
        if resolve(s,ed)!=n[1]:raise ValueError('Ambiguous equipped item')
        return 'Player.GetEquipped '+ed
    if n[0]=='item_count' and len(n)==2:
        from ftt.gameplay.script_inventory import label
        return 'Player.GetItemCount '+label(s,n[1])
    if n[0]=='variable':
        from ftt.narrative.persistent_quests import symbol
        return symbol(s,n,scope)
    if n[0]=='number' and len(n)==2 and isinstance(n[1],str) and re.fullmatch(NUM,n[1]):return n[1]
    if n[0]=='neg' and len(n)==2:return '(-'+sub(n[1])+')'
    if n[0]=='binary' and len(n)==4 and isinstance(n[1],str) and n[1] in PRECEDENCE:return '('+sub(n[2])+' '+n[1]+' '+sub(n[3])+')'
    if n[0]=='query' and len(n)==4 and isinstance(n[1],str) and n[1] in QUERIES:
        cmd,key,args=n[1:];q,ed=quest(key,s)
        if not isinstance(args,list) or len(args)!=QUERIES[cmd][1]:raise ValueError('Invalid query arguments')
        if args:check_index(args[0],q,'stages' if cmd=='GetStageDone' else 'objectives')
        return ' '.join([cmd,ed,*map(str,args)])
    raise ValueError('Invalid expression node')

def _row(row,s,compiler):
    if not isinstance(row,dict) or not isinstance(row.get('kind'),str):raise ValueError('Invalid quest action')
    kind=row['kind']
    from native_quest_source import KIND,source as native_source
    from ftt.gameplay.native_gameplay_calls import KIND as CALL_KIND, source as call_source
    if kind==__import__('ftt.gameplay.script_record_calls', fromlist=["*"]).KIND:
        return __import__('ftt.gameplay.script_record_calls', fromlist=["*"]).emit(row,compiler)
    if kind=='Stop vanilla opening quest':
        from ftt.gameplay.alternate_start import OPENING_QUESTS
        target=row.get('opening')
        if set(row)!={'kind','opening'} or not isinstance(target,str) or target not in OPENING_QUESTS:raise ValueError('Choose VCG00 or VCG01.')
        compiler.call('StopQuest',OPENING_QUESTS[target],[])
        return 'StopQuest '+target
    if kind=='Review SPECIAL attributes':
        if set(row)!={'kind','points'} or type(row['points']) is not int or not 7<=row['points']<=70:raise ValueError('SPECIAL total must be 7–70.')
        import struct
        compiler.emit(0x1218,struct.pack('<Hci',1,b'n',row['points']))
        return 'SetSPECIALPoints '+str(row['points'])
    if kind=='Choose tagged skills':
        if set(row)!={'kind','count'} or type(row['count']) is not int or not 1<=row['count']<=13:raise ValueError('Choose 1–13 tagged skills.')
        import struct
        compiler.emit(0x121A,struct.pack('<Hci',1,b'n',row['count']))
        return 'SetTagSkills '+str(row['count'])
    if kind=='Choose character traits':
        if set(row)!={'kind'}:raise ValueError('Invalid character traits action')
        compiler.emit(0x1268)
        return 'ShowTraitMenu'
    if kind=='Choose SPECIAL attributes':
        if set(row)!={'kind','points'} or type(row['points']) is not int or not 7<=row['points']<=70:raise ValueError('SPECIAL total must be 7–70.')
        import struct
        compiler.emit(0x1245,struct.pack('<Hci',1,b'n',row['points']))
        return 'ShowLoveTesterMenuParams '+str(row['points'])
    if kind=='Enable player controls':
        if set(row)!={'kind'}:raise ValueError('Invalid player controls action')
        compiler.emit(0x1060)
        return 'EnablePlayerControls'
    if kind=='Reference action':
        from reference_script import action
        subject=row.get('subject');prefix=''
        if subject is not None:
            from ftt.gameplay.script_references import token
            if subject=='player' and row.get('command')=='MoveTo':prefix='Player.'
            else:subject=token(subject);prefix=subject+'.'
        op,body,line=action(row.get('command'),row.get('args'),compiler.attached or subject is not None,compiler,subject);i=compiler.emit(op,body)
        if subject is not None:
            import struct
            compiler.prefixes[i]=struct.pack('<H',0x1c)+compiler.ref(0x14 if subject=='player' else subject)[1:]
        return prefix+line
    if kind==CALL_KIND:
        line=call_source(row,s,compiler);compiler.control('Return');return line
    if kind==KIND:
        line=native_source(row,s,compiler.scope)
        # Placeholder only for local structure/reference validation; persistent_quests
        # emits an inert whole-body fallback for engine-compiled scripts.
        compiler.control('Return');return line
    if kind=='Set variable':
        from ftt.narrative.persistent_quests import symbol
        target=row.get('target');expr=row.get('expr');line='Set '+symbol(s,target,compiler.scope)+' to '+expression_source(expr,s,scope=compiler.scope)
        compiler.assign(target,expr);return line
    if kind in CONTROL:
        expr=row.get('expr');line=kind
        if kind in ('If','ElseIf'):line+=' '+expression_source(expr,s,scope=compiler.scope)
        elif expr is not None:raise ValueError('Unexpected expression on '+kind)
        compiler.control(kind,expr);return line
    if kind in ('Give item','Take item'):
        from ftt.gameplay.script_inventory import label,resolve
        item=row.get('item');ed=label(s,item);count=row.get('count')
        if resolve(s,ed)!=item or type(count) is not int or not 1<=count<=2147483647:raise ValueError('Invalid item or quantity')
        cmd='AddItem' if kind=='Give item' else 'RemoveItem';compiler.inventory(cmd,item,count);return f'Player.{cmd} {ed} {count}'
    if kind=='Award XP':
        n=row.get('index')
        if type(n) is not int or not 1<=n<=2147483647:raise ValueError('XP must be a positive integer')
        compiler.call('RewardXP',None,[n]);return 'RewardXP '+str(n)
    if kind not in KINDS:raise ValueError('Invalid quest action')
    key=row.get('quest');q,ed=quest(key,s)
    cmd,collection,*flag=COMMANDS[kind];index=row.get('index');args=[]
    if collection:check_index(index,q,collection);args=[index,*flag]
    elif index is not None:raise ValueError('Unexpected quest action index')
    compiler.call(cmd,key,args);return ' '.join([cmd,ed,*map(str,args)])

def compile_topic(topic,s,scope=None,refs=None,attached=False):
    rows=topic.get('actions',[])
    if type(rows) is not list or len(rows)>100:raise ValueError('Invalid dialogue actions (maximum 100)')
    c=ProgramCompiler(s,scope,attached);lines=[];depth=0
    if refs is not None:
        for key in refs:c.ref(key)
    for i,row in enumerate(rows,1):
        try:
            line=_row(row,s,c);kind=row['kind']
            if kind in ('ElseIf','Else','EndIf'):depth-=1
            lines.append('    '*depth+line)
            if kind in ('If','ElseIf','Else'):depth+=1
        except ValueError as exc:raise ValueError(f'Action {i}: {exc}') from None
    src='\n'.join(lines)
    if len(src)>20000:raise ValueError('Canonical script source exceeds 20,000 characters')
    result=c.finish()
    from native_quest_source import is_native
    if scope in s['quests'] and is_native(s['quests'][scope]):
        from ftt.gameplay.script_references import NPC_PREFIX,ORIG_PREFIX
        if any(row.get('kind')=='Reference action' and row.get('command')=='MoveTo' for row in rows):raise ValueError('Scripted travel currently requires standard bytecode scripts (no extended-source declarations).')
        if any(isinstance(k,str) and k.startswith((NPC_PREFIX,ORIG_PREFIX)) for k in result.refs):raise ValueError('Original and NPC targets currently require standard bytecode scripts (no extended-source declarations).')
        # Keep reference resolution and structural validation, but never return a
        # partially executable program when the source needs NVForever.
        result=CompiledResult(bytes.fromhex('1e000000'),result.refs,engine_source=True)
    return src,result

def source(topic,s,attached=False):return compile_topic(topic,s,attached=attached)[0]

def parse_source(text,s,scope=None,attached=False):
    if len(text)>20000:raise ValueError('Script source exceeds 20,000 characters')
    rows=[];functions={k.casefold():k for k in FUNCTIONS};controls={k.casefold():k for k in CONTROL};c=ProgramCompiler(s,scope,attached);last=1
    for lineno,line in enumerate(text.splitlines(),1):
        line=line.split(';',1)[0].strip()
        if not line:continue
        last=lineno
        try:
            head,*tail=line.split(None,1);rest=tail[0] if tail else '';low=head.casefold()
            from ftt.gameplay.native_gameplay_calls import matches as matches_gameplay, parse as parse_gameplay
            from reference_script import ACTIONS,match
            if (formcmd:=__import__('ftt.gameplay.script_record_calls', fromlist=["*"]).match(head,False)):
                row={'kind':__import__('ftt.gameplay.script_record_calls', fromlist=["*"]).KIND,'command':formcmd,'record':__import__('ftt.gameplay.script_record_calls', fromlist=["*"]).parse(formcmd,rest,s)}
            elif low=='stopquest' and rest.upper() in ('VCG00','VCG01'):
                row={'kind':'Stop vanilla opening quest','opening':rest.upper()}
            elif low=='setspecialpoints':
                if not rest.isdecimal() or not 7<=int(rest)<=70:raise ValueError('SPECIAL total must be 7–70.')
                row={'kind':'Review SPECIAL attributes','points':int(rest)}
            elif low=='settagskills':
                if not rest.isdecimal() or not 1<=int(rest)<=13:raise ValueError('Choose 1–13 tagged skills.')
                row={'kind':'Choose tagged skills','count':int(rest)}
            elif low=='showtraitmenu':
                if rest:raise ValueError('ShowTraitMenu takes no arguments.')
                row={'kind':'Choose character traits'}
            elif low=='showlovetestermenuparams':
                if not rest.isdecimal() or not 7<=int(rest)<=70:raise ValueError('SPECIAL total must be 7–70.')
                row={'kind':'Choose SPECIAL attributes','points':int(rest)}
            elif low=='enableplayercontrols':
                if rest.split() not in ([],['1']*7):raise ValueError('Use EnablePlayerControls without arguments to enable all controls.')
                row={'kind':'Enable player controls'}
            elif low=='player.moveto':
                from ftt.gameplay.script_references import token
                args=rest.split()
                if args:args[0]=token(args[0])
                row={'kind':'Reference action','command':'MoveTo','args':args,'subject':'player'}
            elif (cmd:=match(head,ACTIONS)):
                row={"kind":"Reference action","command":cmd,"args":rest.split()}
            elif '.' in head and (cmd:=match(head.split('.')[-1],ACTIONS)) and __import__('ftt.gameplay.script_references', fromlist=["*"]).PAT.fullmatch(head.split('.')[0]):
                from ftt.gameplay.script_references import token
                row={"kind":"Reference action","command":cmd,"args":rest.split(),"subject":token(head.split('.')[0])}
            elif matches_gameplay(line):
                row=parse_gameplay(line,s,scope)
            elif low in controls:
                kind=controls[low];row={'kind':kind}
                if kind in ('If','ElseIf'):row['expr']=ExpressionParser(rest,s,scope).parse()
                elif rest:raise ValueError(kind+' takes no arguments')
            elif low=='let':
                from native_quest_source import parse as parse_native
                row=parse_native(line,s,scope)
            elif low=='set':
                from ftt.narrative.persistent_quests import resolve
                match=re.fullmatch(r'(\S+)\s+to\s+(.+)',rest,re.I)
                if not match:raise ValueError('Use Set Variable to Expression')
                row={'kind':'Set variable','target':resolve(s,match[1],scope),'expr':ExpressionParser(match[2],s,scope).parse()}
            elif low in ('player.additem','player.removeitem'):
                from ftt.gameplay.script_inventory import resolve
                args=rest.split()
                if len(args)!=2 or not re.fullmatch(r'[0-9]{1,10}',args[1]):raise ValueError('Expected item Editor ID and positive quantity')
                row=dict(kind='Give item' if low.endswith('additem') else 'Take item',item=resolve(s,args[0]),count=int(args[1]))
            elif low=='rewardxp':
                if not re.fullmatch(r'[0-9]{1,10}',rest):raise ValueError('RewardXP requires a positive integer')
                row={'kind':'Award XP','index':int(rest)}
            else:
                words=line.replace(',',' ').split();cmd=functions.get(low)
                if not cmd:raise ValueError('Unsupported command: '+head)
                _,nargs=FUNCTIONS[cmd]
                if len(words)!=2+nargs:raise ValueError(f'{cmd} requires a quest Editor ID and {nargs} integer argument(s)')
                key=lookup(words[1],s)
                if any(not re.fullmatch(r'[0-9]{1,10}',n) for n in words[2:]):raise ValueError('Expected literal nonnegative integers')
                args=list(map(int,words[2:]));index=args[0] if args else None
                if nargs==2 and args[1] not in (0,1):raise ValueError('Objective state must be 0 or 1')
                kind=next(k for k,v in COMMANDS.items() if v[0]==cmd and (len(v)<3 or v[2]==args[-1]))
                row=dict(kind=kind,quest=key,index=index)
            _row(row,s,c);rows.append(row)
            if len(rows)>100:raise ValueError('Maximum 100 actions')
        except ValueError as exc:raise ValueError(f'Line {lineno}: {exc}') from None
    try:
        c.finish();compile_topic({'actions':rows},s,scope,attached=attached)
    except ValueError as exc:raise ValueError(f'Line {last}: {exc}') from None
    return rows

def validate(topic,s):compile_topic(topic,s)
def ready(topic,s):
    try:compile_topic(topic,s);return True
    except ValueError:return False

def pending(s):return [(qk,t,q,d) for qk,q in s['quests'].items() for t,d in q['topics'].items() if not ready(d,s)]

def script_parts(topic,s,form):
    from narrative import empty_script
    src,result=compile_topic(topic,s)
    if not result.code:return empty_script()
    return [('SCHR',result.header),('SCDA',result.code),('SCTX',src.replace('\n','\r\n').encode('ascii')),*[('SCRO',fid(form(r))) for r in result.refs]]
