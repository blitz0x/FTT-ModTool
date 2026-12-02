"""Sky Studio: separate, event-driven preview and persistent sky project."""
from window_policy import EditorWindow
import tkinter as tk
from processing import processing
from tkinter import ttk
from dark_dialogs import filedialog
from dark_dialogs import messagebox, colorchooser
from pathlib import Path
import math, json, copy
from sky import (PHASES,COLORS,preset,validate,load_weathers,label,load_colors,time_colors,blend,star_map,cloud_map,export_zip,export_settings,CLOUD_TAGS)
from sky_import import preview_tile
from sky_import_ui import import_image
from session import atomic_text, encode, DeferredSave

BG='#171b22';FG='#e3e8ef';MUTED='#a4b2c0';ACC='#79b7d6'

class SkyStudio(EditorWindow):
    def __init__(self,app):
        super().__init__(app);self.app=app;self.title('FTT ModTool | Skybox Studio');self.configure(bg=BG);self.geometry('1140x740');self.minsize(920,650)
        self.path=app.preferences_path.with_name('sky_session.json');self.s=preset();self.records={};self.version=1.34;self.timer=None;self.last_saved=None;self.loading=False;self.images=[];self.cloud_cache=None;self.star_cache=None;self.import_cloud_cache=None;self.import_star_cache=None
        try:self.s=validate(json.loads(self.path.read_text(encoding='utf8')))
        except (OSError,ValueError,KeyError,TypeError):pass
        self.autosaves=DeferredSave(self,self.periodic_persist)
        self.protocol('WM_DELETE_WINDOW',self.close)
        self.build();self.reload_records();self.refresh();self.schedule()
    def build(self):
        self.name=tk.StringVar();self.phase=tk.StringVar(value='Day');self.hour=tk.DoubleVar();self.compare=tk.BooleanVar();self.cloud_texture=tk.BooleanVar();self.stars_texture=tk.BooleanVar();self.layer=tk.StringVar();self.cover=tk.IntVar();self.stars=tk.IntVar();self.galaxy=tk.IntVar();self.cloud_seed=tk.StringVar();self.star_seed=tk.StringVar();self.status=tk.StringVar(value='Ready');self.preview_status=tk.StringVar();self.filter=tk.StringVar();self.weather_status=tk.StringVar();self.weather_enabled=tk.BooleanVar();self.export_summary=tk.StringVar();self.import_labels={}
        header=ttk.Frame(self,padding=10);header.pack(fill='x');ttk.Label(header,text='Sky & Weather',style='Title.TLabel').pack(side='left');ttk.Button(header,text='Export mod ZIP',command=self.export).pack(side='right',padx=4);ttk.Button(header,text='Save preset',command=self.save_preset).pack(side='right',padx=4);ttk.Button(header,text='Open preset',command=self.open_preset).pack(side='right',padx=4)
        body=ttk.Frame(self,padding=(10,0));body.pack(fill='both',expand=True);left=ttk.Frame(body,width=330);left.pack(side='left',fill='y',padx=(0,12));left.pack_propagate(False)
        ttk.Label(left,text='Mod ID').pack(anchor='w');ttk.Entry(left,textvariable=self.name).pack(fill='x',pady=(2,6))
        tabs=ttk.Notebook(left);tabs.pack(fill='both',expand=True);colors=ttk.Frame(tabs,padding=8);textures=ttk.Frame(tabs,padding=8);targets=ttk.Frame(tabs,padding=8);tabs.add(colors,text='Colors');tabs.add(textures,text='Textures');imports=ttk.Frame(tabs,padding=8);tabs.add(imports,text='Import');tabs.add(targets,text='Where it applies')
        ttk.Label(colors,text='TIME-OF-DAY KEYFRAME',foreground=ACC).pack(anchor='w');phase=ttk.Combobox(colors,textvariable=self.phase,values=PHASES,state='readonly');phase.pack(fill='x',pady=4);phase.bind('<<ComboboxSelected>>',self.change_phase)
        self.swatches={}
        for key in COLORS:
            row=ttk.Frame(colors);row.pack(fill='x',pady=2);ttk.Label(row,text=key).pack(side='left');btn=tk.Button(row,text='',width=12,relief='flat',bd=0,command=lambda k=key:self.choose_color(k));btn.pack(side='right');self.swatches[key]=btn
        ttk.Button(colors,text='Copy keyframe to all times',command=self.copy_phase).pack(fill='x',pady=(7,2))
        ttk.Label(colors,text='STARTER PRESETS',foreground=ACC).pack(anchor='w',pady=(12,2));self.preset_name=tk.StringVar(value='Desert blue');ttk.Combobox(colors,textvariable=self.preset_name,values=('Desert blue','Dark galaxy','Dusty sunset'),state='readonly').pack(fill='x');ttk.Button(colors,text='Apply color preset',command=self.apply_preset).pack(fill='x',pady=4)
        ttk.Label(colors,text='Colors export into the six native weather time slots. Cloud tint affects the selected cloud layer.',wraplength=285,foreground=MUTED).pack(anchor='w',pady=6)
        ttk.Checkbutton(textures,text='Export custom cloud texture',variable=self.cloud_texture,command=self.schedule).pack(anchor='w');ttk.Label(textures,text='Cloud layer to replace (0–3)').pack(anchor='w',pady=(7,2));ttk.Combobox(textures,textvariable=self.layer,values=('0','1','2','3'),state='readonly',width=5).pack(anchor='w');self.slider(textures,'Cloud coverage',self.cover,0,100);self.seed_entry(textures,'Cloud seed',self.cloud_seed)
        ttk.Separator(textures).pack(fill='x',pady=12);ttk.Checkbutton(textures,text='Export night-sky texture',variable=self.stars_texture,command=self.schedule).pack(anchor='w');self.slider(textures,'Number of stars',self.stars,0,12000);self.slider(textures,'Galactic band concentration',self.galaxy,0,100);self.seed_entry(textures,'Star seed',self.star_seed)
        ttk.Label(textures,text='The cloud DDS is linked to selected weather records. The optional star DDS replaces the vanilla global star texture; engine support may vary. Texture effects in the preview are approximate.',wraplength=285,foreground=MUTED).pack(anchor='w',pady=8)
        ttk.Label(imports,text='IMPORT SKY TEXTURES',foreground=ACC).pack(anchor='w')
        ttk.Label(imports,text='Use your own image instead of the procedural texture. Preview the repeating tile and adjust seam blending before applying.',wraplength=290,foreground=MUTED).pack(anchor='w',pady=6)
        for target,key in (('Cloud','cloud_import'),('Stars','star_import')):
            ttk.Separator(imports).pack(fill='x',pady=7);ttk.Label(imports,text='Day / night clouds' if target=='Cloud' else 'Night sky / starfield',foreground=ACC).pack(anchor='w');self.import_labels[key]=tk.StringVar();ttk.Label(imports,textvariable=self.import_labels[key],wraplength=290).pack(anchor='w',pady=5);row=ttk.Frame(imports);row.pack(fill='x');ttk.Button(row,text='Import image…',command=lambda t=target:import_image(self,t)).pack(side='left',expand=True,fill='x',padx=(0,3));ttk.Button(row,text='Use generated',command=lambda k=key:self.remove_import(k)).pack(side='left',expand=True,fill='x')
        ttk.Label(imports,text='Imported textures are embedded in your autosave and presets. Procedural sliders only affect generated textures. The imported cloud layer is shared across day and night; its tint changes with time.',wraplength=290,foreground=MUTED).pack(anchor='w',pady=10)
        ttk.Label(targets,text='WHAT SHOULD THE MOD CHANGE?',foreground=ACC).pack(anchor='w')
        ttk.Label(targets,text='Weather records are the game’s presets for clear, cloudy, dusty and other conditions. Colors and clouds only change the presets you select. The night-sky texture is a separate global replacement.',wraplength=290,foreground=MUTED).pack(anchor='w',pady=5)
        ttk.Checkbutton(targets,text='Apply colors / clouds to selected weather',variable=self.weather_enabled,command=self.schedule).pack(anchor='w')
        ttk.Button(targets,text='Night sky texture only (no ESP)',command=self.stars_only).pack(fill='x',pady=4)
        ttk.Label(targets,text='Choose weather presets to replace').pack(anchor='w');ttk.Entry(targets,textvariable=self.filter).pack(fill='x',pady=3);self.filter.trace_add('write',lambda *_:self.show_weather())
        frame=ttk.Frame(targets);frame.pack(fill='both',expand=True);self.weather=tk.Listbox(frame,selectmode='extended',exportselection=False,bg=BG,fg=FG,selectbackground='#385b74',selectforeground=FG,highlightthickness=0,font=('Segoe UI',10));self.weather.pack(side='left',fill='both',expand=True);scroll=ttk.Scrollbar(frame,command=self.weather.yview);scroll.pack(side='right',fill='y');self.weather.configure(yscrollcommand=scroll.set);self.weather.bind('<<ListboxSelect>>',self.weather_selected)
        ttk.Label(targets,textvariable=self.weather_status,wraplength=285,foreground=MUTED).pack(anchor='w',pady=3);ttk.Button(targets,text='Select clear-weather matches',command=self.select_clear).pack(fill='x',pady=2);ttk.Button(targets,text='Load selected original colors',command=self.read_colors).pack(fill='x',pady=2);row=ttk.Frame(targets);row.pack(fill='x',pady=2);ttk.Button(row,text='Clear targets',command=self.clear_targets).pack(side='left',expand=True,fill='x');ttk.Button(row,text='Reload',command=self.reload_records).pack(side='left',expand=True,fill='x',padx=(4,0))
        ttk.Label(targets,text='Ctrl-click for multiple. All selected weather presets receive the same edited palette. Review matches before exporting.',wraplength=290,foreground=MUTED).pack(anchor='w',pady=3)
        right=ttk.Frame(body);right.pack(side='left',fill='both',expand=True);bar=ttk.Frame(right);bar.pack(fill='x',pady=(0,6));ttk.Checkbutton(bar,text='Day / night side by side',variable=self.compare,command=self.schedule).pack(side='right');ttk.Label(bar,text='SKY PREVIEW',foreground=ACC).pack(side='left');self.canvas=tk.Canvas(right,bg='#111923',highlightthickness=0);self.canvas.pack(fill='both',expand=True);self.canvas.bind('<Configure>',lambda e:self.schedule());ttk.Label(right,textvariable=self.preview_status,foreground=MUTED).pack(anchor='w',pady=4)
        hours=ttk.Frame(right);hours.pack(fill='x',pady=(6,0));ttk.Label(hours,text='Time of day').pack(side='left');self.clock=tk.StringVar();ttk.Label(hours,textvariable=self.clock,foreground=ACC).pack(side='right');self.timeline=ttk.Scale(right,from_=0,to=24,variable=self.hour,command=lambda _:self.timeline_changed());self.timeline.pack(fill='x',pady=5);self.wheel_guard(self.timeline)
        quick=ttk.Frame(right);quick.pack(fill='x');
        for title,h in (('Midnight',0),('Sunrise',6),('Noon',12),('Sunset',18),('Night',21)):
            ttk.Button(quick,text=title,command=lambda h=h:self.set_hour(h)).pack(side='left',expand=True,fill='x',padx=2)
        ttk.Label(right,textvariable=self.export_summary,foreground=ACC,wraplength=600).pack(anchor='w',pady=(4,0))
        ttk.Label(self,textvariable=self.status,foreground=ACC,padding=(10,6)).pack(fill='x')
        for var in (self.name,self.layer,self.cover,self.stars,self.galaxy,self.cloud_seed,self.star_seed):var.trace_add('write',lambda *_:self.schedule())
    def wheel_guard(self,w):
        for e in ('<MouseWheel>','<Button-4>','<Button-5>'):w.bind(e,lambda e:'break')
    def slider(self,parent,text,var,lo,hi):
        row=ttk.Frame(parent);row.pack(fill='x',pady=(8,0));ttk.Label(row,text=text).pack(side='left');ttk.Label(row,textvariable=var,foreground=ACC).pack(side='right');w=ttk.Scale(parent,from_=lo,to=hi,variable=var);w.pack(fill='x',pady=2);self.wheel_guard(w)
    def seed_entry(self,parent,text,var):
        row=ttk.Frame(parent);row.pack(fill='x',pady=3);ttk.Label(row,text=text).pack(side='left');ttk.Entry(row,textvariable=var,width=9).pack(side='right')
    def refresh(self):
        self.loading=True
        try:
            for var,key in ((self.name,'name'),(self.hour,'hour'),(self.compare,'compare'),(self.cloud_texture,'cloud_texture'),(self.stars_texture,'stars_texture'),(self.layer,'cloud_layer'),(self.cover,'coverage'),(self.stars,'star_count'),(self.galaxy,'galaxy'),(self.cloud_seed,'cloud_seed'),(self.star_seed,'star_seed'),(self.weather_enabled,'weather_enabled')):var.set(self.s[key])
            self.show_weather();self.refresh_swatches();self.refresh_imports()
        finally:self.loading=False
    def refresh_imports(self):
        for k,var in self.import_labels.items():
            t=self.s.get(k);var.set(f"{t['name']} · {t['width']} × {t['height']} · {t['wrap']}" if t else 'Using procedural generation')
    def accept_import(self,target,tile):
        key='cloud_import' if target=='Cloud' else 'star_import';self.s[key]=tile
        if target=='Cloud':self.cloud_texture.set(True);self.weather_enabled.set(True)
        else:self.stars_texture.set(True)
        self.refresh_imports();self.schedule()
    def remove_import(self,key):
        self.s[key]=None;self.refresh_imports();self.schedule()
    def stars_only(self):
        self.weather_enabled.set(False);self.stars_texture.set(True);self.schedule()
    def select_clear(self):
        matches=[i for i,r in self.records.items() if 'clear' in label(r).lower()]
        if not matches:messagebox.showinfo('Clear weather','No weather names containing "clear" were found. Search the list manually.',parent=self);return
        self.s['weather']=sorted(matches);self.weather_enabled.set(True);self.filter.set('');self.show_weather();self.schedule()
    def refresh_swatches(self):
        i=PHASES.index(self.phase.get())
        for k,b in self.swatches.items():
            c=self.s['colors'][k][i];v=int(c[1:3],16)+int(c[3:5],16)+int(c[5:7],16);b.configure(text=c.upper(),bg=c,fg='#10151b' if v>380 else '#ffffff',activebackground=c)
    def change_phase(self,e=None):
        self.refresh_swatches()
        if not self.compare.get():self.set_hour((6,9,18,21,12,0)[PHASES.index(self.phase.get())])
        else:self.schedule()
    def choose_color(self,key):
        i=PHASES.index(self.phase.get());_,c=colorchooser.askcolor(self.s['colors'][key][i],title=key,parent=self)
        if c:self.s['colors'][key][i]=c;self.refresh_swatches();self.schedule()
    def copy_phase(self):
        if not messagebox.askyesno('Copy keyframe','Replace all six time slots with the current colors?',parent=self):return
        i=PHASES.index(self.phase.get())
        for k in COLORS:self.s['colors'][k]=[self.s['colors'][k][i]]*6
        self.refresh_swatches();self.schedule()
    def apply_preset(self):self.s['colors']=preset(self.preset_name.get())['colors'];self.refresh_swatches();self.schedule()
    def reload_records(self):
        self.records={}
        if self.app.game_master:
            try:self.records,self.version=load_weathers(self.app.game_master.path)
            except (OSError,ValueError,KeyError) as e:self.status.set('Weather loading failed: '+str(e))
        self.show_weather()
    def show_weather(self):
        self.weather.delete(0,'end');q=self.filter.get().lower();self.visible_ids=[]
        for i,r in sorted(self.records.items(),key=lambda pair:label(pair[1]).lower()):
            if q not in label(r).lower():continue
            self.visible_ids.append(i);self.weather.insert('end',label(r));
            if i in self.s['weather']:self.weather.selection_set('end')
        self.weather_status.set(f"{len(self.s['weather'])} selected · {len(self.records)} available" if self.records else 'Load the game Data folder in World Builder, then reload here. Star-only export is available without a master.')
    def weather_selected(self,e=None):
        if self.loading:return
        ids=set(self.s['weather'])-set(self.visible_ids);ids.update(self.visible_ids[i] for i in self.weather.curselection());self.s['weather']=sorted(ids);self.weather_status.set(f'{len(ids)} selected · {len(self.records)} available');self.schedule()
    def clear_targets(self):self.s['weather']=[];self.show_weather();self.schedule()
    def read_colors(self):
        ids=[self.visible_ids[i] for i in self.weather.curselection()]
        if len(ids)!=1:messagebox.showinfo('Load original colors','Select exactly one visible weather first.',parent=self);return
        self.s['colors']=load_colors(self.records[ids[0]],int(self.layer.get()));self.refresh_swatches();self.schedule()
    def set_hour(self,h):self.hour.set(h);self.compare.set(False);self.schedule()
    def timeline_changed(self):
        if not self.loading:self.compare.set(False);self.schedule()
    def collect(self):
        candidate=copy.deepcopy(self.s)
        for var,key in ((self.name,'name'),(self.hour,'hour'),(self.compare,'compare'),(self.cloud_texture,'cloud_texture'),(self.stars_texture,'stars_texture'),(self.layer,'cloud_layer'),(self.cover,'coverage'),(self.stars,'star_count'),(self.galaxy,'galaxy'),(self.cloud_seed,'cloud_seed'),(self.star_seed,'star_seed'),(self.weather_enabled,'weather_enabled')):
            v=var.get();candidate[key]=int(v) if key in ('cloud_layer','coverage','star_count','galaxy','cloud_seed','star_seed') else v
        self.s=validate(candidate);return self.s
    def schedule(self):
        if self.loading:return
        if self.timer is not None:self.after_cancel(self.timer)
        self.timer=self.after(120,self.render)
    def persist(self):
        text=encode(self.s)
        if text!=self.last_saved:atomic_text(self.path,text);self.last_saved=text
        self.autosaves.flushed()
    def periodic_persist(self):
        try:
            self.collect();self.persist();self.status.set('Sky project autosaved · No worldspace changes');return True
        except (ValueError,KeyError,TypeError,tk.TclError,OSError) as e:
            self.status.set('Sky autosave deferred: '+str(e));return False
    def render(self):
        if self.timer is not None:self.after_cancel(self.timer);self.timer=None
        try:s=self.collect()
        except (ValueError,KeyError,TypeError,tk.TclError,OSError) as e:self.status.set('Sky settings not saved: '+str(e));return
        self.status.set('Sky changes pending · autosave scheduled');h=s['hour']%24;minute=int(h*60);self.clock.set(f'{minute//60:02}:{minute%60:02}')
        # Cached procedural maps, no continuous redraw loop.
        ck=(s['coverage'],s['cloud_seed']);sk=(s['star_count'],s['star_seed'],s['galaxy'])
        if not s['cloud_import'] and (self.cloud_cache is None or self.cloud_cache[0]!=ck):self.cloud_cache=(ck,cloud_map(s))
        if not s['star_import'] and (self.star_cache is None or self.star_cache[0]!=sk):self.star_cache=(sk,star_map(s))
        try:
            for key,attr,dims in (('cloud_import','import_cloud_cache',(256,256)),('star_import','import_star_cache',(1024,512))):
                tile=s[key];cache=getattr(self,attr)
                if tile is None:setattr(self,attr,None)
                elif cache is None or cache[0]!=tile:setattr(self,attr,(tile,preview_tile(tile,*dims)))
            self.autosaves.request()
        except (ValueError,OSError) as e:self.status.set('Imported texture error: '+str(e));return
        effective=export_settings(s);summary=[]
        if effective['weather']:summary.append(f"ESP: {len(effective['weather'])} weather preset(s)")
        elif s['weather_enabled']:summary.append('No weather selected')
        if effective['cloud_texture']:summary.append('cloud texture' if effective['weather'] else 'cloud export needs weather selection')
        if s['stars_texture']:summary.append('global night-sky DDS')
        self.export_summary.set('Export: '+(' · '.join(summary) or 'nothing selected'))
        w=max(2,self.canvas.winfo_width());ht=max(2,self.canvas.winfo_height());self.canvas.delete('all');self.images=[]
        if w<20 or ht<20:return
        for i,hour in enumerate((12,0) if s['compare'] else (s['hour'],)):
            x0=i*w//2 if s['compare'] else 0;wid=(w//2 if i==0 else w-w//2) if s['compare'] else w
            self.draw_scene(x0,wid,ht,hour)
        if s['compare']:self.canvas.create_line(w//2,0,w//2,ht,fill='#8797a5',width=2)
        self.preview_status.set('Approximate sky projection · '+('imported clouds' if self.import_cloud_cache else 'procedural clouds')+' · '+('imported night sky' if self.import_star_cache else 'procedural stars')+(' · noon / midnight' if s['compare'] else ' · timeline preview'))

    def draw_scene(self,x0,w,h,hour):
        colors=time_colors(self.s,hour);w0=min(320,max(1,w//2));h0=min(260,max(1,h//2));scale=max(1,min(4,math.ceil(max(w/w0,h/h0))));w0=max(1,math.ceil(w/scale));h0=max(1,math.ceil(h/scale));sky_h=int(h0*.79);cloud=self.cloud_cache[1] if self.cloud_cache else None;stars=self.star_cache[1] if self.star_cache else None;data=bytearray();star_tint=colors['Stars'];sunheight=math.sin((hour-6)*math.pi/12);sunx=.5+.36*math.cos((hour-6)*math.pi/12);suny=.79-.68*max(0,sunheight)
        for y in range(h0):
            t=y/max(1,sky_h-1)
            if y<sky_h:
                bg=blend(colors['Upper sky'],colors['Lower sky'],min(1,t*1.25)) if t<.8 else blend(colors['Lower sky'],colors['Horizon'],(t-.8)*5)
            for x in range(w0):
                u=x/w0;v=y/h0
                if y>=sky_h:
                    # A neutral silhouette to show approximate ambient/fog response.
                    ridge=.85+.022*math.sin(u*23)+.022*math.sin(u*47+.9)+.01*math.cos(u*71)
                    c=colors['Horizon'] if v<ridge else blend((26,22,20),colors['Ambient'],.23)
                else:
                    c=bg;sx=int(u*1024);sy=int(y/max(1,sky_h)*512);ex=max(sx+1,int((x+1)/w0*1024));ey=max(sy+1,int((y+1)/max(1,sky_h)*512))
                    if self.import_star_cache:
                        rgba=self.import_star_cache[1];off=(sy*1024+sx)*4;r,g,b,a=rgba[off:off+4]
                        if a and max(star_tint):c=tuple(min(255,round(base+v*tint*a/65025)) for base,v,tint in zip(c,(r,g,b),star_tint))
                    else:
                        sv=max(max(stars[row*1024+sx:row*1024+ex]) for row in range(sy,min(512,ey)))/255
                        if sv and max(star_tint):c=tuple(min(255,round(a+b*sv)) for a,b in zip(c,star_tint))
                    ci=(int(v*256*1.8)%256)*256+int(u*256)%256
                    if self.import_cloud_cache:
                        r,g,b,a=self.import_cloud_cache[1][ci*4:ci*4+4];alpha=a/255*.7
                        if alpha:c=blend(c,tuple(round(v*t/255) for v,t in zip((r,g,b),colors['Cloud tint'])),alpha)
                    else:
                        alpha=cloud[ci]/255*.7
                        if alpha:c=blend(c,colors['Cloud tint'],alpha)
                    if sunheight>0:
                        d=math.hypot((u-sunx)*w0/h0,v-suny);glow=max(0,1-d/.15)**3*.45
                        if glow:c=blend(c,colors['Sun'],glow)
                        if d<.022:c=colors['Sun']
                data.extend(c)
        im=tk.PhotoImage(master=self,data=f'P6\n{w0} {h0}\n255\n'.encode()+data,format='PPM')
        if scale>1:im=im.zoom(scale,scale)
        self.images.append(im);self.canvas.create_image(x0,0,image=im,anchor='nw');self.canvas.create_rectangle(x0+9,9,x0+126,36,fill='#1b232e',outline='');m=int((hour%24)*60);self.canvas.create_text(x0+18,22,text=f'{m//60:02}:{m%60:02}  '+('DAY' if 6<=hour%24<18 else 'NIGHT'),fill=FG,anchor='w',font=('Segoe UI',10,'bold'))
    def save_preset(self):
        try:s=self.collect();p=filedialog.asksaveasfilename(parent=self,defaultextension='.json',filetypes=[('Sky preset','*.json')],initialfile=s['name']+'.json');
        except (ValueError,tk.TclError) as e:messagebox.showerror('Invalid sky settings',str(e),parent=self);return
        if p:
            try:atomic_text(Path(p),encode(s))
            except OSError as e:messagebox.showerror('Save failed',str(e),parent=self)
    def open_preset(self):
        p=filedialog.askopenfilename(parent=self,filetypes=[('Sky preset','*.json')]);
        if not p:return
        try:s=validate(json.loads(Path(p).read_text(encoding='utf8')));self.s=s;self.refresh();self.schedule()
        except (ValueError,KeyError,TypeError,OSError) as e:messagebox.showerror('Invalid preset',str(e),parent=self)
    def export(self):
        try:
            s=self.collect();self.persist()
            if s['name'].casefold() in ('falloutnv','deadmoney','honesthearts','oldworldblues','lonesomeroad','gunrunnersarsenal'):raise ValueError('Choose a unique mod ID')
            s=export_settings(s)
            if s['weather'] and not messagebox.askyesno('Weather overrides',f'Override {len(s["weather"])} original weather records? Load this after other weather mods only if you intend to replace their edits.',parent=self):return
            p=filedialog.asksaveasfilename(parent=self,defaultextension='.zip',filetypes=[('MO2 mod archive','*.zip')],initialfile=s['name']+'.zip')
            if p:
                with processing(self,'Exporting sky mod…'):entries=export_zip(s,self.records,self.version,p)
                messagebox.showinfo('Sky mod exported','Install this independent ZIP with the NVForever launcher or a compatible mod manager.\n\n'+'\n'.join(entries),parent=self)
        except (ValueError,KeyError,TypeError,OSError,tk.TclError) as e:messagebox.showerror('Sky export failed',str(e),parent=self)
    def close(self):
        try:self.collect();self.persist()
        except (ValueError,KeyError,TypeError,OSError,tk.TclError):
            if not messagebox.askyesno('Unsaved settings','Some sky settings are invalid or could not be saved. Close anyway?',parent=self):return False
        if self.timer is not None:self.after_cancel(self.timer);self.timer=None
        self.autosaves.cancel();self.destroy();return True
