"""Local, project-scoped checkpoints for unfinished guided creation forms.

Drafts are not project records and never participate in publication. Recovery
starts at setup so every requirement is checked again by the ordinary wizard.
"""
import hashlib
import json
import os
import tempfile
from pathlib import Path
from tkinter import ttk
from dark_dialogs import messagebox
from guided_workflows import scope


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


class DraftControls:
    def __init__(self, editor, parent, kind, capture, restore, context, subject="quest"):
        self.editor=editor;self.app=editor.owner.app;self.scope=scope(self.app)
        self.capture=capture;self.restore=restore;self.context=context;self.subject=subject
        self.path=None;self.stamp=None
        if self.scope:
            key=hashlib.sha256(self.scope.encode('utf-8')).hexdigest()
            self.path=Path(self.app.preferences_path).parent/'wizard_drafts'/key/(kind+'.json')
        row=ttk.Frame(parent);row.pack(fill='x',pady=(4,0))
        self.save_button=ttk.Button(row,text='Save draft',command=self.save);self.save_button.pack(side='left')
        self.resume_button=ttk.Button(row,text='Resume draft…',command=self.resume);self.resume_button.pack(side='left',padx=6)
        self.note=ttk.Label(row,text='',style='Hint.TLabel');self.note.pack(side='left',fill='x',expand=True)
        self.refresh()

    def refresh(self):
        exists=self.path is not None and self.path.is_file()
        self.save_button.configure(state='normal' if self.path else 'disabled')
        self.resume_button.configure(state='normal' if exists else 'disabled')
        self.note.configure(text='Saved draft available' if exists else 'Drafts are separate from published mods.' if self.path else 'Save the project first to enable drafts.')

    def check(self):
        if self.path is None or scope(self.app)!=self.scope or self.editor.world is not self.app.world:
            raise ValueError('Project changed. Reopen the wizard in the original saved project.')

    def save(self):
        try:
            self.check();p=self.path
            previous=p.read_bytes() if p.exists() else None
            if previous is not None and previous!=self.stamp and not messagebox.askyesno('Replace saved draft?', f'Replace the previously saved draft for this {self.subject} wizard?',parent=self.editor):return False
            raw=canonical(dict(version=1,scope=self.scope,context=self.context(),data=self.capture())).encode('utf-8')
            p.parent.mkdir(parents=True,exist_ok=True);temp=None
            try:
                with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
                    temp=Path(f.name);f.write(raw);f.flush();os.fsync(f.fileno())
                os.replace(temp,p)
            finally:
                if temp is not None:temp.unlink(missing_ok=True)
            self.stamp=raw;self.refresh();self.editor.status.set('Draft saved locally. Reopen this wizard and choose Resume draft to continue.');return True
        except (OSError,ValueError,TypeError) as exc:self.editor.status.set('Could not save draft: '+str(exc));return False

    def resume(self):
        try:
            self.check();raw=self.path.read_bytes();doc=json.loads(raw)
            if doc.get('version')!=1 or doc.get('scope')!=self.scope:raise ValueError('Draft belongs to a different project or format.')
            if canonical(doc.get('context'))!=canonical(self.context()):raise ValueError('Available project content or game data has changed. Draft retained; restore the matching project state to resume it.')
            if not messagebox.askyesno('Resume saved draft?', 'Replace the current unsaved wizard fields with the saved draft?',parent=self.editor):return False
            self.restore(doc['data']);self.stamp=raw;self.editor.status.set(f'Draft restored. Review each step before creating the {self.subject}.');return True
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:self.editor.status.set('Could not resume draft: '+str(exc));return False

    def committed(self):
        # Only clear the checkpoint this window actually saved or resumed.
        if self.path is None or self.stamp is None:return
        try:
            if self.path.read_bytes()==self.stamp:self.path.unlink()
        except OSError:pass
