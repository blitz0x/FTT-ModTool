import unittest,io,wave,struct,math,zipfile
from copy import deepcopy
from ftt.narrative.lip_sync import generate,pack_zeros
from ftt.narrative.dialogue_voice import attach,voice_filename
from core import Master,record,group,z,fid,fields,walk,export_archive
from narrative import state,allocate
from ftt.actors.npc_companion import configure,defaults,WHEEL_TOPICS
import test_npc_companion

def audio():
    f=io.BytesIO()
    with wave.open(f,'wb') as w:
        w.setparams((1,2,44100,0,'NONE',''))
        w.writeframes(b''.join(struct.pack('<h',int(8000*math.sin(i*.1)) if 4410<i<17640 or 26460<i<39690 else 0) for i in range(44100)))
    return f.getvalue()

def decode(raw):
    v,size,v2=struct.unpack_from('<III',raw);assert (v,v2)==(1,1);b=bytearray();i=12
    while i<len(raw):
        if raw[i]:b.append(raw[i]);i+=1
        else:
            n=struct.unpack_from('<H',raw,i+1)[0];assert n;b.extend(bytes(n));i+=3
    assert len(b)==size-16;count,start=struct.unpack_from('<Ii',b);assert len(b)==8+132*count
    return start,list(struct.iter_unpack('<33f',b[8:]))

class LipWheelTests(unittest.TestCase):
    def test_native_frames(self):
        wav=audio();raw=generate(wav,'Wait for me.');self.assertEqual(raw,generate(wav,'Wait for me.'));start,frames=decode(raw);self.assertEqual((start,len(frames)),(-3,37));self.assertTrue(any(any(f[:16]) for f in frames));self.assertTrue(all(not any(f) for f in frames[17:20]));self.assertTrue(all(not any(f) for f in frames[:3]+frames[-4:]));self.assertTrue(all(0<=v<=1 for f in frames for v in f));self.assertEqual(pack_zeros(bytes(65536)),b'\0\xff\xff\0\x01\0')
    def test_wheel_topics_multiple_companions_and_voice(self):
        f=test_npc_companion.CompanionTests();f.setUp();self.addCleanup(f.doCleanups);f.setup_role();s=state(f.w);p=f.m.path
        qid=0xabc0;ids={k:0xabc1+i for i,k in enumerate(WHEEL_TOPICS)}
        p.write_bytes(p.read_bytes()+group(0,'QUST',record('QUST',qid,[('EDID',z('VNPCFollowers')),('CTDA',__import__('narrative').condition(72,0x123,1))]))+group(0,'DIAL',*(record('DIAL',ids[k],[('EDID',z(v)),('QSTI',fid(qid)),('DATA',b'\0\2')]) for k,v in WHEEL_TOPICS.items()))+group(0,'VTYP',record('VTYP',0x911,[('EDID',z('FemaleTest'))])))
        m=Master(p);other=deepcopy(f.d);other.pop('companion');other.pop('event_script_id');other['edid']='SecondCompanion';other['name']='Second companion';otherkey=allocate(s);s['npcs'][otherkey]=other;configure(other,s,defaults())
        t=dict(response=f.d['companion']['lines']['wait'][1],speaker='companion:wait');wav=audio();attach(t,wav);f.d['role_voice']={'companion:wait':t['voice_audio']}
        out=f.root/'wheel.zip';report=export_archive(f.w,m,out)
        with zipfile.ZipFile(out) as a:
            recs={r.id:r for r in walk(a.read(report['plugin'])) if r.id};self.assertEqual(report['lip_assets'],1);path=next(n for n in a.namelist() if n.endswith('.wav'));self.assertEqual(a.read(path),wav);self.assertEqual(path.split('/')[-1],(voice_filename('FTT_Companion_'+format(int(f.key),'06X')+'_Quest','followerswait',int(f.d['companion']['wait'])+1)+'.wav').lower());decode(a.read(path[:-4]+'.lip'))
        for key,d in [(f.key,f.d),(otherkey,other)]:
            for k,tid in ids.items():
                info=recs[0x1000000|int(d['companion'][k])+1];self.assertEqual(info.fields()['TPIC'],fid(tid));self.assertEqual(info.fields()['QSTI'],fid(0x1000000|int(d['companion']['quest'])));self.assertEqual(info.fields()['ANAM'],fid(0x1000000|int(key)));self.assertEqual(info.path[-1],(7,fid(tid)))
        self.assertEqual(sum(r.typ=='DIAL' and r.id in ids.values() for r in recs.values()),3)
        for tid in ids.values():
            self.assertEqual({v for k,v in fields(recs[tid].data()) if k=='QSTI'},{fid(qid),fid(0x1000000|int(f.d['companion']['quest'])),fid(0x1000000|int(other['companion']['quest']))})
        for d in (f.d,other):
            quest=recs[0x1000000|int(d['companion']['quest'])];self.assertEqual(quest.fields()['DATA'][0]&1,1);self.assertNotIn('CTDA',quest.fields())
