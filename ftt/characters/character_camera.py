"""Preview camera orientation from the head's facial UV landmarks.

No model coordinates, animation tracks or export data are changed. The stock
reference orientation is used when a face cannot be identified confidently.
"""
import math
from statistics import median

DEFAULT_FRONT=180.


def front_yaw(vertices,uvs,fallback=DEFAULT_FRONT):
    if len(vertices)<12 or len(vertices)!=len(uvs):return fallback
    # Human face atlases place the central face near U=.5, and the nose and
    # cheeks near the vertical middle. The symmetric V band also handles
    # upside-down V conventions. Ignore ear/scalp islands and outer seams.
    groups=[[],[],[]]
    for p,(u,v) in zip(vertices,uvs):
        if not .34<=v<=.66:continue
        if .25<=u<=.43:groups[0].append(p)
        elif .45<=u<=.55:groups[1].append(p)
        elif .57<=u<=.75:groups[2].append(p)
    if min(map(len,groups))<3:return fallback
    centers=[tuple(median(p[i] for p in g) for i in range(3)) for g in groups]
    left,middle,right=centers
    dx,dy=right[0]-left[0],right[1]-left[1]
    width=math.hypot(dx,dy)
    span=max(max(p[i] for p in vertices)-min(p[i] for p in vertices) for i in (0,1))
    if span<=1e-6 or width<.18*span:return fallback
    nx,ny=-dy/width,dx/width
    # Resolve the sign using the face's central projection relative to its
    # cheeks, then the overall head. Require consistent evidence when both
    # measurements have meaningful separation.
    cheek=((left[0]+right[0])/2,(left[1]+right[1])/2)
    projection=lambda p:p[0]*nx+p[1]*ny
    nose=projection(middle)-projection(cheek)
    projections=[projection(p) for p in vertices]
    center=(max(projections)+min(projections))/2
    forward=projection(middle)-center
    if abs(forward)<.075*span:return fallback
    if abs(nose)>.035*span and nose*forward<0:return fallback
    if forward<0:nx,ny=-nx,-ny
    yaw=math.degrees(math.atan2(nx,-ny))%360
    # Ordinary reference heads are axis-aligned; slight facial asymmetry
    # should not turn a front preset into an oblique view.
    cardinal=round(yaw/90)*90
    return float(cardinal%360) if abs(yaw-cardinal)<=15 else yaw


def mesh_front(mesh,fallback=DEFAULT_FRONT):
    if mesh is None:return fallback
    span=getattr(mesh,'preview_head_range',None)
    if span is None:return fallback
    start,count=span
    if count<=0 or start<0 or start+count>len(mesh.vertices):return fallback
    return front_yaw(mesh.vertices[start:start+count],mesh.uvs[start:start+count],fallback)


def offset_value(value):
    try:
        angle=float(value)
        return angle%360 if math.isfinite(angle) else 0.
    except (ValueError,TypeError):return 0.
