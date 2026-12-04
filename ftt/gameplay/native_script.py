"""Native FNV result-script compiler (quest calls and conditional expressions).

Format evidence: NVForever docs/spec-notes/scripts.md sections 1.2, 2.1–2.4,
script-compiler.md section 3; mod.gib.me/fonv/functions.html (opcode table).
No external executable or extender opcodes. Ref indices are 1-based; numeric
arguments are tagged signed int32, including stage/objective indices.
"""
from dataclasses import dataclass
import struct

# opcode, number of literal integer arguments after the quest reference
FUNCTIONS = {
    'StartQuest': (0x1036, 0),
    'StopQuest': (0x1037, 0),
    'CompleteAllObjectives': (0x11AD, 0),
    'SetStage': (0x1039, 1),
    'SetObjectiveDisplayed': (0x11A3, 2),
    'SetObjectiveCompleted': (0x11A2, 2),
}

@dataclass(frozen=True)
class CompiledResult:
    code: bytes
    refs: tuple
    engine_source: bool = False

    @property
    def header(self):
        return struct.pack('<4sIIIHH', b'\0'*4, len(self.refs), len(self.code), 0, 0, 1 if self.code else 0)


def compile_calls(calls):
    """Compile validated (command, project quest key, integer args) tuples.
    Keep symbolic references until final plugin master slots are known.
    """
    refs = []
    indices = {}
    code = bytearray()
    for command, quest, args in calls:
        if command not in FUNCTIONS:
            raise ValueError('Unsupported result script command: '+str(command))
        opcode, nargs = FUNCTIONS[command]
        if len(args) != nargs or any(type(n) is not int or not 0 <= n <= 0x7fffffff for n in args):
            raise ValueError('Invalid integer arguments for '+command)
        if command.startswith('SetObjective') and args[-1] not in (0, 1):
            raise ValueError('Objective state must be 0 or 1')
        if quest not in indices:
            refs.append(quest)
            if len(refs)>65535:raise ValueError('Too many script references')
            indices[quest] = len(refs)
        body = struct.pack('<HcH', 1+nargs, b'r', indices[quest])
        body += b''.join(struct.pack('<ci', b'n', n) for n in args)
        code += struct.pack('<HH', opcode, len(body)) + body
        if len(code)>65535:raise ValueError('Result script exceeds native size limit')
    return CompiledResult(bytes(code), tuple(refs))

# Native expression calls, opcode and integer arguments following the quest.
QUERIES = {
    'GetQuestRunning': (0x1038, 0), 'GetStage': (0x103A, 0),
    'GetStageDone': (0x103B, 1), 'GetObjectiveCompleted': (0x11A4, 1),
    'GetObjectiveDisplayed': (0x11A5, 1), 'GetQuestCompleted': (0x1222, 0),
}
PRECEDENCE = {op:i for i,ops in enumerate(('&&','||','== !=','< > <= >=','+ -','* / %'),1) for op in ops.split()}

