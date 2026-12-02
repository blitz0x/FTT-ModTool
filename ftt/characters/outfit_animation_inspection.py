"""Bounded, read-only inspection of a single native clip, with a reviewable worst pose."""
from dataclasses import dataclass
from math import isfinite
from native_animation import load_rig, bind_comparison, comparison_pose, UnsafePose
from ftt.characters.outfit_inspection import snapshot, inspect, strain
from meshes import MeshLibrary

@dataclass
class Sample:
    time: float
    reports: tuple = ()
    error: str = ''

@dataclass
class ClipReport:
    label: str
    duration: float
    samples: list
    worst: int | None
    worst_meshes: tuple
    unsupported: int = 0


def scan_clip(bases,rig,label,weights,count=12,in_place=True,cancel=None,progress=None):
    count=int(count)
    if not 2<=count<=24:raise ValueError('Choose 2–24 animation samples.')
    duration=rig.clip.duration
    if not isfinite(duration) or duration<=0:raise ValueError('Invalid animation duration.')
    refs=tuple(map(snapshot,bases));samples=[];worst=None;worst_meshes=();rank=None
    for i in range(count):
        if cancel is not None and cancel.is_set():raise ValueError('Inspection canceled.')
        t=duration*i/(count-1)
        if progress:progress((i+1,count))
        try:frames=tuple(comparison_pose(rig,bases,weights,t,in_place,True))
        except UnsafePose as exc:
            samples.append(Sample(t,error=str(exc)));continue
        reports=[]
        for ref,frame in zip(refs,frames):
            posed=snapshot(frame);r=inspect(posed,cancel);strain(ref,posed,r,cancel);reports.append(r)
        a,b=reports;sample=Sample(t,tuple(reports));samples.append(sample)
        # Rank measured edited issues first; partial samples never imply clean fit.
        key=(b.crossed,b.stretched,max(0,b.crossed-a.crossed),int(b.complete))
        if rank is None or key>rank:rank=key;worst=i;worst_meshes=frames
        # Keep marker locations only for the chosen frame. Counts remain for all.
        if i!=worst:
            for r in sample.reports:r.points=[];r.stretch_points=[];r.hits=[]
        if worst==i:
            for old in samples[:-1]:
                for r in old.reports:r.points=[];r.stretch_points=[];r.hits=[]
    return ClipReport(label,duration,samples,worst,worst_meshes,len(rig.clip.skipped))


def load_scan(bases,root,female,path,asset_path,count,in_place,cancel,progress=None):
    if cancel.is_set():raise ValueError('Inspection canceled.')
    rig,label,_=load_rig(MeshLibrary(root),female,path=asset_path,external=path)
    weights=bind_comparison(rig,bases)
    return scan_clip(bases,rig,label,weights,count,in_place,cancel,progress)
