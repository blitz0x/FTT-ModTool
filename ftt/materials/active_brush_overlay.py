"""Persistent, draggable material brush preview inside the painting viewport.

The actual active stamp (not the library thumbnail) is the source of truth.
No paint state is stored here and no canvas drawing/clear can remove the panel.
"""
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
import numpy as np
from ftt.materials.material_brush import CHANNELS, ROLES, sample

SHORT = {'Base Color':'Color', 'Ambient Occlusion':'AO', 'Roughness':'Rough',
         'Metallic':'Metal', 'Normal':'Normal', 'Height':'Height'}


def stamp_preview(brush, channel, size=88):
    """A bounded preview of the applied material's UV scale and rotation."""
    role=ROLES[channel]
    source=brush.stamp[role]
    # Bound work even for 8K library maps. This is a visual proxy, never export data.
    if max(source.size)>512:
        ratio=512/max(source.size)
        source=source.resize(tuple(max(1,round(v*ratio)) for v in source.size),Image.Resampling.BOX)
    im=sample(source,(size,size),(0,0,size,size),brush.scale,brush.rotation,role)
    if role=='orm':
        im=im.getchannel({'Ambient Occlusion':'R','Roughness':'G','Metallic':'B'}[channel]).convert('RGB')
    return im.convert('RGB')


