"""Read-only setup checks and a keyboard-accessible Project Home guide."""
from dataclasses import dataclass
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk
from design_ui import BG, PANEL, FG, MUTED, ACC, SUCCESS, WARNING, FONT
from ui_icons import icon


@dataclass(frozen=True)
class Step:
    state: str
    detail: str


def game_step(app):
    if app.master_loading:
        return Step('Loading', 'Reading game files…')
    master = app.game_master
    if master is not None:
        try:
            if Path(master.path).is_file():
                from dlc import OFFICIAL
                loaded=getattr(master,'loaded_masters',None)
                if loaded is not None:
                    missing=[n for n in OFFICIAL if n.casefold() not in {str(x).casefold() for x in loaded}]
                    if missing:return Step('Review','Base game connected. Unavailable DLC: '+', '.join(missing)+'. Assets and locations from these add-ons are unavailable.')
                return Step('Ready', 'Game data loaded. Original game files are read-only.')
        except (OSError, ValueError):
            pass
    status=getattr(app,'master_status',None)
    if status is not None and ('missing' in status.get().lower() or 'failed' in status.get().lower()):
        return Step('Needed','Game folder missing or unreadable. Choose the correct game installation again.')
    return Step('Needed', 'Choose your Fallout: New Vegas or NVForever game installation to unlock game assets.')


def manager_step(prefs, platform=None):
    if (platform or sys.platform).startswith('linux'):
        return Step('Optional', 'Native NVForever playtest is available without MO2.')
    saved = prefs.get('mo2', {})
    if not isinstance(saved, dict) or not saved.get('executable'):
        return Step('Optional', 'Native NVForever playtest does not require MO2.')
    from mo2 import Connection
    from mo2_instance import discover, configured_executables, validate_executable
    try:
        c, ini = discover(Connection(**{k: str(saved.get(k, '')) for k in ('executable','mods','profile','instance','title')}))
        try:
            validate_executable(configured_executables(ini), c.title)
        except ValueError:
            return Step('Review', 'Profile found; select a game launcher in MO2 setup.')
        return Step('Ready', 'MO2 profile and game launcher selected.')
    except Exception:
        return Step('Review', 'MO2 configuration is missing or changed. Recheck setup.')


def project_step(app):
    try:
        if app.project and Path(app.project).is_file():
            return Step('Ready', 'Your named project contains all edits. Save to commit; session recovery protects work in progress.')
    except (OSError, ValueError):
        pass
    if app.project:return Step('Needed','Named project file is missing. Save to restore it or open a different project.')
    return Step('Needed', 'Save a named project to keep all your changes together.')


class SetupChecklist(ttk.LabelFrame):
    def __init__(self, parent, app):
        super().__init__(parent, text='Getting started', padding=(9,6))
        self.app = app
        self.rows = {}
        self.row_frames = []
        self.title_labels = {}
        self.signature = None
        self.summary = ttk.Label(self, style='Hint.TLabel', anchor='w')
        self.summary.pack(fill='x', pady=(0,4))
        specs = (
            ('game','1. Connect game','Folder','Find game…',app.load_master,
             'Select the Fallout New Vegas Data folder. ModTool reads the original game assets and records without modifying them.'),
            ('project','2. Save your project','Save','Save project…',app.save,
             'Save the entire project as a .ftt file. All workflows share this file; it is not the game mod itself.'),
        )
        style = ttk.Style(app)
        style.configure('Setup.TFrame', background=PANEL)
        style.configure('SetupTitle.TLabel', background=PANEL, foreground=FG, font=(FONT,10,'bold'))
        style.configure('SetupDetail.TLabel', background=PANEL, foreground=MUTED, font=(FONT,9))
        style.configure('SetupAction.TButton', padding=(7,3))
        for key, title, glyph, action, fn, tip in specs:
            row = ttk.Frame(self, style='Setup.TFrame', padding=(7,5))
            row.pack(fill='x', pady=4)
            self.row_frames.append(row)
            row.columnconfigure(0, weight=1)
            label = ttk.Label(row, text=title, image=icon(app,glyph), compound='left', style='SetupTitle.TLabel')
            label.grid(row=0,column=0,sticky='w')
            self.title_labels[key]=label
            status = tk.Label(row, bg=PANEL, font=(FONT,9,'bold'), anchor='e')
            status.grid(row=0,column=1,sticky='e',padx=(4,0))
            detail = ttk.Label(row,style='SetupDetail.TLabel',justify='left',wraplength=240)
            detail.grid(row=1,column=0,sticky='ew',pady=(2,0),padx=(0,5))
            button = ttk.Button(row,text=action,command=lambda fn=fn:self.run(fn),style='SetupAction.TButton',takefocus=True)
            button.grid(row=1,column=1,sticky='e',pady=(2,0))
            row.bind('<Configure>', lambda e,d=detail,b=button: d.configure(wraplength=max(100,e.width-b.winfo_reqwidth()-24)),add='+')
            if hasattr(app,'tooltips'):app.tooltips.attach(button,tip,title)
            self.rows[key]=(status,detail,button)
        ttk.Label(self,text='Start with any editor above. Save all work in one project; use Playtest project to launch in NVForever.',style='Hint.TLabel',justify='left',wraplength=280).pack(fill='x',pady=(4,0))
        footer=self.footer=self.winfo_children()[-1]
        self.bind('<Configure>',lambda e:footer.configure(wraplength=max(120,e.width-22)),add='+')
        self.refresh(force=True)

    def set_compact(self, compact):
        self.configure(padding=(7,3) if compact else (9,8))
        for key,row in zip(self.rows,self.row_frames):
            status,detail,button=self.rows[key]
            label=self.title_labels[key]
            if compact:
                # Preserve every action and status at small window sizes. The
                # full explanatory text returns on resize.
                detail.grid_remove()
                row.configure(padding=(5,1))
                row.pack_configure(pady=1)
                row.columnconfigure(1,weight=0)
                label.grid_configure(row=0,column=0)
                status.grid_configure(row=0,column=1,padx=(3,5))
                button.grid_configure(row=0,column=2,pady=0)
            else:
                row.configure(padding=(7,6))
                row.pack_configure(pady=4)
                status.grid_configure(row=0,column=1,padx=(4,0))
                detail.grid()
                button.grid_configure(row=1,column=1,pady=(2,0))
        if compact:
            self.summary.pack_forget();self.footer.pack_forget()
        else:
            self.summary.pack(fill='x',pady=(0,4),before=self.row_frames[0])
            self.footer.pack(fill='x',pady=(8,0))

    def run(self, fn):
        fn()
        if self.winfo_exists():self.refresh(force=True)

    def refresh(self, force=False):
        states=(game_step(self.app),project_step(self.app))
        if states==self.signature:return
        self.signature=states
        connected=states[0].state in ('Ready','Review')
        complete=connected and states[1].state=='Ready'
        self.configure(text='Project setup' if complete else 'Getting started')
        self.summary.configure(text='Game connected • project saved' if complete else f'{int(connected)+int(states[1].state=="Ready")}/2 essential steps ready')
        for (status,detail,button),step in zip(self.rows.values(),states):
            status.configure(text={'Ready':'✓ Ready','Needed':'Needed','Loading':'Loading','Review':'Review','Optional':'Optional'}[step.state],fg={'Ready':SUCCESS,'Needed':WARNING,'Loading':ACC,'Review':WARNING,'Optional':MUTED}[step.state])
            detail.configure(text=step.detail)
            if hasattr(button,'tooltip_text'):button.tooltip_text=step.detail
        self.rows['game'][2].configure(text='Change game…' if connected else 'Find game…')
        self.rows['game'][2].state(['disabled'] if states[0].state=='Loading' else ['!disabled'])


