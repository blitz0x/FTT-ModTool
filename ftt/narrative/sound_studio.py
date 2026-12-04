"""Character-first voice browser; authored and inherited game dialogue."""
from copy import deepcopy
from pathlib import Path
from dataclasses import dataclass
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from window_policy import EditorWindow,refresh_on_focus,center_dialog
from narrative import state
from ftt.actors.npc_role_voice import lines
from ftt.narrative.dialogue_voice import raw_audio,wav_info
from ftt.narrative.dialogue_voice_ui import VoiceDialog
from ftt.narrative.voice_capture_ui import play_audio

@dataclass(frozen=True)
class Line:
    key:tuple
    character:str
    context:str
    topic:dict
    npc_key:str=''
    original_path:str=''
    editable:bool=True
    source:object=None
    number:int=1
    original_text:str=''
    voice_id:int=0
    @property
    def status(self):
        if 'voice_audio' not in self.topic:
            if self.key[0] in ('inherited','private','archive'):return 'Original voice' if self.original_path else 'Original · audio not found'
            return 'No voice'
        try:return f'{wav_info(raw_audio(self.topic)):.1f}s · '+('Custom LIP' if 'lip' in self.topic['voice_audio'] else 'Auto lip sync')
        except ValueError:return 'Invalid audio'

def voice_lines(s):
    rows=[];npcs=s['npcs']
    for key,npc in npcs.items():
        for kind,tid,response in lines(npc):
            topic=dict(response=response,speaker=kind)
            if kind in npc.get('role_voice',{}):topic['voice_audio']=npc['role_voice'][kind]
            rows.append(Line(('role',key,kind),npc['name'],kind.replace(':',' · ').title(),topic,key))
    for q,quest in s['quests'].items():
        for t,topic in quest.get('topics',{}).items():
            rows.append(Line(('topic',q,t),npcs.get(topic['speaker'],{}).get('name','Unknown character'),quest['name']+' · '+topic['name'],topic,topic['speaker']))
    return sorted(rows,key=lambda r:(r.character.casefold(),r.context.casefold(),r.key))

def inherited_lines(s,key,m):
    from ftt.narrative.inherited_voice import catalogue
    npc=s['npcs'][key];rows=[]
    for r,num,text,context,path,writable in catalogue(npc,m):
        saved=npc.get('inherited_voice',{}).get(str(r.id));topic=dict(response=text,speaker='inherited:'+str(r.id)+':'+str(num),allow_empty=not bool(text.strip()))
        if saved and saved['number']==num:topic.update(response=saved['response'],voice_audio=saved['voice_audio'])
        rows.append(Line(('inherited',key,str(r.id),num),npc['name'],context,topic,key,path,writable,r,num,text))
    return rows

def full_voice_lines(s,key,m):
    from ftt.narrative.private_voice import catalogue,key as take_key
    from ftt.narrative.inherited_voice import voice_type,library
    npc=s['npcs'][key];v,vt=voice_type(npc,m);rows=[]
    for r,num,text,context,path,editable,saved in catalogue(npc,m):
        topic=dict(response=text,speaker='private:'+take_key(r.id,num),allow_empty=not bool(text.strip()))
        if saved:topic['voice_audio']=saved['voice_audio']
        rows.append(Line(('private',key,str(r.id),num),npc['name'],context,topic,key,path,editable,r,num,text,v or 0))
    if vt and m is not None:
        # Show even recordings without subtitle/INFO matches, rather than silently
        # hiding them. These can be listened to but cannot be synthesized from text.
        covered={r.original_path.rsplit('.',1)[0] for r in rows if r.original_path}
        lib=library(m)
        for path in sorted(lib.voice_files(vt)):
            stem=path.rsplit('.',1)[0]
            if path.endswith('.lip') or stem in covered:continue
            covered.add(stem)
            rows.append(Line(('archive',key,stem),npc['name'],Path(stem).name,dict(response='',speaker='archive',allow_empty=True),key,lib.find(stem),False))
    return rows


def replace_voice(s,key,expected,edited):
    """Modify only selected voice/text, never a stale draft."""
    current=next((r.topic for r in voice_lines(s) if r.key==key),None)
    if current is None or any(current.get(k)!=expected.get(k) for k in ('response','speaker','voice_audio')):raise ValueError('This line changed while you were editing. Cancel, refresh the list and try again.')
    if 'voice_audio' in edited:raw_audio(edited)
    from records import textbytes
    textbytes(edited['response'])
    if not edited['response'].strip():raise ValueError('Enter the spoken line.')
    kind,a,b=key
    if kind=='role':
        npc=s['npcs'][a];target=npc.setdefault('role_voice',{})
        if 'voice_audio' in edited:target[b]=deepcopy(edited['voice_audio'])
        else:
            target.pop(b,None)
            if not target:npc.pop('role_voice',None)
        if b=='merchant':npc['merchant']['response']=edited['response']
        elif b.startswith('companion:'):
            k=b.split(':',1)[1];npc['companion']['lines'][k]=[npc['companion']['lines'][k][0],edited['response']]
        elif b.startswith('service:'):npc['services']['entries'][b.split(':',1)[1]]['response']=edited['response']
    else:
        target=s['quests'][a]['topics'][b];target['response']=edited['response']
        if 'voice_audio' in edited:target['voice_audio']=deepcopy(edited['voice_audio'])
        else:target.pop('voice_audio',None)