class ProgramCompiler:
    """Encode flat statement streams with symbolic references and patched branch spans.
    See NVForever spec-notes/scripts.md sections 2.1–2.6. No extender opcodes.
    """
    def __init__(self, s=None, scope=None, attached=False):
        self.s=s;self.scope=scope;self.attached=attached
        self.refs=[];self.indices={};self.statements=[];self.stack=[];self.prefixes={}
    def ref(self,key):
        if key not in self.indices:
            self.refs.append(key);self.indices[key]=len(self.refs)
        if len(self.refs)>65535:raise ValueError('Too many script references')
        return b'r'+struct.pack('<H',self.indices[key])
    def quest_args(self,key,args):
        return struct.pack('<H',len(args)+1)+self.ref(key)+b''.join(struct.pack('<ci',b'n',n) for n in args)
    def emit(self,op,body=b''):
        self.statements.append((op,body));return len(self.statements)-1
    def patch(self,i):
        op,body=self.statements[i];self.statements[i]=(op,struct.pack('<H',len(self.statements)-i-1)+body[2:])
    def expression(self,node):
        kind=node[0]
        if kind=='variable':
            from ftt.narrative.persistent_quests import encode_variable
            return b' '+encode_variable(self.s,node,self)
        if kind=='number':return b' '+node[1].encode('ascii')
        if node==['intro_completed']:
            body=self.quest_args(0x00104C1C,[]);return b' X'+struct.pack('<HH',QUERIES['GetQuestCompleted'][0],len(body))+body
        if kind=='button_pressed' and node==['button_pressed']:return b' X'+struct.pack('<HH',0x101f,0)
        if kind=='project_record_query':
            return __import__('ftt.gameplay.script_record_calls', fromlist=["*"]).expression(node,self)
        if kind=='reference_query':
            from reference_script import query
            return query(node,self)
        if kind=='player_state':
            op={'GetLevel':0x1050,'IsInCombat':0x1121}[node[1]];return b' '+self.ref(0x14)+b'X'+struct.pack('<HH',op,0)
        if kind=='equipped':
            player=self.ref(0x14);body=struct.pack('<H',1)+self.ref(node[1]);return b' '+player+b'X'+struct.pack('<HH',0x10B6,len(body))+body
        if kind in ('item_count','in_cell'):
            player=self.ref(0x14);body=struct.pack('<H',1)+self.ref(node[1]);return b' '+player+b'X'+struct.pack('<HH',0x102F if kind=='item_count' else 0x1043,len(body))+body
        if kind=='query':
            op,_=QUERIES[node[1]];body=self.quest_args(node[2],node[3]);return b' X'+struct.pack('<HH',op,len(body))+body
        if kind=='neg':return self.expression(node[1])+b' ~'
        if kind=='binary':return self.expression(node[2])+self.expression(node[3])+b' '+node[1].encode('ascii')
        raise ValueError('Invalid expression node')
    def assign(self,target,expr):
        from ftt.narrative.persistent_quests import encode_variable
        b=self.expression(expr);self.emit(0x15,encode_variable(self.s,target,self)+struct.pack('<H',len(b))+b)
    def control(self,kind,expr=None):
        if kind=='If':
            if len(self.stack)>=20:raise ValueError('Maximum conditional nesting is 20')
        elif kind in ('ElseIf','Else','EndIf'):
            if not self.stack:raise ValueError(kind+' without matching If')
            i,has_else=self.stack.pop()
            if has_else and kind!='EndIf':raise ValueError(kind+' after Else')
            self.patch(i)
        if kind in ('If','ElseIf'):
            b=self.expression(expr);i=self.emit(0x16 if kind=='If' else 0x18,struct.pack('<HH',0,len(b))+b);self.stack.append((i,False))
        elif kind=='Else':self.stack.append((self.emit(0x17,b'\0\0'),True))
        elif kind=='EndIf':self.emit(0x19)
        elif kind=='Return':self.emit(0x1e)
        else:raise ValueError('Unsupported control statement: '+kind)
    def inventory(self,command,item,count):
        player=self.ref(0x14);body=self.quest_args(item,[count]);i=self.emit({'AddItem':0x1002,'RemoveItem':0x1052}[command],body);self.prefixes[i]=struct.pack('<H',0x1c)+player[1:]
    def call(self,command,quest,args):
        if command=='RewardXP':self.emit(0x1177,struct.pack('<Hci',1,b'n',args[0]));return
        opcode,nargs=FUNCTIONS[command]
        if len(args)!=nargs:raise ValueError('Invalid argument count')
        self.emit(opcode,self.quest_args(quest,args))
    def finish(self):
        if self.stack:raise ValueError('Missing EndIf for open If block')
        code=b''.join(self.prefixes.get(i,b'')+struct.pack('<HH',op,len(body))+body for i,(op,body) in enumerate(self.statements))
        if len(code)>65535:raise ValueError('Result script exceeds native size limit')
        return CompiledResult(code,tuple(self.refs))
