"""Non-destructive proportional deformation field shared by preview, OBJ and experimental NIF bake."""
import math, json
from pathlib import Path

# Anatomical bands use the FULL stature (feet to crown), not the body NIF's
# feet-to-neck extent. Compact supports keep waist and hip/thigh edits separate.
SLIDERS={'Shoulders':(.815,.065),'Chest':(.745,.065),'Bust size':(.735,.085),'Waist':(.615,.055),'Hips':(.515,.065),'Thighs':(.355,.125),'Calves':(.165,.115),'Abdomen depth':(.58,.085),'Glute depth':(.49,.075)}
SLIDER_LABELS={'Chest':'Chest width'}
# Existing controls retain their exact field for backward compatibility.
LEGACY_FACE_SLIDERS={'Jaw width':(.22,.23),'Cheek width':(.48,.24),'Forehead width':(.78,.24),'Face depth':(.48,.45)}
# Approximate chin-to-crown landmarks. Positive Y is anterior in the reference
# coordinate convention; each new control is gated by anterior and lateral
# falloff. Values are calibrated per mesh using Influence & protection.
FACE_GROUPS={
    'Overall / jaw':{'Jaw width':(.22,.23),'Cheek width':(.48,.24),'Forehead width':(.78,.24),'Face depth':(.48,.45),'Jaw definition':(.22,.16),'Chin width':(.14,.11),'Chin height':(.14,.12),'Chin projection':(.15,.13),'Cheek fullness':(.47,.17),'Cheekbone height':(.51,.17)},
    'Nose':{'Nose width':(.40,.16),'Nose length':(.43,.19),'Nose bridge':(.53,.16),'Nose tip':(.39,.12)},
    'Eyes / brows':{'Eye size':(.57,.14),'Eye spacing':(.57,.15),'Eye height':(.57,.15),'Eye angle':(.57,.14),'Brow height':(.69,.13),'Brow spacing':(.69,.14),'Brow angle':(.69,.13)},
    'Mouth':{'Lip width':(.28,.12),'Lip fullness':(.28,.10),'Mouth height':(.28,.13),'Lip projection':(.28,.12)}
}
FACE_SLIDERS={k:v for group in FACE_GROUPS.values() for k,v in group.items()}
FACE_TARGETS={
    'Jaw definition':('side',.60,.44),'Chin width':('center',0,.42),'Chin height':('center',0,.45),'Chin projection':('center',0,.45),
    'Cheek fullness':('side',.60,.42),'Cheekbone height':('side',.60,.38),
    'Nose width':('center',0,.36),'Nose length':('center',0,.32),'Nose bridge':('center',0,.27),'Nose tip':('center',0,.29),
    'Eye size':('side',.43,.35),'Eye spacing':('side',.43,.38),'Eye height':('side',.43,.38),'Eye angle':('side',.43,.35),
    'Brow height':('side',.43,.43),'Brow spacing':('side',.43,.43),'Brow angle':('side',.43,.43),
    'Lip width':('center',0,.60),'Lip fullness':('center',0,.60),'Mouth height':('center',0,.60),'Lip projection':('center',0,.60),
}


ALL_SLIDERS=SLIDERS|FACE_SLIDERS
# Extend the available range without changing existing saved slider values.
SHAPE_LIMIT=200.0

def validated_regions(regions):
    """Optional overrides in normalized reference stature/head coordinates."""
    if not isinstance(regions,dict) or len(regions)>len(ALL_SLIDERS):raise ValueError('Invalid shape regions')
    result={}
    for name,pair in regions.items():
        if name not in ALL_SLIDERS or not isinstance(pair,(tuple,list)) or len(pair)!=2:raise ValueError('Unknown shape region')
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in pair):raise ValueError('Invalid shape region dimensions')
        center,width=map(float,pair)
        if not 0<=center<=1 or not .015<=width<=.45:raise ValueError('Region center must be 0–100%; half-width 1.5–45%')
        if (center,width)!=ALL_SLIDERS[name]:result[name]=[center,width]
    return result

def validated_masks(masks):
    if not isinstance(masks,list) or len(masks)>16:raise ValueError('Invalid protection bands (maximum 16)')
    result=[]
    for m in masks:
        if not isinstance(m,(tuple,list)) or len(m)!=3 or m[0] not in ('Body','Face'):raise ValueError('Invalid protection band')
        c,w=m[1:]
        if any(type(v) not in (float,int) or not math.isfinite(v) for v in (c,w)) or not 0<=c<=1 or not .015<=w<=.45:raise ValueError('Invalid protection band dimensions')
        result.append([m[0],float(c),float(w)])
    return result