class SoundStudio(EditorWindow):
    def __init__(self,app):
        super().__init__(app);self.app=app;self.world=app.world;self.title('Sound Studio');self.geometry('1180x690');self.minsize(820,480);self.rows={};self.characters={};self.cache={};self.all_lines=[];self.voice_source_missing=False
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Sound Studio',style='Title.TLabel').pack(anchor='w')
        ttk.Label(f,text='Browse the selected character’s full inherited voice-type library (greetings, combat, warnings and dialogue), alongside project lines. Listen or record manually without AI. Optional voice cloning can generate the spoken library only with the necessary permissions.',wraplength=1050,style='Hint.TLabel').pack(anchor='w',fill='x',pady=(4,10))
        from ftt.narrative.voice_clone_ui import ClonePanel
        self.clone_panel=ClonePanel(self,f)
        search=ttk.Frame(f);search.pack(fill='x');ttk.Label(search,text='Search lines').pack(side='left');self.query=tk.StringVar(self);ttk.Entry(search,textvariable=self.query).pack(side='left',fill='x',expand=True,padx=8);self.filter=tk.StringVar(self,value='All lines');ttk.Combobox(search,textvariable=self.filter,values=('All lines','Project dialogue','Original game','Recorded replacements'),state='readonly',width=22).pack(side='left',padx=4);ttk.Button(search,text='Refresh',command=self.reload).pack(side='right');ttk.Button(search,text='Locate voice archives…',command=self.locate_archives).pack(side='right',padx=4)
        body=ttk.Panedwindow(f,orient='horizontal');body.pack(fill='both',expand=True,pady=8)
        left=ttk.Frame(body,padding=(0,0,6,0));body.add(left,weight=1);ttk.Label(left,text='Characters',style='Heading.TLabel').pack(anchor='w');self.actors=ttk.Treeview(left,columns=('voice',),show='tree headings',selectmode='browse',height=10);self.actors.heading('#0',text='Name');self.actors.heading('voice',text='Voice type');self.actors.column('#0',width=125,minwidth=85);self.actors.column('voice',width=120,minwidth=75);self.actors.pack(fill='both',expand=True,side='left');sc=ttk.Scrollbar(left,orient='vertical',command=self.actors.yview);sc.pack(side='right',fill='y');self.actors.configure(yscrollcommand=sc.set)
        right=ttk.Frame(body);body.add(right,weight=4);self.title_var=tk.StringVar(self);ttk.Label(right,textvariable=self.title_var,style='Heading.TLabel').pack(anchor='w');table=ttk.Frame(right);table.pack(fill='both',expand=True);self.tree=ttk.Treeview(table,columns=('context','response','status'),show='tree headings',selectmode='browse');self.tree.heading('#0',text='Source');self.tree.column('#0',width=120,minwidth=85,stretch=False);self.tree.pack(side='left',fill='both',expand=True);scroll=ttk.Scrollbar(table,orient='vertical',command=self.tree.yview);scroll.pack(side='right',fill='y');self.tree.configure(yscrollcommand=scroll.set)
        for key,label,width in [('context','Conversation / sound',180),('response','Spoken line',300),('status','Voice',140)]:self.tree.heading(key,text=label);self.tree.column(key,width=width,minwidth=80,stretch=key!='status')
        self.detail=tk.StringVar(self);ttk.Label(f,textvariable=self.detail,wraplength=1000,justify='left').pack(anchor='w',fill='x',pady=4)
        bar=ttk.Frame(f);bar.pack(fill='x');self.edit_button=ttk.Button(bar,text='Edit line / record…',command=self.edit,style='Accent.TButton');self.edit_button.pack(side='left');self.listen_button=ttk.Button(bar,text='Listen',command=self.listen);self.listen_button.pack(side='left',padx=6);self.original_button=ttk.Button(bar,text='Listen to original',command=lambda:self.listen(original=True));self.original_button.pack(side='left');ttk.Button(bar,text='Close',command=self.destroy).pack(side='right')
        self.source_note=tk.StringVar(self);ttk.Label(f,textvariable=self.source_note,style='Hint.TLabel',wraplength=1050).pack(anchor='w',fill='x',pady=(6,2));self.clone_panel.pack(fill='x',pady=(4,0))
        self.actors.bind('<<TreeviewSelect>>',lambda e:self.refresh_lines());self.tree.bind('<<TreeviewSelect>>',lambda e:self.selection());self.tree.bind('<Double-1>',lambda e:self.edit());self.query.trace_add('write',lambda *_:self.refresh_lines());self.filter.trace_add('write',lambda *_:self.refresh_lines());refresh_on_focus(self,app,self.refresh);self.refresh();center_dialog(self,app)
    def selected(self):
        selected=self.tree.selection();return self.rows.get(selected[0]) if selected else None
    def locate_archives(self):
        from dark_dialogs import filedialog
        from preferences import settings_path,update_settings
        folder=filedialog.askdirectory(parent=self,title='Select the original Fallout New Vegas Data folder containing voice BSAs')
        if not folder:return
        from ftt.narrative.inherited_voice import VoiceLibrary
        lib=VoiceLibrary(folder)
        if not any(not p.endswith('.lip') for p in lib.files):
            messagebox.showerror('Voice archives','No FalloutNV.esm voice recordings found in this folder. Choose the original game Data folder containing the voice BSAs or loose Sound/Voice/FalloutNV.esm files.\n'+'\n'.join(lib.errors[:3]),parent=self);return
        update_settings(settings_path(),voice_archive_directory=str(Path(folder).resolve()));self.reload()
    def reload(self):
        self.cache.clear();m=getattr(self.app,'game_master',None);base=getattr(m,'_project_base',m)
        if hasattr(base,'_voice_library'):del base._voice_library
        self.refresh()
    def refresh(self):
        if self.app.world is not self.world:self.destroy();return
        from ftt.narrative.inherited_voice import voice_type
        previous=self.actors.selection();key=previous[0] if previous else None
        s=state(self.world);m=getattr(self.app,'game_master',None);self.actors.delete(*self.actors.get_children());self.characters={}
        for k,npc in sorted(s['npcs'].items(),key=lambda item:(item[1]['name'].casefold(),item[0])):
            _,vt=voice_type(npc,m);self.actors.insert('','end',iid=k,text=npc['name'],values=(vt or 'Unknown',));self.characters[k]=npc
        keys=self.actors.get_children()
        if keys:self.actors.selection_set(key if key in keys else keys[0])
        self.refresh_lines()
    def refresh_lines(self):
        if self.app.world is not self.world:return
        prior=self.selected();key=prior.key if prior else None;self.tree.delete(*self.tree.get_children());self.rows={};self.all_lines=[];words=self.query.get().casefold().split();s=state(self.world);sel=self.actors.selection();npc_key=sel[0] if sel else None
        if npc_key not in s['npcs']:self.title_var.set('No characters');self.source_note.set('');self.voice_source_missing=False;self.clone_panel.refresh();self.selection();return
        npc=s['npcs'][npc_key];m=getattr(self.app,'game_master',None)
        # Cached original inventory; reapply saved takes on each refresh, not on each keystroke.
        from ftt.narrative.voice_eligibility import signature
        stamp=(id(getattr(m,'_project_base',m)),npc_key,signature(npc),tuple((k,id(v),v.get('response')) for k,v in npc.get('inherited_voice',{}).items()),id(npc.get('private_voice')))
        if stamp not in self.cache:
            self.cache={k:v for k,v in self.cache.items() if k[1]!=npc_key};self.cache[stamp]=full_voice_lines(s,npc_key,m)
        inherited=self.cache[stamp];authored=[r for r in voice_lines(s) if r.npc_key==npc_key];rows=authored+inherited;self.all_lines=rows
        from ftt.narrative.inherited_voice import voice_type,library
        _,vt=voice_type(npc,m);lib=library(m) if m is not None and vt else None
        archive_count=lib.voice_count(vt) if lib else 0;self.voice_source_missing=bool(vt and not archive_count)
        if self.voice_source_missing:
            self.source_note.set(f'No original voice files found for {vt}. Use Locate voice archives… to connect the original game Data folder. Only available project and inferred text lines can be generated.'+(f' Archive errors: {len(lib.errors)}.' if lib.errors else ''))
        elif vt:self.source_note.set(f'{vt}: {archive_count} original audio files indexed · {sum(r.key[0]=="archive" for r in inherited)} without a matching subtitle. Runtime dialogue conditions remain unchanged.')
        else:self.source_note.set('No inherited voice type resolved. Project dialogue is still available.')
        self.clone_panel.refresh(npc_key);self.title_var.set(f"{npc['name']} · {len(authored)} project lines · {len(inherited)} inherited voice entries")
        for line in rows:
            original=line.key[0] in ('inherited','private','archive');mode=self.filter.get()
            if mode=='Original game' and not original or mode=='Project dialogue' and original or mode=='Recorded replacements' and 'voice_audio' not in line.topic:continue
            if not all(w in (line.character+' '+line.context+' '+line.topic['response']).casefold() for w in words):continue
            iid=self.tree.insert('','end',text='Original game' if original else 'Project',values=(line.context,line.topic['response'] or '(Non-verbal / no matching subtitle)',line.status));self.rows[iid]=line
            if line.key==key:self.tree.selection_set(iid);self.tree.see(iid)
        self.selection()
    def manual_editable(self,row):
        if not row:return False
        if row.key[0]=='private' and not self.characters.get(row.npc_key,{}).get('private_voice'):
            from ftt.narrative.inherited_voice import writable
            from ftt.narrative.voice_eligibility import profile,eligibility
            npc=self.characters[row.npc_key];m=self.app.game_master
            return bool(row.source and writable(row.source,npc,m) and (str(row.source.id) in npc.get('inherited_voice',{}) or eligibility(row.source,m,profile(npc,m,row.voice_id))[0]))
        return row.editable
    def selection(self):
        self.clone_panel.update_buttons()
        row=self.selected();self.edit_button.state(['!disabled'] if self.manual_editable(row) else ['disabled']);self.listen_button.state(['!disabled'] if row and ('voice_audio' in row.topic or row.original_path) else ['disabled']);self.original_button.state(['!disabled'] if row and row.original_path else ['disabled'])
        self.detail.set(((row.topic['response'] or '(Non-verbal sound)')+ ('\nOriginal audio is available for listening where present; no synthesizable subtitle, separate sound, or radio response.' if not row.editable else '\nOriginal response: generate the full voice pack or record manually where supported. Original subtitles and quest scripts are preserved during cloning.' if row.source else '')) if row else ('Select a line to edit or listen.' if self.rows else 'No matching lines. Original dialogue requires the base game master and voice archives; add project dialogue using the NPC or quest editor.'))
    def edit(self):
        row=self.selected()
        if not self.manual_editable(row):return
        if row.key[0]=='private' and self.characters.get(row.npc_key,{}).get('private_voice'):
            expected=deepcopy(row.topic);draft=deepcopy(expected)
            def apply_private():
                from ftt.narrative.private_voice import key as take_key
                if self.app.world is not self.world:raise ValueError('The project changed.')
                s=deepcopy(state(self.world));pack=s['npcs'][row.npc_key].get('private_voice');k=take_key(row.source.id,row.number)
                if not pack or 'voice_audio' not in draft:raise ValueError('Replace the recording or use Restore original game voice for the whole character.')
                if pack['takes'].get(k,{}).get('voice_audio')!=expected.get('voice_audio'):raise ValueError('The voice changed; refresh Sound Studio.')
                raw_audio(draft);pack['takes'][k]={t:deepcopy(draft[t]) for t in ('response','speaker','voice_audio')}
                self.app.commit_narrative(s,self.world.project_characters,'Edit private voice take');self.cache.clear();self.refresh()
            return VoiceDialog(self,draft,apply_private,edit_text=False,inherited=True)
        expected=deepcopy(row.topic);draft=deepcopy(expected);saved=deepcopy(state(self.world)['npcs'][row.npc_key].get('inherited_voice',{}).get(str(row.source.id))) if row.source else None
        if saved:
            draft['response']=saved['response'];draft['voice_audio']=deepcopy(saved['voice_audio'])
        def apply():
            if self.app.world is not self.world:raise ValueError('The project changed. Reopen Sound Studio.')
            s=deepcopy(state(self.world))
            if row.source:
                from ftt.narrative.inherited_voice import set_take
                if s['npcs'][row.npc_key]['base']!=self.characters[row.npc_key]['base']:raise ValueError('The character template changed; refresh Sound Studio.')
                set_take(s,row.npc_key,row.source,row.number,row.original_text,saved,draft)
            else:replace_voice(s,row.key,expected,draft)
            self.app.commit_narrative(s,self.world.project_characters,'Edit character voice');self.cache.clear();self.refresh()
        return VoiceDialog(self,draft,apply,edit_text=True,inherited=bool(row.source))
    def listen(self,original=False):
        row=self.selected()
        if not row:return
        try:
            if original or 'voice_audio' not in row.topic:
                from ftt.narrative.inherited_voice import library
                play_audio(self,library(self.app.game_master).preview(row.original_path))
            else:play_audio(self,raw_audio(row.topic))
        except Exception as e:messagebox.showerror('Voice preview',str(e),parent=self)

def open_studio(app):
    win=getattr(app,'sound_studio',None)
    if win is not None and win.winfo_exists():win.refresh();win.lift();return win
    app.sound_studio=SoundStudio(app);return app.sound_studio
