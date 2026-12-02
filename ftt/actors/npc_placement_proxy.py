"""Small stand-in human mesh for draft placement; feet at Z=0, front +Y."""
import math
from functools import lru_cache
from meshes import Mesh

@lru_cache(maxsize=1)
def human_proxy():
    vertices=[];faces=[];colors=[]
    def shape(x,y,z,rx,ry,rz,color):
        # Low-poly ellipsoid, without degenerate pole triangles.
        n=10;base=len(vertices);vertices.append((x,y,z-rz));colors.append(color)
        for j in range(1,6):
            a=-math.pi/2+j*math.pi/6
            for i in range(n):
                t=i*math.tau/n;vertices.append((x+rx*math.cos(a)*math.cos(t),y+ry*math.cos(a)*math.sin(t),z+rz*math.sin(a)));colors.append(color)
        top=len(vertices);vertices.append((x,y,z+rz));colors.append(color)
        for i in range(n):
            k=(i+1)%n;faces.append((base,base+1+k,base+1+i))
            for j in range(4):
                a=base+1+j*n+i;b=base+1+j*n+k;faces.extend(((a,b,b+n),(a,b+n,a+n)))
            faces.append((top,base+1+4*n+i,base+1+4*n+k))
    jacket=(.66,.75,.80);pants=(.37,.46,.53);skin=(.84,.74,.59);boot=(.27,.32,.36)
    for x in (-9,9):
        shape(x,4,6,8,14,6,boot);shape(x,0,26,7,8,23,pants);shape(x,0,56,9,10,22,pants)
    shape(0,0,75,20,12,16,pants);shape(0,0,99,23,13,27,jacket)
    for x in (-25,25):
        shape(x,0,106,8,9,17,jacket);shape(x*1.12,0,82,6,7,15,jacket);shape(x*1.13,1,66,5,6,8,skin)
    shape(0,0,125,7,7,8,skin);shape(0,0,143,12,12,16,skin);shape(0,12,143,3,4,4,skin)
    m=Mesh(vertices,faces);m.colors=colors;return m
