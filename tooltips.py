"""One delayed, non-focus-stealing tooltip per application."""
import tkinter as tk

TIPS={
 'Game Assets':'Browse, duplicate and retexture game objects; export independent changes',
 'Skybox Studio':'Open standalone day/night sky designer and weather mod exporter',
 'Navigation meshes':'Open walkable terrain editor and experimental navigation export',
 'Interiors':'Open indoor cells within World Builder', 'New interior':'Create a new indoor cell', 'New location…':'Add an interior or exterior to the current project', 'Delete interior':'Delete this interior and all of its references',
 'Settings':'Choose Classic or GECK controls and interior/exterior WASD camera speeds', '?':'Show keyboard and mouse controls for the active preset',
 'New':'New project', 'Open':'Open saved project', 'Save':'Save project (Ctrl+S in viewport)',
 'Export mod ZIP':'Export an installable mod ZIP', 'Undo':'Undo last edit (Ctrl+Z)', 'Redo':'Redo last edit (Ctrl+Y or Ctrl+Shift+Z)',
 'Select':'Select objects; Ctrl+click adds/removes selection. GECK: drag selected objects to move; hold S to scale.',
 'Move':'Move selected objects using the axis handles or terrain drag', 'Rotate':'Rotate selected objects using the selected axis', 'Scale':'Scale selected objects uniformly',
 'Place':'Place the selected library asset', 'Raise':'Raise terrain with the brush', 'Lower':'Lower terrain with the brush', 'Flatten':'Flatten terrain to the starting elevation', 'Smooth':'Smooth terrain elevations', 'Scatter':'Scatter assets from the palette', 'Paint':'Paint the selected terrain material', 'Erase':'Erase painted terrain material', 'Road':'Create or edit road waypoints',
 'Fit world':'Frame the entire world', 'Delete selected':'Delete selected objects (Delete)', 'Duplicate (Ctrl+D)':'Duplicate selected objects (Ctrl+D)', 'Visual asset gallery':'Browse rendered asset thumbnails',
 'Place prefab':'Stamp the selected prefab', 'Save selection as prefab':'Save selected objects as a reusable prefab', 'Delete':'Delete selected entry', 'Import':'Import a prefab file', 'Export':'Export a prefab file',
 'Focus object':'Center camera on selection (C in GECK mode)', 'Focus object (C)':'Center camera on selection (C in the viewport)', 'Snap to ground':'Set object origins to terrain height (F in GECK mode)', 'Grid':'Toggle grid snapping (Q in GECK mode)', 'Angle':'Toggle rotation snapping (Ctrl+Q in GECK mode)', 'Wireframe':'Toggle wireframe (W in GECK mode)',
}

TIPS.update({
 'Save project':'Save the complete project, including content from every editor.',
 'Save & Playtest project':'Save and publish the entire project through NVForever for in-game testing.',
 'Save to project':'Commit these edits to the shared project without publishing a mod.',
 'MO2 compatibility':'Optional Mod Organizer 2 deployment and profile tools.',
 'Project Explorer':'Browse all new and modified content in the current project.',
 'Project ZIP':'Package the full project as an installable mod archive.',
 'Export NPC-only mod':'Export only this character as a separate mod; the project remains unchanged.',
 'Export character-only ZIP':'Optional partial export of saved appearance changes; does not publish locations or quests.',
 'Custom texture only (suppress native tint)':'Suppress native FaceGen tint for this NPC while keeping the custom texture and face geometry.',
 'Remove separate eyebrow add-ons':'Exclude detected eyebrow head-part records for this NPC without changing hair color.',
 'NPC face (game approximation)':'Apply supported native FaceGen geometry to the character preview.',
 'Head only':'Isolate the head in the preview without altering the exported outfit.',
 'Hide hair (head view)':'Temporarily hide hair to inspect the face and scalp.',
 'Hair Studio':'Choose and adjust the selected NPC’s hairstyle and hair color.',
 'Paint on 3D model':'Paint directly on the head or its UV texture. Changes stay in the project when committed.',
 'Native geometry':'Inspect and edit native FaceGen geometry coefficients.',
 'Native coloration':'Inspect native FaceGen coloration coefficients; not simulated in the preview.',
 'Import texture':'Replace the selected resource with a DDS, PNG or JPEG file.',
 'Reset resource':'Restore the selected resource to its original appearance.',
 'Remaster / upscale':'Improve or increase the resolution of the selected texture.',
 'Fit / center':'Frame the preview model without modifying the character.',
 'Play idle':'Preview the selected idle animation.',
 'Stop / reference':'Stop animation and return to the reference pose.',
 'Open selected':'Open the selected saved project item in its editor.',
 'Remember my last workflow at startup':'Restore the last editor view when ModTool starts; does not change project contents.',
 'Game Data folder':'Choose the game Data directory containing the original master files and resources.',
 'Browse game NPCs':'Find a base-game character to inspect or modify within this project.',
 'Shared body editor':'Change the shared male or female body preset for the project.',
 'NPCs & Quests':'Create NPCs, quests, stages and dialogue in the current project.',
 'World Builder':'Create or edit exterior locations, terrain and placed objects.',
 'Assets & records':'Inspect game assets and create or modify project resources.',
 'Find (Ctrl+K)':'Search for a tool or command by its purpose or name.',
})

