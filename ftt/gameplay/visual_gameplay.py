"""Visual authoring over the same script draft and compiler. No parallel graph state."""
import re
from copy import copy,deepcopy
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from design_ui import PANEL,FG
from window_policy import EditorWindow
from ftt.gameplay.native_gameplay_calls import ACTOR_VALUES,CALLS
from reference_script import ACTOR_CODES

OPS=('==','!=','>','>=','<','<=')
# label -> (argument fields, template); fields are presented in a dialog, not code snippets.
FORMS={
    'Stop vanilla opening sequence':((),'StopQuest VCG00'),
    'Stop Doc Mitchell introduction':((),'StopQuest VCG01'),
    'Review and choose SPECIAL':(('Total SPECIAL points',),'SetSPECIALPoints {0}'),
    'Choose tagged skills':(('Number of tagged skills',),'SetTagSkills {0}'),
    'Choose character traits (including Wild Wasteland)':((),'ShowTraitMenu'),
    'Open Vigor Tester':(('Total SPECIAL points',),'ShowLoveTesterMenuParams {0}'),
    'Enable all player controls':((),'EnablePlayerControls'),
    'Give player an item':(('Item','Quantity'),'Player.AddItem {0} {1}'),
    'Remove player item':(('Item','Quantity'),'Player.RemoveItem {0} {1}'),
    'Grant experience':(('Quantity',),'RewardXP {0}'),
    'Set numeric variable':(('Variable','Value / expression'),'Set {0} to {1}'),
    'If player has items':(('Item','Comparison','Quantity'),'If Player.GetItemCount {0} {1} {2}'),
    'If quest stage matches':(('Quest','Comparison','Stage'),'If GetStage {0} {1} {2}'),
    'If attached reference scale matches':(('Comparison','Scale'),'If GetScale {0} {1}'),
    'If attached reference position matches':(('Axis','Comparison','Position'),'If GetPos {0} {1} {2}'),
    'If attached reference rotation matches':(('Axis','Comparison','Degrees'),'If GetAngle {0} {1} {2}'),
    'If attached reference disabled':((),'If GetDisabled == 1'),
    'If attached reference 3D loaded':((),'If HasLoaded3D == 1'),
    'If player scale matches':(('Comparison','Scale'),'If Player.GetScale {0} {1}'),
    'If player position matches':(('Axis','Comparison','Position'),'If Player.GetPos {0} {1} {2}'),
    'If player rotation matches':(('Axis','Comparison','Degrees'),'If Player.GetAngle {0} {1} {2}'),
    'If player 3D loaded':((),'If Player.HasLoaded3D == 1'),
    'If target actor stat matches':(('Target','Target attribute','Comparison','Amount'),'If {0}.GetActorValue {1} {2} {3}'),
    'If target actor base stat matches':(('Target','Target attribute','Comparison','Amount'),'If {0}.GetBaseActorValue {1} {2} {3}'),
    'If target actor permanent stat matches':(('Target','Target attribute','Comparison','Amount'),'If {0}.GetPermanentActorValue {1} {2} {3}'),
    'If target actor dead':(('Target','Comparison','Actor state'),'If {0}.GetDead {1} {2}'),
    'If target actor restrained':(('Target','Comparison','Actor state'),'If {0}.GetRestrained {1} {2}'),
    'If target actor has items':(('Target','Item','Comparison','Quantity'),'If {0}.GetItemCount {1} {2} {3}'),
    'If target scale matches':(('Target','Comparison','Scale'),'If {0}.GetScale {1} {2}'),
    'If target position matches':(('Target','Axis','Comparison','Position'),'If {0}.GetPos {1} {2} {3}'),
    'If target rotation matches':(('Target','Axis','Comparison','Degrees'),'If {0}.GetAngle {1} {2} {3}'),
    'If target disabled':(('Target',),'If {0}.GetDisabled == 1'),
    'If target 3D loaded':(('Target',),'If {0}.HasLoaded3D == 1'),
    'If target lock state matches':(('Target','Comparison','Lock state'),'If {0}.GetLocked {1} {2}'),
    'If target lock difficulty matches':(('Target','Comparison','Lock level'),'If {0}.GetLockLevel {1} {2}'),
    'If target open state matches':(('Target','Comparison','Open state'),'If {0}.GetOpenState {1} {2}'),
    'If variable matches':(('Variable','Comparison','Value / expression'),'If {0} {1} {2}'),
    'If custom condition':(('Expression',),'If {0}'),
    'Start quest':(('Quest',),'StartQuest {0}'),
    'Stop quest':(('Quest',),'StopQuest {0}'),
    'Set quest stage':(('Quest','Stage'),'SetStage {0} {1}'),
    'Show quest objective':(('Quest','Objective'),'SetObjectiveDisplayed {0} {1} 1'),
    'Hide quest objective':(('Quest','Objective'),'SetObjectiveDisplayed {0} {1} 0'),
    'Complete quest objective':(('Quest','Objective'),'SetObjectiveCompleted {0} {1} 1'),
    'Reopen quest objective':(('Quest','Objective'),'SetObjectiveCompleted {0} {1} 0'),
    'Complete all quest objectives':(('Quest',),'CompleteAllObjectives {0}'),
    'Enable attached reference':((),'Enable'),
    'Disable attached reference':((),'Disable'),
    'Set attached reference scale':(('Scale',),'SetScale {0}'),
    'Set attached reference position':(('Axis','Position'),'SetPos {0} {1}'),
    'Set attached reference rotation':(('Axis','Degrees'),'SetAngle {0} {1}'),
    'Set target actor stat':(('Target','Target attribute','Amount'),'{0}.SetActorValue {1} {2}'),
    'Modify target actor stat':(('Target','Target attribute','Amount'),'{0}.ModActorValue {1} {2}'),
    'Force target actor stat':(('Target','Target attribute','Amount'),'{0}.ForceActorValue {1} {2}'),
    'Damage target actor stat':(('Target','Target attribute','Amount'),'{0}.DamageActorValue {1} {2}'),
    'Restore target actor stat':(('Target','Target attribute','Amount'),'{0}.RestoreActorValue {1} {2}'),
    'Restrain target actor':(('Target',),'{0}.SetRestrained 1'),
    'Release target actor':(('Target',),'{0}.SetRestrained 0'),
    'Give target actor an item':(('Target','Item','Quantity'),'{0}.AddItem {1} {2}'),
    'Remove target actor item':(('Target','Item','Quantity'),'{0}.RemoveItem {1} {2}'),
    'Move player to destination':(('Target','X offset','Y offset','Z offset'),'Player.MoveTo {0} {1} {2} {3}'),
    'Move player to reference origin':(('Target',),'Player.MoveTo {0}'),
    'Enable target':(('Target',),'{0}.Enable'),
    'Disable target':(('Target',),'{0}.Disable'),
    'Set target scale':(('Target','Scale'),'{0}.SetScale {1}'),
    'Set target position':(('Target','Axis','Position'),'{0}.SetPos {1} {2}'),
    'Set target rotation':(('Target','Axis','Degrees'),'{0}.SetAngle {1} {2}'),
    'Lock target':(('Target','Lock level'),'{0}.Lock {1}'),
    'Unlock target':(('Target',),'{0}.Unlock'),
    'Open target door / activator':(('Target',),'{0}.SetOpenState 1'),
    'Close target door / activator':(('Target',),'{0}.SetOpenState 0'),
    'Activate target as player':(('Target',),'{0}.Activate Player 0'),
    'Stop this script pass':((),'Return'),
    'Read player stat (NVF)':(('Native query','Variable','Actor value'),None),
    'Read gameplay seconds (NVF)':(('Variable',),'Let {0} := GetSecondsPassed'),
    'Read player level (NVF)':(('Variable',),'Let {0} := Player.GetLevel'),
    'Read player health fraction (NVF)':(('Variable',),'Let {0} := Player.GetHealthPercentage'),
    'Check equipped item (NVF)':(('Variable','Item'),'Let {0} := Player.GetEquipped {1}'),
    'Adjust player stat (NVF)':(('Native action','Actor value','Amount'),None),
    'Equip item (NVF)':(('Item',),'Player.EquipItem {0}'),
    'Unequip item (NVF)':(('Item',),'Player.UnequipItem {0}'),
    'Set text variable (NVF)':(('Text variable','Text'),'Let {0} := "{1}"'),
    'Create integer array (NVF)':(('Array variable','Integers (comma-separated)'),'Let {0} := Ar_List {1}'),
    'Read array size (NVF)':(('Variable','Array variable'),'Let {0} := Ar_Size {1}'),
    'Read text length (NVF)':(('Variable','Text variable'),'Let {0} := sv_Length {1}'),
}


