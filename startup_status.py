"""Main-thread startup monitor; workers communicate through queues/futures only."""
from branding import PRODUCT_NAME, CURRENT_GAME
from window_policy import EditorWindow
import tkinter as tk
from tkinter import ttk
from time import monotonic
from design_ui import BG, PANEL, FG, MUTED, ACC, SUCCESS, WARNING, FONT
from diagnostics import log, VERSION
from ui_icons import icon
from startup_bridge import StartupBridge

TASKS = (
    ('settings', 'Editor preferences'),
    ('graphics', 'Graphics engine'),
    ('interface', 'Editor workspaces'),
    ('world', 'Initial world preview'),
    ('session', 'Project recovery'),
    ('master', 'Game data and locations'),
    ('assets', 'Game asset catalog'),
    ('records', 'NPC and game record index'),
)
TERMINAL = {'Done', 'Skipped', 'Warning', 'Failed'}
TASK_ICONS = dict(settings='Settings', graphics='Place', interface='Home', world='World',
                  session='Folder', master='Folder', assets='Place', records='Search')
STATE_COLORS = {'Done': SUCCESS, 'Skipped': MUTED, 'Warning': WARNING,
                'Failed': '#ef9999', 'Loading': ACC, 'Pending': MUTED}
HERO = '#1b2632'
TRACK = '#2e3946'