class Tooltips:
    def __init__(self,root,delay=500):
        self.root=root;self.delay=delay;self.timer=None;self.popup=None;self.target=None
    def attach(self,widget,text,title=None):
        if hasattr(widget,'tooltip_text'):
            widget.tooltip_text=text;widget.tooltip_title=title;return
        widget.tooltip_text=text;widget.tooltip_title=title
        widget.bind('<Enter>',lambda e:self.schedule(widget),add='+')
        for seq in ('<Leave>','<ButtonPress>','<Destroy>','<Unmap>'):
            widget.bind(seq,lambda e:self.hide_for(widget),add='+')
    def hide_for(self,widget):
        if self.target is widget:self.hide()
    def schedule(self,widget):
        self.hide();self.target=widget;self.timer=self.root.after(self.delay,self.show)
    def hide(self):
        if self.timer is not None:
            self.root.after_cancel(self.timer);self.timer=None
        if self.popup is not None:
            try:self.popup.destroy()
            except tk.TclError:pass
            self.popup=None
        self.target=None
    def show(self):
        self.timer=None;w=self.target
        if w is None or not w.winfo_exists() or not w.winfo_viewable():return
        p=self.popup=tk.Toplevel(w);p.withdraw();p.overrideredirect(True)
        try:p.attributes('-topmost',True)
        except tk.TclError:pass
        from ui_icons import icon
        try:title=w.tooltip_title or w.cget('text').strip()
        except (AttributeError,tk.TclError):title=''
        if not title or title==w.tooltip_text:title='Tool help'
        p.configure(bg='#424c59',takefocus=0)
        card=tk.Frame(p,bg='#222831',padx=12,pady=9);card.pack(padx=1,pady=1,fill='both',expand=True)
        tk.Frame(card,bg='#79b7d6',height=2).pack(fill='x',pady=(0,7))
        header=tk.Frame(card,bg='#222831');header.pack(fill='x')
        tk.Label(header,image=icon(self.root,'Info'),bg='#222831').pack(side='left',padx=(0,6))
        tk.Label(header,text=title,bg='#222831',fg='#79b7d6',font=('Segoe UI',10,'bold'),wraplength=330,justify='left').pack(side='left')
        tk.Label(card,text=w.tooltip_text,bg='#222831',fg='#e3e8ef',font=('Segoe UI',10),justify='left',anchor='w',wraplength=330).pack(fill='x',pady=(5,0))
        p.update_idletasks();x=w.winfo_rootx();y=w.winfo_rooty()+w.winfo_height()+5
        # Clamp to the virtual screen, including secondary monitors.
        left=w.winfo_vrootx();top=w.winfo_vrooty();right=left+w.winfo_vrootwidth();bottom=top+w.winfo_vrootheight()
        if __import__('sys').platform=='win32':
            try:
                import ctypes
                from ctypes import wintypes
                class MonitorInfo(ctypes.Structure):
                    _fields_=[('cbSize',wintypes.DWORD),('rcMonitor',wintypes.RECT),('rcWork',wintypes.RECT),('dwFlags',wintypes.DWORD)]
                user=ctypes.windll.user32;user.MonitorFromWindow.restype=wintypes.HANDLE
                m=user.MonitorFromWindow(wintypes.HWND(w.winfo_id()),2);info=MonitorInfo();info.cbSize=ctypes.sizeof(info)
                if user.GetMonitorInfoW(m,ctypes.byref(info)):
                    left,top,right,bottom=info.rcWork.left,info.rcWork.top,info.rcWork.right,info.rcWork.bottom
            except (AttributeError,OSError):pass
        x=max(left,min(x,right-p.winfo_reqwidth()));y=y if y+p.winfo_reqheight()<=bottom else max(top,w.winfo_rooty()-p.winfo_reqheight()-5)
        p.geometry(f'{x:+d}{y:+d}');p.deiconify()
