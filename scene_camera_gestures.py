"""Common camera-only gestures; never mutate selected project objects."""
import math

def pan(camera,dx,dy):
    if not getattr(camera,'unbounded',False):return camera.pan(dx,dy)
    c,s,sp,_=camera.axes();r=-dx/camera.scale;f=dy/camera.scale/math.copysign(max(.2,abs(sp)),sp)
    camera.x+=r*c-f*s;camera.y+=r*s+f*c

def zoom(camera,factor,maximum,point=None):
    camera.zoom=max(.45,min(maximum,camera.zoom*factor))
    if point:
        x,y,z,sx,sy=point;px,py,_=camera.project(x,y,z);pan(camera,sx-px,sy-py)

def wheel(camera,event,maximum,factor=1.22):
    # Anchor to the camera focal plane if no actual surface pick is available.
    x,y=event.x,event.y;o,d=camera.ray(x,y)
    t=(camera.z-o[2])/d[2];p=tuple(a+b*t for a,b in zip(o,d))
    zoom(camera,factor if getattr(event,'num',0)==4 or getattr(event,'delta',0)>0 else 1/factor,maximum,(*p,x,y))

def geck_step(camera,held,previous,event,maximum):
    kind='pan' if 'space' in held else 'orbit' if 'shift' in held else 'zoom' if 'v' in held else None
    if not kind:return False
    if previous:
        dx,dy=event.x-previous[0],event.y-previous[1]
        if kind=='pan':pan(camera,dx,dy)
        elif kind=='orbit':camera.orbit(dx,dy)
        else:zoom(camera,math.exp(max(-2,min(2,-dy*.012))),maximum)
    return True
