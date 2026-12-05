import unittest, zipfile
from unittest.mock import patch
from PIL import Image
from test_asset_workshop import WorkshopTests
from core import World, export_archive, walk, U
from model_import import read_model, create_import, find_texture, variant_row, SOURCE
from world_records import attach
from meshes import MeshLibrary, model_path
from world_asset_edit import isolated_copy,source_row
from multiworld import add
from asset_materials import paint_result
from ftt.materials.pbr_materials import stem
from ftt.materials.texture_import import encode_dds

class ImportTests(unittest.TestCase):
    def setUp(self):
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f;self.root=f.root;self.master=f.f.m
    def build(self,w=None):
        return create_import(w or World(size=1),self.master,read_model(self.f.original),{(3,0):self.f.src},'FTT_ImportedRock')
    def test_portable_roundtrip(self):
        w,b=self.build(add(World(size=1),'Other','Other',1));w.objects=[dict(slot=0,base=b,x=100,y=200)]
        self.f.src.unlink();self.f.original.unlink();p=self.root/'imported.ftt';w.save(p);w=World.load(p)
        m=attach(w,self.master);row,existing=source_row(self.f.idx,m,w,b);self.assertTrue(existing);self.assertEqual(row.source,SOURCE)
        lib=MeshLibrary(self.root,w.variant_assets,w.pbr_materials);mesh=lib.load(row.model);key=mesh.parts[0][2];self.assertTrue(mesh.textures[key]);blue=encode_dds(Image.new('RGBA',(8,8),'blue'));w.pbr_materials[stem(key)]=paint_result(w.pbr_materials[stem(key)],'Base Color',blue)
        out=self.root/'portable.zip';r=export_archive(w,self.master,out)
        with zipfile.ZipFile(out) as z:
            self.assertEqual(z.read(key),blue);self.assertIn(model_path(row.model),z.namelist());self.assertEqual(sum(x.typ=='STAT' and x.id==b for x in walk(z.read(r['plugin']))),1)
        candidate,new=isolated_copy(w,m,self.f.idx,self.root,b,(w.world_slot,-1,0),dict(w.objects[0]));self.assertNotEqual(b,new);self.assertEqual(candidate.objects[0]['base'],new);self.assertEqual(w.objects[0]['base'],b)
    def test_invalid_and_png(self):
        m=read_model(self.f.original);w=World(size=1)
        with self.assertRaisesRegex(ValueError,'every referenced'):create_import(w,self.master,m,{},'FTT_Missing')
        with self.assertRaises(ValueError):create_import(w,self.master,m,{(3,0):self.f.original},'FTT_Bad')
        self.assertFalse(w.variant_assets);self.assertEqual(find_texture(self.root,'Textures\\ROCK.dds'),self.f.src)
        p=self.root/'rock.png';Image.new('RGBA',(8,8),'yellow').save(p);result,b=create_import(w,self.master,m,{(3,0):p},'FTT_PNG');self.assertTrue(result.pbr_materials)
        with self.assertRaisesRegex(ValueError,'conflicts'):create_import(w,self.master,m,{(3,0):p},'TestRock')
    def test_open_imported_workshop(self):
        from app import App
        from ftt.records.record_ui import RecordStudio
        from asset_workshop_ui import AssetWorkshop
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        try:
            a.game_master=self.master;a.world,b=self.build();a.sync();s=RecordStudio(a,autoload=False);s.index=self.f.idx
            row=variant_row(s.index,a.world.custom_records[str(b)],b);win=AssetWorkshop(s,row,b);a.update();self.assertTrue(win.selected_target().startswith('textures/ftt_variants/'));win.destroy();s.close()
        finally:a.destroy()

    def test_import_dialog_and_undo(self):
        from app import App
        from ftt.records.record_ui import RecordStudio
        from tkinter import ttk
        from asset_workshop_ui import AssetWorkshop
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        try:
            a.game_master=self.master;a.world=World(size=1);a.sync();s=RecordStudio(a,autoload=False);s.index=self.f.idx
            errors=[]
            with patch('model_import_ui.filedialog.askopenfilename',return_value=str(self.f.original)),patch('model_import_ui.messagebox.showerror',side_effect=lambda *args,**kw:errors.append(args)):
                d=s.import_model();a.update()
                def widgets(w):
                    for c in w.winfo_children():
                        yield c;yield from widgets(c)
                # Select the texture directory if NIF is in a sibling directory.
                with patch('model_import_ui.filedialog.askdirectory',return_value=str(self.root)):
                    next(c for c in widgets(d) if isinstance(c,ttk.Button) and c.cget('text')=='Locate textures folder…').invoke()
                button=next(c for c in widgets(d) if isinstance(c,ttk.Button) and c.cget('text')=='Import into project & edit');self.assertEqual(str(button.cget('state')),'normal');button.invoke();a.update()
                self.assertFalse(errors);self.assertEqual(len(a.world.variant_assets),1);win=next(c for c in s.winfo_children() if isinstance(c,AssetWorkshop));win.destroy();a.undo_action();self.assertFalse(a.world.variant_assets);a.redo_action();self.assertEqual(len(a.world.variant_assets),1);s.close()
        finally:a.destroy()