# Read nodes use the ordinary bytecode compiler rather than switching the whole script to source mode.
PROJECT_FIELDS={'Message':'MESG','Sound':'SOUN','Note':'NOTE','Perk':'PERK','Ability':'SPEL'}
READ_FORMS={
    'Read player level':(('Variable',),'Set {0} to Player.GetLevel'),
    'Read player item count':(('Variable','Item'),'Set {0} to Player.GetItemCount {1}'),
    'Read equipped state':(('Variable','Item'),'Set {0} to Player.GetEquipped {1}'),
    'Read target actor stat':(('Variable','Target','Target attribute'),'Set {0} to {1}.GetActorValue {2}'),
    'Read target actor item count':(('Variable','Target','Item'),'Set {0} to {1}.GetItemCount {2}'),
    'Read message button':(('Variable',),'Set {0} to GetButtonPressed'),
    'Read perk ownership':(('Variable','Perk'),'Set {0} to Player.HasPerk {1}'),
    'Read note ownership':(('Variable','Note'),'Set {0} to GetHasNote {1}'),
}
# Specific templates must precede the generic Set variable pattern when identifying nodes.
FORMS={**READ_FORMS,**FORMS,
    'Show project message':(('Message',),'ShowMessage {0}'),
    'Play project sound':(('Sound',),'PlaySound {0}'),
    'Give player a note':(('Note',),'AddNote {0}'),
    'Remove player note':(('Note',),'RemoveNote {0}'),
    'Give player a perk':(('Perk',),'Player.AddPerk {0}'),
    'Remove player perk':(('Perk',),'Player.RemovePerk {0}'),
    'Give player an ability':(('Ability',),'Player.AddSpell {0}'),
    'Remove player ability':(('Ability',),'Player.RemoveSpell {0}'),
    'If player has perk':(('Perk','Comparison','Actor state'),'If Player.HasPerk {0} {1} {2}'),
    'If player has note':(('Note','Comparison','Actor state'),'If GetHasNote {0} {1} {2}'),
}

INTERACTION_FORMS={'If target actor has items':'GetItemCount','Give target actor an item':'AddItem','Remove target actor item':'RemoveItem','Lock target':'Lock','Unlock target':'Unlock','Open target door / activator':'SetOpenState','Close target door / activator':'SetOpenState','Activate target as player':'Activate','If target lock state matches':'GetLocked','If target lock difficulty matches':'GetLockLevel','If target open state matches':'GetOpenState'}
INTERACTION_HELP={'GetItemCount':'Read the selected actor’s inventory count. Notes do not count in NVForever.','AddItem':'Give a concrete item to the selected actor. Guard repeated rewards.','RemoveItem':'Remove a concrete item from the selected actor. Guard repeated actions.','Lock':'0 keeps the existing difficulty. 25/50/75/100 set difficulty; 255 is key-only for ordinary locks. Terminals use engine-specific lock behavior.', 'Unlock':'Unlocks the chosen door, container or terminal.', 'SetOpenState':'Opens or closes a physical door or an activator with compatible animation sequences. Does not travel through a load door.', 'Activate':'Performs normal player activation, bypassing the target’s OnActivate block. Can open menus or travel through a linked door.', 'GetLocked':'0 = unlocked, 1 = locked, 2 = broken lock.', 'GetLockLevel':'Compare lock difficulty; 0 may also mean very easy.', 'GetOpenState':'0 = none, 1 = open, 2 = opening, 3 = closed, 4 = closing.'}

INTERACTION_FORMS.update({'If target actor stat matches': 'GetActorValue', 'If target actor base stat matches': 'GetBaseActorValue', 'If target actor permanent stat matches': 'GetPermanentActorValue', 'If target actor dead': 'GetDead', 'If target actor restrained': 'GetRestrained', 'Set target actor stat': 'SetActorValue', 'Modify target actor stat': 'ModActorValue', 'Force target actor stat': 'ForceActorValue', 'Damage target actor stat': 'DamageActorValue', 'Restore target actor stat': 'RestoreActorValue', 'Restrain target actor': 'SetRestrained', 'Release target actor': 'SetRestrained'})
INTERACTION_HELP.update({'GetActorValue': 'Read the current stat including modifiers and damage. Health is in points, not a percentage.', 'GetBaseActorValue': 'Read the base stat before modifiers and damage.', 'GetPermanentActorValue': 'Read the base stat plus permanent modifiers.', 'GetDead': '0 = alive, 1 = dead.', 'GetRestrained': '0 = not restrained, 1 = restrained.', 'SetActorValue': 'Set the base stat; existing modifiers and damage remain.', 'ModActorValue': 'Add a signed permanent modifier. Guard against repeated changes.', 'ForceActorValue': 'Adjust the permanent modifier to achieve the specified current value.', 'DamageActorValue': 'Apply nonnegative stat damage; Health damage can kill.', 'RestoreActorValue': 'Restore existing stat damage by a nonnegative amount. Does not resurrect a dead actor.', 'SetRestrained': 'Set or clear the actor restraint flag. Do not assume this is a complete AI package or scene editor.'})

INTERACTION_FORMS.update({'Read target actor stat':'GetActorValue','Read target actor item count':'GetItemCount'})
INTERACTION_FORMS.update({'Move player to destination':'MoveTo','Move player to reference origin':'MoveTo'})
INTERACTION_HELP['MoveTo']='Choose a location, then click a safe arrival point in 3D. The player can travel between cells; offsets are world-axis game units. Test on a disposable save.'

