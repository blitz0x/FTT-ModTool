"""Per-topic audio attachment, preview and removal; project-owned bytes."""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk,filedialog
from dark_dialogs import messagebox
from window_policy import EditorWindow,center_dialog
from ftt.narrative.dialogue_voice import attach,attach_lip,raw_audio,wav_info,MAX_LIP
from ftt.narrative.voice_capture_ui import VoiceControls

class VoiceDialog(EditorWindow):
    def __init__(self,owner,topic,changed,*,edit_text=False,inherited=False):
        super().__init__(owner);self.owner=owner;self.topic=topic;self.changed=changed;self.draft=deepcopy(topic)
        self.edit_text=edit_text;self.inherited=inherited;self.title('Dialogue voice');self.geometry('820x410');self.minsize(770,360)
        f=ttk.Frame(self,padding=14);f.pack(fill='both',expand=True)
        if edit_text:
            ttk.Label(f,text='Spoken line / subtitle').pack(anchor='w');self.response=tk.StringVar(self,value=topic['response']);self.response_entry=ttk.Entry(f,textvariable=self.response);self.response_entry.pack(fill='x',pady=(0,10));self.response.trace_add('write',lambda *_:self.draft.update(response=self.response.get()))
        else:ttk.Label(f,text=topic['response'],wraplength=500).pack(fill='x',pady=(0,10))
        if inherited:ttk.Label(f,text='Original game line. Record or import a replacement; removing it restores the original voice and text.',wraplength=750).pack(fill='x')
        ttk.Label(f,text='Record using your default Windows microphone, or import a WAV. Voice is optional. A new recording replaces the previous take and removes any attached lip animation. Basic lip sync is generated automatically when publishing. Import an existing LIP to override it.',wraplength=500).pack(fill='x')
        self.status=tk.StringVar(self);ttk.Label(f,textvariable=self.status,wraplength=500).pack(fill='x',pady=10)
        self.controls=VoiceControls(f,lambda:self.draft,self.recorded);self.controls.pack(fill='x',pady=4)
        b=ttk.Frame(f);b.pack(fill='x')
        for title,fn in [('Import WAV…',self.load),('Import LIP…',self.load_lip),('Use automatic lip sync',self.remove_lip),('Remove voice',self.remove)]:ttk.Button(b,text=title,command=fn).pack(side='left',padx=3)
        ttk.Button(f,text='Apply to topic',command=self.save).pack(side='right',pady=10);ttk.Button(f,text='Cancel',command=self.destroy).pack(side='right',padx=5)
        self.refresh();previous=self.grab_current();center_dialog(self,owner);self.grab_set()
        self.bind('<Destroy>',lambda e:previous.grab_set() if e.widget is self and previous is not None and previous.winfo_exists() else None,add='+')
    def recorded(self,audio):
        self.draft['voice_audio']=audio;self.refresh()
    def refresh(self):
        self.controls.refresh()
        self.status.set((f'Recording: {wav_info(raw_audio(self.draft)):.1f} seconds' + (' · LIP attached' if 'lip' in self.draft['voice_audio'] else ' · automatic lip sync on publish')) if 'voice_audio' in self.draft else ('Original game voice (no replacement)' if self.inherited else 'No recording — subtitles only'))
    def load(self):
        if self.controls.recorder is not None:return
        p=filedialog.askopenfilename(parent=self,filetypes=[('PCM WAV','*.wav')])
        if not p:return
        try:
            with open(p,'rb') as f:raw=f.read(12*1024*1024+1)
            attach(self.draft,raw);self.refresh()
        except Exception as e:messagebox.showerror('Voice import',str(e),parent=self)
    def load_lip(self):
        if self.controls.recorder is not None:return
        p=filedialog.askopenfilename(parent=self,filetypes=[('Fallout lip animation','*.lip')])
        if not p:return
        try:
            with open(p,'rb') as f:raw=f.read(MAX_LIP+1)
            attach_lip(self.draft,raw);self.refresh()
        except Exception as e:messagebox.showerror('Lip import',str(e),parent=self)
    def remove_lip(self):
        if self.controls.recorder is not None:return
        self.draft.get('voice_audio',{}).pop('lip',None);self.refresh()
    def play(self):self.controls.play()
    def remove(self):
        if self.controls.recorder is not None:return
        self.draft.pop('voice_audio',None);self.refresh()
    def save(self):
        if self.controls.recorder is not None:
            messagebox.showerror('Recording in progress','Stop recording before applying this voice line.',parent=self);return
        if self.edit_text:
            from records import textbytes
            try:
                textbytes(self.draft['response'])
                if not self.draft['response'].strip() and not self.draft.get('allow_empty'):raise ValueError('Enter the spoken line.')
                if self.inherited and 'voice_audio' not in self.draft and self.draft['response']!=self.topic['response'] and 'voice_audio' not in self.topic:raise ValueError('Record or import audio to replace an original line.')
            except ValueError as e:messagebox.showerror('Invalid dialogue',str(e),parent=self);return
            self.topic['response']=self.draft['response']
        if 'voice_audio' in self.draft:self.topic['voice_audio']=self.draft['voice_audio']
        else:self.topic.pop('voice_audio',None)
        try:self.changed()
        except Exception as e:messagebox.showerror('Cannot apply voice',str(e),parent=self);return
        self.destroy()
