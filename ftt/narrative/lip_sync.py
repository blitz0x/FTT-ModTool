"""Approximate English visemes from text and PCM amplitude; native FNV LIP.
Format: NVForever docs/spec-notes/lipsync.md (sections 2 and 3).
No third-party runtime, forced alignment, or proprietary speech data.
"""
import io, math, re, struct, wave
from array import array
import sys

# Index is native phoneme channel. Relative durations, not a forced aligner.
GROUPS={'ch':3,'sh':3,'th':14,'ph':7,'qu':15,'ee':5,'ea':5,'oo':12,'ou':12,'ow':11,'ai':6,'ay':6,'oi':11,'oy':11,'ng':10,'ck':9}
LETTERS={c:i for i,chars in enumerate(('a','', 'bmp','j','dstz','ey','', 'fv','i','kgqcx','nl','o','u','r','','w')) for c in chars}

def tokens(text):
    text=re.sub(r'\[[^]]*\]|<[^>]*>',' ',text.lower());out=[];i=0
    while i<len(text):
        pair=text[i:i+2];c=text[i];i+=1
        if pair in GROUPS:out.append((GROUPS[pair],1.3));i+=1
        elif c in LETTERS:out.append((LETTERS[c],1.4 if c in 'aeiouy' else .75))
        elif c in '.!?,;:':out.append((-1,1.2))
        elif c.isspace() and out and out[-1][0]!=-1:out.append((-1,.35))
    return out or [(0,1.)]

def pack_zeros(data):
    out=bytearray();i=0
    while i<len(data):
        if data[i]:out.append(data[i]);i+=1;continue
        j=i+1
        while j<len(data) and data[j]==0 and j-i<65535:j+=1
        out.extend(struct.pack('<BH',0,j-i));i=j
    return bytes(out)

def generate(raw,text):
    from ftt.narrative.dialogue_voice import wav_info
    duration=wav_info(raw)
    with wave.open(io.BytesIO(raw),'rb') as f:
        pcm=array('h',f.readframes(f.getnframes()))
    if sys.byteorder!='little':pcm.byteswap()
    n=math.ceil(duration*30);hop=1470
    rms=[]
    for i in range(n):
        block=pcm[i*hop:(i+1)*hop];rms.append(math.sqrt(sum(v*v for v in block)/max(1,len(block))))
    peak=max(rms,default=0);floor=max(45.,peak*.035)
    env=[min(1.,max(0.,(v-floor)/max(1.,peak*.55-floor)))**.65 for v in rms]
    # Progress only while audio is active; pauses in the waveform stay closed.
    progress=[0.]
    for e in env:progress.append(progress[-1]+(e**.35 if e>.015 else 0.))
    seq=tokens(text);ends=[];total=0.
    for _,length in seq:total+=length;ends.append(total)
    frames=[];j=0
    for i,e in enumerate(env):
        pos=(progress[i]+(progress[i+1]-progress[i])*.5)/max(progress[-1],1e-9)*total
        while j+1<len(seq) and pos>=ends[j]:j+=1
        start=ends[j-1] if j else 0.;frac=max(0.,min(1.,(pos-start)/seq[j][1]));ch=seq[j][0]
        row=[0.]*33
        if ch>=0 and e>.015:
            strength=min(.95,.22+.72*e)
            row[ch]=strength
            # Blend adjacent shapes softly; avoid opening the lips on BMP/FV.
            if ch not in (2,7) and j+1<len(seq) and seq[j+1][0]>=0 and frac>.7:
                nxt=seq[j+1][0];mix=(frac-.7)*1.25;row[ch]*=1-mix;row[nxt]+=strength*mix
        frames.append(row)
    # Small lead and closing tail, neutral at each endpoint.
    frames=[[0.]*33]*3+frames+[[0.]*33]*4
    body=struct.pack('<Ii',len(frames),-3)+b''.join(struct.pack('<33f',*r) for r in frames)
    return struct.pack('<III',1,len(body)+16,1)+pack_zeros(body)
