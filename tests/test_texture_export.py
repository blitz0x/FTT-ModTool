import io,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
from ftt.materials.texture_export import export_resource
from ftt.characters.character_workshop_ui import CharacterWorkshop

class TextureExportTests(unittest.TestCase):
    def test_full_resolution_png_and_exact_dds(self):
        im=Image.new('RGBA',(4096,2048),(32,64,128,96));buf=io.BytesIO();im.save(buf,format='DDS',pixel_format='DXT5');raw=buf.getvalue()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'Data';root.mkdir();src=root/'source.dds';src.write_bytes(raw)
            png=export_resource(raw,Path(d)/'texture.png',root,'png');dds=export_resource(raw,Path(d)/'texture.dds',root,'dds')
            with Image.open(png) as result,Image.open(io.BytesIO(raw)) as expected:
                self.assertEqual(result.size,(4096,2048));self.assertEqual(result.mode,'RGBA');self.assertEqual(result.getpixel((100,100)),expected.convert('RGBA').getpixel((100,100)))
            self.assertEqual(dds.read_bytes(),raw);self.assertEqual(src.read_bytes(),raw)
            with self.assertRaises(ValueError):export_resource(raw,src,root,'dds')
            self.assertEqual(src.read_bytes(),raw)
            with self.assertRaises(ValueError):export_resource(raw,Path(d)/'invalid.jpg',root,'png')
    def test_scope_isolation(self):
        # Hashable resource identity, as in Character.resources.
        from collections import namedtuple
        r=namedtuple('Resource','path')('textures/skin.dds')
        c=SimpleNamespace(replacements={},private_replacements={r:b'private'},shared_replacements={r.path:b'shared'},texture=lambda r,original:b'original')
        w=SimpleNamespace(character=c,shared_mode=lambda r:False)
        self.assertEqual(CharacterWorkshop.read_texture(w,r,False),b'private');self.assertEqual(CharacterWorkshop.read_texture(w,r,True),b'original')
        c.private_replacements.clear();self.assertEqual(CharacterWorkshop.read_texture(w,r,False),b'original')
        w.shared_mode=lambda r:True;self.assertEqual(CharacterWorkshop.read_texture(w,r,False),b'shared')
    def test_menu_save(self):
        import tkinter as tk
        from tkinter import ttk
        from ftt.materials.texture_export_ui import ExportMenu
        root=tk.Tk();root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as d:
                data=Path(d)/'Data';data.mkdir();buf=io.BytesIO();Image.new('RGBA',(8,8),'red').save(buf,format='DDS');raw=buf.getvalue();status=tk.StringVar(root);selected=[('texture','textures/skin.dds')];menu=ExportMenu(root,root,lambda:selected[0],lambda original:raw,data,status)
                self.assertEqual(menu.actions.entrycget(0,'label'),'Original as PNG…');self.assertEqual(menu.actions.entrycget(4,'label'),'Working as DDS…')
                out=Path(d)/'working.dds'
                with patch('ftt.materials.texture_export_ui.filedialog.asksaveasfilename',return_value=str(out)):menu.actions.invoke(4)
                self.assertEqual(out.read_bytes(),raw);self.assertIn('Exported',status.get());selected[0]=None;menu.refresh();self.assertTrue(menu.instate(['disabled']))
        finally:root.destroy()
