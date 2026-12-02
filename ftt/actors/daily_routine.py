"""Compile beginner daily plans into the existing project-owned PACK rows.
No additional saved schema, scripts, or engine-specific runtime dependency.
"""
from copy import deepcopy

PRESETS = ('Home and work', 'Home and leisure', 'Stay near home')


def daily_plan(preset, home, work, leisure, sleep_start=22, wake=6,
               work_start=8, work_end=17, leisure_hours=2, services=False):
    """Return disjoint daily windows, including wraparound shifts and sleep.

    Cell-targeted sandbox/wander packages let the engine choose the precise
    furniture/path. Near-spawn packages instead use an explicit radius.
    """
    if preset not in PRESETS:
        raise ValueError('Choose a routine.')
    if any(type(h) is not int or not 0 <= h < 24 for h in (sleep_start,wake,work_start,work_end)):
        raise ValueError('Choose hours between 00:00 and 23:00.')
    if type(leisure_hours) is not int or not 0 <= leisure_hours <= 24:
        raise ValueError('Leisure must be between 0 and 24 hours.')
    def interval(a,b):
        if a==b:raise ValueError('Start and end hours must be different.')
        return [(a+i)%24 for i in range((b-a)%24)]
    slots=[('Sandbox',home,False)]*24
    if preset=='Stay near home':
        slots=[('Wander',home,services)]*24
    else:
        sleep=set(interval(sleep_start,wake))
        for h in sleep:slots[h]=('Sleep',home,False)
        if preset=='Home and work':
            shift=set(interval(work_start,work_end))
            if shift & sleep:raise ValueError('Working and sleeping hours overlap. Adjust either time window.')
            for h in shift:slots[h]=('Work (sandbox)',work,services)
            for i in range(leisure_hours):
                h=(work_end+i)%24
                if h in shift or h in sleep:break
                slots[h]=('Wander',leisure,False)
        else:
            # Leisure follows waking, leaving a distinct home period when possible.
            for i in range(leisure_hours):
                h=(wake+i)%24
                if h in sleep:break
                slots[h]=('Wander',leisure,False)
    def row(h,n):
        activity,target,offers=slots[h]
        return dict(id=None,type=activity,day=-1,hour=h if n<24 else -1,duration=n,
                    target=deepcopy(target),radius=(256 if activity=='Wander' else 512) if target==['spawn'] else 0,
                    services=bool(offers),quest=None,stage=None)
    starts=[h for h in range(24) if slots[h]!=slots[(h-1)%24]]
    if not starts:return [row(0,24)]
    return [row(h,(starts[(i+1)%len(starts)]-h)%24) for i,h in enumerate(starts)]
