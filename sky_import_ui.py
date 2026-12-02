"""Owner-scoped tile editor. Preview the seam in a repeated 2x2 tile before applying."""
from window_policy import EditorWindow, hold_owner
import tkinter as tk
from processing import processing
from tkinter import ttk
from dark_dialogs import filedialog
from dark_dialogs import messagebox
from pathlib import Path
from sky_import import SIZES,WRAPS,ALPHAS,open_source,process,pack_tile,pillow

class TextureImport(EditorWindow):
    def __init__(self,studio,target,path,source,has_alpha):
        super().__init__(studio);self.studio=studio;self.target=target;self.path=path;self.source=source;self.has_alpha=has_alpha;self.tile=None;self.photo=None
        self.title('Import '+target.lower()+' texture');self.geometry('760x560');self.minsize(660,500);hold_owner(self,studio)
        self.size=tk.StringVar(value='1024x1024' if target=='Cloud' else '1024x512');self.wrap=tk.StringVar(value='Both axes' if target=='Cloud' else 'Horizontal only');self.blend=tk.StringVar(value='15');self.alpha=tk.StringVar(value='Automatic');self.status=tk.StringVar()
        bar=ttk.Frame(self,padding=10);bar.pack(fill='x');ttk.Label(bar,text=Path(path).name,foreground='#79b7d6',font=('Segoe UI',12,'bold')).pack(anchor='w');ttk.Label(bar,text=f'Source: {source.width} × {source.height} · center crop to fit output; no stretching.').pack(anchor='w')
        body=ttk.Frame(self,padding=10);body.pack(fill='both',expand=True);left=ttk.Frame(body,width=220);left.pack(side='left',fill='y',padx=(0,10));left.pack_propagate(False)
        for name,var,options in [('Output resolution',self.size,[f'{w}x{h}' for w,h in SIZES[target]]),('Seamless edges',self.wrap,WRAPS),('Edge blend width (%)',self.blend,('5','10','15','20','30','40')),('Transparency',self.alpha,ALPHAS)]:
            ttk.Label(left,text=name).pack(anchor='w',pady=(6,2));box=ttk.Combobox(left,textvariable=var,values=options,state='readonly');box.pack(fill='x');box.bind('<<ComboboxSelected>>',lambda e:self.update_preview())
        ttk.Label(left,text='Automatic: use source transparency if present, otherwise brightness becomes opacity. Opaque preserves full RGB with no transparency. Both axes is best for tiles; horizontal only preserves the poles of a panorama.',wraplength=215,foreground='#a4b2c0').pack(anchor='w',pady=8)
        ttk.Button(left,text='Update tile preview',command=self.update_preview).pack(fill='x',pady=4)
        right=ttk.Frame(body);right.pack(side='left',fill='both',expand=True);ttk.Label(right,text='REPEATING TEXTURE · 2 × 2',foreground='#79b7d6').pack(anchor='w');self.preview=tk.Label(right,bg='#111923');self.preview.pack(fill='both',expand=True,pady=6);ttk.Label(right,text='The center cross shows where the edges meet. Preview is composited against black.',wraplength=420,foreground='#a4b2c0').pack(anchor='w')
        bottom=ttk.Frame(self,padding=10);bottom.pack(fill='x');ttk.Label(bottom,textvariable=self.status,foreground='#79b7d6').pack(side='left');ttk.Button(bottom,text='Cancel',command=self.destroy).pack(side='right',padx=4);self.apply_button=ttk.Button(bottom,text='Use texture',command=self.apply);self.apply_button.pack(side='right',padx=4);self.update_preview()
    def update_preview(self):
        try:
            Image,_,_=pillow();size=tuple(map(int,self.size.get().split('x')));self.tile=process(self.source,self.has_alpha,self.target,size,self.wrap.get(),int(self.blend.get()),self.alpha.get())
            small=self.tile.copy();small.thumbnail((205,165),Image.Resampling.LANCZOS);w,h=small.size;canvas=Image.new('RGB',(w*2,h*2),(10,13,20))
            for y in range(2):
                for x in range(2):canvas.paste(small,(x*w,y*h),small.getchannel('A'))
            self.photo=tk.PhotoImage(master=self,data=f'P6\n{w*2} {h*2}\n255\n'.encode()+canvas.tobytes(),format='PPM');self.preview.configure(image=self.photo);self.status.set(f'{size[0]} × {size[1]} · ready');self.apply_button.configure(state='normal')
        except (ValueError,OSError,tk.TclError) as e:self.tile=None;self.status.set(str(e));self.apply_button.configure(state='disabled')
    def apply(self):
        if self.tile is None:return
        self.studio.accept_import(self.target,pack_tile(self.tile,Path(self.path).name,self.wrap.get(),int(self.blend.get()),self.alpha.get()));self.destroy()

def import_image(studio,target):
    try:pillow()
    except ValueError as e:messagebox.showerror('Image support',str(e),parent=studio);return
    p=filedialog.askopenfilename(parent=studio,title='Choose '+target.lower()+' image',filetypes=[('Images','*.png *.jpg *.jpeg *.webp *.bmp *.tga *.dds *.tif *.tiff'),('All files','*.*')])
    if not p:return
    try:
        with processing(studio,'Reading sky texture…'):source,alpha=open_source(p)
        TextureImport(studio,target,p,source,alpha)
    except (ValueError,OSError, pillow()[0].DecompressionBombError) as e:messagebox.showerror('Import failed',str(e),parent=studio)
