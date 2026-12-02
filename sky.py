"""Independent sky/weather authoring and texture pack exporter. No world edits."""
from __future__ import annotations
import math, random, struct, zipfile, tempfile, os, re, mmap
from pathlib import Path
from sky_import import validate_tile,dds_rgba
from core import walk, fields, record, group, node_count, P, U, z, string, COMP

PHASES=('Sunrise','Day','Sunset','Night','High noon','Midnight')
# FNV NAM0 is ten color categories, each with six RGBA values. Slots 2/9 unused.
SLOTS={'Upper sky':0,'Fog':1,'Ambient':3,'Sunlight':4,'Sun':5,'Stars':6,'Lower sky':7,'Horizon':8}
COLORS=tuple(SLOTS)+('Cloud tint',)
HOURS=((0,5),(5,3),(6,0),(9,1),(12,4),(15,1),(18,2),(21,3),(24,5))
CLOUD_TAGS=('DNAM','CNAM','ANAM','BNAM')

def rgb(h):
    if not isinstance(h,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',h):raise ValueError('Invalid RGB color')
    return tuple(bytes.fromhex(h[1:]))
def hexcolor(b):return '#'+bytes(b[:3]).hex()

def preset(style='Desert blue'):
    # order: sunrise, day, sunset, night, high noon, midnight
    rows=[['#594e83','#418bc5','#8c426b','#101d3c','#367bbb','#080e24'],
          ['#aa8380','#b8cbd6','#b87270','#243149','#c2d3de','#151e30'],
          ['#9d7d85','#aab6c4','#9a6770','#333e58','#afbbca','#202940'],
          ['#f7b48a','#fff1d0','#ffad72','#7583a7','#fff6e4','#505f85'],
          ['#ffb16e','#fff3cf','#ff985a','#8090ba','#fff6e2','#7184a8'],
          ['#383345','#000000','#463345','#e0e8ff','#000000','#ffffff'],
          ['#eca984','#a4c7df','#e58b64','#233658','#a9cde6','#16233d'],
          ['#edb88d','#d4d6cc','#e7ab78','#39435c','#d9e0df','#222c43'],
          ['#e4b9aa','#f0f2ec','#e8a1a0','#72819c','#f9f9ef','#505e7a']]
    if style=='Dark galaxy':
        for k,c in enumerate(('#05091c','#131b31','#141c32','#495975','#b6c4e2','#ffffff','#0c152a','#172138','#36445f')):rows[k][3]=c;rows[k][5]=c
    elif style=='Dusty sunset':
        for k,c in enumerate(('#935f4e','#c0a281','#c9a887','#ffd6aa','#ffce8a','#000000','#d9b391','#e4c6a2','#e2c2a0')):rows[k][1]=c;rows[k][4]=c
    return {'version':1,'name':'NVFMT_Sky','weather':[],'colors':dict(zip(COLORS,rows)), 'cloud_layer':0,'cloud_texture':False,'coverage':45,'cloud_seed':42,'stars_texture':False,'star_count':1800,'star_seed':42,'galaxy':55,'hour':12,'compare':True,'weather_enabled':True,'cloud_import':None,'star_import':None}

def validate(s):
    if not isinstance(s,dict) or s.get('version')!=1:raise ValueError('Unsupported sky project')
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,47}',s.get('name','')):raise ValueError('Mod ID must be 1–48 letters, digits or underscores, starting with a letter')
    if set(s['colors'])!=set(COLORS):raise ValueError('Missing sky colors')
    for values in s['colors'].values():
        if len(values)!=6:raise ValueError('Expected six time-of-day colors')
        for v in values:rgb(v)
    for k,lo,hi in [('cloud_layer',0,3),('coverage',0,100),('cloud_seed',0,999999),('star_seed',0,999999),('star_count',0,12000),('galaxy',0,100)]:
        if type(s[k]) is not int or not lo<=s[k]<=hi:raise ValueError('Invalid '+k)
    if not isinstance(s['weather'],list) or any(type(i) is not int or not 0<i<0x1000000 for i in s['weather']) or len(set(s['weather']))!=len(s['weather']):raise ValueError('Invalid weather selection')
    if any(type(s[k]) is not bool for k in ('compare','cloud_texture','stars_texture')):raise ValueError('Invalid toggle')
    if not isinstance(s['hour'],(int,float)) or not 0<=s['hour']<=24:raise ValueError('Invalid hour')
    s.setdefault('weather_enabled',True);s.setdefault('cloud_import',None);s.setdefault('star_import',None)
    if type(s['weather_enabled']) is not bool:raise ValueError('Invalid weather scope')
    validate_tile(s['cloud_import'],'Cloud');validate_tile(s['star_import'],'Stars')
    return s

