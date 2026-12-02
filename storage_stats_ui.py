"""Home storage card. Only immutable file paths and results cross threads."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import time
import tkinter as tk
from tkinter import ttk, font as tkfont
from design_ui import BG, PANEL, FG, MUTED, ACC, FONT
from storage_stats import COLORS, collect, format_bytes


CATEGORY_HELP={
    'Asset variants':'Independent custom model resources and variant textures.',
    'PBR materials':'Baked material maps used by the mod.',
    'Material paint layers':'Editable masks and brush data, not published to the mod.',
    'Character assets':'Individual NPC appearance resources.',
    'Texture editing':'Other embedded texture edits.',
    'Global bodies / outfits':'Shared body and outfit resources.',
    'Global textures':'Project-wide texture replacements.',
    'Shared assets':'Identical resources referenced by multiple categories, counted once.',
    'Data / database overhead':'Project records, metadata and database overhead.',
    'Reusable space':'Unused database pages available for future saves.',
    'Legacy project':'Legacy project file without a detailed breakdown.',
}

class StorageStats(ttk.LabelFrame):
    def __init__(self, parent, app):
        super().__init__(parent, text='Project statistics', padding=(8,5))
        self.app = app
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='ftt-storage-stats')
        self.future = None; self.request = None; self.context = None
        self.saved = None; self.published = None; self.due = 0; self.compact = False
        self.closed = False; self.problem = False; self.refresh_job = None
        self.expanded = None; self.row_count=0; self.hover_row=None
        self.row_font=tkfont.Font(root=self,family=FONT,size=9)
        self.small_font=tkfont.Font(root=self,family=FONT,size=8)
        self.total_font=tkfont.Font(root=self,family=FONT,size=11,weight='bold')
        self.row_height=max(17,self.row_font.metrics('linespace')+4)
        self.header=tk.Canvas(self,background=BG,highlightthickness=0,width=1,height=self.total_font.metrics('linespace')+15,takefocus=0)
        self.header.pack(fill='x')
        options=ttk.Frame(self);options.pack(fill='x')
        ttk.Label(options,text='Storage breakdown',style='Hint.TLabel').pack(side='left')
        self.expand_button=ttk.Button(options,text='Compact list',command=self.toggle_expanded);self.expand_button.pack(side='right')
        rows=ttk.Frame(self);rows.pack(fill='x',pady=(2,0))
        self.canvas = tk.Canvas(rows, background=BG, highlightthickness=0, height=1, width=1, takefocus=0,yscrollincrement=self.row_height)
        self.scroll=ttk.Scrollbar(rows,orient='vertical',command=self.canvas.yview)
        # Reserve the scrollbar gutter to avoid width/height feedback during layout.
        self.scroll.pack(side='right',fill='y');self.canvas.pack(side='left',fill='x',expand=True);self.canvas.configure(yscrollcommand=self.scroll.set)
        for seq in ('<MouseWheel>','<Button-4>','<Button-5>'):self.canvas.bind(seq,self.wheel)
        self.footer=tk.Canvas(self,background=BG,highlightthickness=0,width=1,height=self.small_font.metrics('linespace')*2+6,takefocus=0)
        self.footer.pack(fill='x')
        controls=ttk.Frame(self);controls.pack(fill='x',pady=(4,0))
        def action():
            from ftt.projects.project_optimize_ui import optimize
            optimize(app)
        self.optimize_button=ttk.Button(controls,text='Optimize…',command=action);self.optimize_button.pack(side='left')
        if hasattr(app,'tooltips'):
            app.tooltips.attach(self.canvas,'Storage reflects the last saved project. Shared assets are identical binary resources used by multiple categories and counted once. Reusable space is available for future saves; File → Compact project storage can reclaim it. Published NVForever size counts the last measured manifest-owned files, not the project or a new export estimate. When there is no named project, the current saved recovery session is measured instead and labeled explicitly. Separate backups are not included.','Project storage')
        for canvas in (self.header,self.canvas,self.footer):canvas.bind('<Configure>',lambda e:self.render(),add='+')
        self.canvas.bind('<Motion>',self.row_hover,add='+')
        self.canvas.bind('<Leave>',lambda e:setattr(self,'hover_row',None),add='+')
        self.bind('<Destroy>', self.destroyed, add='+')
        self.bind('<Map>', self.mapped, add='+')
        self.bind('<Unmap>', self.unmapped, add='+')
        self.render()

    def mapped(self, event):
        if event.widget is self and not self.closed and self.refresh_job is None:
            self.refresh_job = self.after_idle(self.tick)

    def unmapped(self, event):
        if event.widget is self and self.refresh_job is not None:
            self.after_cancel(self.refresh_job); self.refresh_job = None

    def tick(self):
        self.refresh_job = None
        if self.closed or not self.winfo_ismapped():return
        try:
            self.refresh()
        finally:
            if not self.closed and self.winfo_ismapped():self.refresh_job = self.after(500, self.tick)

    def destroyed(self, event):
        if event.widget is self and not self.closed:
            self.closed = True
            if self.refresh_job is not None:self.after_cancel(self.refresh_job);self.refresh_job = None
            if self.future is not None:self.future.cancel()
            self.worker.shutdown(wait=False, cancel_futures=True)

    def set_compact(self, compact):
        self.compact = compact
        self.configure(padding=(6,2) if compact else (8,5))
        self.render()

    def toggle_expanded(self):
        self.expanded=not self.all_rows();self.render()

    def all_rows(self):
        return not self.compact if self.expanded is None else self.expanded

    def wheel(self,event):
        first,last=self.canvas.yview();direction=-1 if getattr(event,'num',None)==4 or getattr(event,'delta',0)>0 else 1
        if (direction<0 and first>0) or (direction>0 and last<1):
            self.canvas.yview_scroll(direction*3,'units');return 'break'
        # Allow the enclosing Home column to scroll at either boundary.
        return None

    def row_hover(self,event):
        i=int(self.canvas.canvasy(event.y)//self.row_height)
        if i==self.hover_row:return
        self.hover_row=i
        if hasattr(self.app,'tooltips') and 0<=i<len(self.entries):
            name,n=self.entries[i];self.canvas.tooltip_title=name;self.canvas.tooltip_text=CATEGORY_HELP.get(name,name)+' • '+format_bytes(n);self.app.tooltips.schedule(self.canvas)

    def refresh(self):
        if self.closed or not self.winfo_ismapped():return
        a = self.app
        # Root exterior identity without constructing any World or copying data.
        w = a.world
        edid = w.edid if w.world_slot == 0 else w.other_worlds.get('0',{}).get('edid','')
        path = Path(a.project) if a.project else None
        kind = 'project'; file_stamp = a.project_stamp
        # A recovered unnamed session is a saved project too. Only use the
        # committed snapshot belonging to this active project, never a stale
        # recovery copy from a previous project.
        if path is None:
            session = getattr(a,'_saved_session_state',None) or {}
            sw = session.get('world',{})
            root = sw if sw.get('world_slot',0)==0 else sw.get('other_worlds',{}).get('0',{})
            if not session.get('project') and root.get('edid') == edid and getattr(a,'_recovery_stamp',None):
                path = Path(a.session_path); kind = 'session'; file_stamp = a._recovery_stamp
        ctx = (path, edid, kind)
        if ctx != self.context:
            self.context = ctx; self.saved = None; self.published = None; self.due = 0; self.problem = False
            self.render()
        if self.future is not None:
            if not self.future.done():return
            try:
                result = self.future.result()
                if self.request == ctx:
                    self.saved,self.published = result; self.problem = False; self.render()
            except Exception:
                if self.request == ctx:self.problem = True; self.render()
            self.future = None
        if getattr(a,'_narrative_save_future',None) is not None or getattr(a,'_publish_busy',False):return
        # Check after a committed save (stamp is already known), and infrequently
        # for external modifications or native installs. No project traversals.
        key = (str(path),tuple(file_stamp or ()),kind) if path else None
        changed = key != getattr(self,'last_key',None)
        now = time.monotonic()
        if not changed and now < self.due:return
        self.last_key = key; self.due = now+15
        self.request = ctx
        self.future = self.worker.submit(collect,path,self.saved,a.preferences_path,edid,self.published,kind)

    def render(self):
        c=self.canvas;h=self.header;f=self.footer
        for canvas in (c,h,f):canvas.delete('all')
        saved=self.saved[1] if self.saved else None
        mod=self.published[1] if self.published else None
        pad=2
        def text(canvas,x,y,value,color=FG,anchor='nw',font=None):
            return canvas.create_text(x,y,text=value,fill=color,anchor=anchor,font=font or self.row_font)
        right=max(pad,h.winfo_width()-2);y=self.total_font.metrics('linespace')+2
        text(h,pad,0,('Recovery session' if self.context and self.context[2]=='session' else 'Saved project') + (' (last measured)' if self.problem and saved else ''),MUTED)
        text(h,right,0,format_bytes(saved.disk) if saved else '—',ACC,'ne',self.total_font)
        self.entries=[]
        if saved:
            h.create_rectangle(pad,y,right,y+8,fill=PANEL,outline='')
            offset=pad
            for name,n in saved.categories:
                end=offset+(right-pad)*n/max(1,saved.disk)
                if n:h.create_rectangle(offset,y,end,y+8,fill=COLORS[name],outline='')
                offset=end
            values=dict(saved.categories)
            self.entries=list(saved.categories) if saved.legacy else [(k,values.get(k,0)) for k in COLORS if k!='Legacy project']
            right=max(pad,c.winfo_width()-2)
            amounts=[f'{format_bytes(n)}  ·  {n/max(1,saved.disk):.1%}' for _,n in self.entries]
            left=pad+16+max(self.row_font.measure(k) for k,_ in self.entries)
            end=right-max(self.row_font.measure(v) for v in amounts)-8
            for i,((name,n),amount) in enumerate(zip(self.entries,amounts)):
                yy=i*self.row_height
                c.create_rectangle(pad,yy+4,pad+8,yy+12,fill=COLORS[name],outline='')
                text(c,pad+13,yy,name,MUTED);text(c,right,yy,amount,FG,'ne')
                if end>left:
                    c.create_rectangle(left,yy+5,end,yy+11,fill=PANEL,outline='')
                    if n:c.create_rectangle(left,yy+5,left+(end-left)*n/max(1,saved.disk),yy+11,fill=COLORS[name],outline='')
        else:
            text(c,pad,0,'Waiting for saved project or recovery.' if not self.context or not self.context[0] else 'Storage unavailable; retrying shortly.' if self.problem else 'No saved project file found.' if self.saved else 'Measuring saved storage…',MUTED)
        count=max(1,len(self.entries));height=count*self.row_height;visible=count if self.all_rows() else min(5,count)
        wanted=visible*self.row_height
        if int(c.cget('height'))!=wanted:c.configure(height=wanted)
        c.configure(scrollregion=(0,0,max(1,c.winfo_width()),height))
        if self.all_rows():c.yview_moveto(0)
        self.expand_button.configure(text='Compact list' if self.all_rows() else 'Show all rows',state='normal' if count>5 else 'disabled')
        line=self.small_font.metrics('linespace')+2
        if saved:text(f,pad,0,'Legacy JSON • convert to .ftt for breakdown' if saved.legacy else 'Dedup saved '+format_bytes(saved.deduplicated),MUTED,font=self.small_font)
        text(f,pad,line,'Published NVForever'+(' (characters only)' if mod and mod[1]=='characters' else ' (last measured)' if mod else ''),MUTED,font=self.small_font)
        text(f,max(pad,f.winfo_width()-2),line,format_bytes(mod[0]) if mod else 'Not measured',FG,'ne',self.small_font)


def compress_copy(app):
    from dark_dialogs import filedialog,messagebox
    from background_publish import run_job,PublishCancelled
    from project_store import compressed_copy,is_container
    from session import stamp
    if not app.publish_ready():return
    if not app.project or not is_container(app.project):
        messagebox.showinfo('Compress project copy','Save the project as .ftt first.',parent=app);return
    if not app.close_direct_character():return
    app.finish_edit();app._finish_narrative_autosave(wait=True)
    if app.dirty:
        messagebox.showinfo('Compress project copy','Save current changes first so the copy includes them.',parent=app);return
    source=Path(app.project);expected=app.project_stamp
    if stamp(source)!=expected:app.error('Project changed on disk. Reopen first.');return
    name=filedialog.asksaveasfilename(parent=app,title='Save a new compressed project copy',initialdir=str(source.parent),initialfile=source.stem+'-compressed.ftt',defaultextension='.ftt',filetypes=[('FTT project','*.ftt')])
    if not name:return
    try:
        before,after=run_job(app,app,'Compressing project copy…',lambda control:compressed_copy(source,name,expected=expected,control=control))
        messagebox.showinfo('Verified project copy',f'Before: {format_bytes(before)}\nAfter: {format_bytes(after)}\nDifference: {format_bytes(abs(before-after))} '+('saved' if before>=after else 'larger')+f'\n\n{name}\n\nOriginal project is unchanged. Open the new copy in FTT 0.8.106 or later to continue editing. Installed mod size is unchanged.',parent=app)
    except PublishCancelled:return
    except Exception as exc:app.error(exc)


def share_project(app):
    from debug_dump import capture
    return capture(app,app,mode='full')
