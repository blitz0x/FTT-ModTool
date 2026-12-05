import unittest,struct,time
from pathlib import Path
from core import record,group,walk,fields,P,z,node_count,World,Master,export_archive
from records import Index
from ftt.characters.character_workshop import Character
from meshes import MeshLibrary,Mesh
from ftt.characters.character_preview import load_comparison,combine,Piece,aligned_pieces
from ftt.characters.hair_studio import choices,assign,set_color,selected,changed
from ftt.projects.project_characters import capture,restore,key
from test_project_characters import ProjectCharacterTests,mesh_file
from test_gpu import textured_nif

class HairTests(unittest.TestCase):
    def setUp(self):
        f=ProjectCharacterTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.root=f.root;p=f.m.path;old=p.read_bytes();head=next(walk(old));body=old[24+len(head.raw):]
        # Override test race and NPC in a reconstructed base, preserving the existing world fixture.
        from multiworld_export import parse,encode,Group
        nodes=parse(old)
        for g in nodes[1:]:
            if not isinstance(g,Group):continue
            if g.label==b'RACE':
                g.children=[record(r.typ,r.id,list(fields(r.data()))+[('HNAM',P('<4I',0x210,0x211,0x212,0x213))],r.flags,r.version) for item in g.children for r in walk(item)]
            if g.label==b'NPC_':
                g.children=[record(r.typ,r.id,list(fields(r.data()))+[('HNAM',P('<I',0x210)),('HCLR',b'\x78\x50\x30\x7f')],r.flags,r.version) for item in g.children for r in walk(item)]
        def hair(i,name,flag):return record('HAIR',i,[('EDID',z(name)),('FULL',z(name)),('MODL',z(name+'.nif')),('ICON',z('head.dds')),('DATA',bytes([flag]))])
        body=b''.join(encode(n) for n in nodes[1:])+group(0,'HAIR',hair(0x210,'Original',1),hair(0x211,'Alternative',1),hair(0x212,'MaleOnly',4),hair(0x213,'Fixed',8),hair(0x214,'OtherRace',1))
        p.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body)
        for n in ('Original','Alternative','MaleOnly','Fixed','OtherRace'):(self.root/'meshes'/f'{n}.nif').write_bytes(mesh_file([(-3,-2,0),(3,-2,0),(3,2,5),(-3,2,5)]))
        self.idx=Index([p]);self.c=Character(self.idx,self.idx.winners['falloutnv.esm',0x202],MeshLibrary(self.root));self.m=Master(p)
    def row(self,n):return self.idx.winners['falloutnv.esm',n]
    def test_selection_color_export_and_project(self):
        c=self.c;self.assertEqual({r.object_id for r in choices(c)},{0x210,0x211,0x213})
        with self.assertRaises(ValueError):assign(c,self.row(0x212))
        with self.assertRaises(ValueError):assign(c,self.row(0x214))
        assign(c,self.row(0x211));set_color(c,(255,30,40));self.assertTrue(changed(c));self.assertEqual(selected(c),self.row(0x211))
        self.assertEqual(next(r.path for r in c.original_resources if r.row.typ=='HAIR' and r.kind=='model'),'meshes/original.nif');self.assertEqual(next(r.path for r in c.resources if r.row.typ=='HAIR' and r.kind=='model'),'meshes/alternative.nif')
        name,blob,assets=c.build('HairTest');npc=next(r for r in walk(blob) if r.typ=='NPC_');self.assertEqual(npc.fields()['HNAM'],P('<I',0x211));self.assertEqual(npc.fields()['HCLR'],bytes([255,30,40,127]));self.assertEqual(npc.fields()['RNAM'],P('<I',0x200));self.assertFalse(assets);self.assertFalse(any(r.typ=='HAIR' for r in walk(blob)))
        saved=capture(c);self.assertFalse(saved['error'],saved['error']);fresh=Character(self.idx,c.row,MeshLibrary(self.root));restore(fresh,saved);self.assertEqual(selected(fresh),selected(c));self.assertEqual(fresh.hair_color,c.hair_color)
        w=World(size=1,project_characters={key(c):saved});w.validate();import zipfile
        out=self.root/'hair.zip';report=export_archive(w,self.m,out)
        with zipfile.ZipFile(out) as a:
            npcs=[r for r in walk(a.read(report['plugin'])) if r.typ=='NPC_'];self.assertEqual(len(npcs),1);self.assertEqual(npcs[0].fields()['HCLR'],npc.fields()['HCLR']);self.assertEqual(npcs[0].fields()['HNAM'],npc.fields()['HNAM'])
        assign(c,None);set_color(c,None);self.assertFalse(changed(c))
    def test_fixed_color_and_texture_isolation(self):
        c=self.c;assign(c,self.row(0x213));self.assertRaises(ValueError,set_color,c,(1,2,3));assign(c,self.row(0x211));r=next(r for r in c.resources if r.row.typ=='HAIR' and r.editable);c.replace(r,self.f.raw)
        self.assertRaises(ValueError,assign,c,None);_,blob,assets=c.build('HairTexture');n=next(r for r in walk(blob) if r.typ=='NPC_');h=next(r for r in walk(blob) if r.typ=='HAIR');self.assertEqual(n.fields()['HNAM'],P('<I',h.id));self.assertEqual(h.fields()['MODL'],z('Alternative.nif'));self.assertTrue(assets)
    def test_approximate_local_hair_placement(self):
        m=Mesh([(-1,0,0),(1,0,0),(0,0,5)],[(0,1,2)]);h=Mesh([(-3,0,85),(3,0,85),(0,0,95)],[(0,1,2)]);pieces,notes=aligned_pieces([Piece('Head',h),Piece('Hair',m)],[]);self.assertEqual(len(pieces),2);self.assertGreater(pieces[1].mesh.bounds[2][0],85);self.assertEqual(m.bounds[2],(0,5));self.assertIn('approximate',notes[0])
    def test_rear_scalp_clearance_preview_only(self):
        from ftt.characters.character_preview import clear_hair_scalp
        # Closed rectangular reference head, near-surface hair on the rear.
        h=Mesh([(-5,-4,80),(5,-4,80),(5,4,80),(-5,4,80),(-5,-4,100),(5,-4,100),(5,4,100),(-5,4,100)],[(0,1,5),(0,5,4),(1,2,6),(1,6,5),(2,3,7),(2,7,6),(3,0,4),(3,4,7)])
        m=Mesh([(0,-3.8,94),(1,-3.8,94),(0,3.8,94),(0,-3.8,84),(0,-1,94)],[(0,1,2),(0,3,4)])
        notes=[];p=clear_hair_scalp(Piece('Hair',m),h,notes)
        self.assertTrue(p.preview_placement);self.assertLess(p.mesh.vertices[0][1],-4)
        self.assertEqual(p.mesh.vertices[2:],m.vertices[2:]);self.assertEqual(m.vertices[0],(0,-3.8,94))
        self.assertEqual(p.mesh.faces,m.faces);self.assertIs(clear_hair_scalp(p,h,[]),p)
    def test_blended_hair_pixels(self):
        import io
        from PIL import Image
        from test_armor_preview import alpha_nif
        from meshes import parse_nif
        from native_gl import Renderer
        from viewport import Camera
        try:r=Renderer()
        except Exception as exc:self.skipTest(str(exc))
        self.addCleanup(r.close)
        m=parse_nif(alpha_nif(1,0),True);self.assertEqual(m.blend_ranges,{0:False})
        f=io.BytesIO();Image.new('RGBA',(8,8),(255,0,0,128)).save(f,format='DDS');m.textures['textures/rock.dds']=f.getvalue()
        cam=Camera(width=160,height=120,extent=200,exaggeration=1,pitch=85,yaw=0)
        r.begin(cam);r.draw(m);blended=r.pixel(80,60,120)&255
        m.blend_ranges={};r.begin(cam);r.draw(m);opaque=r.pixel(80,60,120)&255
        self.assertGreater(blended,16);self.assertLess(blended,opaque)
    def test_preview_and_ui(self):
        from app import App
        from ftt.records.record_ui import RecordStudio
        from ftt.characters.character_workshop_ui import CharacterWorkshop
        from unittest.mock import patch
        c=self.c;assign(c,self.row(0x211));set_color(c,(255,30,40));before,after,notes=load_comparison(c);self.assertTrue(any(p.label=='Hair' and p.model_resource.row==self.row(0x210) for p in before));self.assertTrue(any(p.label=='Hair' and p.model_resource.row==self.row(0x211) for p in after));self.assertNotEqual(combine(c,before)[0].colors,combine(c,after,True)[0].colors)
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        try:
            a.world=World(size=1);a.game_master=self.m;s=RecordStudio(a,autoload=False);s.index=self.idx;s.root=self.root;win=CharacterWorkshop(s,c.row)
            end=time.monotonic()+5
            while win.model_future and time.monotonic()<end:a.update();time.sleep(.02)
            d=win.open_hair();self.assertIsNotNone(d)
            def descendants(widget):
                return [child for w in widget.winfo_children() for child in [w,*descendants(w)]]
            from tkinter import ttk
            apply_btn=next(w for w in descendants(d) if isinstance(w,ttk.Button) and w.cget('text')=='Apply to NPC')
            end=time.monotonic()+5
            while apply_btn.instate(['disabled']) and time.monotonic()<end:a.update();time.sleep(.02)
            self.assertTrue(apply_btn.instate(['!disabled']))
            mode=next(w for w in descendants(d) if isinstance(w,ttk.Combobox))
            for value in ('Hair only','Scalp only','Geometry','Unfitted','Alpha mask','On character'):
                mode.set(value);mode.event_generate('<<ComboboxSelected>>');a.update()
            self.assertIsNone(win.character.hair_choice)
            copy_btn=next(w for w in descendants(d) if isinstance(w,ttk.Button) and w.cget('text')=='Copy diagnostics');copy_btn.invoke();self.assertIn('bounds',d.clipboard_get());self.assertIn('Effective preview hair materials',d.clipboard_get())
            from preferences import read_settings
            from ftt.projects.project_characters import draft
            original_draft=draft(win.character)
            before_vertices=list(win.models[0].mesh.vertices)
            buttons={w.cget('text'):w for w in descendants(d) if isinstance(w,ttk.Button)}
            buttons['85% raw'].invoke();a.update()
            self.assertEqual(win.character.hair_preview_fits,{})
            buttons['Save preview fit'].invoke();a.update()
            self.assertEqual(draft(win.character),original_draft)
            fits=read_settings(a.preferences_path)['character_hair_preview_fits'][win.project_key]
            self.assertEqual(list(fits.values())[0],['Raw',85,85,85,0,0,0])
            self.assertNotEqual(win.models[0].mesh.vertices,before_vertices)
            d.destroy();win.destroy()
            reopened=CharacterWorkshop(s,c.row)
            self.assertEqual(reopened.character.hair_preview_fits,fits)
            reopened.destroy();s.close()
        finally:a.destroy()
    def test_contextual_candidate_and_inspection(self):
        from ftt.characters.hair_studio_ui import candidate_character,load_hair,inspection_mesh
        c=self.c;before=list(c.resources);row=self.row(0x211)
        candidate=candidate_character(c,row);base=load_comparison(c)[0]
        pieces,notes=load_hair(candidate,base)
        self.assertEqual(c.resources,before);self.assertIsNone(c.hair_choice)
        self.assertEqual(selected(candidate),row)
        self.assertEqual(len([p for p in pieces if p.label=='Hair']),1)
        self.assertTrue(any(p.label=='Head' for p in pieces))
        full,_=inspection_mesh(candidate,pieces,'On character');hair,_=inspection_mesh(candidate,pieces,'Hair only');scalp,_=inspection_mesh(candidate,pieces,'Scalp only');geo,_=inspection_mesh(candidate,pieces,'Geometry')
        self.assertEqual(len(full.faces),len(hair.faces)+len(scalp.faces));self.assertEqual(full.vertices,geo.vertices);self.assertFalse(geo.textures);self.assertFalse(geo.blend_ranges);self.assertIn((.28,.68,.86),geo.colors)
        self.assertEqual(c.resources,before);self.assertIsNone(c.hair_choice)
