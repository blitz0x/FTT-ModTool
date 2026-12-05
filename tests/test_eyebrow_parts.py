import unittest,struct,zipfile
from core import walk,fields,record,group,node_count,World,Master,P,z,export_archive
from records import Index
from ftt.characters.character_workshop import Character
from meshes import MeshLibrary
from ftt.projects.project_characters import capture,restore,key
from ftt.characters.character_preview import load_comparison
from ftt.characters.eyebrow_parts import candidates
import test_project_characters as fixture

class EyebrowTests(unittest.TestCase):
    def setUp(self):
        f=fixture.ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
        path=f.m.path;raw=path.read_bytes();head=next(walk(raw));body=[];pos=24+len(head.raw)
        while pos<len(raw):
            n=struct.unpack_from('<I',raw,pos+4)[0]
            if raw[pos+8:pos+12]==b'NPC_':
                children=[]
                for rec in walk(raw,pos+24,pos+n):
                    parts=list(fields(rec.data()))
                    parts += [('PNAM',P('<I',0x205)),('PNAM',P('<I',0x206)),('HCLR',bytes([220,100,10,0]))]
                    children.append(record(rec.typ,rec.id,parts,rec.flags,rec.version))
                body.append(group(0,'NPC_',*children))
            else:body.append(raw[pos:pos+n])
            pos+=n
        body.append(group(0,'HDPT',record('HDPT',0x205,[('EDID',z('FemaleEyebrows')),('MODL',z('eyebrowf.nif'))]),record('HDPT',0x206,[('EDID',z('Eyelashes')),('MODL',z('lashes.nif'))])))
        body=b''.join(body);parts=[(k,P('<fII',1.34,node_count(body),0x1000) if k=='HEDR' else b) for k,b in fields(head.data())];path.write_bytes(record('TES4',0,parts,head.flags,head.version)+body)
        (f.root/'meshes/eyebrowf.nif').write_bytes(f.head);(f.root/'meshes/lashes.nif').write_bytes(f.head)
        self.idx=Index([path]);self.c=Character(self.idx,self.idx.winners['falloutnv.esm',0x202],MeshLibrary(f.root))
    def test_removal_preview_project_and_restore(self):
        c=self.c;c.remove_eyebrows=True;self.assertEqual(list(candidates(c)),[P('<I',0x205)])
        a,b,notes=load_comparison(c);self.assertTrue(any('Eyebrows' in p.label for p in a));self.assertFalse(any('Eyebrows' in p.label for p in b));self.assertTrue(any('Eyelashes' in p.label for p in b))
        _,blob,assets=c.build('BrowsTest');npc=next(r for r in walk(blob) if r.typ=='NPC_');self.assertEqual(list(fields(npc.data())),[(k,b) for k,b in c.parts if not(k=='PNAM' and b==P('<I',0x205))]);self.assertFalse(assets)
        d=capture(c);self.assertFalse(d['error'],d['error']);fresh=Character(self.idx,c.row,MeshLibrary(self.f.root));restore(fresh,d);self.assertTrue(fresh.remove_eyebrows)
        w=World(size=1,project_characters={key(c):d});w.validate();out=self.f.root/'brows.zip';report=export_archive(w,Master(self.f.m.path),out)
        with zipfile.ZipFile(out) as zf:
            rec=next(r for r in walk(zf.read(report['plugin'])) if r.typ=='NPC_');self.assertEqual([b for k,b in fields(rec.data()) if k=='PNAM'],[P('<I',0x206)]);self.assertEqual(rec.fields()['HCLR'],bytes([220,100,10,0]))
        fresh.remove_eyebrows=False;self.assertFalse(capture(fresh)['bundle'])
    def test_no_candidate_fails_closed(self):
        c=self.c;c.parts=[(k,b) for k,b in c.parts if k!='PNAM'];c.remove_eyebrows=True
        self.assertIn('No resolved explicit eyebrow',capture(c)['error'])
