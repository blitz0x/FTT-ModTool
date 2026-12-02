"""Inline record/stop and listen controls shared by NPC and dialogue editors."""
import time
import threading
import tkinter as tk
from tkinter import ttk
from dark_dialogs import messagebox
from ftt.narrative.dialogue_voice import attach,raw_audio,wav_info
from ftt.narrative.voice_capture import Recorder,MAX_SECONDS

_playback=None

def play_audio(owner,raw):
    global _playback
    if Recorder.active is not None:raise RuntimeError('Stop recording before listening.')
    if _playback is not None and _playback.is_alive():raise RuntimeError('A voice preview is already playing.')
    import winsound
    errors=[]
    def worker():
        try:winsound.PlaySound(raw,winsound.SND_MEMORY)
        except Exception as e:errors.append(str(e))
    thread=threading.Thread(target=worker,daemon=True);_playback=thread;thread.start()
    def check():
        if not owner.winfo_exists():return
        if thread.is_alive():owner.after(100,check)
        elif errors:messagebox.showerror('Voice preview',errors[0],parent=owner.winfo_toplevel())
    # The app root survives popup closure, avoiding a stale Tcl callback.
    root=owner._root();root.after(100,check if owner is root else lambda:poll_root(root,thread,errors))

def poll_root(root,thread,errors):
    if thread.is_alive():root.after(100,lambda:poll_root(root,thread,errors))
    elif errors:messagebox.showerror('Voice preview',errors[0],parent=root)

class VoiceControls(ttk.Frame):
    def __init__(self,parent,topic,set_audio,*,compact=False,recorder_factory=None):
        super().__init__(parent);self.topic=topic;self.set_audio=set_audio;self.factory=recorder_factory or Recorder;self.recorder=None;self.timer=None;self.snapshot=None;self.started=0
        self.record_button=ttk.Button(self,text='Record',command=self.toggle,style='Compact.TButton',width=0);self.record_button.pack(side='left')
        self.play_button=ttk.Button(self,text='Listen',command=self.play,style='Compact.TButton',width=0);self.play_button.pack(side='left',padx=3)
        self.status=tk.StringVar(self);self.note=ttk.Label(self,textvariable=self.status,style='Hint.TLabel');self.note.pack(side='left',padx=4) if not compact else None
        self.bind('<Destroy>',self.destroyed,add='+');self.bind('<Unmap>',self.hidden,add='+');self.refresh()
    def refresh(self):
        if self.recorder is not None:return
        topic=self.topic();has='voice_audio' in topic
        self.play_button.state(['!disabled'] if has else ['disabled'])
        self.record_button.configure(text='Re-record' if has else 'Record')
        try:self.status.set(f'{wav_info(raw_audio(topic)):.1f}s recorded' if has else 'No voice yet')
        except ValueError:self.status.set('Invalid recording — re-record')
    def toggle(self):
        if self.recorder is not None:self.stop();return
        try:
            topic=self.topic()
            if not topic['response'].strip() and not topic.get('allow_empty'):raise ValueError('Write what the character will say before recording.')
            if _playback is not None and _playback.is_alive():raise RuntimeError('Wait for the voice preview to finish.')
            self.snapshot=dict(response=topic['response'],speaker=topic['speaker']);self.recorder=self.factory();self.recorder.start();self.started=time.monotonic()
            self.record_button.configure(text='Stop');self.play_button.state(['disabled']);self.tick()
        except Exception as e:self.cancel();self.refresh();messagebox.showerror('Cannot record voice',str(e),parent=self.winfo_toplevel())
    def tick(self):
        self.timer=None
        if self.recorder is None:return
        try:
            elapsed=time.monotonic()-self.started
            if self.recorder.poll() or elapsed>=MAX_SECONDS:self.stop();return
            self.status.set(f'Recording… {elapsed:.0f}s');self.record_button.configure(text=f'Stop ({elapsed:.0f}s)');self.timer=self.after(50,self.tick)
        except Exception as e:self.cancel();self.refresh();messagebox.showerror('Recording stopped',str(e),parent=self.winfo_toplevel())
    def stop(self):
        r=self.recorder;self.recorder=None
        if self.timer is not None:self.after_cancel(self.timer);self.timer=None
        try:
            raw=r.stop();topic=dict(self.snapshot);attach(topic,raw);self.set_audio(topic['voice_audio'])
        except Exception as e:messagebox.showerror('Recording not saved',str(e),parent=self.winfo_toplevel())
        finally:r.close();self.refresh()
    def cancel(self):
        if self.timer is not None:self.after_cancel(self.timer);self.timer=None
        if self.recorder is not None:self.recorder.close();self.recorder=None
    def hidden(self,event):
        if event.widget is self and self.recorder is not None:self.stop()
    def destroyed(self,event):
        if event.widget is self:self.cancel()
    def play(self):
        try:play_audio(self,raw_audio(self.topic()))
        except Exception as e:messagebox.showerror('Voice preview',str(e),parent=self.winfo_toplevel())

def role_controls(parent,recordings,key,response,*,compact=False):
    def topic():
        d=dict(response=response().strip(),speaker=key)
        if key in recordings:d['voice_audio']=recordings[key]
        return d
    return VoiceControls(parent,topic,lambda value:recordings.__setitem__(key,value),compact=compact)