def export_settings(s):
    validate(s)
    if s['weather_enabled']:return s
    return dict(s,weather=[],cloud_texture=False)

def load_weathers(path):
    path=Path(path)
    if path.name.lower()!='falloutnv.esm':raise ValueError('Expected FalloutNV.esm')
    result={};version=1.34
    # Skip unrelated records/groups, rather than copying the whole game master.
    with path.open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
        i=0
        while i<len(mm):
            if i+24>len(mm):raise ValueError('Truncated master')
            tag,n=U('<4sI',mm,i);end=i+n+(0 if tag==b'GRUP' else 24)
            if end<=i or end>len(mm):raise ValueError('Invalid master group')
            if tag==b'TES4':
                h=next(walk(mm,i,end)).fields();version=U('<f',h['HEDR'])[0]
            elif tag==b'GRUP' and mm[i+8:i+12]==b'WTHR':
                for r in walk(mm,i,end):
                    if r.typ!='WTHR' or not r.id or r.id>>24 or r.flags&0x20:continue
                    d=r.fields()
                    if len(d.get('NAM0',b''))==240:result[r.id]=r
            i=end
    return result,version

def label(r):return f'{string(r.fields().get("EDID",b""))}  [{r.id:08X}]'
def load_colors(r,layer):
    d=r.fields();a=d['NAM0'];p=d.get('PNAM',b'');result={k:[hexcolor(a[(slot*6+t)*4:]) for t in range(6)] for k,slot in SLOTS.items()}
    result['Cloud tint']=[hexcolor(p[(layer*6+t)*4:]) for t in range(6)] if len(p)==96 else ['#ffffff']*6
    return result

def time_colors(s,hour):
    hour=hour%24
    for (a,i),(b,j) in zip(HOURS,HOURS[1:]):
        if a<=hour<b:
            t=(hour-a)/(b-a);return {k:tuple(round(x+(y-x)*t) for x,y in zip(rgb(v[i]),rgb(v[j]))) for k,v in s['colors'].items()}
    raise AssertionError('hour')

def blend(a,b,t):return tuple(round(x+(y-x)*t) for x,y in zip(a,b))