class StartupStatus:
    def __init__(self, root, *, relay=False):
        self.root = root
        self.tasks = {key: ['Pending', '', None, None] for key, _ in TASKS}
        self.started = monotonic()
        self.finished = None
        self.future = None
        self.button_text = tk.StringVar(root, 'Starting…')
        self.window = None
        self.splash = True
        self.auto_window = False
        self.bridge = StartupBridge.from_environment() if relay else StartupBridge()
        if self.bridge.path is None:self.show()

    def show(self, automatic=False):
        self.auto_window = automatic
        if self.window is not None and self.window.winfo_exists():
            self.window.lift()
            return
        w = self.window = EditorWindow(self.root, bg=BG)
        w.title(f'{PRODUCT_NAME} | Loading status')
        w.protocol('WM_DELETE_WINDOW', lambda: None if self.splash else self.hide())
        frame = tk.Frame(w, bg=BG, padx=18, pady=14)
        frame.pack(fill='both', expand=True)
        self.hero = tk.Canvas(frame, width=594, height=92, bg=HERO, highlightthickness=0)
        self.hero.pack(fill='x')
        self.hero.bind('<Configure>', self.draw_hero)
        self.hero_mode = 'STARTING EDITOR' if self.splash else 'PROJECT WORKSPACE'
        progress = tk.Frame(frame, bg=BG)
        progress.pack(fill='x', pady=(12, 4))
        self.summary = tk.Label(progress, text='', bg=BG, fg=FG, font=(FONT, 12, 'bold'), anchor='w')
        self.summary.pack(side='left', fill='x', expand=True)
        self.count = tk.Label(progress, bg=BG, fg=ACC, font=(FONT, 11, 'bold'))
        self.count.pack(side='right')
        self.bar = tk.Canvas(frame, height=9, bg=BG, highlightthickness=0)
        self.bar.pack(fill='x', pady=(0, 3))
        self.bar.bind('<Configure>', lambda e: self.draw_progress())
        self.elapsed_label = tk.Label(frame, bg=BG, fg=MUTED, font=(FONT, 9), anchor='w')
        self.elapsed_label.pack(fill='x', pady=(0, 3))
        self.rows = {}
        for key, title in TASKS:
            if key in ('settings', 'master'):
                section = '01   EDITOR & PROJECT' if key == 'settings' else '02   GAME DATA & INDEXING'
                tk.Label(frame, text=section, bg=BG, fg=ACC, font=(FONT, 9, 'bold'), anchor='w').pack(fill='x', pady=(7, 3))
            row = tk.Frame(frame, bg=PANEL)
            row.pack(fill='x', pady=2)
            accent = tk.Frame(row, width=3, bg=TRACK)
            accent.pack(side='left', fill='y')
            tk.Label(row, image=icon(self.root,TASK_ICONS[key]), bg=PANEL, padx=9).pack(side='left', anchor='n', pady=8)
            content = tk.Frame(row, bg=PANEL, pady=4)
            content.pack(side='left', fill='both', expand=True, padx=(0,9))
            top = tk.Frame(content, bg=PANEL); top.pack(fill='x')
            tk.Label(top, text=title, bg=PANEL, fg=FG, font=(FONT, 10, 'bold')).pack(side='left')
            state = tk.Label(top, bg=PANEL, fg=MUTED, font=(FONT, 9, 'bold'))
            state.pack(side='right')
            detail = tk.Label(content, bg=PANEL, fg=MUTED, font=(FONT, 9), wraplength=515, justify='left', anchor='w')
            detail.pack(fill='x')
            content.bind('<Configure>', lambda e, d=detail: d.configure(wraplength=max(100,e.width-4)))
            self.rows[key] = (state, detail, accent)
        footer = tk.Frame(frame, bg=BG)
        footer.pack(fill='x', pady=(10,0))
        if not self.splash:
            ttk.Button(footer, text='Return to project', command=self.hide).pack(side='right', padx=(12,0))
        self.hint = tk.Label(footer, bg=BG, fg=MUTED, font=(FONT,9), wraplength=400 if not self.splash else 540, justify='left', anchor='w')
        self.hint.pack(side='left', fill='x', expand=True)
        w.minsize(570, 500)
        self.refresh()
        if self.window is None: return
        w.update_idletasks()
        w.minsize(570, min(w.winfo_reqheight(), max(500, w.winfo_screenheight()-80)))
        w.geometry(f'+{max(0,(w.winfo_screenwidth()-w.winfo_width())//2)}+{max(0,(w.winfo_screenheight()-w.winfo_height())//2)}')
        w.update_idletasks()

    def draw_hero(self, event=None):
        c = self.hero
        width = max(1, c.winfo_width())
        c.delete('all')
        # Technical drafting motif, kept to the right of the brand.
        right = width - 52
        for x in range(max(315,width-168), width, 16):
            c.create_line(x, 0, x, 90, fill='#243442')
        for y in range(8,92,16):
            c.create_line(max(315,width-168), y, width, y, fill='#243442')
        if width >= 480:
            x, y = right, 44
            points = [(x,y-30),(x+30,y-14),(x+30,y+16),(x,y+32),(x-30,y+16),(x-30,y-14)]
            c.create_polygon(*[v for p in points for v in p], fill=HERO, outline=ACC, width=2)
            for px,py in (points[3],points[1],points[5]):
                c.create_line(x,y,px,py,fill=ACC,width=2)
            c.create_oval(x-3,y-3,x+3,y+3,fill=ACC,outline='')
        c.create_rectangle(0,0,4,92,fill=ACC,outline='')
        c.create_text(17,13,text=self.hero_mode,anchor='nw',fill=ACC,font=(FONT,9,'bold'))
        c.create_text(16,32,text=PRODUCT_NAME,anchor='nw',fill=FG,font=(FONT,23,'bold'))
        c.create_text(18,68,text=f'{CURRENT_GAME.name} / {CURRENT_GAME.runtime}   ·   v{VERSION}',anchor='nw',fill=MUTED,font=(FONT,9))

    def draw_progress(self):
        c = self.bar
        c.delete('all')
        width = max(1,c.winfo_width())
        gap = 4
        size = (width - gap*(len(TASKS)-1))/len(TASKS)
        if size <= 0: return
        for i,(key,_) in enumerate(TASKS):
            x = i*(size+gap)
            state = self.tasks[key][0]
            color = STATE_COLORS[state] if state in TERMINAL else TRACK
            c.create_rectangle(x,0,x+size,9,fill=color,outline='',tags=('segment',key,state))
            if state == 'Loading':
                # Activity marker, not a percentage estimate of the current task.
                marker = min(size, max(8,size*.24))
                offset = (monotonic()-self.started)*1.2 % 2
                offset = offset if offset<=1 else 2-offset
                left = x+(size-marker)*offset
                c.create_rectangle(left,0,left+marker,9,fill=ACC,outline='',tags=('activity',key))

    def hide(self):
        self.auto_window = False
        if self.window is not None:
            self.window.destroy()
            self.window = None

    def editor_ready(self):
        self.hide()
        self.splash = False
        self.refresh()

    def set(self, key, state, detail=''):
        old, _, start, end = self.tasks[key]
        now = monotonic()
        if state == 'Pending':
            start = end = None
        elif state == 'Loading':
            if old != state: start = now
            end = None
        elif state in TERMINAL:
            end = now
        self.tasks[key] = [state, str(detail), start, end]
        self.bridge.report(self.tasks)
        log.info('Loading status: %s / %s / %s', key, state, detail)
        self.refresh()
        # Paint synchronous stages without dispatching user input or timer callbacks.
        if self.window is not None:
            self.window.update_idletasks()

    def track_records(self, future, count):
        self.future = future
        self.set('records', 'Loading', f'Indexing {count} plugin file(s) for Game Assets and character editing.')
        self.tick()

    def tick(self):
        if self.future is not None and self.future.done():
            future, self.future = self.future, None
            try:
                index = future.result()
                self.set('records', 'Done', f'{len(index.rows):,} records indexed.' if hasattr(index, 'rows') else 'Record index ready.')
            except Exception as exc:
                self.set('records', 'Failed', str(exc))
        if self.finished is None or self.window is not None:self.refresh()

    def refresh(self):
        complete = sum(t[0] in TERMINAL for t in self.tasks.values())
        active = [title for key, title in TASKS if self.tasks[key][0] == 'Loading']
        issues = sum(t[0] in ('Warning', 'Failed') for t in self.tasks.values())
        if complete == len(TASKS):
            if self.finished is None: self.finished = monotonic()
            text = 'Loading finished with issues' if issues else 'Loading complete'
        else:
            self.finished = None
            text = ('Loading: ' + active[0]) if active else 'Preparing next task…'
        short = {'master':'Game data','assets':'Assets','records':'NPC / record index'}
        active_key = next((key for key, _ in TASKS if self.tasks[key][0] == 'Loading'), None)
        caption = (f'Loading {short.get(active_key, "startup")} ({complete}/{len(TASKS)})' if self.finished is None else ('Loading issues' if issues else 'Loading complete'))
        if self.button_text.get() != caption+'  ·  Details': self.button_text.set(caption+'  ·  Details')
        if self.finished is not None and not issues and self.auto_window:
            self.hide()
        if self.window is None: return
        elapsed = (self.finished or monotonic()) - self.started
        self.summary.configure(text=text)
        self.count.configure(text=f'{complete} / {len(TASKS)} resolved')
        self.elapsed_label.configure(text=f'{elapsed:.1f}s elapsed   ·   {issues} issue(s)' if issues else f'{elapsed:.1f}s elapsed   ·   Task-based progress')
        self.draw_progress()
        for key, (label, detail, accent) in self.rows.items():
            state, message, start, end = self.tasks[key]
            color = STATE_COLORS[state]
            duration = f'  ·  {(end or monotonic())-start:.1f}s' if start is not None else ''
            label.configure(text=state+duration, fg=color)
            accent.configure(bg=color if state != 'Pending' else TRACK)
            detail.configure(text=message or {'Done':'Ready', 'Pending':'Waiting', 'Loading':'Working…'}.get(state,state))
        if self.splash:
            hint = 'Opening the editor. Game data and NPC indexing continue in the background.'
        elif self.finished is None:
            hint = 'Editor ready. Continue working while game data loads; some tools become available after indexing.'
        elif issues:
            hint = 'Startup finished with issues. Review the highlighted tasks above before using affected tools.'
        else:
            hint = 'Startup tasks resolved. Deferred previews and assets load when requested.'
        self.hint.configure(text=hint)
