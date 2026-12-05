"""Named seed independence, clone identity and legacy appearance migration."""
import unittest
from core import P, U, fields, walk, record, group, World, string
from ftt.projects.project_characters import capture, dec, enc, overlay_clone_appearance, clone_armor_map
from ftt.projects.project_npc_characters import configure, row_for, key
from ftt.characters.character_workshop import Character
from meshes import MeshLibrary, parse_nif
from narrative import allocate, clone_parts
from multiworld_export import parse, encode, Group
from outfit_playtest import inspect_published
import test_clone_outfit_playtest as fixture

class CloneIdentityTests(unittest.TestCase):
    def setUp(self):
        f=fixture.CloneOutfitTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
    def test_named_seed_bundle_is_new_actor_not_seed_override(self):
        f=self.f;d=f.w.project_characters[f.identity];rows=list(walk(dec(d['bundle'])))
        npc=next(r for r in rows if r.typ=='NPC_');self.assertEqual(npc.id,0x01000000|int(f.local));self.assertEqual(d['clone_bundle_version'],2)
        self.assertNotEqual(npc.id,f.c.row.object_id)
        self.assertEqual(string(npc.fields()['EDID']),'SunnyFrowns')
        self.assertEqual(U('<I',next(r for r in walk((f.folder/f.plugin).read_bytes()) if r.typ=='ACHR' and r.fields().get('NAME')==P('<I',npc.id)).fields()['NAME'])[0],npc.id)
    def test_legacy_bundle_remains_exportable_and_resaves_as_clone(self):
        f=self.f;d=f.w.project_characters[f.identity];old=inspect_published(f.w,f.conn,f.identity);raw=dec(d['bundle']);nodes=parse(raw)
        for g in nodes:
            if isinstance(g,Group) and g.label==b'NPC_':
                r=next(walk(g.children[0]));g.children=[record('NPC_',f.c.row.object_id,list(fields(r.data())),r.flags,r.version)]
        d['bundle']=enc(b''.join(encode(n) for n in nodes));d.pop('clone_bundle_version');f.conn.publish(f.w,f.m)
        self.assertEqual(inspect_published(f.w,f.conn,f.identity)['outfits'],old['outfits'])
        from ftt.projects.project_characters import restore
        c=configure(Character(f.c.index,row_for(f.c.index,f.w,f.identity),MeshLibrary(f.c.library.root)),f.w,f.m,f.identity);restore(c,d);fresh=capture(c);self.assertFalse(fresh['error'],fresh['error']);self.assertEqual(fresh['token'],d['token']);self.assertEqual(fresh['clone_bundle_version'],2)
        f.w.project_characters[f.identity]=fresh;f.conn.publish(f.w,f.m);self.assertEqual(inspect_published(f.w,f.conn,f.identity)['outfits'],old['outfits'])
    def test_custom_outfit_named_vs_generic_same_seed(self):
        # Same source and same outfit isolate the starting-point mode, not race/armor differences.
        f=self.f;s=f.w.narrative;seed=f.c.row.object_id;named=s['npcs'][f.local];named['outfit']=[0x205]
        src=f.m.npc_records[seed];f.m.npc_records[seed]=next(walk(record('NPC_',seed,[*fields(src.data()),('AIDT',bytes(20))])))
        generic=allocate(s);s['npcs'][generic]=dict(named,origin='generic',race=0x200,female=True,name='Generic test',edid='GenericTest',placement=None)
        result=[]
        for n in (f.local,generic):
            k=key(n);c=configure(Character(f.c.index,row_for(f.c.index,f.w,k),MeshLibrary(f.c.library.root)),f.w,f.m,k)
            c.shape_values={'Waist':-55,'Hips':35};d=capture(c);self.assertFalse(d['error'],d['error']);f.w.project_characters[k]=d
            result.append(next(dec(b) for p,b in d['assets'].items() if 'outfit_' in p and p.endswith('.nif')))
        self.assertEqual(result[0],result[1]);f.conn.publish(f.w,f.m)
        a=inspect_published(f.w,f.conn,f.identity);b=inspect_published(f.w,f.conn,key(generic));self.assertNotEqual(a['outfits'][0][1:],b['outfits'][0][1:]);self.assertNotEqual(a['body_paths'],b['body_paths'])
    def test_overlay_never_replays_source_inventory_or_actor_fields(self):
        original=[('EDID',b'Clone\0'),('RNAM',P('<I',1)),('CNTO',P('<Ii',0x205,7)),('COED',bytes(12)),('CNTO',P('<Ii',0x01000200,3)),('AIDT',b'current'),('HCLR',bytes(4)),('FGGS',b'old')]
        stale=[('EDID',b'Sunny\0'),('RNAM',P('<I',2)),('CNTO',P('<Ii',0x999,1)),('AIDT',b'stale'),('HCLR',b'new!'),('FGGS',b'new')]
        result=overlay_clone_appearance(original,stale,{0x205:0x02f00100});self.assertEqual(dict(result)['EDID'],b'Clone\0');self.assertEqual(dict(result)['AIDT'],b'current');self.assertEqual(dict(result)['RNAM'],P('<I',2));self.assertEqual([b for k,b in result if k=='CNTO'],[P('<Ii',0x02f00100,7),P('<Ii',0x01000200,3)]);self.assertEqual(dict(result)['COED'],bytes(12));self.assertEqual(dict(result)['HCLR'],b'new!')
    def test_clear_seed_template_flags(self):
        f=self.f;src=f.m.npc_records[f.c.row.object_id];parts=[(k,P('<I',5)+b[4:22]+P('<H',0x141) if k=='ACBS' else b) for k,b in fields(src.data())];r=next(walk(record('NPC_',src.id,parts)))
        a=dict(clone_parts(r,f.w.narrative['npcs'][f.local],f.m))['ACBS'];self.assertEqual(U('<I',a)[0],1);self.assertEqual(a[22:],b'\0\0')