def shape_settings(character):
    return getattr(character,'shape_regions',{}),getattr(character,'shape_masks',[])

def preset(values,regions,masks):
    if not isinstance(values,dict) or any(k not in ALL_SLIDERS or type(v) not in (int,float) or not math.isfinite(v) or abs(v)>SHAPE_LIMIT for k,v in values.items()):raise ValueError('Invalid shape slider values')
    return {'format':'NVFMT-shape-preset-1','sliders':{k:float(v) for k,v in values.items() if v},'regions':validated_regions(regions),'masks':validated_masks(masks)}

def read_preset(path):
    p=Path(path)
    if p.stat().st_size>65536:raise ValueError('Shape preset exceeds 64 KiB')
    d=json.loads(p.read_text(encoding='utf-8'))
    if not isinstance(d,dict) or d.get('format')!='NVFMT-shape-preset-1':raise ValueError('Not a ModTool shape preset')
    return preset(d['sliders'],d.get('regions',{}),d.get('masks',[]))


def bounds(vertices):
    return tuple((min(v[i] for v in vertices),max(v[i] for v in vertices)) for i in range(3))


def influence(t,center,width):
    # Compact, smooth support; preserve neck/ankle seams.
    x=abs(t-center)/width
    return (1-x*x)**2 if x<1 else 0.


def clamp01(x):return max(0.,min(1.,x))

def smooth(x):
    x=clamp01(x);return x*x*(3-2*x)



