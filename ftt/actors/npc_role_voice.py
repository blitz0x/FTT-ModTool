"""Optional recordings for generated NPC dialogue; native INFO identities are reused."""
from copy import deepcopy

def lines(d):
    r=d.get('merchant')
    if r:yield 'merchant',r['topic'],r['response']
    r=d.get('companion')
    if r:
        for k,v in r['lines'].items():yield 'companion:'+k,r[k],v[1]
    for k,v in d.get('services',{}).get('entries',{}).items():yield 'service:'+k,v['topic'],v['response']

def merge_recordings(d,*sources):
    available={k for k,_,_ in lines(d)};out={k:deepcopy(v) for source in sources for k,v in source.items() if k in available}
    if out:d['role_voice']=out
    else:d.pop('role_voice',None)

def topics(d,key):
    for kind,tid,response in lines(d):
        if kind in d.get('role_voice',{}):yield tid,dict(name=kind,response=response,speaker=kind,voice_audio=d['role_voice'][kind])

def validate(d):
    from ftt.narrative.dialogue_voice import raw_audio
    data=d.get('role_voice',{})
    if not isinstance(data,dict) or set(data)-{k for k,_,_ in lines(d)}:raise ValueError('Invalid NPC role voice recordings')
    for _,topic in topics(d,None):raw_audio(topic)

def edit(owner,recordings,kind,response,changed=lambda:None):
    from ftt.narrative.dialogue_voice_ui import VoiceDialog
    topic=dict(response=response,speaker=kind)
    if kind in recordings:topic['voice_audio']=deepcopy(recordings[kind])
    def apply():
        if 'voice_audio' in topic:recordings[kind]=topic['voice_audio']
        else:recordings.pop(kind,None)
        changed()
    return VoiceDialog(owner,topic,apply)