class ScrollColumn(ttk.Frame):
    """Only the right column scrolls; Tab brings a focused action into view."""
    def __init__(self, parent):
        super().__init__(parent)
        self.columnconfigure(0,weight=1);self.rowconfigure(0,weight=1)
        self.canvas=tk.Canvas(self,bg=BG,highlightthickness=0,height=1,width=400,takefocus=0)
        self.canvas.grid(row=0,column=0,sticky='nsew')
        self.scroll=ttk.Scrollbar(self,orient='vertical',command=self.canvas.yview)
        self.scroll.grid(row=0,column=1,sticky='ns');self.canvas.configure(yscrollcommand=self.scroll.set)
        self.content=ttk.Frame(self.canvas)
        self.window=self.canvas.create_window(0,0,anchor='nw',window=self.content)
        self.content.bind('<Configure>',self.resize,add='+');self.canvas.bind('<Configure>',self.resize,add='+')
    def resize(self,event=None):
        width=self.canvas.winfo_width()
        if width>1:self.canvas.itemconfigure(self.window,width=width)
        height=max(self.content.winfo_reqheight(),self.canvas.winfo_height())
        self.canvas.configure(scrollregion=(0,0,width,height))
    def connect(self):
        def attach(w):
            w.bind('<MouseWheel>',self.wheel,add='+');w.bind('<Button-4>',self.wheel,add='+');w.bind('<Button-5>',self.wheel,add='+')
            w.bind('<FocusIn>',self.focus_reveal,add='+')
            for child in w.winfo_children():attach(child)
        attach(self.canvas)
    def wheel(self,event):
        delta=getattr(event,'delta',0)
        direction=-1 if getattr(event,'num',None)==4 or delta>0 else 1
        self.canvas.yview_scroll(direction*3,'units')
        return 'break'
    def focus_reveal(self,event):
        w=event.widget
        # Tk sends virtual FocusIn events to ancestors of the focused control.
        # Revealing the entire content frame scrolls to its bottom before
        # the button release can invoke the clicked action.
        if w in (self.canvas,self.content) or not w.winfo_ismapped():return
        if self.focus_get() is not w:return
        if not isinstance(w,(ttk.Button,ttk.Checkbutton,ttk.Radiobutton,ttk.Entry,ttk.Combobox,ttk.Treeview,tk.Button,tk.Entry,tk.Listbox)):return
        y=w.winfo_rooty()-self.content.winfo_rooty();h=self.canvas.winfo_height();top=self.canvas.canvasy(0)
        # A partly visible control can be clicked; never move it out from
        # underneath the pointer during the press/release sequence.
        if y+w.winfo_height()<=top or y>=top+h:self.reveal(event)
    def reveal(self,event):
        # Explicit scroll requests (e.g. the Globals panel) still reveal the
        # full target, even if it is not the focused control.
        w=event.widget
        if w in (self.canvas,self.content) or not w.winfo_ismapped():return
        y=w.winfo_rooty()-self.content.winfo_rooty();h=self.canvas.winfo_height();top=self.canvas.canvasy(0)
        total=max(self.content.winfo_reqheight(),h,1)
        if y<top:self.canvas.yview_moveto(y/total)
        elif y+w.winfo_height()>top+h:self.canvas.yview_moveto((y+w.winfo_height()-h)/total)