class ActiveBrushOverlay(ttk.Frame):
    def __init__(self, studio):
        super().__init__(studio.canvas, padding=6, relief='solid', borderwidth=1)
        self.studio=studio
        self.anchor_fraction=(1.,0.)
        self.drag_start=None
        self.preview_key=None;self.preview_source=None;self.texture_photo=None
        self.pattern_key=None;self.pattern_photo=None
        self.preview_channel=None
        self.header=ttk.Label(self,text='Active material  ·  drag to move',style='Hint.TLabel',cursor='fleur')
        self.header.pack(fill='x')
        self.material_label=ttk.Label(self,text='',wraplength=208,justify='left',style='Section.TLabel')
        self.material_label.pack(fill='x',pady=(1,4))
        row=ttk.Frame(self);row.pack(fill='x')
        image_col=ttk.Frame(row);image_col.pack(side='left',anchor='n')
        self.texture_label=ttk.Label(image_col,anchor='center');self.texture_label.pack()
        self.channel_button=ttk.Button(image_col,text='Color',width=10,command=self.cycle_channel)
        self.channel_button.pack(fill='x',pady=(2,0))
        detail=ttk.Frame(row);detail.pack(side='left',fill='both',expand=True,padx=(7,0))
        self.tool_label=ttk.Label(detail,text='',wraplength=116,justify='left');self.tool_label.pack(anchor='w')
        self.settings_label=ttk.Label(detail,text='',justify='left');self.settings_label.pack(anchor='w',pady=(3,0))
        pat=ttk.Frame(detail);pat.pack(fill='x',pady=(3,0))
        self.pattern_label=ttk.Label(pat);self.pattern_label.pack(side='left')
        self.pattern_name=ttk.Label(pat,text='',wraplength=76,justify='left');self.pattern_name.pack(side='left',padx=(3,0))
        self.channels_label=ttk.Label(self,text='',wraplength=208,justify='left',style='Hint.TLabel');self.channels_label.pack(fill='x',pady=(4,0))
        self.mapping_label=ttk.Label(self,text='',wraplength=208,justify='left',style='Hint.TLabel');self.mapping_label.pack(fill='x')
        for w in (self.header,self.material_label):
            w.bind('<Button-1>',self.start_drag);w.bind('<B1-Motion>',self.move_drag);w.bind('<ButtonRelease-1>',self.end_drag)
            w.bind('<Double-Button-1>',self.reset_position)
        studio.canvas.bind('<Configure>',self.reposition,add='+')
        self.bind('<Configure>',self.reposition,add='+')
        self.place(x=8,y=8)
        self.refresh()
        self.reposition()

    def limits(self):
        return (max(0,self.master.winfo_width()-self.winfo_reqwidth()-16),
                max(0,self.master.winfo_height()-self.winfo_reqheight()-16))

    def reposition(self,event=None):
        if not self.winfo_exists():return
        x,y=self.limits();self.place_configure(x=8+round(x*self.anchor_fraction[0]),y=8+round(y*self.anchor_fraction[1]))
        self.lift()

    def start_drag(self,event):
        self.drag_start=(event.x_root,event.y_root,self.winfo_x(),self.winfo_y());return 'break'

    def move_drag(self,event):
        if self.drag_start is None:return 'break'
        rx,ry,x,y=self.drag_start;mx,my=self.limits()
        px=min(mx,max(0,x+event.x_root-rx-8));py=min(my,max(0,y+event.y_root-ry-8))
        self.anchor_fraction=(px/mx if mx else 0.,py/my if my else 0.)
        self.reposition();return 'break'

    def end_drag(self,event):
        self.drag_start=None;return 'break'

    def reset_position(self,event=None):
        self.drag_start=None;self.anchor_fraction=(1.,0.);self.reposition();return 'break'

    def active_channels(self):
        b=self.studio.brush
        return tuple(c for c in CHANNELS if c in b.channels and ROLES[c] in b.stamp)

    def cycle_channel(self):
        channels=self.active_channels()
        if channels:
            i=channels.index(self.preview_channel) if self.preview_channel in channels else -1
            self.preview_channel=channels[(i+1)%len(channels)]
            self.refresh()

    def refresh(self,*_):
        p=self.studio;b=p.brush
        if not self.winfo_exists():return
        name=p.names[p.material_index]
        self.material_label.configure(text=name)
        self.tool_label.configure(text='Tool: '+('Edit polygon' if p.tool.get()=='Polygon' else p.tool.get()))
        try:
            mirror='  ·  Mirror '+p.mirror_axis.get()+'%' if p.symmetry.get() else ''
            self.settings_label.configure(text=f'Radius {p.radius.get():.0f} px\nOpacity {p.opacity.get():.0f}%\nHardness {p.hardness.get():.0f}%')
        except (tk.TclError,ValueError):mirror=''
        channels=self.active_channels()
        self.channels_label.configure(text='Paint: '+(' · '.join(SHORT[c] for c in channels) if channels else 'No channels enabled'))
        self.mapping_label.configure(text=f'Scale {b.scale:g}×  ·  {b.rotation:g}°  ·  {b.blend_mode}\nLayer {b.active_opacity:g}%{mirror}')
        if self.preview_channel not in channels:self.preview_channel=channels[0] if channels else None
        channel=self.preview_channel
        source=b.stamp.get(ROLES[channel]) if channel else None
        key=(id(source),channel,b.scale,b.rotation)
        if self.preview_source is not source or self.preview_key!=key:
            im=stamp_preview(b,channel) if channel else Image.new('RGB',(88,88),'#30343b')
            self.texture_photo=ImageTk.PhotoImage(im,master=self)
            self.texture_label.configure(image=self.texture_photo)
            self.preview_key=key;self.preview_source=source
        self.channel_button.configure(text=SHORT[channel]+' ↻' if channel else 'No channel')
        self.channel_button.state(['!disabled'] if len(channels)>1 else ['disabled'])
        pattern=p.pattern
        self.pattern_name.configure(text=p.pattern_name+(f'\n{pattern.scale:g}×  {pattern.rotation:g}°' if pattern is not None else ''))
        if self.pattern_photo is None or self.pattern_key is not pattern:
            im=Image.new('L',(26,26),255) if pattern is None else Image.fromarray(np.rint(np.asarray(Image.fromarray(pattern.pixels).resize((26,26),Image.Resampling.BOX))*255).astype(np.uint8))
            self.pattern_photo=ImageTk.PhotoImage(im,master=self);self.pattern_label.configure(image=self.pattern_photo);self.pattern_key=pattern
