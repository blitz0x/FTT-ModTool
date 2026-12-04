"""Project-owned custom New Game quest and conservative legacy template repair."""
from copy import deepcopy,copy
from narrative import state,is_background_script

LEGACY_NAME='Skip introduction — custom new game (experimental)'
OPENING_QUESTS={'VCG00':0x00102037,'VCG01':0x00104C1C}

def is_start(q):
    return is_background_script(q) and not q.get('start') and (q.get('new_game_start') is True or q.get('name')==LEGACY_NAME)

def startup_quest(w):
    quests=[q['edid'] for k,q in state(w)['quests'].items() if is_start(q) and 'quests:'+k not in w.export_exclusions]
    if len(quests)>1:raise ValueError('This project has more than one New Game script. Include only one before building.')
    return quests[0] if quests else None

def phased_body(flag,caps,move,special,tags='SetTagSkills 3',*,legacy=False):
    """First stop the opening, then leave Doc's cell before opening the review menu.
    The compiler also runs the first guarded branch at the engine's New Game MenuMode entry.
    1 and 4 remain completed legacy latches; phase 6 means travel has been requested.
    """
    menus=[] if legacy else [f'ElseIf {flag} == 7',f'    Set {flag} to 8','    '+tags,
        f'ElseIf {flag} == 8',f'    Set {flag} to 2','    ShowTraitMenu']
    return '\n'.join([f'If {flag} == 0','    StopQuest VCG00','    StopQuest VCG01',f'    Set {flag} to 5',
        f'ElseIf {flag} == 5',f'    Set {flag} to 6','    '+move,
        f'ElseIf {flag} == 6',f'    Set {flag} to {2 if legacy else 7}','    '+special,*menus,
        f'ElseIf {flag} == 2',f'    Set {flag} to 3','    '+caps,
        f'ElseIf {flag} == 3','    StopQuest VCG00','    StopQuest VCG01',f'    Set {flag} to 4','    EnablePlayerControls','EndIf'])


def opening_guard(source):
    """Only the exact guarded first branch is eligible for early MenuMode execution.
    Do not copy a customized branch or any inventory, travel or menu action into MenuMode.
    """
    import re
    lines=[x.strip() for x in source.splitlines()]
    if len(lines)<6:return None
    m=re.fullmatch(r'If \(([A-Za-z][A-Za-z0-9_]*) == 0\)',lines[0])
    if not m:return None
    flag=m[1]
    if lines[1:5]!=['StopQuest VCG00','StopQuest VCG01',f'Set {flag} to 5',f'ElseIf ({flag} == 5)']:return None
    return '\n'.join(lines[:4]+['EndIf'])


def repair(w):
    """Upgrade exact older template shapes only, preserving destination, caps and budget."""
    from ftt.narrative.quest_actions import compile_topic
    from ftt.narrative.persistent_quests import variables,update_script
    from ftt.gameplay.visual_gameplay import guard_name
    import re
    s=state(w);updated=None
    for key,q in s['quests'].items():
        if not is_start(q) or not q.get('script'):continue
        decl='\n'.join(r['type']+' '+r['name'] for r in variables(q))
        src=compile_topic(q['script'],s,key)[0];lines=[x.strip() for x in src.splitlines()]
        flag=guard_name(decl,src)
        if flag and len(lines) in (6,7) and lines[2]=='EnablePlayerControls' and lines[3].startswith('Player.AddItem Caps001 ') and lines[4].startswith('Player.MoveTo '):
            caps,move=lines[3:5];special=lines[5] if len(lines)==7 else 'ShowLoveTesterMenuParams 40'
        else:
            m=re.fullmatch(r'If \(([A-Za-z][A-Za-z0-9_]*) == 0\)',lines[0]) if lines else None
            if not m:continue
            flag=m[1]
            if len(lines)==11:
                special,caps,move=lines[2],lines[5],lines[6]
                expected=[f'If ({flag} == 0)',f'Set {flag} to 2',special,f'ElseIf ({flag} == 2)',f'Set {flag} to 3',caps,move,f'ElseIf ({flag} == 3)',f'Set {flag} to 4','EnablePlayerControls','EndIf']
            elif len(lines)==17:
                special,caps,move=lines[6],lines[9],lines[10]
                expected=[f'If ({flag} == 0)','StopQuest VCG00','StopQuest VCG01',f'Set {flag} to 5',f'ElseIf ({flag} == 5)',f'Set {flag} to 2',special,f'ElseIf ({flag} == 2)',f'Set {flag} to 3',caps,move,f'ElseIf ({flag} == 3)','StopQuest VCG00','StopQuest VCG01',f'Set {flag} to 4','EnablePlayerControls','EndIf']
            else:
                # Match the entire preview.58 template, never rewrite customized scripts.
                if len(lines)!=19:continue
                move,special,caps=lines[6],lines[9],lines[12]
                expected=[re.sub(r'^(If|ElseIf) (.+)$',r'\1 (\2)',x.strip()) for x in phased_body(flag,caps,move,special,legacy=True).splitlines()]
            if lines!=expected:continue
        if not caps.startswith('Player.AddItem Caps001 ') or not move.startswith('Player.MoveTo '):continue
        m=re.fullmatch(r'(?:ShowLoveTesterMenuParams|SetSPECIALPoints) ([0-9]+)',special)
        if not m:continue
        if updated is None:updated=deepcopy(s)
        update_script(updated,key,decl,phased_body(flag,caps,move,'SetSPECIALPoints '+m[1]))
        updated['quests'][key].pop('graph_layout',None)
    if updated is None:return w
    result=copy(w);result.narrative=updated;return result

