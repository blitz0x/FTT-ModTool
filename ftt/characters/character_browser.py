from window_policy import EditorWindow
import tkinter as tk
from processing import processing
from tkinter import ttk
from ftt.characters.character_preview import named_npcs

class CharacterBrowser(EditorWindow):
    def __init__(self,studio,parent=None,open_character=None):
        super().__init__(parent if parent is not None else studio);self.studio=studio;self.open_character=open_character;self.title('Choose a character');self.geometry('710x560');self.minsize(480,350);self.configure(bg='#171b22');self.pending=None;self.rows=[];self.project_rows={}
        f=ttk.Frame(self,padding=12);f.pack(fill='both',expand=True)
        ttk.Label(f,text='Find a character',style='Section.TLabel').pack(anchor='w');ttk.Label(f,text='Search by name (e.g. Sunny Smiles), Editor ID or source plugin.').pack(anchor='w',pady=4)
        self.q=tk.StringVar(self);e=ttk.Entry(f,textvariable=self.q);e.pack(fill='x');e.focus_set();self.status=tk.StringVar(self);ttk.Label(f,textvariable=self.status,style='Hint.TLabel').pack(anchor='w',pady=4)
        footer=ttk.Frame(f);footer.pack(side='bottom',fill='x');ttk.Button(footer,text='Cancel',command=self.close).pack(side='right');self.open_btn=ttk.Button(footer,text='Open Character Studio',style='Accent.TButton',command=self.open);self.open_btn.pack(side='right',padx=6)
        body=ttk.Frame(f);body.pack(fill='both',expand=True,pady=5);self.table=ttk.Treeview(body,columns=('editor','source'),show='tree headings',selectmode='browse');self.table.heading('#0',text='Character name');self.table.column('#0',width=240);self.table.heading('editor',text='Editor ID');self.table.column('editor',width=190);self.table.heading('source',text='Source');self.table.column('source',width=150);sb=ttk.Scrollbar(body,command=self.table.yview);sb.pack(side='right',fill='y');self.table.configure(yscrollcommand=sb.set);self.table.pack(fill='both',expand=True)
        self.table.bind('<Double-Button-1>',lambda e:self.open() if self.table.identify_row(e.y) else None);self.table.bind('<Return>',self.open);e.bind('<Return>',self.open);self.q.trace_add('write',self.schedule);self.protocol('WM_DELETE_WINDOW',self.close);self.bind('<Destroy>',self.destroyed,add='+');self.refresh()
    def schedule(self,*_):
        if self.pending:self.after_cancel(self.pending)
        self.pending=self.after(150,self.refresh)
    def refresh(self):
        if self.pending:self.after_cancel(self.pending)
        self.pending=None;previous=self.table.selection();identity=None
        if previous:
            k=previous[0]
            if k in self.project_rows:identity=k
            elif k.isdigit() and int(k)<len(self.rows):identity=self.rows[int(k)].identity
        self.rows,total=named_npcs(self.studio.index,self.q.get());self.table.delete(*self.table.get_children())
        from ftt.projects.project_npc_characters import entries
        self.project_rows={}
        for k,d in entries(self.studio.app.world):
            if all(word in (d['name']+' '+d['edid']+' project npc').casefold() for word in self.q.get().casefold().split()):
                self.project_rows[k]=d;self.table.insert('','end',iid=k,text=d['name'],values=(d['edid'],'Project NPC'))
        total+=len(self.project_rows)
        for i,r in enumerate(self.rows):self.table.insert('','end',iid=str(i),text=r.name or r.edid,values=(r.edid,r.source))
        children=self.table.get_children()
        if children:
            selected=identity if isinstance(identity,str) and identity in self.project_rows else next((str(i) for i,r in enumerate(self.rows) if r.identity==identity),children[0]);self.table.selection_set(selected);self.table.focus(selected);self.table.see(selected)
        self.open_btn.state(['!disabled'] if children else ['disabled']);self.status.set(f'{total:,} characters'+(' • first 500 shown; search to narrow' if total>500 else ''))
    def open(self,*_):
        if self.pending:self.after_cancel(self.pending);self.refresh()
        sel=self.table.selection()
        if not sel:return
        studio=self.studio
        if sel[0] in self.project_rows:
            from ftt.projects.project_npc_characters import row_for
            try:
                with processing(self,'Opening project NPC…'):
                    row=row_for(studio.index,studio.app.world,sel[0]);win=self.open_character(studio,row,project_npc=sel[0]) if self.open_character else studio.app.workflows.open_character(studio,row,project_npc=sel[0])
                if win is not None:self.close()
                return win
            except Exception as exc:studio.err(exc);return
        row=self.rows[int(sel[0])]
        if studio.busy or studio.index.winners.get(row.identity)!=row:return
        from ftt.characters.character_workshop_ui import CharacterWorkshop
        try:
            with processing(self,'Opening Character Studio…'):win=self.open_character(studio,row) if self.open_character else CharacterWorkshop(studio,row)
        except Exception as exc:studio.err(exc);return
        if win is not None:self.close()
        return win
    def destroyed(self,event):
        if event.widget is self and self.pending:
            try:self.after_cancel(self.pending)
            except tk.TclError:pass
            self.pending=None
    def close(self):self.destroy()
