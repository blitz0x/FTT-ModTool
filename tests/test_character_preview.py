import unittest,tempfile,time
from pathlib import Path
from types import SimpleNamespace
from PIL import Image
from core import record,group,node_count,z,P
from records import Index
from meshes import MeshLibrary
from ftt.characters.character_workshop import Character
from ftt.characters.character_preview import named_npcs,outfits,load_pieces,combine
from ftt.materials.texture_import import import_texture
from test_gpu import textured_nif

class CharacterPreviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        race=record('RACE',0x100,[('EDID',z('Human')),('NAM0',b''),('FNAM',b''),('INDX',P('<I',0)),('MODL',z('head.nif')),('ICON',z('head.dds')),('INDX',P('<I',6)),('MODL',z('eye.nif')),('NAM1',b''),('FNAM',b''),('INDX',P('<I',0)),('MODL',z('body.nif')),('INDX',P('<I',3)),('ICON',z('body.dds'))]);eye=record('EYES',0x101,[('EDID',z('Brown')),('ICON',z('eye.dds')),('DATA',b'\1')]);hair=record('HAIR',0x102,[('EDID',z('Hair')),('MODL',z('hair.nif')),('ICON',z('hair.dds')),('DATA',b'\1')]);armor=record('ARMO',0x104,[('EDID',z('Outfit')),('FULL',z('Wasteland clothing')),('BMDT',P('<I',4)+bytes(4)),('MODL',z('male.nif')),('MOD3',z('outfit.nif'))]);npc=record('NPC_',0x103,[('EDID',z('SunnyTest')),('FULL',z('Sunny Smiles')),('ACBS',b'\1'+bytes(23)),('RNAM',P('<I',0x100)),('HNAM',P('<I',0x102)),('ENAM',P('<I',0x101)),('CNTO',P('<Ii',0x104,1))]);unnamed=record('NPC_',0x105,[('EDID',z('UnnamedNPC')),('ACBS',bytes(24))]);body=group(0,'RACE',race)+group(0,'EYES',eye)+group(0,'HAIR',hair)+group(0,'ARMO',armor)+group(0,'NPC_',npc+unnamed);self.master=self.root/'FalloutNV.esm';self.master.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body);self.idx=Index([self.master]);self.row=self.idx.winners['falloutnv.esm',0x103];self.c=Character(self.idx,self.row,MeshLibrary(self.root));(self.root/'meshes').mkdir();(self.root/'textures').mkdir()
        for name in ('head','body','hair','eye','outfit'):(self.root/'meshes'/f'{name}.nif').write_bytes(textured_nif())
        for name in ('head','body','hair','eye','rock'):Image.new('RGB',(8,8),'red').save(self.root/'textures'/f'{name}.dds')
        p=self.root/'blue.png';Image.new('RGB',(32,32),'blue').save(p);self.raw=import_texture(p)
    def test_search_and_outfit(self):
        rows,n=named_npcs(self.idx);self.assertEqual(rows[0],self.row);self.assertEqual(n,2);self.assertEqual(named_npcs(self.idx,'sunny smiles')[0],[self.row]);self.assertEqual(outfits(self.c)[0].path,'meshes/outfit.nif')
    def test_assembly_comparison_and_reset(self):
        pieces,notes=load_pieces(self.c,outfits(self.c)[0]);self.assertEqual(notes,['Right eye: no loaded race eye mesh']);self.assertEqual({p.label for p in pieces},{'Head','Hair','Left eye','Inventory outfit: Wasteland clothing'});original,_,_=combine(self.c,pieces);eye=next(r for r in self.c.resources if r.editable and r.row.typ=='EYES');self.c.replace(eye,self.raw);edited,_,_=combine(self.c,pieces,True);self.assertEqual(original.vertices,edited.vertices);self.assertEqual(original.faces,edited.faces);self.assertEqual(original.uvs,edited.uvs);self.assertNotIn(self.raw,original.textures.values());self.assertIn(self.raw,edited.textures.values());self.assertEqual(len([p for p,q in zip(original.parts,edited.parts) if p!=q]),1);self.c.replacements.clear();self.assertEqual(original.parts,combine(self.c,pieces,True)[0].parts);self.assertLess(len(combine(self.c,pieces,False,True)[0].faces),len(original.faces))
    def test_paint_head_mapping_and_private_texture(self):
        from ftt.projects.project_characters import draft,restore
        pieces,_=load_pieces(self.c);head=next(p for p in pieces if p.label=='Head');r=head.resource
        before=combine(self.c,pieces,True,True,True)[0];self.assertTrue(before.paint_head_ranges)
        a,n,k,resource=before.paint_head_ranges[0];self.assertEqual(resource,r);self.assertEqual(before.textures[k],self.c.texture(r))
        self.c.replace_private(r,self.raw);after=combine(self.c,pieces,True,True,True)[0];self.assertEqual(after.textures[after.paint_head_ranges[0][2]],self.raw);self.assertEqual(before.faces,after.faces)
        restored=Character(self.idx,self.row,MeshLibrary(self.root));restore(restored,draft(self.c));self.assertEqual(restored.texture(r),self.raw)

    def test_missing_outfit_falls_back_to_body(self):
        (self.root/'meshes'/'outfit.nif').unlink();pieces,notes=load_pieces(self.c,outfits(self.c)[0]);self.assertIn('Upper body',[p.label for p in pieces]);self.assertTrue(any('outfit' in n.lower() for n in notes))
    def test_opengl_before_after_pixels(self):
        from native_gl import Renderer
        from viewport import Camera
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close);pieces,_=load_pieces(self.c);hair=next(p for p in pieces if p.label=='Hair');self.c.replace(hair.resource,self.raw);cam=Camera(width=160,height=120,extent=200,exaggeration=1,pitch=85,yaw=0)
        before=combine(self.c,[hair])[0];after=combine(self.c,[hair],True)[0]
        r.begin(cam);r.draw(before);p=r.pixel(80,60,120);self.assertGreater(p&255,(p>>16)&255)
        r.begin(cam);r.draw(after);p=r.pixel(80,60,120);self.assertGreater((p>>16)&255,p&255)
        r.begin(cam);r.draw(before);p=r.pixel(80,60,120);self.assertGreater(p&255,(p>>16)&255)
    def test_pan_in_screen_plane(self):
        from viewport import Camera
        from ftt.characters.character_workshop_ui import pan_character_camera
        for pitch in (0,30,-35,85):
            cam=Camera(width=800,height=600,extent=150,pitch=pitch,yaw=28,zoom=2,exaggeration=1)
            before=cam.project(10,20,30);pan_character_camera(cam,50,-80);after=cam.project(10,20,30)
            self.assertAlmostEqual(after[0]-before[0],50);self.assertAlmostEqual(after[1]-before[1],-80);self.assertAlmostEqual(after[2],before[2])
    def test_ui_search_compare_and_camera(self):
        from unittest.mock import patch
        from app import App
        from ftt.records.record_ui import RecordStudio
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        try:
            a.game_master=SimpleNamespace(path=self.master);studio=RecordStudio(a,autoload=False);studio.index=self.idx;studio.root=self.root;picker=studio.browse_characters();picker.q.set('Sunny Smiles');win=picker.open();deadline=time.monotonic()+5
            while win.model_future and time.monotonic()<deadline:a.update();time.sleep(.025)
            self.assertIsNotNone(win.models[0].mesh);self.assertEqual(win.models[0].mesh.faces,win.models[1].mesh.faces);win.zoom_compare(0,SimpleNamespace(num=4,delta=120));self.assertEqual(win.models[0].camera.zoom,win.models[1].camera.zoom);self.assertEqual(win.views.select(),str(win.compare_tab));
            self.assertTrue(win.facegen_mode.get());win.facegen_toggle.invoke();deadline=time.monotonic()+5
            while win.model_future and time.monotonic()<deadline:a.update();time.sleep(.025)
            self.assertFalse(win.character.facegen_preview);self.assertIn('FaceGen: off',win.model_status.get());self.assertTrue(win.facegen_toggle.instate(['!disabled']))
            win.facegen_toggle.invoke();deadline=time.monotonic()+5
            while win.model_future and time.monotonic()<deadline:a.update();time.sleep(.025)
            self.assertTrue(win.character.facegen_preview);self.assertIn('FaceGen: reference fallback',win.model_status.get())
            self.assertEqual(win.character.facegen_basis_preview,'Race + NIF');self.assertFalse(hasattr(win,'basis_toggle'));self.assertFalse(hasattr(win,'color_toggle'));self.assertFalse(win.character.facegen_color_preview)
            self.assertEqual(win.scope_filter.get(),'This NPC only');self.assertTrue(all(win.character.resources[int(i)].editable or win.character.private_allowed(win.character.resources[int(i)]) or win.character.body_mesh_allowed(win.character.resources[int(i)]) for i in win.tree.get_children()));self.assertIn('Sunny Smiles',win.scope_hint.get())
            win.scope_filter.set('Shared textures');win.fill_resources();self.assertTrue(all(win.character.shared_allowed(win.character.resources[int(i)]) for i in win.tree.get_children()));self.assertIn('ALL characters',win.edit_scope.get());self.assertFalse(win.export_btn.instate(['!disabled']))
            win.scope_filter.set('All components');win.fill_resources();self.assertEqual(len(win.tree.get_children()),len(win.character.resources));win.scope_filter.set('This NPC only');win.fill_resources()
            for mode in ('White','Black','Default','White'):
                win.background_swatches[mode].invoke();a.update();self.assertEqual(win.background_swatches[mode].cget('text'),'✓');self.assertEqual(sum(b.cget('text')=='✓' for b in win.background_swatches.values()),1)
                from mesh_view import PREVIEW_BACKGROUNDS
                from preferences import read_settings
                self.assertEqual(read_settings(a.preferences_path)['character_preview_background'],mode)
                self.assertTrue(all(v.background_mode==mode and v.canvas.cget('bg')==PREVIEW_BACKGROUNDS[mode][0] for v in win.models))
            win.toggle_preview_settings();a.update();win.light_preset.set('Directional');win.light_brightness.set('150%');win.light_direction.set('Back');win.light_controls[0].event_generate('<<ComboboxSelected>>');a.update()
            light=('Directional','150%','Back');self.assertEqual(win.lighting_settings(),light);self.assertTrue(all(v.preview_light==light for v in [*win.models,win.preview]));self.assertEqual(read_settings(a.preferences_path)['character_preview_light'],list(light))
            win.light_preset.set('Flat');win.change_lighting();self.assertTrue(win.light_controls[2].instate(['disabled']));win.light_reset.invoke();self.assertEqual(win.lighting_settings(),('Studio','100%','Front left'));win.light_preset.set('Directional');win.light_brightness.set('150%');win.light_direction.set('Back');win.change_lighting()
            from test_character_camera import head
            from meshes import Mesh
            previous=win.models[0].mesh;v,uv=head(270);test_mesh=Mesh(v,[],uv);test_mesh.preview_head_range=(0,len(v));win.models[0].mesh=test_mesh
            original_cam=win.models[0].camera;frame=(original_cam.x,original_cam.y,original_cam.z,original_cam.zoom,original_cam.extent)
            win.front_models();self.assertEqual(win.models[0].camera.yaw,270);self.assertEqual(win.models[1].camera.yaw,270)
            win.side_models();self.assertEqual(win.models[0].camera.yaw,180);self.assertEqual(win.models[1].camera.yaw,180);self.assertEqual((original_cam.x,original_cam.y,original_cam.z,original_cam.zoom,original_cam.extent),frame)
            win.set_front_offset(90);self.assertEqual(win.models[0].camera.yaw,0);self.assertEqual(read_settings(a.preferences_path)['character_camera_offsets'][win.project_key],90)
            win.set_front_offset(0);self.assertNotIn(win.project_key,read_settings(a.preferences_path)['character_camera_offsets']);win.models[0].mesh=previous
            win.front_models();self.assertEqual(win.models[0].camera.yaw,180);self.assertEqual(win.models[1].camera.yaw,180);cam=win.models[0].camera;old=cam.z;zoom=cam.zoom;win.start_model(0,SimpleNamespace(x=30,y=40));win.pan_compare(0,SimpleNamespace(x=60,y=90));self.assertGreater(cam.z,old);self.assertEqual(cam.zoom,zoom);self.assertEqual(win.models[1].camera.z,cam.z);self.assertEqual(win.models[1].camera.x,cam.x);win.stop_model(0);self.assertIsNone(win.models[0].origin)
            win.start_model(1,SimpleNamespace(x=30,y=40));win.orbit_compare(1,SimpleNamespace(x=30,y=20));self.assertLess(win.models[1].camera.pitch,0);self.assertEqual(win.models[0].camera.pitch,win.models[1].camera.pitch)
            win.toggle_fullscreen();self.assertTrue(win.fullscreen);win.exit_fullscreen();self.assertFalse(win.fullscreen);win.geometry('1100x700');a.update();self.assertTrue(win.import_btn.winfo_ismapped());self.assertTrue(win.save_btn.winfo_ismapped());self.assertTrue(win.export_menu_btn.winfo_ismapped());self.assertGreater(win.models[0].canvas.winfo_height(),100);win.fit_models();self.assertEqual(win.models[0].camera.zoom,win.models[1].camera.zoom)
            eye=next(r for r in win.character.resources if r.editable and r.row.typ=='EYES');win.character.replace(eye,self.raw);win.refresh_models();self.assertIn(self.raw,win.models[1].mesh.textures.values());self.assertNotIn(self.raw,win.models[0].mesh.textures.values());win.destroy()
            from ftt.characters.character_workshop_ui import CharacterWorkshop
            reopened=CharacterWorkshop(studio,self.row);self.assertEqual(reopened.background_mode.get(),'White');self.assertEqual(reopened.lighting_settings(),light);reopened.destroy();studio.close()
        finally:a.destroy()

    def test_face_body_texture_workspaces(self):
        from unittest.mock import patch
        from app import App
        from ftt.records.record_ui import RecordStudio
        from ftt.characters.character_workshop_ui import resource_region
        from texture_remaster_ui import RemasterDialog
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        try:
            a.game_master=SimpleNamespace(path=self.master);studio=RecordStudio(a,autoload=False);studio.index=self.idx;studio.root=self.root;studio.selected=self.row;win=studio.asset_workshop();win.geometry('1100x700')
            deadline=time.monotonic()+5
            while win.model_future and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIsNone(win.model_future)
            a.update();self.assertEqual([win.edit_tabs.tab(t,'text') for t in win.edit_tabs.tabs()],['Face','Body','Textures & meshes'])
            self.assertEqual(win.edit_tabs.select(),str(win.appearance_tab));self.assertEqual(win.selected().kind,'texture');self.assertTrue(win.remaster_btn.winfo_ismapped());self.assertTrue(win.import_btn.winfo_ismapped());self.assertGreater(win.tree.winfo_height(),100)
            win.edit_tabs.select(win.face_tab);a.update();b=win.shape_window;self.assertTrue(b.winfo_ismapped());self.assertTrue(win.head_only.get());self.assertTrue(win.hair_btn.winfo_ismapped());self.assertEqual(b.tabs.index(b.tabs.select()),1)
            b.vars['Nose tip'].set(60);b.apply();win.edit_tabs.select(win.shape_tab);a.update();self.assertFalse(win.head_only.get());self.assertIs(b,win.shape_window);b.vars['Waist'].set(75);b.apply();self.assertEqual(win.character.shape_values['Nose tip'],60)
            b.reset();b.flush();self.assertEqual(win.character.shape_values['Nose tip'],60);self.assertEqual(win.character.shape_values['Waist'],0)
            win.open_textures('Body');a.update();self.assertTrue(win.tree.get_children());self.assertTrue(all(resource_region(win.character.resources[int(i)])=='Body' for i in win.tree.get_children()));self.assertEqual(win.selected().kind,'texture');self.assertTrue(win.remaster_btn.instate(['!disabled']));self.assertEqual(win.views.select(),str(win.compare_tab))
            win.open_face();a.update();self.assertEqual(b.vars['Nose tip'].get(),60);win.open_textures('Face');a.update();self.assertTrue(all(resource_region(win.character.resources[int(i)])=='Face' for i in win.tree.get_children()));self.assertTrue(win.head_only.get())
            r=win.selected();self.assertEqual(r.kind,'texture');win.inspect_btn.invoke();a.update();self.assertEqual(win.views.select(),str(win.body));self.assertTrue(win.photos)
            with patch('texture_remaster_ui.RemasterDialog',autospec=True) as dialog:
                win.remaster_btn.invoke();dialog.assert_called_once();args=dialog.call_args.args;self.assertEqual(args[-1],r.path);args[2](self.raw)
            self.assertEqual(win.read_texture(r,False),self.raw);self.assertTrue(win.reset_btn.instate(['!disabled']));win.reset_btn.invoke();self.assertNotEqual(win.read_texture(r,False),self.raw)
            with patch('ftt.characters.character_workshop_ui.filedialog.askopenfilename',return_value=str(self.root/'blue.png')):
                win.import_btn.invoke()
            deadline=time.monotonic()+5
            while win.future and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIsNone(win.future);self.assertEqual(win.read_texture(r,False),self.raw);win.open_body();a.update();self.assertEqual(win.views.select(),str(win.compare_tab));self.assertTrue(win.project_btn.instate(['!disabled']));win.destroy();studio.close()
        finally:a.destroy()

    def test_selected_texture_can_open_2d_painter(self):
        from unittest.mock import patch
        from app import App
        from ftt.records.record_ui import RecordStudio
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        try:
            a.game_master=SimpleNamespace(path=self.master);studio=RecordStudio(a,autoload=False);studio.index=self.idx;studio.root=self.root;studio.selected=self.row;win=studio.asset_workshop();win.geometry('1100x700')
            deadline=time.monotonic()+5
            while win.model_future and time.monotonic()<deadline:a.update();time.sleep(.02)
            self.assertIsNone(win.model_future)
            win.open_textures('Body');a.update();r=win.selected();self.assertEqual(r.kind,'texture');self.assertTrue(win.paint_btn.instate(['!disabled']))
            with patch('ftt.characters.character_workshop_ui.messagebox.showerror') as err, patch('ftt.materials.texture_paint_ui.TexturePaintStudio',autospec=True) as dialog:
                win.paint_btn.invoke();dialog.assert_called_once();err.assert_not_called();args=dialog.call_args.args;self.assertIs(args[0],win);self.assertEqual(dialog.call_args.kwargs['title'].split(' — ',1)[-1],r.label.replace(' (shared race)',''))
            win.destroy();studio.close()
        finally:a.destroy()

    def test_material_palette_is_modeless_and_persistent(self):
        from unittest.mock import patch
        from app import App
        from ftt.records.record_ui import RecordStudio
        from preferences import read_settings
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        try:
            a.game_master=SimpleNamespace(path=self.master);studio=RecordStudio(a,autoload=False);studio.index=self.idx;studio.root=self.root;studio.selected=self.row;win=studio.asset_workshop()
            deadline=time.monotonic()+5
            while win.model_future and time.monotonic()<deadline:a.update();time.sleep(.02)
            a.update();before=tuple(v.mesh for v in win.models);self.assertIsNotNone(before[0]);self.assertTrue(before[0].material_skin_ranges)
            cameras=[(v.camera.x,v.camera.y,v.camera.z,v.camera.zoom,v.camera.yaw) for v in win.models]
            d=win.open_materials();self.assertIs(win.open_materials(),d);self.assertIsNone(a.grab_current())
            d.material_vars['skin_tone'].set('75%');d.material_vars['warmth'].set('-20%');d.apply_materials();a.update()
            self.assertEqual(read_settings(a.preferences_path)['character_preview_materials']['skin_tone'],75)
            self.assertTrue(all(v.preview_materials==win.material_settings for v in win.models));self.assertTrue(all(v.mesh is m for v,m in zip(win.models,before)))
            self.assertEqual(cameras,[(v.camera.x,v.camera.y,v.camera.z,v.camera.zoom,v.camera.yaw) for v in win.models]);d.destroy();win.destroy()
            from ftt.characters.character_workshop_ui import CharacterWorkshop
            win=CharacterWorkshop(studio,self.row);self.assertEqual(win.material_settings.warmth,-20);win.destroy();studio.close()
        finally:a.destroy()