START_KEYS=('schargenquest','sintromovie')

def ini_values(text):
    values={};general=False;seen=False
    for line in text.splitlines():
        stripped=line.strip()
        if stripped.startswith('[') and stripped.endswith(']'):
            general=stripped.casefold()=='[general]'
            if general and seen:raise ValueError('Duplicate [General] sections in NVForever.ini.')
            seen|=general
        elif general and '=' in stripped and not stripped.startswith(('#',';')):
            key,value=stripped.split('=',1);key=key.strip().casefold()
            if key in START_KEYS:values[key]=value.strip()
    return values

def with_values(text,values):
    lines=[];general=False;seen=False
    def add():
        lines.extend(k+'='+values[k.casefold()] for k in ('sCharGenQuest','sIntroMovie') if k.casefold() in values)
    for line in text.splitlines():
        stripped=line.strip()
        if stripped.startswith('[') and stripped.endswith(']'):
            if general:add()
            general=stripped.casefold()=='[general]';seen|=general
        elif general and '=' in stripped and stripped.split('=',1)[0].strip().casefold() in START_KEYS:continue
        lines.append(line)
    if general:add()
    elif not seen and values:lines.extend(['','[General]']);add()
    return '\n'.join(lines)+'\n'

def activation(home,folder,files,desired,legacy=None):
    """Merge startup into the same journal as the plugin and activation files.
    Keep other profile settings, restore prior values only while still owned.
    """
    import json
    from mo2_resources import checked_path
    marker=checked_path(home,'.ftt-new-game.json');ini=checked_path(home,'NVForever.ini')
    data=json.loads(marker.read_text(encoding='utf8')) if marker.is_file() else {}
    if data and data.get('folder')!=folder.name:
        if desired:raise ValueError('Another installed ModTool project owns New Game. Disable that mod before installing this alternate start.')
        return files
    if not desired and not data and not legacy:return files
    text=files.get(ini,ini.read_text(encoding='utf-8-sig') if ini.is_file() else '')
    current=ini_values(text)
    if not data and legacy and current.get('schargenquest','').casefold()==legacy.casefold():
        # Previous releases wrote these keys in isolated homes without tracking them.
        data={'folder':folder.name,'quest':legacy,'previous':{}}
    if data:
        expected={'schargenquest':data['quest'],'sintromovie':''}
        if current!=expected:
            if desired:raise ValueError('New Game settings were changed outside ModTool. Restore the previous custom startup settings or disable this mod before rebuilding.')
            # Do not overwrite external edits when relinquishing ownership.
            files[marker]='{}\n';return files
    if desired:
        previous=data['previous'] if data else current
        files[ini]=with_values(text,{'schargenquest':desired,'sintromovie':''})
        files[marker]=json.dumps({'folder':folder.name,'quest':desired,'previous':previous},indent=2)+'\n'
    elif data:
        files[ini]=with_values(text,data['previous']);files[marker]='{}\n'
    return files