def star_map(s,w=1024,h=512):
    rng=random.Random(s['star_seed']);data=bytearray(w*h)
    for i in range(s['star_count']):
        x=rng.randrange(w);y=rng.randrange(h)
        if rng.random()<s['galaxy']/100:
            y=int((h*.5+math.sin(x/w*math.tau)*h*.17+rng.gauss(0,h*.065)))%h
        v=int(50+205*rng.random()**2);idx=y*w+x;data[idx]=max(data[idx],v)
        if v>220:
            for dx,dy in ((0,1),(0,-1),(1,0),(-1,0)):
                j=((y+dy)%h)*w+(x+dx)%w;data[j]=max(data[j],v//4)
    return bytes(data)

def cloud_map(s,w=256,h=256):
    rng=random.Random(s['cloud_seed']);layers=[]
    for n,weight in ((4,.48),(8,.27),(16,.15),(32,.10)):
        layers.append((n,weight,[rng.random() for _ in range(n*n)]))
    def sample(x,y,n,grid):
        a=x*n/w;b=y*n/h;i=int(a);j=int(b);u=a-i;v=b-j;u=u*u*(3-2*u);v=v*v*(3-2*v)
        def g(i,j):return grid[(j%n)*n+i%n]
        return (g(i,j)*(1-u)+g(i+1,j)*u)*(1-v)+(g(i,j+1)*(1-u)+g(i+1,j+1)*u)*v
    threshold=1-s['coverage']/100
    if s['coverage']==0:return bytes(w*h)
    return bytes(round(255*max(0,min(1,(sum(weight*sample(x,y,n,g) for n,weight,g in layers)-threshold)*4))) for y in range(h) for x in range(w))

def dds_luma(data,w,h,cloud=False):
    """Uncompressed 32-bit BGRA DDS, with alpha mask and full mip chain."""
    if len(data)!=w*h or not w or not h:raise ValueError('Invalid texture dimensions')
    levels=[];a=data;ww=w;hh=h
    while True:
        pix=bytearray(ww*hh*4)
        for i,v in enumerate(a):pix[i*4:i*4+4]=bytes((255,255,255,v)) if cloud else bytes((v,v,v,v))
        levels.append(pix)
        if ww==hh==1:break
        nw=max(1,ww//2);nh=max(1,hh//2)
        a=bytes(round(sum(a[min(hh-1,y*2+dy)*ww+min(ww-1,x*2+dx)] for dy in (0,1) for dx in (0,1))/4) for y in range(nh) for x in range(nw));ww,hh=nw,nh
    header=P('<7I',124,0x2100f,h,w,w*4,0,len(levels))+b'\0'*44+P('<8I',32,0x41,0,32,0xff0000,0xff00,0xff,0xff000000)+P('<5I',0x401008,0,0,0,0)
    return b'DDS '+header+b''.join(levels)

def build_plugin(s,records,version):
    validate(s)
    if not s['weather']:raise ValueError('Select at least one vanilla weather to override')
    out=[]
    for i in s['weather']:
        if i not in records:raise ValueError(f'Weather {i:08X} no longer exists in the loaded master')
        r=records[i];parts=[];seen=set()
        for k,v in fields(r.data()):
            if k=='NAM0':
                if len(v)!=240 or k in seen:raise ValueError('Unexpected NAM0 format')
                a=bytearray(v)
                for key,slot in SLOTS.items():
                    for t,c in enumerate(s['colors'][key]):off=(slot*6+t)*4;a[off:off+3]=bytes(rgb(c))
                v=bytes(a)
            elif k=='PNAM' and len(v)==96:
                a=bytearray(v)
                for t,c in enumerate(s['colors']['Cloud tint']):off=(s['cloud_layer']*6+t)*4;a[off:off+3]=bytes(rgb(c))
                v=bytes(a)
            elif k==CLOUD_TAGS[s['cloud_layer']] and s['cloud_texture']:
                if not string(v):raise ValueError('Selected cloud layer has no existing texture; choose an active layer in '+label(r))
                v=z('sky\\nvfmt\\'+s['name']+'_cloud.dds')
            seen.add(k);parts.append((k,v))
        if 'NAM0' not in seen:raise ValueError('Missing weather colors')
        if s['cloud_texture'] and (CLOUD_TAGS[s['cloud_layer']] not in seen or len(r.fields().get('PNAM',b''))!=96):raise ValueError('Selected weather does not support this cloud layer')
        out.append(record('WTHR',r.id,parts,r.flags&~COMP,r.version))
    body=group(0,'WTHR',*out);head=record('TES4',0,[('HEDR',P('<fII',version,node_count(body),0x800)),('CNAM',z('FTT ModTool')),('SNAM',z('Sky Studio weather overrides')),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))]);return head+body

def export_zip(s,records,version,path):
    s=export_settings(s);path=Path(path);blob=build_plugin(s,records,version) if s['weather'] else None
    if blob is None and not s['stars_texture']:raise ValueError('Select weather records or enable the standalone star texture')
    if s['cloud_texture'] and not blob:raise ValueError('Cloud textures need selected weather records')
    entries={}
    if blob:entries[s['name']+'.esp']=blob
    if s['cloud_texture']:entries['textures/sky/nvfmt/'+s['name']+'_cloud.dds']=dds_rgba(s['cloud_import']) if s['cloud_import'] else dds_luma(cloud_map(s),256,256,True)
    if s['stars_texture']:entries['textures/sky/skystars.dds']=dds_rgba(s['star_import']) if s['star_import'] else dds_luma(star_map(s),1024,512)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,suffix='.zip',delete=False) as f:tmp=Path(f.name)
        with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED) as f:
            for k,v in entries.items():f.writestr(k,v)
        with zipfile.ZipFile(tmp) as f:
            if f.testzip() is not None:raise ValueError('Corrupt ZIP')
        os.replace(tmp,path)
    finally:
        if tmp:tmp.unlink(missing_ok=True)
    return list(entries)
