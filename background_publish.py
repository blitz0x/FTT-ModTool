"""Modal input guard, responsive Tk event loop, and cooperative publish checkpoints.
Workers never call Tk. Cancellation is allowed before the irreversible phase.
"""
import threading
import queue
from time import monotonic
from concurrent.futures import ThreadPoolExecutor
from tkinter import ttk
import tkinter as tk
from design_ui import BG, PANEL, FG, MUTED, ACC, BORDER, WARNING, FONT
from branding import PRODUCT_NAME
from window_policy import dark_titlebar

class PublishCancelled(Exception): pass

class PublishControl:
    def __init__(self):
        self.events=queue.Queue();self.lock=threading.Lock();self.cancelled=False;self.committing=False
    def cancel(self):
        with self.lock:
            if self.committing:return False
            self.cancelled=True;return True
    def stage(self,label,commit=False):
        with self.lock:
            if self.cancelled:raise PublishCancelled('Cancelled before installing or replacing output.')
            if commit:self.committing=True
            self.events.put((label,self.committing))

def center_progress(dialog, anchor):
    """Center on the main application, not the often-small launch dialog.

    Use its absolute desktop position so secondary monitors are respected.
    A hidden root (e.g. an isolated dialog) falls back to screen center.
    """
    dialog.update_idletasks()
    width, height = dialog.winfo_reqwidth(), dialog.winfo_reqheight()
    anchor.update_idletasks()
    if anchor.winfo_viewable() and anchor.winfo_width() > 1:
        x = anchor.winfo_rootx() + (anchor.winfo_width() - width)//2
        y = anchor.winfo_rooty() + (anchor.winfo_height() - height)//2
    else:
        x = (dialog.winfo_screenwidth() - width)//2
        y = (dialog.winfo_screenheight() - height)//2
    # Explicit '+' means an absolute coordinate, including negative monitor origins.
    dialog.geometry(f'{width}x{height}+{x}+{y}')


