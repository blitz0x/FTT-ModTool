import math,struct,tempfile,unittest,time
from pathlib import Path
from meshes import Mesh,MeshLibrary,parse_nif,IDENTITY
from native_animation import *
from test_meshes import P
from test_gpu import textured_nif
from test_dismember_preview import unpack_fixture


def file(kinds,blobs,names,roots):
    types=list(dict.fromkeys(kinds));ss=[s.encode() for s in names];ts=[s.encode() for s in types]
    return b'Gamebryo File Format, Version 20.2.0.7\n'+P('IBIII',0x14020007,1,11,len(blobs),34)+b'\0\0\0'+P('H',len(ts))+b''.join(P('I',len(t))+t for t in ts)+P(f'{len(kinds)}H',*[types.index(k) for k in kinds])+P(f'{len(blobs)}I',*map(len,blobs))+P('II',len(ss),max(map(len,ss),default=0))+b''.join(P('I',len(t))+t for t in ss)+P('I',0)+b''.join(blobs)+P('I',len(roots))+b''.join(P('i',i) for i in roots)

def node(name,children=(),translation=(0,0,0),rotation=IDENTITY):
    return P('iiiI3f9ffIi',name,0,-1,14,*translation,*rotation,1,0,-1)+P('I',len(children))+b''.join(P('i',i) for i in children)+P('I',0)

def skeleton_fixture():
    return file(['NiNode']*2,[node(0,[1]),node(1,translation=(0,0,2))],['Bip01','Bip01 Head'],[0])

def clip_fixture(compact=False):
    seq=P('iIIiiB5i',0,1,1,1,-1,0,1,-1,2,-1,-1)+P('fiI3fiiH',1,-1,0,1,0,2,-1,0,0)
    names=['Idle','Bip01 Head','NiTransformController']
    if not compact:
        interp=P('3f4ffi',0,0,2,1,0,0,0,1,2)
        data=P('II',2,1)+P('5f',0,1,0,0,0)+P('5f',2,math.sqrt(.5),0,0,math.sqrt(.5))+P('II',0,0)
        return file(['NiControllerSequence','NiTransformInterpolator','NiTransformData'],[seq,interp,data],names,[0])
    interp=P('2f2i3f4ff3I6f',0,2,2,3,0,0,2,1,0,0,0,1,0,65535,65535,0,2,0,0,0,0)
    data=P('II12h',0,12,0,0,32767,0,0,32767,32767,0,32767,32767,0,32767)
    return file(['NiControllerSequence','NiBSplineCompTransformInterpolator','NiBSplineData','NiBSplineBasisData'],[seq,interp,data,P('I',4)],names,[0])

def weighted_fixture():
    types,ids,bs=unpack_fixture(textured_nif(),4);shape=bytearray(bs[0]);struct.pack_into('<i',shape,len(shape)-4,4);bs[0]=bytes(shape)
    skin=P('iiiIi',5,-1,6,1,7);tf=P('9f3ff',*IDENTITY,0,0,0,1);data=tf+P('IB',1,1)+tf+P('4fH',0,0,0,1,3)+b''.join(P('Hf',i,1.) for i in range(3))
    return file([types[i].decode() for i in ids]+['NiSkinInstance','NiSkinData','NiNode','NiNode'],bs+[skin,data,node(0,[7]),node(1,translation=(0,0,2))],['Bip01','Bip01 Head'],[0,6])

