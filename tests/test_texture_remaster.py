import io,struct,unittest,os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from PIL import Image
from texture_remaster import Settings,output_size,remaster,bake,comparison_tile
from ftt.materials.texture_import import encode_dds,dimensions

class RemasterTests(unittest.TestCase):
    def setUp(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        folder=TemporaryDirectory();self.addCleanup(folder.cleanup)
        patcher=patch('texture_remaster_ui.settings_path',return_value=Path(folder.name)/'settings.json');patcher.start();self.addCleanup(patcher.stop)
        image=Image.new('RGBA',(32,16),(70,110,150,80));self.raw=encode_dds(image)
    def test_aspect_no_downscale(self):
        self.assertEqual(output_size((1024,512),4096),(4096,2048));self.assertEqual(output_size((4096,2048),1024),(4096,2048));self.assertEqual(output_size((256,1024),8192),(2048,8192))
        with self.assertRaises(ValueError):output_size((8193,1),0)
    def test_adjustment_preserves_alpha(self):
        base=remaster(self.raw,Settings());changed=remaster(self.raw,Settings(brightness=50,contrast=20,saturation=20,denoise=50,sharpen=50));self.assertNotEqual(base.getpixel((0,0))[:3],changed.getpixel((0,0))[:3]);self.assertEqual(base.getchannel('A').tobytes(),changed.getchannel('A').tobytes())
    def test_data_map_ignores_color(self):
        a=remaster(self.raw,Settings(data_map=True));b=remaster(self.raw,Settings(data_map=True,brightness=50,sharpen=50));self.assertEqual(a.tobytes(),b.tobytes());self.assertEqual(bake(self.raw,Settings(data_map=True,brightness=50)),self.raw)

    def test_creative_mode_and_prompt_preserve_alpha(self):
        with patch('creative_ai.generate',side_effect=lambda im,s,*_:Image.new('RGB',(64,32),'red' if s.preset=='Skin' else 'blue')) as gen:
            base=remaster(self.raw,Settings(target=1024,mode='Creative Remaster',preset='Skin',creativity=45,preserve=75,prompt='more realistic skin pores'))
            alt=remaster(self.raw,Settings(target=1024,mode='Creative Remaster',preset='Gore / damage',creativity=70,preserve=55,prompt='more realistic burned flesh'))
            self.assertEqual(gen.call_count,2);self.assertEqual(gen.call_args.args[1].prompt,'more realistic burned flesh')
        self.assertEqual(base.getchannel('A').tobytes(),alt.getchannel('A').tobytes())
        self.assertNotEqual(base.tobytes(),alt.tobytes())
    def test_export_full_size_mips(self):
        result=bake(self.raw,Settings(target=1024,sharpen=10));self.assertEqual(dimensions(result),(1024,512));self.assertEqual(result[84:88],b'DXT5');self.assertEqual(struct.unpack_from('<I',result,28)[0],11);self.assertEqual(bake(self.raw,Settings()),self.raw)
    def test_preview_crop(self):
        a=remaster(self.raw,Settings());self.assertEqual(comparison_tile(a,(.5,.5),4).mode,'RGB')
    def test_dialog_apply_and_cancel(self):
        import tkinter as tk
        from texture_remaster_ui import RemasterDialog
        from time import sleep,monotonic
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('Tk display unavailable')
        root.withdraw();results=[]
        try:
            with ThreadPoolExecutor(1) as pool,patch('texture_remaster_ui.ready',return_value=True),patch('creative_ai.generate',return_value=Image.new('RGB',(32,16),'red')):
                dialog=RemasterDialog(root,self.raw,results.append,pool);root.update();dialog.mode.set('Creative Remaster');dialog.preset.set('Skin');dialog.prompt.set('more realistic skin pores');dialog.changed();dialog.vars['brightness'].set(20);dialog.start(False);deadline=monotonic()+8
                while dialog.job and monotonic()<deadline:root.update();sleep(.02)
                self.assertIsNone(dialog.job);self.assertEqual(results,[]);dialog.start(True);deadline=monotonic()+8
                while dialog.winfo_exists() and monotonic()<deadline:root.update();sleep(.02)
                self.assertEqual(len(results),1);self.assertNotEqual(results[0],self.raw)
                dialog=RemasterDialog(root,self.raw,results.append,pool);dialog.close();self.assertEqual(len(results),1)
        finally:root.destroy()