class PublishProgress:
    """Dedicated launch/publish UI. No guessed percentage or extra worker work."""
    def __init__(self, owner, label, cancel):
        self.started = monotonic()
        self.dialog = d = tk.Toplevel(owner)
        d.withdraw(); d.title(f'{PRODUCT_NAME} — Progress')
        d.transient(owner.winfo_toplevel()); d.resizable(False, False)
        d.configure(bg=BG)
        f = tk.Frame(d, bg=BG, padx=26, pady=22)
        f.pack(fill='both', expand=True)
        tk.Frame(f, bg=ACC, height=3).pack(fill='x', pady=(0,19))
        tk.Label(f, text=PRODUCT_NAME.upper()+'  /  OPERATION IN PROGRESS', bg=BG,
                 fg=ACC, font=(FONT,9,'bold'), anchor='w').pack(fill='x')
        tk.Label(f, text=label.rstrip('…'), bg=BG, fg=FG, font=(FONT,18,'bold'),
                 anchor='w', justify='left', wraplength=490).pack(fill='x', pady=(5,17))
        panel=tk.Frame(f,bg=PANEL,highlightbackground=BORDER,highlightthickness=1,padx=16,pady=13)
        panel.pack(fill='x')
        tk.Label(panel,text='CURRENT STAGE',bg=PANEL,fg=MUTED,font=(FONT,9,'bold'),anchor='w').pack(fill='x')
        self.status=tk.StringVar(d,value=label)
        tk.Label(panel,textvariable=self.status,bg=PANEL,fg=FG,font=(FONT,11),
                 width=1,height=3,wraplength=455,justify='left',anchor='nw').pack(fill='x',pady=(5,0))
        self.bar=tk.Canvas(panel,width=466,height=10,bg=BG,highlightthickness=0,bd=0)
        self.bar.pack(fill='x',pady=(6,12))
        self.segment=self.bar.create_rectangle(0,0,1,10,fill=ACC,outline='')
        meta=tk.Frame(panel,bg=PANEL);meta.pack(fill='x')
        self.activity=tk.Label(meta,text='Processing in background',bg=PANEL,fg=ACC,font=(FONT,9),anchor='w')
        self.activity.pack(side='left')
        self.elapsed=tk.Label(meta,text='Elapsed  00:00',bg=PANEL,fg=MUTED,font=(FONT,9),anchor='e')
        self.elapsed.pack(side='right')
        self.hint=tk.Label(f,text='You can cancel before a protected operation begins.',bg=BG,fg=MUTED,
                           font=(FONT,10),anchor='w',justify='left',wraplength=490,height=2)
        self.hint.pack(fill='x',pady=(9,5))
        self.button=ttk.Button(f,text='Cancel',command=cancel)
        self.button.pack(anchor='e')
        d.protocol('WM_DELETE_WINDOW',cancel)
        d.bind('<Escape>',lambda event:cancel())
        center_progress(d, owner._root())
        d.deiconify();dark_titlebar(d);d.lift()

    def stage(self, message, committing):
        self.status.set(message)
        if committing:
            self.button.state(['disabled'])
            self.activity.configure(text='Protected operation',fg=WARNING)
            self.hint.configure(text='Finishing safely. Cancellation is disabled during this operation.')
            self.bar.itemconfigure(self.segment,fill=WARNING)

    def cancelling(self):
        self.status.set('Cancellation requested — finishing the current staging operation…')
        self.button.state(['disabled'])
        self.activity.configure(text='Cancellation requested',fg=WARNING)
        self.hint.configure(text='Waiting for the worker to stop safely.')
        self.bar.itemconfigure(self.segment,fill=WARNING)

    def tick(self):
        elapsed=monotonic()-self.started
        seconds=int(elapsed)
        self.elapsed.configure(text=f'Elapsed  {seconds//60:02d}:{seconds%60:02d}')
        width=max(1,self.bar.winfo_width()); segment=max(1,width//4)
        x=int(elapsed*230)%(width+segment)-segment
        self.bar.coords(self.segment,x,0,x+segment,10)


def run_job(owner,app,label,fn):
    if getattr(app,'_publish_busy',False):raise RuntimeError('Another publishing operation is active.')
    control=PublishControl()
    def cancel():
        if control.cancel():view.cancelling()
    view=PublishProgress(owner,label,cancel);dialog=view.dialog;button=view.button
    top=owner.winfo_toplevel();old_close=top.protocol("WM_DELETE_WINDOW");top.protocol("WM_DELETE_WINDOW",cancel)
    previous=owner.grab_current();dialog.grab_set();button.focus_set();app._publish_busy=True
    executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='Publish');future=executor.submit(fn,control)
    job=None
    def poll():
        nonlocal job
        job=None
        while True:
            try:message,committing=control.events.get_nowait()
            except queue.Empty:break
            if not control.cancelled:view.stage(message,committing)
        if future.done():dialog.destroy()
        else:
            view.tick();job=dialog.after(50,poll)
    try:
        view.tick();job=dialog.after(20,poll);owner.wait_window(dialog);result=future.result()
        if control.cancelled and not control.committing:raise PublishCancelled("Cancelled before installing or replacing output.")
        return result
    finally:
        if job is not None:
            try:owner.after_cancel(job)
            except tk.TclError:pass
        app._publish_busy=False;executor.shutdown(wait=True)
        if top.winfo_exists():top.protocol("WM_DELETE_WINDOW",old_close)
        if previous is not None and previous.winfo_exists():previous.grab_set()


def run_project_check(owner, app, label, check):
    """Run a read-only check on a detached committed project, never live Tk data."""
    if getattr(app,"_publish_busy",False):raise RuntimeError("Another publishing operation is active.")
    from core import World
    from edit_history import clone_world
    from time import perf_counter
    from hitch_monitor import monitor
    start=perf_counter()
    from world_allocation import ensure
    ensure(app.world)
    frozen=World(**clone_world(app.world.__dict__))
    master=app.game_master
    monitor.record('Detach verification snapshot',perf_counter()-start)
    def job(control):
        control.stage(label)
        result=check(frozen,master)
        control.stage('Verification finished')
        return result
    return run_job(owner,app,label,job)
