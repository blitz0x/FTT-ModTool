import unittest
from core import Master,record,group,z,fid,fields,walk,U,export
from ftt.actors.npc_companion import EXTRA_WHEEL,wheel_id,tactics_result,WHEEL_VARIABLES
import test_npc_companion

class TacticsTests(unittest.TestCase):
    def test_all_native_tactics(self):
        f=test_npc_companion.CompanionTests();f.setUp();self.addCleanup(f.doCleanups);f.setup_role();p=f.m.path
        qid=0xabc0;ids={k:0xabc1+i for i,k in enumerate(EXTRA_WHEEL)}
        p.write_bytes(p.read_bytes()+group(0,'QUST',record('QUST',qid,[('EDID',z('VNPCFollowers'))]))+group(0,'DIAL',*(record('DIAL',ids[k],[('EDID',z(v[0])),*([('QSTI',fid(qid))] if k!='near' else []),('DATA',b'\0\2')]) for k,v in EXTRA_WHEEL.items()))+group(0,'CSTY',record('CSTY',0xC80B6,[('EDID',z('FollowersCombatStyleRanged'))]),record('CSTY',0x33DE3,[('EDID',z('FollowersCombatStyleMelee'))])))
        m=Master(p);out=f.root/'tactics.esp';export(f.w,m,out);rs=list(walk(out.read_bytes()));recs={r.id:r for r in rs if r.id};self.assertEqual(len(recs),sum(bool(r.id) for r in rs));actor=0x1000000|int(f.key);ref=actor+1
        for i,k in enumerate(EXTRA_WHEEL):
            info=recs[0x1000000|wheel_id(f.key,i)];self.assertEqual(info.fields()['TPIC'],fid(ids[k]));self.assertEqual(info.fields()['QSTI'],fid(0x1000000|int(f.d['companion']['quest'])));self.assertEqual(info.fields()['ANAM'],fid(actor));self.assertEqual(info.fields()['SCDA'],dict(tactics_result(k,ref,f.d['edid']+'_REF'))['SCDA'])
        long=0x1000000|wheel_id(f.key,6);self.assertIn(fid(long),[v for k,v in fields(recs[actor].data()) if k=='PKID']);self.assertEqual(U('<iiif',recs[long].fields()['PTDT'])[2],512)
        script=recs[0x1000000|int(f.d['event_script_id'])];self.assertEqual([b for k,b in fields(script.data()) if k=='SCVR'],[z(v) for v in WHEEL_VARIABLES]);self.assertEqual([U('<I',b)[0] for k,b in fields(script.data()) if k=='SLSD'],[1,2,3,4])