def face_chin(vertices, head_mesh=None):
    """Find a chin-to-crown origin rather than treating the neck seam as the chin.

    Positive Y is anterior. Prefer paired real eyelid loops, and use a central
    sagittal profile to detect the neck-to-chin transition on closed meshes.
    Sparse/non-human geometry retains the uncalibrated reference bounds.
    """
    b=bounds(vertices);lo,hi=b[2];h=hi-lo;w=b[0][1]-b[0][0];d=b[1][1]-b[1][0]
    if min(h,w,d)<=1e-5:return lo,'head bounds (uncalibrated)'
    cx=sum(b[0])/2
    # Estimate the forward silhouette only near the midline. Ears and rear
    # neck geometry must not determine the origin of facial regions.
    bins=[[] for _ in range(32)]
    for x,y,z in vertices:
        if abs(x-cx)<=w*.18:bins[min(31,max(0,int((z-lo)/h*32)))].append((z,y))
    profile=[]
    for i,items in enumerate(bins):
        if items:
            z,y=max(items,key=lambda p:p[1]);profile.append((i,z,y))
    neck=[y for i,z,y in profile if i<=5];lower=[y for i,z,y in profile if 6<=i<=15]
    chin=None
    if len(neck)>=3 and len(lower)>=4:
        base=sorted(neck)[len(neck)//2];peak=max(lower);gain=peak-base
        if gain>=d*.18:
            threshold=base+gain*.46
            for j,(i,z,y) in enumerate(profile[:-1]):
                if 4<=i<=13 and y>=threshold and profile[j+1][0]-i<=2 and profile[j+1][2]>=threshold:
                    if j and profile[j-1][2]<threshold and i-profile[j-1][0]<=3:
                        _,z0,y0=profile[j-1];z=z0+(z-z0)*(threshold-y0)/(y-y0)
                    if .10<=(z-lo)/h<=.42:chin=z
                    break
    if head_mesh is not None and head_mesh.faces:
        # Use real topology, never the eye attachment fallback (which itself
        # estimates positions from the head bounds).
        from ftt.characters.character_preview import eye_socket
        left,right=eye_socket(head_mesh,-1),eye_socket(head_mesh,1)
        if left and right and abs(left[2]-right[2])<=h*.045 and abs(left[1]-right[1])<=d*.12:
            eye_z=(left[2]+right[2])/2
            eye_chin=(eye_z-.57*hi)/.43
            # The existing defaults describe a chin-to-crown face. Anchor
            # their eye band to the measured eyelids when plausible.
            if lo+.08*h<=eye_chin<=lo+.42*h and (chin is None or abs(chin-eye_chin)<=h*.13):
                return eye_chin,'paired eyelid landmarks'
    if chin is not None:return chin,'anterior chin profile'
    return lo,'head bounds (uncalibrated)'


def calibrated_chin(mesh):
    # Reference meshes are immutable during slider editing. Avoid rebuilding
    # the eyelid boundary graph on every preview/overlay refresh.
    if not hasattr(mesh,'_face_chin_calibration'):
        mesh._face_chin_calibration=face_chin(mesh.vertices,mesh)
    return mesh._face_chin_calibration

def neck_protection(mesh):
    """Reference-space guard around the true head rim. No synthetic seam snapping.

    Width is relative to head size. The inner zone covers normal source body/
    outfit offsets; the outer zone smoothly restores ordinary deformation.
    """
    from neck_diagnostics import head_ring
    if hasattr(mesh,'_neck_protection'):return mesh._neck_protection
    try:
        ring=[mesh.vertices[i] for i in head_ring(mesh.vertices,mesh.faces)]
        h=max(v[2] for v in mesh.vertices)-min(v[2] for v in mesh.vertices)
        guard=(ring,bounds(ring),h*.045,h*.12)
    except (ValueError,IndexError,TypeError):guard=None
    mesh._neck_protection=guard
    return guard


def neck_weight(vertex,guard):
    if guard is None:return 1.
    ring,limits,inner,outer=guard
    if any(v<lo-outer or v>hi+outer for v,(lo,hi) in zip(vertex,limits)):return 1.
    from neck_diagnostics import segment_distance
    d=min(segment_distance(vertex,a,b) for a,b in zip(ring,ring[1:]+ring[:1]))
    return smooth((d-inner)/(outer-inner))


class ShapeFrame:
    """One continuous reference-space field per assembly, not per submesh.
    Leg centers are estimated from the actual reference body cross-sections.
    No skeleton or runtime morph is implied.
    """
    def __init__(self,vertices,face=False,head_vertices=None,regions=None,masks=None,strokes=None,face_origin=None,neck_guard=None):
        self.regions=validated_regions(regions or {});self.masks=validated_masks(masks or [])
        self.b=bounds(vertices);self.face=face;self.neck_guard=neck_guard
        self.cx=sum(self.b[0])/2;self.cy=sum(self.b[1])/2
        self.lo,self.hi=self.b[2];self.height=self.hi-self.lo
        self.body_top=self.hi
        self.reference_lo=self.lo;self.reference_height=self.height
        self.calibration='full stature' if not face else 'head bounds (uncalibrated)'
        if face and self.height>1e-6:
            self.lo,self.calibration=face_origin if face_origin is not None else face_chin(vertices)
            self.height=self.hi-self.lo
        if not face and self.height>1e-6:
            # Body geometry normally stops at the neck. Trust an aligned head,
            # not a head mesh at the origin or an unrelated/outlier attachment.
            crown=max((v[2] for v in head_vertices or []),default=self.body_top)
            if self.body_top < crown <= self.lo+self.height*1.35:
                self.hi=crown
            else:
                self.hi=self.lo+self.height/.86
            self.height=self.hi-self.lo
        self.half=max(1e-6,(self.b[0][1]-self.b[0][0])/2)
        from sculpt import Field,validate
        self.sculpt=Field(validate(strokes or []),'Face' if face else 'Body',self.cx)
        self.centers={};self.torso=self.half;self.chest_depth=0.;self.chest_mid=self.cy
        if not face and self.height>1e-6:
            waist=[abs(x-self.cx) for x,y,z in vertices if .585<=(z-self.lo)/self.height<=.65]
            # At waist height an A-pose can include hands. Use a robust inner percentile.
            if waist:self.torso=max(self.half*.14,min(self.half,sorted(waist)[int(.7*(len(waist)-1))]))
            chest=[y for x,y,z in vertices if .70<=(z-self.lo)/self.height<=.78 and abs(x-self.cx)<=self.torso*1.15]
            if chest:
                front,back=min(chest),max(chest);self.chest_depth=back-front;self.chest_mid=(front+back)/2
            for sign in (-1,1):
                bins=[[] for _ in range(21)]
                for x,y,z in vertices:
                    t=(z-self.lo)/self.height
                    if 0<=t<=.5 and (x-self.cx)*sign>0:bins[min(20,round(t*40))].append((x,y))
                samples=[]
                for i,items in enumerate(bins):
                    if items:samples.append((i/40,(min(x for x,y in items)+max(x for x,y in items))/2,(min(y for x,y in items)+max(y for x,y in items))/2))
                self.centers[sign]=samples
    def leg_center(self,t,sign):
        samples=self.centers.get(sign,[])
        if not samples:return self.cx,self.cy
        if t<=samples[0][0]:return samples[0][1:]
        for a,b in zip(samples,samples[1:]):
            if t<=b[0]:
                w=smooth((t-a[0])/(b[0]-a[0]));return (a[1]+w*(b[1]-a[1]),a[2]+w*(b[2]-a[2]))
        return samples[-1][1:]
    def zone(self,name):return self.regions.get(name,ALL_SLIDERS[name])
    def factors(self,x,y,z):
        t=(z-self.lo)/max(self.height,1e-6)
        if self.face and self.lo>self.reference_lo:
            # Fade below the estimated chin and at the skull crown; retain
            # the original neck-seam lock while allowing chin controls to act.
            seam=clamp01((z-self.reference_lo)/max(self.reference_height*.10,1e-6))
            edge=seam*smooth((z-self.lo+self.height*.08)/max(self.height*.12,1e-6))*clamp01((1-t)*10)
        else:edge=clamp01(min(t,1-t)*10)
        if not self.face:edge*=smooth((self.body_top-z)/max(self.height*.035,1e-6))
        for scope,c,w in self.masks:
            if scope==('Face' if self.face else 'Body'):
                # Fully lock central half of band; blend to unmasked outside.
                edge*=smooth((abs(t-c)/w-.5)*2)
        edge*=neck_weight((x,y,z),self.neck_guard)
        lateral=1. if self.face else 1-smooth((abs(x-self.cx)-self.torso*1.1)/max(self.torso*.8,self.half*.15))
        return t,edge,lateral
    def region_weight(self,vertex,name,factors=None):
        if self.height<1e-6 or name not in (FACE_SLIDERS if self.face else SLIDERS):return 0.
        x,y,z=vertex;t,edge,lateral=factors if factors is not None else self.factors(x,y,z);c,w=self.zone(name)
        v=influence(t,c,w)*edge
        if self.face:
            if name in LEGACY_FACE_SLIDERS:return v
            _,center,width=FACE_TARGETS[name]
            u=abs(x-self.cx)/self.half
            # Keep the skull/back and ears outside the local face field.
            front=smooth((y-self.cy)/max((self.b[1][1]-self.cy)*.55,1e-6))
            return v*front*influence(u,center,width)*smooth((1-u)/.10)
        if name in ('Thighs','Calves'):return v
        if name=='Bust size':
            if self.chest_depth<=1e-6:return 0.
            u=abs(x-self.cx)/max(self.torso,1e-6)
            return v*lateral*smooth((y-self.chest_mid)/(self.chest_depth*.5))*(.72+.28*smooth(u/.45))*(1-smooth((u-.55)/.75))
        if name in ('Abdomen depth','Glute depth'):
            direction=1 if name=='Abdomen depth' else -1
            return v*lateral*smooth(direction*(y-self.cy)/max(self.chest_depth*.5,self.height*.025))
        return v*lateral
    def deform(self,vertices,values,sculpt=True):
        if self.height<1e-6 or not (any(values.values()) or self.sculpt.ops):return list(vertices)
        sliders=FACE_SLIDERS if self.face else SLIDERS
        weights=[(name,max(-SHAPE_LIMIT,min(SHAPE_LIMIT,float(values[name])))*.0025) for name in sliders if values.get(name,0)]
        out=[]
        for x,y,z in vertices:
            t,edge,lateral=self.factors(x,y,z)
            if edge<=0:out.append((x,y,z));continue
            dx=dy=dz=0.
            for name,weight in weights:
                v=weight*self.region_weight((x,y,z),name,(t,edge,lateral))
                if not v:continue
                if self.face:
                    if name=='Face depth':dy+=(y-self.cy)*v
                    elif name in LEGACY_FACE_SLIDERS:dx+=(x-self.cx)*v
                    else:
                        # Local directional deformation, applied in one common
                        # head frame to skin and supported face attachments.
                        h=self.height;u=x-self.cx;side=1 if u>=0 else -1
                        eye_x=self.cx+side*self.half*.43
                        center_z=self.lo+self.zone(name)[0]*h
                        if name in ('Nose width','Chin width','Lip width'):dx+=u*v
                        elif name in ('Eye spacing','Brow spacing'):dx+=side*h*.09*v
                        elif name=='Eye size':dx+=(x-eye_x)*v;dz+=(z-center_z)*v
                        elif name in ('Eye angle','Brow angle'):dz+=side*(x-eye_x)*v
                        elif name in ('Eye height','Brow height','Mouth height','Cheekbone height'):dz+=h*.10*v
                        elif name=='Nose length':dz-=h*.13*v
                        elif name=='Chin height':dz-=h*.10*v
                        elif name=='Lip fullness':dz+=(z-center_z)*v;dy+=h*.035*v
                        elif name=='Jaw definition':dx+=side*h*.08*v;dy+=h*.025*v
                        else:dy+=h*.12*v
                elif name=='Bust size':
                    dy+=v*min(self.chest_depth*.72,self.height*.072)
                elif name in ('Abdomen depth','Glute depth'):
                    dy+=v*min(max(self.chest_depth,self.height*.05)*.65,self.height*.06)*(1 if name=='Abdomen depth' else -1)
                elif name in ('Thighs','Calves'):
                    # Widen each leg about its own center, not the body's midline.
                    # Blend the two fields near the center to avoid a discontinuity.
                    lc=self.leg_center(t,-1);rc=self.leg_center(t,1)
                    blend=smooth(.5+(x-self.cx)/max(self.torso*.35,1e-6))
                    lx=lc[0]+blend*(rc[0]-lc[0]);ly=lc[1]+blend*(rc[1]-lc[1])
                    dx+=(x-lx)*v;dy+=(y-ly)*v*.55
                else:
                    dx+=(x-self.cx)*v;dy+=(y-self.cy)*v*.4
            out.append(self.sculpt.apply((x,y,z),(x+dx,y+dy,z+dz),edge) if sculpt and self.sculpt.ops else (x+dx,y+dy,z+dz))
        return out


def deform_vertices(vertices,values,face=False):
    if not vertices:return []
    return ShapeFrame(vertices,face).deform(vertices,values)


def is_body(piece):return piece.label in ('Upper body','Left hand','Right hand') or piece.label.startswith('Inventory outfit:')


def shape_frames(pieces,regions=None,masks=None,strokes=None):
    body=[v for p in pieces if p.label=='Upper body' or p.label.startswith('Inventory outfit:') for v in p.mesh.vertices]
    heads=[p.mesh for p in pieces if p.label=='Head'];head=[v for mesh in heads for v in mesh.vertices]
    origin=calibrated_chin(heads[0]) if len(heads)==1 and head else None
    guard=neck_protection(heads[0]) if len(heads)==1 and head else None
    return (ShapeFrame(body,head_vertices=head,regions=regions,masks=masks,strokes=strokes,neck_guard=guard) if body else None,ShapeFrame(head,True,regions=regions,masks=masks,strokes=strokes,face_origin=origin,neck_guard=guard) if head else None)


def sculptable(piece):
    return is_body(piece) or piece.label in ('Head','Ears','Mouth','Lower teeth','Upper teeth','Tongue','Left eye','Right eye')


def piece_vertices(piece,values,frames=None):
    if frames is None:frames=shape_frames([piece])
    frame=frames[0] if is_body(piece) else frames[1]
    # Hair/head parts are not written by the private-race NIF exporter.
    # Do not show them deformed by sliders when the exported version is unchanged.
    return frame.deform(piece.mesh.vertices,values) if frame and sculptable(piece) else list(piece.mesh.vertices)

def export_obj(path,pieces,values,regions=None,masks=None,strokes=None):
    """Preview-only OBJ, retaining indices and UVs, not a skinned game mesh."""
    pieces=list(pieces);frames=shape_frames(pieces,regions,masks,strokes);p=Path(path)
    if p.suffix.lower()!='.obj':raise ValueError('Choose an OBJ file')
    with p.open('w',encoding='utf-8',newline='\n') as f:
        f.write('# FTT ModTool proportional preview. Not a game-ready skinned NIF.\n');offset=1
        for piece in pieces:
            m=piece.mesh;verts=piece_vertices(piece,values,frames)
            f.write('o '+''.join(c if c.isalnum() else '_' for c in piece.label)+'\n')
            for x,y,z in verts:f.write(f'v {x:.8g} {y:.8g} {z:.8g}\n')
            for u,v in m.uvs if len(m.uvs)==len(verts) else [(0,0)]*len(verts):f.write(f'vt {u:.8g} {1-v:.8g}\n')
            for tri in m.faces:f.write('f '+' '.join(f'{j+offset}/{j+offset}' for j in tri)+'\n')
            offset+=len(verts)