def declarations(text):
    result={}
    for line in text.splitlines():
        m=re.fullmatch(r'\s*(short|long|float|string_var|array_var)\s+([A-Za-z][A-Za-z0-9_]*)\s*',line.split(';',1)[0],re.I)
        if m:result[m[2].casefold()]=(m[2],m[1].lower())
    return result


def add_declaration(text,kind,name):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*',name):raise ValueError('Use a variable name containing letters, numbers and underscores.')
    if name.casefold() in declarations(text):raise ValueError('Variable already declared: '+name)
    return '\n'.join(filter(None,[text.rstrip(),kind+' '+name]))


def source_mode(text):
    rows=declarations(text)
    if any(t in ('string_var','array_var') for _,t in rows.values()):return text
    n='FTT_SourceMode';i=2
    while n.casefold() in rows:n='FTT_SourceMode'+str(i);i+=1
    return add_declaration(text,'string_var',n)


def make_line(form,args):
    fields,template=FORMS[form]
    if len(args)!=len(fields) or any((not a.strip() and fields[i]!='Text') or '\n' in a or '\r' in a or ';' in a for i,a in enumerate(args)):raise ValueError('Complete every field. Use a single line without comments.')
    for field,arg in zip(fields,args):
        if field in ('Item','Quest','Variable','Text variable','Array variable',*PROJECT_FIELDS) and not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*',arg):raise ValueError('Choose a valid '+field.lower()+' identifier.')
        if field=='Target':__import__('ftt.gameplay.script_references', fromlist=["*"]).token(arg)
        if field=='Comparison' and arg not in OPS:raise ValueError('Choose a comparison.')
        if field=='Text' and ('"' in arg or '\\' in arg):raise ValueError('Text cannot contain quotes or backslashes.')
    if form=='Read player stat (NVF)':return f'Let {args[1]} := Player.{args[0]} {args[2]}'
    if form=='Adjust player stat (NVF)':return f'Player.{args[0]} {args[1]} {args[2]}'
    return template.format(*args)


def field_choices(label,decl,baseline):
    """Same choices for canvas controls and the complete node dialog."""
    choices={'Lock level':('0','25','50','75','100','255'),'Lock state':('0','1','2'),'Open state':('0','1','2','3','4'),'Comparison':OPS,'Axis':('X','Y','Z'),'Actor value':ACTOR_VALUES,'Target attribute':tuple(ACTOR_CODES),'Actor state':('0','1'),
             'Native query':tuple(k for k,v in CALLS.items() if v[0]=='av' and v[1]),
             'Native action':tuple(k for k,v in CALLS.items() if v[0]=='avnum'),
             'Quest':tuple(q['edid'] for q in baseline['quests'].values() if not __import__('narrative').is_background_script(q))}
    if label in choices:return choices[label],True
    kinds={'Variable':('short','long','float'),'Text variable':('string_var',),'Array variable':('array_var',)}
    return tuple(n for n,t in declarations(decl).values() if t in kinds.get(label,())),False


def prepare_node(form,args,decl,guard):
    """Build a node and its declarations without mutating the draft."""
    line=make_line(form,args);fields=dict(zip(FORMS[form][0],args))
    protected=(guard,) if isinstance(guard,str) else guard or ()
    if protected and not form.startswith('If ') and fields.get('Variable','').casefold() in {n.casefold() for n in protected}:
        raise ValueError('The execution flag is managed by WHEN. Choose another variable.')
    if form in READ_FORMS and fields['Variable'].casefold() not in declarations(decl):
        decl=add_declaration(decl,'float' if form=='Read target actor stat' else 'long',fields['Variable'])
    if '(NVF)' in form:
        output={'Set text variable (NVF)':('Text variable','string_var'),'Create integer array (NVF)':('Array variable','array_var')}.get(form)
        if 'Variable' in fields and fields['Variable'].casefold() not in declarations(decl):
            decl=add_declaration(decl,'float',fields['Variable'])
        if output and fields[output[0]].casefold() not in declarations(decl):
            decl=add_declaration(decl,output[1],fields[output[0]])
        decl=source_mode(decl)
    return decl,line


def identify(line):
    """Recognize exact supported forms; unknown source is never silently converted."""
    line=line.strip()
    # The compiler emits outer parentheses around canonical conditions. Recognize
    # simple forms after reload without losing compound expressions.
    m=re.fullmatch(r'If \(([^()]+)\)',line,re.I)
    if m:line='If '+m[1]
    for form,(fields,template) in FORMS.items():
        if template is None:continue
        pat=re.escape(template)
        for i,field in enumerate(fields):
            # Expressions occupy the remaining portion of a line. All IDs and amounts are single tokens.
            group=r'(.*)' if field=='Text' else r'(.+)' if field in ('Expression','Value / expression','Integers (comma-separated)') else r'(==|!=|>=|<=|>|<)' if field=='Comparison' else r'('+__import__('ftt.gameplay.script_references', fromlist=["*"]).PAT.pattern+r')' if field=='Target' else r'(\S+)'
            pat=pat.replace(re.escape('{'+str(i)+'}'),group)
        m=re.fullmatch(pat,line,re.I)
        if m:return form,list(m.groups())
    m=re.fullmatch(r'Let (\w+) := Player\.(GetActorValue|GetBaseActorValue|GetPermanentActorValue) (\w+)',line,re.I)
    if m:return 'Read player stat (NVF)',[m[2],m[1],m[3]]
    m=re.fullmatch(r'Player\.(SetActorValue|ModActorValue|ForceActorValue|DamageActorValue|RestoreActorValue) (\w+) (-?\d+)',line,re.I)
    if m:return 'Adjust player stat (NVF)',list(m.groups())
    return None,[]


def token(line):
    return line.split(';',1)[0].strip().split(None,1)[0].casefold() if line.split(';',1)[0].strip() else ''


def block_end(lines,index):
    if token(lines[index])!='if':return index
    depth=0
    for i in range(index,len(lines)):
        t=token(lines[i]);depth+=(t=='if')-(t=='endif')
        if depth==0:return i
    raise ValueError('Condition is missing its EndIf. Repair it in Scripts first.')


def depth_at(lines,index):
    depth=0
    for line in lines[:index]:
        t=token(line)
        if t=='if':depth+=1
        elif t=='endif':depth=max(0,depth-1)
    if index<len(lines) and token(lines[index]) in ('else','elseif','endif'):
        # Inserting before a closing/alternate branch belongs inside the preceding branch.
        return depth
    return depth


