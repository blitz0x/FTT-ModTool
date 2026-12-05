import unittest,json,zipfile
from core import walk, fields, string
from ftt.characters.character_exclusion import audit, describe, inspect_install
import test_clone_outfit_playtest as fixtures

class CharacterExclusionTests(unittest.TestCase):
    def setUp(self):
        f=fixtures.CloneOutfitTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
        self.key='falloutnv.esm:000202';self.off='npc:'+self.key
    def test_exclude_original_keep_clone_and_global(self):
        f=self.f;w=f.w;original=w.project_characters[self.key];clone=w.project_characters[f.identity]
        before={p:(f.folder/p).read_bytes() for p in clone['assets']};global_before=(f.folder/'meshes/outfit.nif').read_bytes()
        w.export_exclusions=[self.off]
        with self.assertRaisesRegex(ValueError,'checkboxes changed'):f.conn.check_published_selection(w)
        with self.assertRaisesRegex(ValueError,'excluded NPC override'):inspect_install(w,f.conn)
        report,folder,plugin=f.conn.publish(w,f.m)
        self.assertEqual(report['excluded_character_overrides'],[original['name']]);self.assertGreater(report['removed_resources'],0)
        rows=list(walk((folder/plugin).read_bytes()));self.assertFalse(any(r.typ=='NPC_' and r.id==0x202 for r in rows))
        self.assertFalse(any(string(r.fields().get('EDID',b'')).startswith('NVFMT_'+original['token']+'_') for r in rows if r.typ in ('ARMO','RACE','HAIR','EYES')))
        self.assertTrue(all(not (folder/p).exists() for p in original['assets']))
        self.assertEqual(before,{p:(folder/p).read_bytes() for p in clone['assets']});self.assertEqual(global_before,(folder/'meshes/outfit.nif').read_bytes())
        self.assertIn('Verified omitted',inspect_install(w,f.conn));f.conn.check_published_selection(w)
        self.assertIn('Global female body included', ' '.join(describe(w,f.m)))
        self.assertIn('Leather Armor (global fitted mesh)', ' '.join(describe(w,f.m)))
        self.assertIn(self.key,w.project_characters)
        w.export_exclusions.append('shared:female');f.conn.publish(w,f.m)
        self.assertFalse((folder/'meshes/outfit.nif').exists());self.assertEqual(before,{p:(folder/p).read_bytes() for p in clone['assets']})
        w.export_exclusions=[]
        with self.assertRaisesRegex(ValueError,'checkboxes changed'):f.conn.check_published_selection(w)
        f.conn.publish(w,f.m);self.assertTrue(all((folder/p).is_file() for p in original['assets']))
    def test_untracked_private_files_flagged(self):
        f=self.f;w=f.w;d=w.project_characters[self.key];w.export_exclusions=[self.off];f.conn.publish(w,f.m)
        name=next(p for p in d['assets'] if '/nvfmt_variants/' in p);p=f.folder/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'unknown')
        with self.assertRaisesRegex(ValueError,'private appearance'):inspect_install(w,f.conn)
        self.assertEqual(p.read_bytes(),b'unknown')
        with self.assertRaisesRegex(ValueError,'Untracked private'):f.conn.publish(w,f.m)
        self.assertEqual(p.read_bytes(),b'unknown')
    def test_legacy_selection_requires_republish(self):
        f=self.f;w=f.w;marker=f.folder/'.nvfmt-owner.json';owner=json.loads(marker.read_text());owner.pop('export_selection');marker.write_text(json.dumps(owner));w.export_exclusions=[self.off]
        with self.assertRaisesRegex(ValueError,'predates'):f.conn.check_published_selection(w)
    def test_archive_exclusion(self):
        from core import export_archive
        f=self.f;w=f.w;w.export_exclusions=[self.off];path=f.f.f.root/'excluded.zip';r=export_archive(w,f.m,path)
        with zipfile.ZipFile(path) as z:
            self.assertEqual(audit(w,z.read(r['plugin']),z.namelist()),r['excluded_character_overrides'])
    def test_character_only_all_excluded(self):
        f=self.f;w=f.w;w.project_characters.pop(f.identity);w.narrative={};w.shared_bodies={}
        f.conn.publish(w,f.m,character_paths=[f.f.path])
        w.export_exclusions=[self.off];r,folder,plugin=f.conn.publish(w,f.m,character_paths=[f.f.path])
        self.assertEqual(r['characters'],0);self.assertEqual(r['published_resources'],0)
        rows=list(walk((folder/plugin).read_bytes()));self.assertNotIn('NPC_',[x.typ for x in rows]);self.assertTrue(all(string(x.fields().get('EDID',b'')).startswith('FTT_Restore_') for x in rows if x.typ!='TES4'));self.assertGreater(r['character_restorations'][0]['aliases'],0)
        self.assertIn('Verified omitted',inspect_install(w,f.conn))