class AnimationTests(unittest.TestCase):
    def test_real_binary_subset_and_deform(self):
        bones=skeleton(skeleton_fixture());self.assertEqual([b.name for b in bones],['bip01','bip01 head']);self.assertEqual(bones[1].parent,0)
        clip=load_clip(clip_fixture());rig=Rig(bones,clip);self.assertEqual(clip.duration,2)
        m=Mesh([(1.,0.,2.),(0.,0.,2.),(0.,1.,2.)],[(0,1,2)]);m.animation_weights=[(('bip01 head',1.),)]*3;w=rig.bind(m)
        new=rig.deform(m,w,rig.pose(1));self.assertAlmostEqual(new.vertices[0][0],math.sqrt(.5));self.assertAlmostEqual(new.vertices[0][1],math.sqrt(.5));self.assertEqual(new.vertices[1],m.vertices[1]);self.assertEqual(m.vertices[0],(1.,0.,2.));self.assertIs(new.faces,m.faces)
        self.assertEqual(rig.deform(m,w,rig.pose(0)).vertices,m.vertices)
    def test_nonidentity_native_matrix_matches_quaternion(self):
        # Native file rows rotate +X to +Y. An identical KF orientation
        # must yield identity skinning, even with a translated child bone.
        rows=(0,-1,0,1,0,0,0,0,1)
        raw=file(['NiNode']*2,[node(0,[1],rotation=rows),node(1,translation=(2,0,0))],['Bip01','Bip01 Head'],[0])
        bones=skeleton(raw);world=world_pose(bones)
        self.assertEqual(world[1][0],(0.,2.,0.))
        clip=Clip(0,1,{'bip01':lambda t:((0,0,0),(math.sqrt(.5),0,0,math.sqrt(.5)),1.)})
        rig=Rig(bones,clip);m=Mesh([(0.,2.,0.),(1.,2.,0.),(0.,3.,0.)],[(0,1,2)])
        m.animation_weights=[(('bip01 head',1.),)]*3
        posed=rig.deform(m,rig.bind(m),rig.pose(.5))
        for a,b in zip(m.vertices,posed.vertices):self.assertLess(math.dist(a,b),1e-6)

    def test_bind_frame_consensus_and_isolation(self):
        bones=[Bone('root',-1,REST),Bone('arm',0,((2,0,0),IDENTITY,1)),Bone('head',0,((0,0,3),IDENTITY,1))]
        clip=Clip(0,1,{'arm':lambda t:((2,0,0),(1,0,0,0),1.)});rig=Rig(bones,clip)
        frame=((5.,6.,7.),quat((math.sqrt(.5),0,0,math.sqrt(.5))),1.)
        m=Mesh([(5.,6.,7.),(5.,8.,7.),(5.,6.,10.)],[(0,1,2)])
        m.animation_weights=[(('root',1.),),(('arm',1.),),(('head',1.),)]
        # C = frame; authored inverse binds are the individual rest inverses.
        m.animation_bindings=[(frame,{'bones':{b.name:rig.rest[i] for i,b in enumerate(bones)}})]
        w=rig.bind(m);self.assertEqual(w.bind_matches,3);self.assertEqual(w.frame,frame)
        # A skeleton +X translation appears as +Y in this preview frame.
        posed=rig.deform(m,w,[((1.,0.,0.),IDENTITY,1.)]*3)
        for a,b in zip(m.vertices,posed.vertices):self.assertLess(math.dist((a[0],a[1]+1,a[2]),b),1e-6)
        m.animation_bindings=[(frame,{'bones':{'root':REST}})];self.assertEqual(rig.bind(m).bind_matches,0)

    def test_in_place_travel_locks_all_root_axes_and_preserves_limb_motion(self):
        bones=[Bone('bip01',-1,REST),Bone('bip01 nonaccum',0,((0,0,1),IDENTITY,1)),Bone('leg',1,((1,0,0),IDENTITY,1))]
        clip=Clip(0,2,{'bip01':lambda t:((100*t,20*t,0),(1,0,0,0),1.),'bip01 nonaccum':lambda t:((0,3*t,1+.5*t),(1,0,0,0),1.),'leg':lambda t:((1,0,0),(math.cos(t/2),0,0,math.sin(t/2)),1.)})
        rig=Rig(bones,clip);m=Mesh([(1.,0.,1.),(2.,0.,1.),(1.,1.,1.)],[(0,1,2)]);m.animation_weights=[(('leg',1.),)]*3;w=rig.bind(m)
        with self.assertRaisesRegex(ValueError,'Unsafe skeletal deformation'):rig.deform(m,w,rig.pose(1))
        out=rig.deform(m,w,rig.pose(1,in_place=True))
        self.assertAlmostEqual(out.vertices[0][0],1.);self.assertAlmostEqual(out.vertices[0][1],0.);self.assertAlmostEqual(out.vertices[0][2],1.)
        self.assertAlmostEqual(out.vertices[1][0],1+math.cos(1));self.assertAlmostEqual(out.vertices[1][1],math.sin(1))
        self.assertEqual(m.vertices[0],(1.,0.,1.))
    def test_in_place_locks_root_in_any_preview_basis(self):
        # Skeleton X is the preview vertical axis; strip all root motion.
        bones=[Bone('bip01',-1,REST)];rig=Rig(bones,Clip(0,1,{'bip01':lambda t:((2,9,0),(1,0,0,0),1.)}))
        frame=((5,6,7),quat((math.sqrt(.5),0,math.sqrt(.5),0)),1.)
        p=rig.pose(.5,in_place=True,frame=frame)[0][0]
        self.assertAlmostEqual(p[0],0);self.assertAlmostEqual(p[1],0);self.assertAlmostEqual(p[2],0)
    def test_grounding_shared_across_comparison_and_not_head_only(self):
        bones=[Bone('bip01',-1,REST),Bone('pelvis',0,REST)]
        rig=Rig(bones,Clip(0,1,{'pelvis':lambda t:((0,0,3*t),(1,0,0,0),1.)}))
        a=Mesh([(0.,0.,0.),(2.,0.,0.),(0.,0.,4.),(0.,0.,-100.)],[(0,1,2)])
        b=Mesh([(0.,0.,0.),(2.,0.,0.),(0.,0.,5.),(0.,0.,-100.)],[(0,1,2)])
        for m in (a,b):m.animation_weights=[(('pelvis',1.),)]*3+[()]
        w=[rig.bind(m) for m in (a,b)]
        plain=comparison_pose(rig,[a,b],w,.5,True,False)
        grounded=comparison_pose(rig,[a,b],w,.5,True,True)
        self.assertAlmostEqual(plain[0].vertices[0][2],1.5)
        self.assertAlmostEqual(grounded[0].vertices[0][2],0.)
        self.assertAlmostEqual(grounded[1].vertices[2][2],5.)
        self.assertEqual(a.vertices[0],(0.,0.,0.))

    def test_playback_clock_wraps_and_one_shot(self):
        from animation_ui import advance_clock
        elapsed=0;cycles=0
        for _ in range(30):
            elapsed,n,ended=advance_clock(elapsed,.25,1.,True);cycles+=n;self.assertFalse(ended)
        self.assertEqual(cycles,7);self.assertEqual(elapsed,.5)
        self.assertEqual(advance_clock(.75,.25,1.,False),(1.,0,True))
        self.assertEqual(advance_clock(.75,.25,1.,True),(0.,1,False))

    def test_reject_exploding_triangle(self):
        rig=Rig(skeleton(skeleton_fixture()),load_clip(clip_fixture()));m=Mesh([(0.,0.,2.),(1.,0.,2.),(0.,1.,2.)],[(0,1,2)])
        m.animation_weights=[(('bip01',1.),),(('bip01 head',1.),),(('bip01',1.),)]
        w=rig.bind(m)
        with self.assertRaisesRegex(ValueError,'Unsafe skeletal deformation'):
            rig.deform(m,w,[REST,((100.,0.,0.),IDENTITY,1.)])
        self.assertEqual(m.vertices[1],(1.,0.,2.))

    def test_compact_spline(self):
        clip=load_clip(clip_fixture(True));rig=Rig(skeleton(skeleton_fixture()),clip);a=rig.pose(1)[1];self.assertAlmostEqual(a[0][0],1.);self.assertAlmostEqual(a[0][2],0.)
        self.assertEqual(spline([(0.,),(1.,),(2.,),(3.,)],0),(0.,));self.assertEqual(spline([(0.,),(1.,),(2.,),(3.,)],1),(3.,))
    def test_skin_data_extracted_only_for_preview(self):
        raw=weighted_fixture();a=parse_nif(raw,True);b=parse_nif(raw)
        self.assertEqual(a.skin_weights,[(('bip01 head',1.),)]*3);self.assertEqual(b.skin_weights,[]);self.assertEqual(a.vertices,b.vertices);self.assertEqual(a.faces,b.faces);self.assertEqual(len(a.skin_bindings),1);self.assertEqual(b.skin_bindings,[])
    def test_missing_weights_fail_closed(self):
        rig=Rig(skeleton(skeleton_fixture()),load_clip(clip_fixture()));m=Mesh([(0,0,0)]*3,[(0,1,2)]);m.animation_weights=[(('missing',1.),)]*3
        with self.assertRaisesRegex(ValueError,'Missing compatible'):rig.bind(m)
        with self.assertRaises(ValueError):load_clip(clip_fixture()[:-15])
    def test_discovery_and_external_file(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);d=root/'Meshes'/'Characters'/'_Male';d.mkdir(parents=True);(d/'skeleton.nif').write_bytes(skeleton_fixture());(d/'mtidle.kf').write_bytes(clip_fixture());(d/'weapidle.kf').write_bytes(b'bad');rig,path,skel=load_rig(MeshLibrary(root),True);self.assertTrue(path.endswith('mtidle.kf'));self.assertEqual(rig.matched,1)
            self.assertEqual(load_rig(MeshLibrary(root),False,external=d/'mtidle.kf')[1],'mtidle.kf')
    def test_library_discovery_and_selected_clip(self):
        from animation_library import filtered,category
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);d=root/'Meshes'/'Characters'/'_Male';d.mkdir(parents=True)
            (d/'skeleton.nif').write_bytes(skeleton_fixture())
            for name in ('mtidle.kf','mtwalkforward.kf','1haattack.kf'):(d/name).write_bytes(clip_fixture())
            first=d/'1stperson';first.mkdir();(first/'idle.kf').write_bytes(clip_fixture())
            lib=MeshLibrary(root);paths=animation_paths(lib);self.assertEqual(len(paths),3)
            walk=filtered(paths,'Walk / run','forward');self.assertEqual(len(walk),1)
            self.assertEqual(category(walk[0]),'Walk / run');self.assertEqual(load_rig(lib,False,path=walk[0])[1],walk[0])
            self.assertEqual(len(filtered(paths,'Combat / weapons')),1)
    def test_archived_idle_is_discoverable(self):
        from meshes import BSA
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'Fallout - Meshes.bsa';folder=b'meshes\\characters\\_male\\locomotion\0';name=b'mtidle.kf\0';raw=clip_fixture();pos=36+16+1+len(folder)+16+len(name)
            p.write_bytes(P('4s8I',b'BSA\0',104,36,3,1,1,len(folder),len(name),1)+P('QII',0,1,52+len(name))+P('B',len(folder))+folder+P('QII',0,len(raw),pos)+name+raw)
            lib=MeshLibrary(Path(t));paths=find_assets(lib,False);self.assertEqual(paths,['meshes/characters/_male/locomotion/mtidle.kf']);self.assertEqual(lib.read_asset(paths[0]),raw)
    def test_workshop_play_stop_and_edit(self):
        from test_character_preview import CharacterPreviewTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        from types import SimpleNamespace
        from unittest.mock import patch
        f=CharacterPreviewTests();f.setUp();self.addCleanup(f.doCleanups)
        for name in ('head','body','hair','eye','outfit'):(f.root/'meshes'/f'{name}.nif').write_bytes(weighted_fixture())
        d=f.root/'meshes'/'characters'/'_male';d.mkdir(parents=True);(d/'skeleton.nif').write_bytes(skeleton_fixture());(d/'mtidle.kf').write_bytes(clip_fixture());(d/'mtwalkforward.kf').write_bytes(clip_fixture())
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            a.game_master=SimpleNamespace(path=f.master);studio=RecordStudio(a,autoload=False);studio.index=f.idx;studio.root=f.root;win=studio.browse_characters().open()
            def wait(pred,seconds=5):
                end=time.monotonic()+seconds
                while not pred() and time.monotonic()<end:a.update();time.sleep(.02)
                self.assertTrue(pred(),win.animation.status.get())
            wait(lambda:not win.model_future);cam=win.models[0].camera;cam.yaw=53;cam.pitch=21;cam.zoom=2.5;cam.x+=3;cam.z+=7;win.sync_camera(0);expected=(cam.yaw,cam.pitch,cam.zoom,cam.x,cam.y,cam.z,cam.extent)
            def view_state(v):
                c=v.camera;return (c.yaw,c.pitch,c.zoom,c.x,c.y,c.z,c.extent)
            win.outfit.set('Reference body (no outfit)');win.load_model();wait(lambda:not win.model_future);self.assertTrue(all(view_state(v)==expected for v in win.models));old=[v.mesh for v in win.models];project=dict(a.world.project_characters);win.animation.toggle();wait(lambda:win.models[0].mesh is not old[0]);self.assertEqual(win.models[0].mesh.vertices,win.models[1].mesh.vertices);self.assertEqual(a.world.project_characters,project);self.assertTrue(all(view_state(v)==expected for v in win.models));win.animation.open_library();browser=win.animation.browser;wait(lambda:len(browser.animation_tree.get_children())==2);self.assertIsNone(a.grab_current());browser.animation_query.set('walk');a.update();self.assertEqual(len(browser.animation_tree.get_children()),1);browser.animation_tree.selection_set(browser.animation_tree.get_children()[0]);browser.play_selected();wait(lambda:win.animation.rig is not None);self.assertTrue(win.animation.asset_path.endswith('mtwalkforward.kf'));self.assertTrue(all(view_state(v)==expected for v in win.models));browser.destroy();self.assertIsNone(win.animation.browser)
            # Short native clip interval exercises the real Tk scheduler and worker.
            win.animation.rig.clip.stop=win.animation.rig.clip.start+.22
            from animation_ui import comparison_pose as real_pose
            calls=[0]
            def intermittent(*args):
                calls[0]+=1
                if calls[0]%3==1:raise UnsafePose('synthetic stretched edge')
                return real_pose(*args)
            with patch('animation_ui.comparison_pose',side_effect=intermittent):
                wait(lambda:win.animation.cycles>=3 and win.animation.rejected>=2)
                self.assertTrue(win.animation.running);self.assertIn('unsafe frames skipped',win.animation.status.get());self.assertTrue(all(view_state(v)==expected for v in win.models))
            win.animation.loop.set(False);wait(lambda:win.animation.ended);self.assertFalse(win.animation.running);win.animation.loop.set(True);win.animation.loop_changed();wait(lambda:win.animation.cycles>=1);self.assertTrue(win.animation.running)
            with patch('animation_ui.comparison_pose',side_effect=UnsafePose('persistent invalid sample')):
                wait(lambda:not win.animation.running)
                self.assertIn('no safe pose',win.animation.status.get());self.assertIs(win.models[0].mesh,old[0]);self.assertIs(win.models[1].mesh,old[1]);self.assertIsNone(win.animation.timer)
            win.animation.toggle();wait(lambda:win.animation.rig is not None);win.animation.toggle();self.assertFalse(win.animation.running);win.animation.stop();self.assertIs(win.models[0].mesh,old[0]);self.assertIsNone(win.animation.timer);win.animation.toggle();win.refresh_models();self.assertFalse(win.animation.running);self.assertIsNone(win.animation.timer);win.destroy();studio.close()
        finally:a.destroy()