def guard_name(decl,body):
    """Recognize the whole-body guard generated by this editor, including after reload."""
    lines=body.splitlines()
    if len(lines)<3:return None
    head=re.fullmatch(r'If\s+(.+)',lines[0].strip(),re.I)
    if not head:return None
    condition=head[1].strip()
    if condition.startswith('(') and condition.endswith(')'):condition=condition[1:-1].strip()
    m=re.fullmatch(r'(FTT_Granted(?:[0-9]+)?)\s*==\s*0',condition,re.I)
    if not m:return None
    name=m[1];row=declarations(decl).get(name.casefold())
    if not row or row[1]!='short':return None
    if not re.fullmatch(r'Set '+re.escape(name)+r' to 1',lines[1].strip(),re.I):return None
    try:
        if block_end(lines,0)!=len(lines)-1:return None
    except ValueError:return None
    depth=0
    for line in lines:
        t=token(line)
        if t in ('else','elseif') and depth==1:return None
        depth+=(t=='if')-(t=='endif')
    return name


def once(decl,body):
    if guard_name(decl,body):return decl,body
    names=declarations(decl);name='FTT_Granted';i=2
    while name.casefold() in names:name='FTT_Granted'+str(i);i+=1
    # Set before executing actions, so Return cannot bypass the guard.
    lines=[f'If {name} == 0',f'    Set {name} to 1']
    lines.extend('    '+line if line.strip() else line for line in body.splitlines())
    lines.append('EndIf')
    return add_declaration(decl,'short',name),'\n'.join(lines)


def repeat(decl,body):
    if not guard_name(decl,body):return decl,body
    # Do not remove the persistent variable slot: published saves rely on it.
    lines=body.splitlines()[2:-1]
    return decl,'\n'.join(line[4:] if line.startswith('    ') else line for line in lines)


