import unittest, json, struct
from core import walk,fields,record,group,P,z,node_count,Master,U
from ftt.projects.project_characters import capture,dec
from ftt.characters.character_workshop import Character
from records import Index
from meshes import MeshLibrary
from ftt.characters.character_restore import context,stable_variant,recovery_script,restore_build,restoration_notices
import test_clone_outfit_playtest as fixture
from ftt.projects.project_npc_characters import configure,row_for


class RestoreTests(unittest.TestCase):
    def setUp(self):
        f=fixture.CloneOutfitTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
        self.key='falloutnv.esm:000202';self.off='npc:'+self.key
        # Add two source placed actors (one unrelated). Re-capture with valid source stamps.
        path=f.f.path;raw=path.read_bytes();h=next(walk(raw));body=raw[24+len(h.raw):]
        body+=group(0,'ACHR',record('ACHR',0x209,[('EDID',z('SunnyRef')),('NAME',P('<I',0x202)),('DATA',bytes(24))]),record('ACHR',0x20a,[('EDID',z('OtherRef')),('NAME',P('<I',0x203)),('DATA',bytes(24))]))
        path.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body)
        f.m=Master(path);idx=Index([path]);c=Character(idx,idx.winners['falloutnv.esm',0x202],MeshLibrary(path.parent));c.shape_values={'Waist':-95,'Hips':95};c.token=f.w.project_characters[self.key]['token'];f.w.project_characters[self.key]=capture(c)
        clone=configure(Character(idx,row_for(idx,f.w,f.identity),MeshLibrary(path.parent)),f.w,f.m,f.identity);clone.shape_values={'Waist':-55,'Hips':35};clone.token=f.w.project_characters[f.identity]['token'];f.w.project_characters[f.identity]=capture(clone)
        for d in f.w.project_characters.values():self.assertFalse(d['error'],d['error'])
        f.conn.publish(f.w,f.m)
    def installed(self):return {r.id:r for r in walk((self.f.folder/self.f.plugin).read_bytes())}
    def test_ongoing_restore_and_reinclude(self):
        f=self.f;old=self.installed();npc=old[0x202];armor=next(U('<I',b)[0] for k,b in fields(npc.data()) if k=='CNTO');race=U('<I',npc.fields()['RNAM'])[0]
        self.assertIn('nvfmt_variants',old[armor].fields()['MOD3'].decode())
        original=f.m.npc_records[0x202];self.assertEqual(U('<I',original.fields()['RNAM'])[0],0x200)
        f.w.export_exclusions=[self.off];r,_,_=f.conn.publish(f.w,f.m);now=self.installed()
        self.assertNotIn(0x202,now);self.assertEqual(now[armor].fields()['MOD3'],z('outfit.nif'));self.assertEqual(now[race].fields()['MODL'],z('body.nif'))
        self.assertEqual(now[armor].fields()['DATA'],f.m.npc_armor[0x205].fields()['DATA'])
        scripts=[x for x in now.values() if x.typ=='SCPT' and x.fields().get('EDID',b'').startswith(b'FTT_Restore_')];self.assertEqual(len(scripts),1)
        s=scripts[0];refs=[U('<I',b)[0] for k,b in fields(s.data()) if k=='SCRO'];self.assertIn(0x209,refs);self.assertNotIn(0x20a,refs);self.assertIn(0x205,refs);self.assertNotIn(armor,refs)
        self.assertIn(P('<HHH',4589,2,0),s.fields()['SCDA']);self.assertIn(b'Restored to 1',s.fields()['SCTX']);self.assertEqual(r['character_restorations'][0]['references'],1);self.assertTrue(r['character_restoration_notices'][0]['transition'])
        self.assertTrue((f.folder/'meshes/outfit.nif').is_file())
        # Same state keeps quest ID and epoch. Re-enable uses private armor again.
        r,_,_=f.conn.publish(f.w,f.m);self.assertEqual(r['character_restorations'][0]['epoch'],1);self.assertEqual(r['character_restoration_notices'],[])
        again=self.installed();self.assertEqual(again[s.id].data(),s.data());self.assertEqual({x.id:x.data() for x in now.values() if x.typ=='QUST'},{x.id:x.data() for x in again.values() if x.typ=='QUST'})
        f.w.export_exclusions=[];r,_,_=f.conn.publish(f.w,f.m);now=self.installed();self.assertIn(0x202,now);self.assertEqual(r['character_restorations'][0]['epoch'],2)
        restored=now[s.id];refs=[U('<I',b)[0] for k,b in fields(restored.data()) if k=='SCRO'];self.assertIn(armor,refs);self.assertIn(b'Restored to 2',restored.fields()['SCTX']);self.assertTrue(r['character_restoration_notices'][0]['transition'])
        # Repeat the included build with a fresh connection to simulate restarting ModTool.
        from mo2 import Connection
        conn=Connection(f.conn.executable,f.conn.mods,f.conn.profile)
        r,_,_=conn.publish(f.w,f.m);self.assertEqual(r['character_restoration_notices'],[]);self.assertEqual(r['character_restorations'][0]['epoch'],2)
        again=self.installed();self.assertEqual(again[s.id].data(),restored.data());self.assertEqual({x.id:x.data() for x in now.values() if x.typ=='QUST'},{x.id:x.data() for x in again.values() if x.typ=='QUST'})
        f.w.export_exclusions=[self.off];r,_,_=f.conn.publish(f.w,f.m);self.assertEqual(r['character_restorations'][0]['epoch'],3)
    def test_legacy_notice_and_warning_changes(self):
        item={'identity':self.key,'name':'Sunny','epoch':2,'transition':False,'warnings':['old']}
        owner={'character_restorations':[{'name':'Sunny','epoch':2,'warnings':['old']}]}
        self.assertEqual(restoration_notices([item],owner),[])
        item['warnings'].append('new')
        self.assertEqual(restoration_notices([item],owner)[0]['warnings'],['new'])
        item['transition']=True
        self.assertEqual(restoration_notices([item],owner)[0]['warnings'],['old','new'])
    def test_rebuild_missing_global_fit(self):
        f=self.f;d=f.w.shared_bodies['female'];expected=dec(d['outfit_assets'].pop('meshes/outfit.nif'));f.w.export_exclusions=[self.off];r,_,_=f.conn.publish(f.w,f.m)
        self.assertEqual((f.folder/'meshes/outfit.nif').read_bytes(),expected);self.assertIn('meshes/outfit.nif',r['character_restorations'][0]['rebaked_outfits']);self.assertNotIn('meshes/outfit.nif',d['outfit_assets'])
        f.w.export_exclusions.append('shared:female');r,_,_=f.conn.publish(f.w,f.m);self.assertFalse((f.folder/'meshes/outfit.nif').exists());self.assertEqual(r['character_restorations'][0]['rebaked_outfits'],[])
    def test_legacy_omission_rebuilt(self):
        f=self.f;f.w.export_exclusions=[self.off]
        # Simulate 0.8.68's deleted variants via direct archive output and marker.
        from core import build_mod_files
        from mo2_resources import digest
        p=f.f.f.root/'legacy.esp';_,_=build_mod_files(f.w,f.m,p);dest=f.folder/f.plugin;dest.write_bytes(p.read_bytes());marker=f.folder/'.nvfmt-owner.json';d=json.loads(marker.read_text());d['sha256']=digest(dest);d['export_selection']=[self.off];d.pop('restoration_epochs',None);marker.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,'predates character restoration'):f.conn.check_published_selection(f.w)
        r,_,_=f.conn.publish(f.w,f.m);self.assertGreater(r['character_restorations'][0]['aliases'],0)
        self.assertTrue(any(x.typ=='ARMO' and x.fields().get('EDID',b'').startswith(b'FTT_Restore_') for x in self.installed().values()))

if __name__=='__main__':unittest.main()
