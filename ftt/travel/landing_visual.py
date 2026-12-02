"""Shared door-landing geometry and canvas overlays (not collision simulation)."""
import math

COLOR='#76e8c0'

def transform(x,y,z,angle,distance,turn=0):
    a=math.radians(angle)
    return (x+distance*math.sin(a),y-distance*math.cos(a),z+8,0.,0.,math.radians(angle+turn))

def draw_marker(canvas,project,door,arr,tag='door-landing',label='Player lands here'):
    x,y=project(*door[:3])[:2];px,py=project(*arr[:3])[:2]
    a=arr[5];fx,fy=project(arr[0]+math.sin(a)*96,arr[1]+math.cos(a)*96,arr[2])[:2]
    dx,dy=fx-px,fy-py;n=math.hypot(dx,dy)
    if n<.001:dx,dy,n=0,-1,1
    canvas.create_line(x,y,px,py,fill=COLOR,dash=(4,3),width=2,tags=tag)
    canvas.create_oval(px-5,py-5,px+5,py+5,fill=COLOR,outline='#15232a',width=1,tags=tag)
    canvas.create_line(px,py,px+dx/n*29,py+dy/n*29,fill=COLOR,width=2,arrow='last',tags=tag)
    if label:canvas.create_text(px+9,py+11,text=label,anchor='nw',fill=COLOR,tags=tag)

def local_preview(canvas,door,arr,objects=(),title='Arrival at this door',show_coordinates=True,projection=None):
    canvas.delete('all');width=canvas.winfo_width();height=canvas.winfo_height();x,y,z,a=door
    if width<80 or height<60:return
    span=max(220,math.hypot(arr[0]-x,arr[1]-y)*1.45);scale=min((width-30)/(2*span),(height-42)/(2*span));cx=width/2;cy=height/2
    if projection:cx,cy,scale=projection
    # Light spatial grid, not collision geometry.
    step=128*scale
    if step>=12:
        for i in range(-int(width/step)-1,int(width/step)+2):
            xx=cx+i*step;canvas.create_line(xx,0,xx,height,fill="#202b35")
        for i in range(-int(height/step)-1,int(height/step)+2):
            yy=cy+i*step;canvas.create_line(0,yy,width,yy,fill="#202b35")
    def p(xx,yy,zz=0):return cx+(xx-x)*scale,cy-(yy-y)*scale
    canvas.create_text(7,5,text=title,anchor='nw',fill='#d2dbe4')
    for o in objects:
        ox,oy=p(o['x'],o['y'])
        if 4<ox<width-4 and 20<oy<height-4:canvas.create_oval(ox-2,oy-2,ox+2,oy+2,fill='#77838f',outline='')
    dx,dy=math.cos(math.radians(a)),math.sin(math.radians(a));half=17
    canvas.create_line(cx-dx*half,cy-dy*half,cx+dx*half,cy+dy*half,fill='#e8c081',width=5)
    draw_marker(canvas,p,door,arr,label='')
    if show_coordinates:canvas.create_text(width-6,height-5,anchor='se',fill=COLOR,text=f'X {arr[0]:.0f}  Y {arr[1]:.0f}  Z {arr[2]:.1f}  ·  {math.degrees(arr[5])%360:.0f}°')

    return cx,cy,scale