class VisualEditor:
    available_forms=tuple(k for k in FORMS if 'attached reference' not in k)
    def __init__(self,studio,parent):
        self.s=studio;self.f=parent;self.dialog=None;self.pending_repeat=False;self.graph_slot=None;self.list_mode=False
        top=ttk.Frame(parent);top.pack(fill='x',pady=(0,5))
        self.choice=ttk.Combobox(top,textvariable=studio.choice,state='readonly',width=20);self.choice.pack(side='left',fill='x',expand=True);self.choice.bind('<<ComboboxSelected>>',studio.select_quest)
        ttk.Button(top,text='+ New',command=studio.new).pack(side='left',padx=3)
        ttk.Button(top,text='Scripts',command=lambda:studio.show('Scripts')).pack(side='left');ttk.Button(top,text='Templates…',command=studio.open_examples).pack(side='left',padx=3)
        name=ttk.Frame(parent);name.pack(fill='x',pady=(0,5));ttk.Label(name,text='Behavior name').pack(side='left');self.name=ttk.Entry(name,textvariable=studio.name);self.name.pack(side='left',fill='x',expand=True,padx=5);self.start=ttk.Checkbutton(name,text='Start automatically',variable=studio.start,command=self.refresh);self.start.pack(side='right')
        when=ttk.Frame(parent);when.pack(fill='x',pady=(0,3))
        self.mode=tk.StringVar(value='once');self.when_hint=tk.StringVar()
        r=ttk.Frame(when);r.pack(fill='x');ttk.Label(r,text='WHEN',style='Section.TLabel').pack(side='left',padx=(0,8))
        ttk.Radiobutton(r,text='Once per saved game',variable=self.mode,value='once',command=self.guard).pack(side='left')
        ttk.Radiobutton(r,text='Repeatedly during gameplay',variable=self.mode,value='repeat',command=self.set_repeat).pack(side='left',padx=8)
        ttk.Button(r,text='+ Variable…',command=self.variable).pack(side='right')
        self.timer_btn=ttk.Button(r,text='Timer…',command=self.timer_dialog);self.timer_btn.pack(side='left',padx=3)
        self.event_btn=ttk.Button(r,text='Event…',command=self.event_dialog);self.event_btn.pack(side='left',padx=3)
        ttk.Label(when,textvariable=self.when_hint,style='Hint.TLabel').pack(anchor='w')
        # Execution details are also visible inside the trigger node. Keep the toolbar compact.
        flow=ttk.LabelFrame(parent,text='Behavior graph',padding=4);flow.pack(fill='both',expand=True)
        tools=ttk.Frame(flow);tools.pack(fill='x',pady=(0,4))
        from ftt.gameplay.gameplay_graph import GraphCanvas
        ttk.Button(tools,text='Fit',style='Compact.TButton',command=lambda:self.graph.fit()).pack(side='left')
        ttk.Button(tools,text='Auto arrange',style='Compact.TButton',command=lambda:self.graph.auto_layout()).pack(side='left',padx=3)
        self.view_btn=ttk.Button(tools,text='List view',style='Compact.TButton',command=self.toggle_view);self.view_btn.pack(side='right');self.library_btn=ttk.Button(tools,text='Function library',style='Compact.TButton',command=studio.toggle_graph_library);self.library_btn.pack(side='right',padx=3)
        ttk.Label(tools,text='Click fields • Drag • Zoom',style='Hint.TLabel').pack(side='left',padx=5)
        from ftt.gameplay.gameplay_dataflow import COLORS
        legend=ttk.Frame(tools);legend.pack(side='left',padx=3)
        for kind,color in COLORS.items():ttk.Label(legend,text='• '+kind,foreground=color).pack(side='left',padx=2)
        self.graph=GraphCanvas(flow,self);self.graph.pack(fill='both',expand=True)
        self.list_frame=ttk.Frame(flow)
        self.tree=ttk.Treeview(self.list_frame,columns=('step',),show='tree headings',height=5,selectmode='browse');self.tree.heading('#0',text='Step');self.tree.heading('step',text='Details');self.tree.column('#0',width=155,minwidth=90,stretch=False);self.tree.column('step',width=250,minwidth=120)
        self.tree.pack(side='left',fill='both',expand=True);sb=ttk.Scrollbar(self.list_frame,orient='vertical',command=self.tree.yview);sb.pack(side='right',fill='y');self.tree.configure(yscrollcommand=sb.set);self.tree.bind('<Double-1>',lambda e:self.edit());self.tree.bind('<<TreeviewSelect>>',lambda e:self.actions())
        row=ttk.Frame(parent);ttk.Button(row,text='+ Node…',command=self.add).pack(side='left');self.edit_btn=ttk.Button(row,text='Edit…',command=self.edit);self.edit_btn.pack(side='left',padx=3);self.remove_btn=ttk.Button(row,text='Remove…',command=self.remove);self.remove_btn.pack(side='left');ttk.Button(row,text='Append node…',command=self.append_node).pack(side='right')
        self.hint=tk.StringVar(value='Select a step to insert before it, or append at the end. Select End condition to add inside a condition.')
        hint_label=ttk.Label(parent,textvariable=self.hint,style='Hint.TLabel',wraplength=850)
        bar=ttk.Frame(parent);bar.pack(side='bottom',fill='x',pady=(4,0),before=flow);hint_label.pack(side='bottom',anchor='w',fill='x',before=flow);row.pack(side='bottom',fill='x',pady=3,before=flow);ttk.Button(bar,text='Validate',command=studio.check).pack(side='left');ttk.Button(bar,text='Debug…',command=self.open_debugger).pack(side='left',padx=3);ttk.Button(bar,text='View generated script',command=lambda:studio.show('Scripts')).pack(side='left',padx=4);self.save_btn=ttk.Button(bar,text='Save to project',style='Accent.TButton',command=studio.save);self.save_btn.pack(side='right')
    def open_debugger(self):
        from ftt.gameplay.gameplay_debugger_ui import open_debugger
        return open_debugger(self)
    def toggle_view(self):
        if not self.graph.commit_inline():return
        self.list_mode=not self.list_mode
        if self.list_mode:self.graph.pack_forget();self.list_frame.pack(fill='both',expand=True)
        else:self.list_frame.pack_forget();self.graph.pack(fill='both',expand=True);self.graph.request_fit()
        self.hint.set('Select a row to insert before it. End condition inserts into that branch.' if self.list_mode else 'Execution ports: add / rewire • Colored value ports: drag to matching inputs • Click a field to edit • Double-click for all settings')
        self.view_btn.configure(text='Graph view' if self.list_mode else 'List view')
    def graph_select(self,k):
        self.tree.selection_remove(*self.tree.selection())
        if isinstance(k,int) and self.tree.exists(str(k)):self.tree.selection_set(str(k))
        elif k=='end' and self.protection():self.tree.selection_set(str(self.bounds()[1]))
        elif k=='start' and self.protection():self.tree.selection_set('0')
        if k=='start':self.s.status.set(self.when_hint.get())
        self.actions()
    def graph_add(self,edge):
        if not self.graph.commit_inline():return
        if self.dialog is not None and self.dialog.winfo_exists():self.dialog.lift();return
        if edge.slot is None:return
        # First use of an empty draft installs the one-time guard. The trigger's
        # original insertion slot becomes the first guarded action.
        slot=edge.slot
        if self.s.key is None and not self.s.text_value(self.s.body).strip() and self.mode.get()=='once':
            if not self.guard():return
            slot=2
        self.graph_slot=(slot,edge.add_else)
        self.open_dialog(None)
    def graph_bind(self,source,target):
        if not self.graph.commit_inline():return
        from ftt.gameplay.gameplay_dataflow import connect
        try:
            decl=self.s.text_value(self.s.decl)
            lines=connect(self.lines(),decl,self.graph.edges,self.graph.data_sockets,source,target)
            self.apply(decl,'\n'.join(lines),select=target.node)
            self.s.status.set(f'Connected {source.value} → {target.label}. Save to project to retain the binding.')
        except (ValueError,KeyError,TypeError) as e:
            self.s.status.set(str(e));messagebox.showerror('Cannot connect values',str(e),parent=self.s)
    def graph_edit_field(self,index,field,value,expected):
        if self.s.draft()!=expected:raise ValueError('The draft changed. Reopen the field before editing.')
        lines=self.lines();guard=self.managed_names()
        if not 0<=index<len(lines) or self.protected(index):
            raise ValueError('This node is managed by WHEN.')
        old=lines[index];form,args=identify(old.split(';',1)[0])
        if not form or field not in FORMS[form][0]:raise ValueError('This parameter is no longer available.')
        args[FORMS[form][0].index(field)]=value if field=='Text' else value.strip()
        decl,line=prepare_node(form,args,self.s.text_value(self.s.decl),guard)
        indent=old[:len(old)-len(old.lstrip())];comment=';'+old.split(';',1)[1] if ';' in old else ''
        lines[index]=indent+line+(' '+comment if comment else '')
        self.apply(decl,'\n'.join(lines),select=index)
        self.graph.layout_dirty=True
    def graph_move(self,index,edge):
        if not self.graph.commit_inline():return
        from ftt.gameplay.gameplay_graph import relocate
        try:
            lines,select=relocate(self.lines(),index,edge.slot,edge.add_else,self.protection())
            self.apply(self.s.text_value(self.s.decl),'\n'.join(lines),select=select)
        except (ValueError,TypeError,KeyError) as e:
            self.s.status.set(str(e));messagebox.showerror('Cannot connect nodes',str(e),parent=self.s)
    def lines(self):return self.s.text_value(self.s.body).splitlines()
    def selected(self):
        v=self.tree.selection();return int(v[0]) if v else None
    def guarded(self):return guard_name(self.s.text_value(self.s.decl),self.s.text_value(self.s.body))
    def timer(self):
        from ftt.gameplay.gameplay_timers import detect
        return detect(self.s.text_value(self.s.decl),self.s.text_value(self.s.body))
    def event(self):
        from ftt.gameplay.gameplay_events import detect
        return detect(self.s.text_value(self.s.decl),self.s.text_value(self.s.body))
    def managed_trigger(self):return self.timer() or self.event()
    def protection(self):
        t=self.managed_trigger()
        return (t.start,t.tail) if t else bool(self.guarded())
    def bounds(self):
        from ftt.gameplay.gameplay_graph import execution_bounds
        return execution_bounds(self.lines(),self.protection())
    def protected(self,index):
        if not self.protection() or index is None:return False
        lo,hi=self.bounds();return not lo<=index<hi
    def managed_names(self):
        t=self.managed_trigger();return t.names if t else self.guarded()
    def phased_start(self):
        from ftt.gameplay.alternate_start import LEGACY_NAME
        return self.s.name.get()==LEGACY_NAME and not self.s.start.get() and any('ShowLoveTesterMenuParams' in line or 'SetSPECIALPoints' in line for line in self.lines()) and any(line.strip().startswith('ElseIf') for line in self.lines())
    def trigger_label(self):
        if self.phased_start():return 'New Game • step by step'
        t=self.managed_trigger()
        return t.label if t else 'Once per saved game' if self.guarded() or self.mode.get()=='once' else 'Repeated during gameplay'
    def clear_selection(self):
        self.tree.selection_remove(*self.tree.selection())
        if self.protection():self.tree.selection_set(str(self.bounds()[1]))
        self.actions();self.graph.selection='end';self.graph.draw()
    def append_node(self):
        if not self.graph.commit_inline():return
        self.clear_selection();self.add()
    def insertion_index(self,index):
        if self.protection():
            lo,end=self.bounds()
            return end if index is None else max(lo,min(index,end))
        return len(self.lines()) if index is None else index
    def actions(self):
        i=self.selected();lines=self.lines();line=lines[i] if i is not None and i<len(lines) else ''
        protected=self.protected(i)
        form,_=identify(line.split(';',1)[0]);self.edit_btn.state(['!disabled'] if form and not protected else ['disabled']);self.remove_btn.state(['!disabled'] if i is not None and not protected and token(line) not in ('else','elseif','endif') else ['disabled'])
    def refresh(self,select=None):
        self.choice.configure(values=list(self.s.mapping));self.name.state(['!disabled'] if self.s.key is None else ['disabled']);self.start.state(['!disabled'] if self.s.key is None else ['disabled'])
        lines=self.lines();guarded=self.guarded();default_once=self.s.key is None and not any(line.strip() for line in lines) and not self.pending_repeat
        timer=self.timer();event=self.event();trigger=timer or event;protection=self.protection();self.mode.set(trigger.mode if trigger else 'once' if guarded or default_once else 'repeat')
        self.timer_btn.configure(text='Edit timer…' if timer else 'Timer…')
        self.event_btn.configure(text='Edit event…' if event else 'Event…')
        if self.phased_start():
            self.when_hint.set('New Game only • stop the original opening before gameplay, travel, review SPECIAL, then restore controls on separate gameplay passes. Do not wrap in another one-time guard.')
        elif event:
            self.when_hint.set(event.label+' • Evaluated during gameplay; an already true condition counts on activation.')
        elif timer:
            self.when_hint.set(timer.label+' • Active gameplay only; pauses in menus and loading screens.')
        elif guarded or default_once:
            self.when_hint.set('Runs once after activation; its saved flag prevents another run after reloading.')
        else:
            self.when_hint.set('Runs repeatedly while active. Conditions can limit repeated changes.')
        self.hint.set('Execution ports: add / rewire • Colored value ports: drag to matching inputs • Click a field to edit • Double-click for all settings • Trigger guard protected' if protection else 'Execution ports: add / rewire • Colored value ports: drag to matching inputs • Click a field to edit • Double-click for all settings')
        self.tree.delete(*self.tree.get_children());depth=0
        for i,line in enumerate(lines):
            t=token(line);depth=max(0,depth-(t in ('else','elseif','endif')));form,_=identify(line.split(';',1)[0]);label=form or {'endif':'End condition','else':'Otherwise','elseif':'Otherwise if'}.get(t,'Source / comment')
            if guarded:label={0:'Once-only guard',1:'Mark as executed',len(lines)-1:'End one-time guard'}.get(i,label)
            self.tree.insert('','end',iid=str(i),text='  '*depth+label,values=(line.strip(),));depth+=(t in ('if','else','elseif'))
        if trigger:
            for i in range(len(lines)):
                if self.protected(i):self.tree.item(str(i),text='Managed trigger • '+lines[i].strip())
        if select is None and protection:select=self.bounds()[1]
        if select is not None and self.tree.exists(str(select)):self.tree.selection_set(str(select));self.tree.see(str(select))
        self.actions()
        context=(id(self.s.world),self.s.key,self.s.edid.get())
        graph_selection=self.selected()
        if protection and self.protected(graph_selection):graph_selection='start' if graph_selection<self.bounds()[0] else 'end'
        old=self.graph.signature
        self.graph.rebuild(lines,protection,graph_selection,context)
        if old is None or (old!=self.graph.signature and (old[0]!=context or old[2]!=protection or len(old[1])!=len(lines) or any(token(a)!=token(b) for a,b in zip(old[1],lines)))):self.graph.request_fit()
    def apply(self,decl,body,registered=None,select=None,registered_cells=None):
        s=self.s
        if s.world is not s.app.world or s.baseline!=__import__('narrative').state(s.world):raise ValueError('Project changed; reload the draft before applying visual edits.')
        from ftt.gameplay.gameplay_studio import candidate_script
        from narrative import validate
        base=deepcopy(s.baseline);reg=dict(s.registered if registered is None else registered)
        if reg:base.setdefault('script_items',{}).update(reg)
        cells=dict(s.registered_cells if registered_cells is None else registered_cells)
        if cells:base.setdefault('visit_cells',{}).update(cells)
        draft=s.draft();updated,key=candidate_script(base,s.key,*draft[:3],decl,body);candidate=copy(s.world);candidate.narrative=updated;validate(candidate)
        from ftt.gameplay.script_references import validate_interactions
        validate_interactions(candidate,updated,s.app.game_master)
        for widget,value in ((s.decl,decl),(s.body,body)):
            if s.text_value(widget)!=value:widget.edit_separator();widget.delete('1.0','end');widget.insert('1.0',value);widget.edit_separator()
        s.registered=reg;s.registered_cells=cells;s.highlight();self.refresh(select);s.status.set('Visual draft updated. Validate and save to project when ready.')
    def guard(self):
        if not self.graph.commit_inline():return
        try:
            from ftt.gameplay.gameplay_timers import unwrap
            from ftt.gameplay.gameplay_events import unwrap as unwrap_event
            decl,body=unwrap_event(*unwrap(self.s.text_value(self.s.decl),self.s.text_value(self.s.body)));decl,body=once(decl,body);self.apply(decl,body,select=len(body.splitlines())-1);self.pending_repeat=False;self.s.status.set('Once per saved game: all existing actions are inside the persistent guard. Save and republish to apply.')
            return True
        except ValueError as e:
            self.refresh();self.s.status.set(str(e));messagebox.showerror('Cannot change execution mode',str(e),parent=self.s);return False
    def set_repeat(self):
        if not self.graph.commit_inline():return
        if self.protection() and not messagebox.askyesno('Enable repeated execution?','All actions will be evaluated repeatedly while this script is active. Rewards or other changes may repeat. Continue?',parent=self.s):self.refresh();return
        try:
            from ftt.gameplay.gameplay_timers import unwrap
            from ftt.gameplay.gameplay_events import unwrap as unwrap_event
            protected=self.protection();decl,body=unwrap_event(*unwrap(self.s.text_value(self.s.decl),self.s.text_value(self.s.body)));decl,body=repeat(decl,body);self.pending_repeat=True
            if protected:self.apply(decl,body)
            else:self.refresh()
            self.s.status.set('Repeated execution selected. Conditions may limit how often actions run.')
        except ValueError as e:self.refresh();self.s.status.set(str(e));messagebox.showerror('Cannot change execution mode',str(e),parent=self.s)
    def configure_timer(self,seconds,mode):
        from ftt.gameplay.gameplay_timers import wrap
        decl,body=wrap(self.s.text_value(self.s.decl),self.s.text_value(self.s.body),seconds,mode)
        self.apply(decl,body);self.s.status.set(self.timer().label+' • Verify timing in NVForever; save to project and publish.')
    def configure_event(self,kind,target,amount,recurring=False,registered=None,registered_cells=None):
        from ftt.gameplay.gameplay_events import wrap
        decl,body=wrap(self.s.text_value(self.s.decl),self.s.text_value(self.s.body),kind,target,amount,recurring)
        self.apply(decl,body,registered=registered,registered_cells=registered_cells)
        self.s.status.set(self.event().label+' • Save and publish to verify in NVForever.')
    def event_dialog(self):
        if not self.graph.commit_inline():return
        if self.dialog is not None and self.dialog.winfo_exists():self.dialog.lift();return
        from ftt.gameplay.gameplay_event_ui import EventDialog
        self.dialog=EventDialog(self)
    def timer_dialog(self):
        if not self.graph.commit_inline():return
        if self.dialog is not None and self.dialog.winfo_exists():self.dialog.lift();return
        win=self.dialog=EditorWindow(self.s);win.title('Gameplay timer');win.geometry('490x300');win.minsize(440,270)
        f=ttk.Frame(win,padding=14);f.pack(fill='both',expand=True);t=self.timer();mode=tk.StringVar(win,value=t.mode if t else 'delay');seconds=tk.StringVar(win,value=str(t.seconds if t else 10));error=tk.StringVar(win)
        ttk.Label(f,text='When should these actions run?',style='Section.TLabel').pack(anchor='w')
        ttk.Radiobutton(f,text='After a delay — once per saved game',variable=mode,value='delay').pack(anchor='w',pady=4)
        ttk.Radiobutton(f,text='At regular intervals — repeat',variable=mode,value='timer').pack(anchor='w',pady=4)
        r=ttk.Frame(f);r.pack(fill='x',pady=5);ttk.Label(r,text='Gameplay seconds (1–86400)').pack(side='left');ttk.Entry(r,textvariable=seconds,width=12).pack(side='right')
        ttk.Label(f,text='Counts active gameplay time, not time in menus or loading screens. The timer wraps all current actions. Changing to a repeating timer can repeat rewards.',style='Hint.TLabel',wraplength=420).pack(anchor='w',pady=4)
        ttk.Label(f,textvariable=error,wraplength=420).pack(anchor='w')
        snapshot=self.s.draft()
        def apply():
            try:
                if snapshot!=self.s.draft():raise ValueError('Draft changed. Reopen the timer settings.')
                n=int(seconds.get())
                if mode.get()=='timer' and (not t or t.mode!='timer') and not messagebox.askyesno('Enable recurring timer?','All actions will repeat at the selected interval. Continue?',parent=win):return
                self.configure_timer(n,mode.get());win.destroy()
            except (ValueError,KeyError,TypeError) as e:error.set(str(e))
        b=ttk.Frame(f);b.pack(side='bottom',fill='x');ttk.Button(b,text='Cancel',command=win.destroy).pack(side='right');ttk.Button(b,text='Apply timer',style='Accent.TButton',command=apply).pack(side='right',padx=4);win.grab_set()
    def variable(self):
        if self.graph.commit_inline():self.open_dialog(None,variable=True)
    def add(self):
        if not self.graph.commit_inline():return
        self.graph_slot=None
        if self.s.key is None and not self.s.text_value(self.s.body).strip() and self.mode.get()=='once':
            if not self.guard():return
        self.open_dialog(None)
    def edit(self):
        if not self.graph.commit_inline():return
        i=self.selected()
        if i is not None and not self.protected(i):self.open_dialog(i)
    def remove(self):
        if not self.graph.commit_inline():return
        i=self.selected();lines=self.lines()
        if i is None or token(lines[i]) in ('else','elseif','endif') or self.protected(i):return
        try:
            end=block_end(lines,i)
            if end>i and not messagebox.askyesno('Remove condition?', 'Remove this condition and every step inside it?',parent=self.s):return
            del lines[i:end+1];self.apply(self.s.text_value(self.s.decl),'\n'.join(lines),select=min(i,len(lines)-1))
        except ValueError as e:self.s.status.set(str(e))
    def open_dialog(self,edit,variable=False):
        if self.dialog is not None and self.dialog.winfo_exists():self.dialog.lift();return
        self.dialog=BlockDialog(self,edit,variable);self.graph_slot=None


