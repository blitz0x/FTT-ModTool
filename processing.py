"""Shared, nonmodal activity indicator. All Tk operations stay on the UI thread.

Synchronous work paints a static status before it starts; an event-loop-blocking
operation cannot honestly animate. Future-based work animates while Tk is free.
"""
from contextlib import contextmanager
from functools import wraps
from time import monotonic
import tkinter as tk
from design_ui import PANEL, FG, ACC, MUTED, BORDER, FONT


class ProcessingMonitor:
    def __init__(self, root):
        self.root = root
        self.tasks = {}
        self.badges = {}
        self.job = None
        self.next_id = 0
        self.closed = False

    def begin(self, owner, label, future=None):
        if self.closed: return None
        # A nested root operation (e.g. autosave) belongs to the initiating dialog.
        sync = [task for task in self.tasks.values() if task[2] is None]
        if future is None and owner is self.root:
            if sync:
                owner = sync[-1][0]
            elif label in ('Autosaving project…','Saving recovery session…'):
                # Periodic recovery can run while an editor dialog has focus.
                try:
                    focused = self.root.focus_get()
                    if focused is not None: owner = focused.winfo_toplevel()
                except tk.TclError: pass
        self.next_id += 1
        token = self.next_id
        self.tasks[token] = (owner, label, future, monotonic())
        if future is None:
            self.refresh(owner)
            # Never dispatch arbitrary user events or nested timer callbacks.
            try: owner.update_idletasks()
            except tk.TclError: pass
        else:
            self.schedule()
        return token

    def end(self, token):
        task = self.tasks.pop(token, None)
        if task:
            self.refresh(task[0])
        if not self.tasks and self.job is not None:
            try: self.root.after_cancel(self.job)
            except tk.TclError: pass
            self.job = None

    def schedule(self):
        if not self.closed and self.job is None:
            try: self.job = self.root.after(80, self.tick)
            except tk.TclError: self.closed = True

    def tick(self):
        self.job = None
        if self.closed: return
        for token, (owner, label, future, started) in list(self.tasks.items()):
            try: alive = owner.winfo_exists()
            except tk.TclError: alive = False
            if not alive or (future is not None and future.done()):
                self.end(token)
        for owner in {t[0] for t in self.tasks.values()}:
            self.refresh(owner)
        if any(t[2] is not None for t in self.tasks.values()): self.schedule()

    def refresh(self, owner):
        active = [t for t in self.tasks.values() if t[0] is owner]
        # Short background jobs do not flash an overlay.
        visible = [t for t in active if t[2] is None or monotonic()-t[3] >= .15]
        badge = self.badges.get(owner)
        try:
            if not owner.winfo_exists():
                self.badges.pop(owner, None); return
            if not visible:
                if badge:
                    badge[0].destroy(); self.badges.pop(owner, None)
                return
            if not badge:
                frame = tk.Frame(owner, bg=PANEL, highlightbackground=BORDER,
                                 highlightthickness=1, padx=14, pady=8)
                label = tk.Label(frame, bg=PANEL, fg=FG, font=(FONT,10,'bold'), anchor='w')
                label.pack(fill='x')
                detail = tk.Label(frame, bg=PANEL, fg=MUTED, font=(FONT,9), anchor='w')
                detail.pack(fill='x')
                bar = tk.Canvas(frame, bg=BORDER, height=4, width=250, highlightthickness=0)
                bar.pack(fill='x', pady=(5,0)); badge = (frame,label,detail,bar)
                self.badges[owner] = badge
                frame.place(relx=.5, y=10, anchor='n'); frame.lift()
            frame, label, detail, bar = badge
            # Prefer the current blocking stage over concurrent background work.
            current = next((t for t in reversed(visible) if t[2] is None), visible[-1])
            running = current[2] is not None
            extra = f'  •  +{len(active)-1} more' if len(active)>1 else ''
            label.configure(text=current[1]+extra)
            detail.configure(text=(f'Processing in background  •  {monotonic()-current[3]:.1f}s' if running else 'Processing — interface may pause briefly'))
            bar.delete('all'); width=max(250,bar.winfo_width())
            if running:
                x=int((monotonic()-current[3])*210)%(width+60)-60
                bar.create_rectangle(x,0,x+60,5,fill=ACC,outline='')
            else:
                bar.create_rectangle(0,0,width,5,fill=ACC,outline='')
            frame.lift()
        except tk.TclError:
            self.badges.pop(owner, None)

    def close(self):
        self.closed = True
        if self.job is not None:
            try: self.root.after_cancel(self.job)
            except tk.TclError: pass
            self.job = None
        self.tasks.clear()
        for owner in list(self.badges): self.refresh(owner)


def monitor_for(owner):
    if not isinstance(owner, tk.Misc): return None, None
    try:
        owner = owner.winfo_toplevel(); root = owner._root()
        if not owner.winfo_exists(): return None, None
        manager = getattr(root, 'processing_monitor', None)
        if manager is None:
            manager = root.processing_monitor = ProcessingMonitor(root)
        return manager, owner
    except tk.TclError: return None, None


@contextmanager
def processing(owner, label):
    manager, owner = monitor_for(owner)
    token = manager.begin(owner, label) if manager else None
    try: yield
    finally:
        if manager: manager.end(token)


def busy(label):
    def decorate(fn):
        @wraps(fn)
        def wrapped(self, *args, **kwargs):
            with processing(self, label): return fn(self, *args, **kwargs)
        return wrapped
    return decorate


def track_future(owner, label, future):
    """Return the original Future; monitor it without callbacks from worker threads."""
    manager, owner = monitor_for(owner)
    if manager and not future.done(): manager.begin(owner, label, future)
    return future
