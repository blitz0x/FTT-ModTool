import base64, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from core import World, export_archive, export
from ftt.materials.texture_import import encode_dds
from ftt.materials.global_textures import TITLE, BACKGROUND, GROUPS, catalog, commit, merge_assets
from meshes import MeshLibrary
from test_location_workspace import IntegratedLocations
from multiworld import add,switch
from storage_stats import measure

PIP='textures/pipboy3000/xbox/english/pipboyarm01.dds'

def image(color):return encode_dds(Image.new('RGBA',(32,32),color))

class GlobalTextureTests(unittest.TestCase):
    setUp=IntegratedLocations.setUp
    def test_catalog_persistence_publish_and_undo(self):
        a=self.a;root=a.game_master.path.parent;raw=image((40,50,60,128));new=image((70,80,90,128))
        for path in (TITLE,BACKGROUND,PIP,'textures/interface/loading/loading01.dds','textures/interface/hud/test.dds'):
            f=root/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(raw)
        library=MeshLibrary(root)
        self.assertEqual(catalog(library,GROUPS[0]),[PIP]);self.assertEqual(catalog(library,GROUPS[1]),[TITLE]);self.assertEqual(catalog(library,GROUPS[2]),[BACKGROUND])
        e=a.workflows.explorer('Globals');self.assertEqual(e.selected_tab(),'Globals')
        commit(a,TITLE,new,a.world.global_textures);e.refresh();iid='global:'+TITLE
        self.assertTrue(e.tree.exists(iid));self.assertEqual(e.tree.set(iid,'include'),'Always')
        saved=a.world.global_textures;a.world=add(a.world,'Other','OtherTest',1,relief=0);self.assertIs(a.world.global_textures,saved);a.world=switch(a.world,0);self.assertIs(a.world.global_textures,saved);a.sync()
        path=root/'global.ftt';a.world.save(path);w=World.load(path);w.validate();self.assertEqual(w.global_textures,saved);self.assertGreater(dict(measure(path).categories)['Global textures'],0)
        out=root/'global.zip';r=export_archive(w,a.game_master,out);self.assertEqual(r['global_textures'],1)
        with zipfile.ZipFile(out) as z:self.assertEqual(z.read(TITLE),new);self.assertNotIn(BACKGROUND,z.namelist())
        self.assertEqual((root/TITLE).read_bytes(),raw)
        with self.assertRaisesRegex(ValueError,'full ZIP'):export(w,a.game_master,root/'invalid.esp')
        e.refresh();e.tree.selection_set(iid)
        with patch('ftt.projects.project_explorer.messagebox.askyesno',return_value=True):e.remove_selected()
        self.assertNotIn(TITLE,a.world.global_textures);a.undo_action();self.assertEqual(a.world.global_textures,saved)
        self.assertFalse(self.errors)
    def test_editor_reopen_and_paint(self):
        a=self.a;root=a.game_master.path.parent;raw=image((10,20,30,128));f=root/TITLE;f.parent.mkdir(parents=True);f.write_bytes(raw)
        e=a.workflows.explorer('Globals');win=e.open_global_texture(group=GROUPS[1]);a.update();self.assertEqual(win.path,TITLE);self.assertEqual(win.raw,raw)
        painter=win.paint();a.update()
        painter.doc.begin(5,(255,0,0),100);painter.doc.segment((5,5),(5,5));painter.doc.finish();painter.commit();a.update()
        self.assertIn(TITLE,a.world.global_textures);win.destroy();e.refresh();e.tree.selection_set('global:'+TITLE);win=e.open_selected();a.update();self.assertEqual(win.path,TITLE);self.assertNotEqual(win.raw,raw);win.destroy();self.assertFalse(self.errors)
    def test_invalid_and_conflict(self):
        a=self.a;raw=image((10,20,30,255));old=a.world.global_textures
        with self.assertRaises(ValueError):commit(a,'textures/../bad.dds',raw,old)
        commit(a,TITLE,raw,old)
        with self.assertRaisesRegex(ValueError,'changed'):commit(a,TITLE,None,old)
        with self.assertRaisesRegex(ValueError,'conflicts'):merge_assets(a.world,{TITLE:b'other'})
        a.world.global_textures={'textures/pbr/bad.dds':base64.b64encode(raw).decode()}
        with self.assertRaises(ValueError):a.world.validate()

    def test_mo2_publish_and_reset(self):
        from mo2 import Connection
        a=self.a;root=a.game_master.path.parent;raw=image((40,70,100,128))
        mods=root/'mods';mods.mkdir();profile=root/'Profile';profile.mkdir();exe=root/'ModOrganizer.exe';exe.touch()
        (profile/'modlist.txt').touch();(profile/'plugins.txt').write_text('FalloutNV.esm\n')
        c=Connection(str(exe),str(mods),str(profile));w=World(size=1,global_textures={TITLE:base64.b64encode(raw).decode()})
        report,folder,_=c.publish(w,a.game_master);self.assertEqual((folder/TITLE).read_bytes(),raw)
        w.global_textures={};c.publish(w,a.game_master);self.assertFalse((folder/TITLE).exists())
