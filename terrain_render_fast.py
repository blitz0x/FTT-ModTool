"""Optional vectorized terrain preparation; the original scalar path remains available.
Only preview geometry is affected. No changes to saved heights or LAND data.
"""
from array import array
from landscape import swatch
try:
    import numpy as np
except ImportError:
    np=None


def terrain_colors(mesh,color,colors):
    if np is None or not hasattr(color,'terrain_range'):return None
    lo,span=color.terrain_range
    z=np.asarray(mesh.vertices,dtype=np.float64).reshape(-1,3)[:,2]/8
    t=(z-lo)/span
    rgb=np.clip(np.trunc(np.asarray((58.,72.,66.))+t[:,None]*np.asarray((135.,103.,65.))),0,255)
    weights=mesh.paint_weights
    if mesh.material_ids:
        layout=mesh._terrain_layout
        key=tuple((i,tuple(colors.get(i) or swatch(i))) for i in sorted(mesh.material_ids))
        if layout.get('blend_key')!=key:
            remain=np.asarray([255-sum(w.values()) for w in weights],dtype=np.float64)
            added=np.zeros((len(weights),3),dtype=np.float64)
            palette=dict(key)
            for k,w in enumerate(weights):
                for i,v in w.items():added[k]+=np.asarray(palette[int(i)])*v
            layout.update(blend_key=key,blend_remain=remain,blend_added=added)
        rgb=np.clip(np.rint((rgb*layout['blend_remain'][:,None]+layout['blend_added'])/255),0,255)
    return rgb/255


def terrain_shades(mesh):
    if np is None:return None
    v=np.asarray(mesh.vertices,dtype=np.float64).reshape(-1,3)
    layout=mesh._terrain_layout
    if 'face_array' not in layout:layout['face_array']=np.asarray(mesh.faces,dtype=np.intp).reshape(-1,3)
    f=layout['face_array'];norm=np.zeros_like(v)
    if len(f):
        cross=np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]])
        # Accumulate area-weighted triangle normals, matching Renderer.lighting.
        for axis in range(3):
            for corner in range(3):norm[:,axis]+=np.bincount(f[:,corner],weights=cross[:,axis],minlength=len(v))
    length=np.maximum(1e-9,np.sqrt(np.sum(norm*norm,axis=1)))
    return .48+.52*np.abs((norm[:,0]*.35-norm[:,1]*.45+norm[:,2]*.82)/length)


def _array(code,data,dtype):
    out=array(code);out.frombytes(np.asarray(data,dtype=dtype).tobytes());return out


def client_arrays(mesh,shades,exposure):
    if np is None:return None
    n=len(mesh.vertices);static=mesh._terrain_arrays
    if 'uv' not in static:
        static['uv']=_array('f',mesh.uvs if mesh.uvs else np.zeros((n,2)),np.float32)
        static['indices']=_array('I',mesh.faces,np.uint32)
    pos=_array('f',mesh.vertices,np.float32)
    cols=np.empty((n,4),dtype=np.float32)
    cols[:,:3]=np.asarray(getattr(mesh,'colors',[(.9,.9,.9)]*n))*np.asarray(shades)[:,None]/exposure
    cols[:,3]=getattr(mesh,'alphas',1.)
    return pos,static['uv'],_array('f',cols,np.float32),static['indices']
