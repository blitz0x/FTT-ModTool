import unittest,struct,tempfile,zipfile,time
from pathlib import Path
from types import SimpleNamespace
from core import fields,walk,P,string
from ftt.characters.body_studio import deform_vertices,piece_vertices,export_obj
from ftt.characters.character_preview import load_pieces,combine,Piece
from meshes import Mesh
from ftt.characters.character_variants import race_slots
import test_character_preview

class ShapeTests(unittest.TestCase):
    def test_sliders_preserve_topology_and_source(self):
        v=[(-10,0,0),(10,0,0),(-10,0,71.5),(10,0,71.5),(-10,0,100),(10,0,100)]
        mesh=Mesh(v,[(0,1,2),(2,3,4)],[(0,0)]*len(v));p=Piece('Upper body',mesh)
        result=piece_vertices(p,{'Waist':100});self.assertGreater(result[3][0],10);self.assertAlmostEqual(result[3][0],-result[2][0]);self.assertEqual(result[:2],v[:2]);self.assertEqual(result[-2:],v[-2:]);self.assertEqual(mesh.vertices,v);self.assertEqual(piece_vertices(p,{'Waist':0}),v)
        head=Piece('Head',mesh);self.assertNotEqual(piece_vertices(head,{'Cheek width':70}),v);self.assertEqual(piece_vertices(head,{'Waist':100}),v)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'body.obj';export_obj(path,[p],{'Waist':100});text=path.read_text();self.assertIn('Not a game-ready skinned NIF',text);self.assertEqual(text.count('\nv '),len(v));self.assertEqual(text.count('\nvt '),len(v));self.assertEqual(text.count('\nf '),len(mesh.faces))

    def test_shared_field_wrist_and_leg_centers(self):
        from ftt.characters.body_studio import shape_frames
        # Symmetric legs centered at +/-12, narrow waist and outstretched arms.
        body=[]
        for z in (0,10,13,20,30,32,40):
            for cx in (-12,12):
                for dx in (-4,0,4):
                    body.extend([(cx+dx,-3,z),(cx+dx,3,z)])
        body.extend([(x,y,z) for z in (47,58,72,82,100) for x in (-10,10) for y in (-5,5)])
        wrist=(48.,0.,72.);body.extend([wrist,(-48.,0.,72.)]);p=Piece('Upper body',Mesh(body,[]));hand=Piece('Right hand',Mesh([wrist,(52.,0.,72.)],[]));frames=shape_frames([p,hand]);values={'Chest':100,'Shoulders':100,'Waist':-100,'Thighs':100,'Calves':-100};out=piece_vertices(p,values,frames)
        self.assertEqual(out[-2],piece_vertices(hand,values,frames)[0]);self.assertEqual(out[-2],wrist)
        self.assertAlmostEqual(out[body.index((12,-3,32))][0],12)
        self.assertGreater(out[body.index((16,-3,32))][0],16)
        self.assertLess(out[body.index((16,-3,13))][0],16)
        self.assertGreater(out[body.index((8,-3,13))][0],8)
        self.assertEqual(out[0],body[0]);self.assertEqual(p.mesh.vertices,body)
    def test_anatomical_bands_use_full_stature(self):
        from ftt.characters.body_studio import shape_frames
        # Body ends at the neck, 86% of total height; head supplies the crown.
        v=[];regions={}
        for name,z,width in [('ankle',0,10),('calf',16.5,11),('thigh',35.5,14),('hips',51.5,18),('waist',61.5,12),('chest',74.5,17),('shoulder',81.5,21),('neck',86,6)]:
            regions[name]=len(v);v.extend([(-width,-6,z),(width,-6,z),(-width,6,z),(width,6,z)])
        # Chest front and back at paired bust positions, plus hands away from torso.
        front=(6,6,73.5);back=(6,-6,73.5);v.extend([front,back,(40,6,73.5),(-40,6,73.5)])
        body=Piece('Upper body',Mesh(v,[]));head=Piece('Head',Mesh([(-5,0,86),(5,0,100)],[]));frames=shape_frames([body,head]);self.assertEqual(frames[0].height,100)
        for slider,region,unaffected in [('Waist','waist',('hips','thigh','chest')),('Hips','hips',('waist','thigh','chest')),('Chest','chest',('waist','hips','thigh')),('Shoulders','shoulder',('waist','hips','thigh','neck'))]:
            for amount in (-100,100):
                out=piece_vertices(body,{slider:amount},frames);i=regions[region]+1
                self.assertGreater((out[i][0]-v[i][0])*amount,0,slider)
                for name in unaffected:
                    j=regions[name];self.assertEqual(out[j:j+4],v[j:j+4],(slider,name))
        for amount in (-100,100):
            out=piece_vertices(body,{'Bust size':amount},frames)
            self.assertGreater((out[-4][1]-front[1])*amount,0)
            self.assertEqual(out[-3:],v[-3:]);self.assertEqual(out[regions['waist']:regions['waist']+4],v[regions['waist']:regions['waist']+4]);self.assertEqual(out[-4][0],front[0])
        self.assertEqual(piece_vertices(body,{'Bust size':0},frames),v)
    def test_bust_direction_from_side_view(self):
        from ftt.characters.body_studio import shape_frames
        from viewport import Camera
        # +Y faces screen right at yaw=90, as in the reported Sunny side view.
        v=[(x,y,z) for z in (0,51.5,61.5,73.5,86) for x in (-12,12) for y in (-6,6)]
        front=[(-6,8,73.5),(6,8,73.5)];back=[(-6,-8,73.5),(6,-8,73.5)]
        v.extend(front+back+[(0,8,73.5),(40,8,73.5),(-40,8,73.5)])
        body=Piece('Upper body',Mesh(v,[]));head=Piece('Head',Mesh([(-5,0,86),(5,0,100)],[]));frames=shape_frames([body,head]);cam=Camera(yaw=90,pitch=0,width=500,height=500,extent=100,exaggeration=1)
        for amount in (-100,100):
            out=piece_vertices(body,{'Bust size':amount},frames)
            for a,b in zip(v[-7:-5],out[-7:-5]):
                self.assertGreater((cam.project(*b)[0]-cam.project(*a)[0])*amount,0)
                self.assertEqual((a[0],a[2]),(b[0],b[2]))
            self.assertEqual(out[-5:-3],v[-5:-3]) # back unchanged
            self.assertGreater((out[-3][1]-v[-3][1])*amount,0) # gently blended sternum
            self.assertEqual(out[-2:],v[-2:])
        self.assertEqual(piece_vertices(body,{},frames),v)

    def test_bust_broad_blend_and_bounded_armor_stretch(self):
        from ftt.characters.body_studio import shape_frames
        import math
        # Coarse triangulated clothing-like chest, including center seam.
        xs=list(range(-18,19,2));zs=[65,69,73.5,78,82];v=[]
        for z in zs:
            for x in xs:
                v.append((x,8-.012*x*x,z))
        n=len(v);v.extend([(x,-8,z) for z in zs for x in xs]);v.extend([(x,y,z) for z in (0,51.5,61.5,86) for x in (-12,12) for y in (-6,6)])
        v.extend([(40,0,73.5),(-40,0,73.5)])
        faces=[]
        for j in range(len(zs)-1):
            for i in range(len(xs)-1):
                a=j*len(xs)+i;b=a+len(xs);faces.extend([(a,a+1,b),(a+1,b+1,b)])
        p=Piece('Inventory outfit: test armor',Mesh(v,faces));head=Piece('Head',Mesh([(-5,0,86),(5,0,100)],[]));frames=shape_frames([p,head]);frame=frames[0]
        for amount in (-100,100):
            out=piece_vertices(p,{'Bust size':amount},frames);d=[abs(a[1]-b[1]) for a,b in zip(v,out)]
            self.assertGreater(max(d),0);self.assertLessEqual(max(d),min(frame.chest_depth*.18,frame.height*.018)+1e-8)
            row=d[2*len(xs):3*len(xs)];self.assertGreaterEqual(row[len(xs)//2],max(row)*.7)
            for a,b in zip(row,reversed(row)):self.assertAlmostEqual(a,b)
            self.assertEqual(out[n:2*n],v[n:2*n]);self.assertEqual(out[-2:],v[-2:]);self.assertEqual(p.mesh.vertices,v)
            for tri in faces:
                for i,j in zip(tri,tri[1:]+tri[:1]):
                    self.assertLessEqual(math.dist(out[i],out[j]),math.dist(v[i],v[j])*1.25)

    def test_face_components_share_frame(self):
        from ftt.characters.body_studio import shape_frames
        p=Piece('Head',Mesh([(-5,0,100),(5,0,100),(-5,0,110),(5,0,110),(-5,0,120),(5,0,120)],[]));eye=Piece('Left eye',Mesh([(5,0,110)],[]));frames=shape_frames([p,eye]);a=piece_vertices(p,{'Cheek width':100},frames);b=piece_vertices(eye,{'Cheek width':100},frames);self.assertEqual(a[3],b[0]);self.assertGreater(b[0][0],5);self.assertEqual(a[0],p.mesh.vertices[0])
    def test_misaligned_attachment_report(self):
        from ftt.characters.character_preview import aligned_pieces
        head=Piece('Head',Mesh([(0,0,100),(0,0,120)],[]));hair=Piece('Hair',Mesh([(0,0,0),(0,0,10)],[]));eye=Piece('Left eye',Mesh([(0,0,110)],[]));pieces,notes=aligned_pieces([head,hair,eye],[]);self.assertEqual(pieces,[head,eye]);self.assertIn('Hair: omitted',notes[0]);self.assertEqual(hair.mesh.vertices[-1],(0,0,10))

class PrivateTests(unittest.TestCase):
    def setUp(self):
        fixture=test_character_preview.CharacterPreviewTests();fixture.setUp();self.addCleanup(fixture.doCleanups);self.__dict__.update({k:v for k,v in fixture.__dict__.items() if k in ('root','master','idx','row','c','raw')})
    def test_private_skin_and_eyes(self):
        skin=next(r for r in self.c.resources if r.label.startswith('Head texture'));body=next(r for r in self.c.resources if r.label.startswith('Body skin texture'));eye=next(r for r in self.c.resources if r.editable and r.row.typ=='EYES');original=self.master.read_bytes()
        self.c.replace_private(skin,self.raw);self.c.replace_private(body,self.raw);self.c.replace(eye,self.raw)
        name,blob,assets=self.c.build('SunnyPrivate');r=list(walk(blob));npc=next(x for x in r if x.typ=='NPC_');race=next(x for x in r if x.typ=='RACE');eye_new=next(x for x in r if x.typ=='EYES');old=self.idx.read(self.row).fields();new=npc.fields();self.assertEqual(new['RNAM'],P('<I',race.id));self.assertEqual(new['ENAM'],P('<I',eye_new.id));self.assertEqual({k:v for k,v in old.items() if k not in ('RNAM','ENAM')},{k:v for k,v in new.items() if k not in ('RNAM','ENAM')});self.assertEqual(npc.id,self.row.id);self.assertEqual(len(assets),3)
        slots=dict((i,string(b).replace('\\','/')) for i,_,_,_,b in race_slots(list(fields(race.data())),True) if b);self.assertTrue(all('textures/'+slots[x.slot] in assets for x in (skin,body)));self.assertNotIn(skin.path,assets);self.assertEqual(self.master.read_bytes(),original)
        pieces,_=load_pieces(self.c);self.assertNotIn(self.raw,combine(self.c,pieces)[0].textures.values());self.assertIn(self.raw,combine(self.c,pieces,True)[0].textures.values())
        p=self.root/'SunnyPrivate.esp';p.write_bytes(blob);from records import Index
        reloaded=Index([self.master,p]);self.assertEqual(reloaded.winners[self.row.identity].source,'sunnyprivate.esp');self.assertIn(('sunnyprivate.esp',race.id&0xffffff),reloaded.winners)
    def test_private_and_shared_mesh(self):
        from test_gpu import textured_nif
        r=next(r for r in self.c.resources if r.label.startswith('Upper body mesh'))
        raw=textured_nif().replace(struct.pack('<3f',-100.,-100.,0.),struct.pack('<3f',-120.,-100.,0.),1)
        self.c.replace_mesh(r,raw);name,blob,assets=self.c.build('Mesh');self.assertIn(raw,assets.values());self.assertNotIn(r.path,assets);race=next(x for x in walk(blob) if x.typ=='RACE');path=next(string(b) for i,_,_,_,b in race_slots(list(fields(race.data())),True) if i==r.slot);self.assertEqual(assets['meshes/'+path.replace('\\','/')],raw)
        pieces,_=load_pieces(self.c);self.assertNotEqual(combine(self.c,pieces)[0].vertices,combine(self.c,pieces,True)[0].vertices)
        self.c.private_meshes.clear();self.c.replace_mesh(r,raw,True);p=self.root/'shared.zip';self.c.export_shared(p)
        with zipfile.ZipFile(p) as z:self.assertEqual(z.namelist(),[r.path]);self.assertEqual(z.read(r.path),raw)
        with self.assertRaises(ValueError):self.c.replace_mesh(r,b'bad')
    def test_mesh_studio_ui(self):
        from unittest.mock import patch
        from app import App
        from ftt.records.record_ui import RecordStudio
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        try:
            a.game_master=SimpleNamespace(path=self.master);s=RecordStudio(a,autoload=False);s.index=self.idx;s.root=self.root;s.selected=self.row;w=s.asset_workshop();deadline=time.monotonic()+5
            while w.model_future and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertTrue(any(w.character.private_allowed(w.character.resources[int(i)]) for i in w.tree.get_children()));w.open_shapes();w.geometry('1100x700');a.update();b=w.shape_window;self.assertEqual(w.edit_tabs.select(),str(w.shape_tab));self.assertTrue(b.winfo_ismapped());self.assertIn('Bust size',b.vars);w.side_models();self.assertEqual(w.models[0].camera.yaw,90);self.assertEqual(w.models[1].camera.yaw,90);self.assertGreater(w.models[0].canvas.winfo_height(),100);self.assertEqual(b.winfo_toplevel(),w); b.vars['Waist'].set(45);b.apply();self.assertEqual(w.character.shape_values['Waist'],45);b.reset();b.flush();self.assertFalse(any(w.character.shape_values.values()));b.close();w.scope_filter.set('Shared meshes');w.fill_resources();self.assertTrue(w.tree.get_children());self.assertEqual(w.import_btn.cget('text'),'Import edited NIF…');self.assertIn('ALL characters',w.edit_scope.get());w.destroy();s.close()
        finally:a.destroy()