class BlockDialog(EditorWindow):
    def __init__(self,editor,edit,variable):
        super().__init__(editor.s);self.v=editor;self.s=editor.s;self.edit=edit;self.variable=variable;self.snapshot=self.s.draft();self.world=self.s.world;self.key=self.s.key;self.baseline=deepcopy(self.s.baseline);self.reg=dict(self.s.registered);self.index=editor.selected();self.graph_slot=editor.graph_slot if edit is None and not variable else None;self.title('Add variable' if variable else 'Edit step' if edit is not None else 'Add action or condition');self.geometry('560x460');self.minsize(500,390)
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True);self.form=tk.StringVar();self.inputs={};self.fields=ttk.Frame(f);self.note=tk.StringVar();self.error=tk.StringVar();self.decl=self.snapshot[3];self.lines=self.snapshot[4].splitlines()
        if variable:
            ttk.Label(f,text='Add a persistent variable. Existing slots cannot be changed.',wraplength=500).pack(anchor='w');self.fields.pack(fill='x',pady=12);self.field('Name','Counter');self.field('Type','long',('short','long','float','string_var','array_var'))
        else:
            ttk.Label(f,text='Choose a node. Conditions have True and False outputs.',wraplength=500).pack(anchor='w');form,args=identify(self.lines[edit].split(';',1)[0]) if edit is not None else ('Give player an item',[])
            if form is None or form not in getattr(editor,'available_forms',FORMS):self.destroy();return
            self.form.set(form);available=getattr(editor,'available_forms',tuple(FORMS));opts=[x for x in available if x.startswith('If ')==form.startswith('If ')] if edit is not None else list(available)
            if edit is None:
                ttk.Label(f,text='Search node types',style='Hint.TLabel').pack(anchor='w',pady=(8,0))
                self.node_search=tk.StringVar();search=ttk.Entry(f,textvariable=self.node_search);search.pack(fill='x');search.focus_set()
            combo=ttk.Combobox(f,textvariable=self.form,values=opts,state='readonly');combo.pack(fill='x',pady=8);combo.bind('<<ComboboxSelected>>',lambda e:self.build());self.fields.pack(fill='x');self.build(args)
            if edit is None:
                def filter_nodes(*_):
                    q=self.node_search.get().casefold().split();matches=[x for x in opts if all(t in x.casefold() for t in q)];combo.configure(values=matches)
                    if matches and self.form.get() not in matches:self.form.set(matches[0]);self.build()
                    self.error.set('' if matches else 'No matching node types. Clear or change your search.')
                self.node_search.trace_add('write',filter_nodes)
        ttk.Label(f,textvariable=self.note,style='Hint.TLabel',wraplength=500).pack(anchor='w',pady=6);ttk.Label(f,textvariable=self.error,wraplength=500).pack(anchor='w',fill='x',pady=3)
        b=ttk.Frame(f);b.pack(side='bottom',fill='x');ttk.Button(b,text='Cancel',command=self.destroy).pack(side='right');ttk.Button(b,text='Apply to draft',style='Accent.TButton',command=self.apply).pack(side='right',padx=5);self.grab_set()
    def field(self,label,default='',choices=None):
        r=ttk.Frame(self.fields);r.pack(fill='x',pady=3);ttk.Label(r,text=label,width=25).pack(side='left');v=tk.StringVar(self,value=default);self.inputs[label]=v
        if choices is not None:ttk.Combobox(r,textvariable=v,values=choices,state='readonly').pack(side='left',fill='x',expand=True)
        else:ttk.Entry(r,textvariable=v).pack(side='left',fill='x',expand=True)
        if label=='Item' or label in PROJECT_FIELDS:ttk.Button(r,text='Browse…',command=lambda:self.pick(label)).pack(side='left',padx=3)
        if label=='Target':
            from ftt.gameplay.target_guidance import guidance
            g=guidance(INTERACTION_FORMS.get(self.form.get()));r.winfo_children()[0].configure(text='Destination' if g.noun=='destinations' else 'Character' if g.noun=='characters' else 'Target')
            r.winfo_children()[1].destroy();self.target_hint=tk.StringVar(self,value=self.target_description(v.get()));ttk.Entry(r,textvariable=self.target_hint,state='readonly').pack(side='left',fill='x',expand=True);ttk.Button(r,text='Choose…',command=self.pick_target).pack(side='left',padx=3)
    def build(self,values=None):
        for w in self.fields.winfo_children():w.destroy()
        self.inputs={};form=self.form.get();fields,_=FORMS[form];nums=[n for n,t in declarations(self.decl).values() if t in ('short','long','float')]
        quests=[q['edid'] for q in self.baseline['quests'].values() if not __import__('narrative').is_background_script(q)]
        self.note.set('Uses NVForever source compilation. Output variables are created if needed; existing variable slots are preserved.' if '(NVF)' in form else 'Repeated rewards or stat changes should be guarded so they do not run every update.')
        if 'attached reference' in form:
            self.note.set('Targets the instance running this event, not every copy of its base asset. Position and rotation are absolute, not offsets. Disabling may prevent further events until another script enables it.' if not form.startswith('If ') else 'Tests the instance running this event. Scale is a multiplier; rotation is in degrees; position is in game units.')
        if form in INTERACTION_FORMS:
            self.note.set(INTERACTION_HELP[INTERACTION_FORMS[form]])
        if form in ('Stop vanilla opening sequence','Stop Doc Mitchell introduction'):
            self.note.set('For custom New Game scripts only. Stops the original quest without completing it or running its stage results. Does not initialize the rest of the game.')
        for i,label in enumerate(fields):
            opts={'Lock level':('0','25','50','75','100','255'),'Lock state':('0','1','2'),'Open state':('0','1','2','3','4'),'Comparison':OPS,'Axis':('X','Y','Z'),'Actor value':ACTOR_VALUES,'Target attribute':tuple(ACTOR_CODES),'Actor state':('0','1'),'Native query':tuple(k for k,v in CALLS.items() if v[0]=='av' and v[1]),'Native action':tuple(k for k,v in CALLS.items() if v[0]=='avnum'),'Quest':quests}.get(label)
            default={'Number of tagged skills':'3','Total SPECIAL points':'40','X offset':'0','Y offset':'0','Z offset':'32','Target attribute':'Health','Scale':'1.5','Position':'0','Degrees':'90','Item':'Caps001','Quantity':'1','Amount':'1','Stage':'10','Objective':'10','Value / expression':'1','Expression':'','Variable':'Result' if '(NVF)' in form else nums[0] if nums else 'Result','Text variable':'Label','Array variable':'Values','Text':'FTT','Integers (comma-separated)':'10, 20, 30'}.get(label,opts[0] if opts else '')
            if values and i<len(values):default=values[i]
            self.field(label,default,opts)
            available=nums if label=='Variable' else [n for n,t in declarations(self.decl).values() if t=={'Text variable':'string_var','Array variable':'array_var'}.get(label)]
            if label in ('Variable','Text variable','Array variable') and available:
                # editable combobox: allows selecting an existing local or creating a result local
                r=self.fields.winfo_children()[-1];r.winfo_children()[1].destroy();ttk.Combobox(r,textvariable=self.inputs[label],values=available).pack(side='left',fill='x',expand=True)
    def target_description(self,key):
        from ftt.gameplay.script_references import display
        return display(self.world,self.s.app.game_master,key) if key else 'Not selected — click Choose…'
    def pick_target(self):
        from ftt.gameplay.script_reference_picker import open_target_picker
        def chosen(key):
            self.inputs['Target'].set(key);self.target_hint.set(self.target_description(key))
        open_target_picker(self,self.s.app,chosen,command=INTERACTION_FORMS.get(self.form.get()),context=self.form.get())
    def pick(self,field='Item'):
        from ftt.narrative.quest_item_picker import QuestItemPicker
        from ftt.gameplay.script_inventory import register,label,register_project,form_label,project_options,TYPES
        types={PROJECT_FIELDS[field]} if field in PROJECT_FIELDS else TYPES
        options=project_options(self.world,types)
        if not self.s.app.game_master and not options:self.error.set('Connect game data or create a compatible project record first.');return
        def apply(n):
            base=deepcopy(self.baseline);base.setdefault('script_items',{}).update(self.reg)
            if field in PROJECT_FIELDS:
                register_project(base,n,self.world,types);ed=form_label(base,n,types)
            else:
                register(base,n,self.s.app.game_master,self.world);ed=label(base,n)
            self.reg=dict(base['script_items']);self.inputs[field].set(ed)
        picker=QuestItemPicker(self,self.s.app.game_master if field=='Item' else None,apply,project=self.baseline if field=='Item' else {},allowed_types=types,registry_items=options,app=self.s.app,registry_provider=lambda w:project_options(w,types),creation_types=types,context='Choose '+('an item for this action' if field=='Item' else 'a project '+field.lower()))
        if field!='Item':picker.title('Choose project '+field.lower())
        return picker
    def apply(self):
        try:
            if hasattr(self,'node_search') and not any(all(t in x.casefold() for t in self.node_search.get().casefold().split()) for x in getattr(self.v,'available_forms',FORMS)):raise ValueError('Choose a matching node type first.')
            if self.s.world is not self.world or self.s.key!=self.key or self.s.draft()!=self.snapshot or self.s.baseline!=self.baseline:raise ValueError('The draft changed. Close and reopen this dialog.')
            decl=self.decl;lines=list(self.lines);i=self.edit if self.edit is not None else self.v.insertion_index(self.index)
            if self.variable:
                decl=add_declaration(decl,self.inputs['Type'].get(),self.inputs['Name'].get().strip());self.v.apply(decl,self.snapshot[4],self.reg);self.destroy();return
            form=self.form.get();args=[v.get() if k=='Text' else v.get().strip() for k,v in self.inputs.items()]
            decl,line=prepare_node(form,args,decl,self.v.managed_names())
            if self.edit is not None:
                old=lines[i];indent=old[:len(old)-len(old.lstrip())];comment=';'+old.split(';',1)[1] if ';' in old else '';lines[i]=indent+line+(' '+comment if comment else '');select=i
            else:
                if self.graph_slot is not None:
                    i,create_else=self.graph_slot
                    if create_else:
                        if i>=len(lines) or token(lines[i])!='endif':raise ValueError('False branch target changed.')
                        lines.insert(i,'    '*max(0,depth_at(lines,i)-1)+'Else');i+=1
                indent='    '*depth_at(lines,i);add=[indent+line]
                if line.startswith('If '):add.append(indent+'EndIf')
                lines[i:i]=add;select=i+len(add)-1 if len(add)>1 else i+1 if i+1<len(lines) else None
            self.v.apply(decl,'\n'.join(lines),self.reg,select);self.destroy()
        except (ValueError,KeyError,TypeError,UnicodeError) as e:self.error.set(str(e))
