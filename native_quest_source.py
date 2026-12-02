"""Narrow, opt-in NVForever source-compiled quest path.
No private IR or invented opcodes. Only typed local-only extender operations here;
ordinary quest actions still use the existing stable form resolver.
"""
import re

TYPES = ('string_var', 'array_var')
KIND = 'NVForever assignment'
ID = r'[A-Za-z][A-Za-z0-9_]*'
INTEGER = r'-?[0-9]{1,10}'
TEXT = r'"[ -!#-:<-~]{0,256}"'  # no double quote or semicolon


def is_native(q):
    from ftt.narrative.persistent_quests import variables
    return any(r['type'] in TYPES for r in variables(q))


def local(s, scope, token, allowed):
    from ftt.narrative.persistent_quests import variables
    if scope is None or scope not in s['quests']:
        raise ValueError('NVForever assignments require a persistent quest script')
    for i, row in enumerate(variables(s['quests'][scope]), 1):
        if row['name'].casefold() == token.casefold():
            if row['type'] not in allowed:
                raise ValueError(f'{token} must be declared as {" or ".join(allowed)}')
            return i
    raise ValueError('Unknown local variable: '+token)


def parse(line, s, scope):
    m = re.fullmatch(r'Let\s+('+ID+r')\s*:=\s*(.+)', line, re.I)
    if not m:
        raise ValueError('Use Let LocalVariable := SupportedExpression')
    target, rhs = m.groups()
    if rhs.casefold()=='getsecondspassed':
        return dict(kind=KIND, operation='seconds', target=local(s,scope,target,('float',)), value=None)
    if re.fullmatch(TEXT, rhs) and "\\" not in rhs:
        return dict(kind=KIND, operation='string', target=local(s,scope,target,('string_var',)), value=rhs[1:-1])
    m = re.fullmatch(r'Ar_List\s+(.+)', rhs, re.I)
    if m:
        tokens = [x.strip() for x in m[1].split(',')]
        if not 1 <= len(tokens) <= 64 or any(not re.fullmatch(INTEGER,x) or not -2147483648 <= int(x) <= 2147483647 for x in tokens):
            raise ValueError('Ar_List currently accepts 1–64 comma-separated signed integers')
        return dict(kind=KIND, operation='list', target=local(s,scope,target,('array_var',)), value=[int(x) for x in tokens])
    m = re.fullmatch(r'(Ar_Size|sv_Length)\s+('+ID+r')', rhs, re.I)
    if m:
        op='size' if m[1].casefold()=='ar_size' else 'length'
        return dict(kind=KIND, operation=op, target=local(s,scope,target,('short','long','float')), value=local(s,scope,m[2],('array_var',) if op=='size' else ('string_var',)))
    raise ValueError('Unsupported NVForever expression. Supported: Ar_List, Ar_Size, sv_Length, GetSecondsPassed and string literals.')


def source(row,s,scope):
    from ftt.narrative.persistent_quests import variable
    if scope is None or scope not in s['quests'] or not is_native(s['quests'][scope]):
        raise ValueError('NVForever assignments require an array_var or string_var declaration in a persistent quest')
    if set(row) != {'kind','operation','target','value'}:
        raise ValueError('Invalid NVForever assignment')
    _, target=variable(s,scope,row['target']);op=row['operation'];value=row['value']
    if op=='seconds' and value is None:rhs='GetSecondsPassed'
    elif op=='string' and isinstance(value,str):rhs='"'+value+'"'
    elif op=='list' and isinstance(value,list) and all(type(x) is int for x in value):rhs='Ar_List '+', '.join(map(str,value))
    elif op in ('size','length') and type(value) is int:
        _, arg=variable(s,scope,value);rhs=('Ar_Size ' if op=='size' else 'sv_Length ')+arg['name']
    else:raise ValueError('Invalid NVForever assignment value')
    line='Let '+target['name']+' := '+rhs
    if parse(line,s,scope)!=row:raise ValueError('Invalid NVForever assignment types')
    return line


def status(q, byte_count):
    if is_native(q):
        return 'Source checks passed • NVForever runtime compilation required; safe inert fallback. Verify in game.'
    return f'Valid standard quest script • {byte_count} bytes. Runtime behavior still requires playtest.'


EXAMPLE_DECL = 'short Granted\nlong Count\narray_var Rewards\nstring_var Label\nlong LabelLength'
EXAMPLE_BODY = ('If Granted == 0\n    Let Rewards := Ar_List 10, 20, 30\n    Let Count := Ar_Size Rewards\n'
                '    Let Label := "FTT"\n    Let LabelLength := sv_Length Label\n'
                '    If Count == 3 && LabelLength == 3\n        Player.AddItem Caps001 100\n'
                '        Set Granted to 1\n    EndIf\nEndIf')


def warnings(world):
    from narrative import state
    from export_selection import excluded
    return [f"{q['name']}: experimental NVForever source script. Requires CompileSource=auto (or always). If compilation fails, the script does nothing; verify behavior in game."
            for key,q in state(world)['quests'].items() if not excluded(world,'quests:'+key) and is_native(q)]
