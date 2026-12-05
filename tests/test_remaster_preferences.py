import unittest,tempfile,time
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from ftt.materials.texture_import import encode_dds
from preferences import read_settings,update_settings
import ftt.materials.remaster_preferences as rp

class RemasterPreferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'settings.json'
    def test_invalid_values_and_unrelated_settings(self):
        update_settings(self.path,other='keep',texture_remaster_last={'mode':[],'target':'9K','seed':-1,'brightness':float('nan'),'creativity':110,'preserve':55.4,'prompt':'test'})
        self.assertEqual(rp.load(self.path),{'preserve':55,'prompt':'test'})
        rp.save(self.path,{'mode':'Full Retexture'});rp.save(self.path,{'target':'8K'})
        self.assertEqual(read_settings(self.path)['other'],'keep');self.assertEqual(rp.load(self.path),{'preserve':55,'prompt':'test','mode':'Full Retexture','target':'8K'})
        with patch.object(rp,'update_settings') as write:rp.save(self.path,{'target':'8K'});write.assert_not_called()
    def test_dialog_roundtrip_and_source_fallback(self):
        import tkinter as tk
        from texture_remaster_ui import RemasterDialog
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('No display')
        root.withdraw();self.addCleanup(root.destroy)
        current=encode_dds(Image.new('RGBA',(32,32),'red'));original=encode_dds(Image.new('RGBA',(16,16),'blue'))
        with ThreadPoolExecutor(1) as pool,patch('texture_remaster_ui.settings_path',return_value=self.path),patch('texture_remaster_ui.ready',return_value=True):
            make=lambda **kw:RemasterDialog(root,current,lambda _:None,pool,**kw)
            d=make(original_raw=original);d.target.set('8K');d.mode.set('Full Retexture');d.preset.set('Skin');d.prompt.set('new makeup');d.source_kind.set('Original texture');d.source_changed();d.method.set('AI — Real-ESRGAN');d.tile.set('128');d.ai_strength.set('100%');d.vars['creativity'].set(63);d.vars['preserve'].set(26);d.vars['contrast'].set(-14);d.variation();expected=d.control_snapshot();d.close()
            d=make(original_raw=original);self.assertEqual(d.control_snapshot(),expected);self.assertIs(d.selected_raw,original);self.assertEqual(d.source.size,(16,16));self.assertIsNone(d.preview_settings);d.close()
            d=make(data_map=True);self.assertEqual(d.source_kind.get(),'Current texture');self.assertTrue(d.settings().data_map);self.assertFalse(d.settings().ai);self.assertEqual(str(d.mode_box.cget('state')),'disabled');d.close();self.assertEqual(rp.load(self.path)['source_kind'],'Original texture')
            d=make(original_raw=original);self.assertFalse(d.settings().data_map);self.assertEqual(d.source_kind.get(),'Original texture');d.reset();d.close()
            d=make(original_raw=original);self.assertEqual(d.mode.get(),'Standard Upscale');self.assertEqual(d.target.get(),'Original');self.assertEqual(d.seed,42);self.assertEqual(d.prompt.get(),'');d.close()
    def test_debounce_and_multiple_windows(self):
        import tkinter as tk
        from texture_remaster_ui import RemasterDialog
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('No display')
        root.withdraw();self.addCleanup(root.destroy)
        raw=encode_dds(Image.new('RGBA',(16,16),'red'))
        with ThreadPoolExecutor(1) as pool,patch('texture_remaster_ui.settings_path',return_value=self.path):
            a=RemasterDialog(root,raw,lambda _:None,pool);b=RemasterDialog(root,raw,lambda _:None,pool)
            self.assertFalse(self.path.exists())
            a.prompt.set('pasted guidance');a.vars['preserve'].set(42);a.vars['preserve'].set(43)
            with patch.object(rp,'update_settings',wraps=rp.update_settings) as write:
                deadline=time.monotonic()+.8
                while time.monotonic()<deadline:root.update();time.sleep(.02)
                self.assertEqual(write.call_count,1)
                b.vars['contrast'].set(15);b.close();a.close();self.assertEqual(write.call_count,2)
            self.assertEqual(rp.load(self.path),{'prompt':'pasted guidance','preserve':43,'contrast':15})
    def test_upscaler_dropdowns_commit_before_reopen_and_apply(self):
        import tkinter as tk
        from texture_remaster_ui import RemasterDialog
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('No display')
        root.withdraw();self.addCleanup(root.destroy)
        raw=encode_dds(Image.new('RGBA',(16,16),'red'));applied=[]
        with ThreadPoolExecutor(1) as pool,patch('texture_remaster_ui.ready',return_value=True),patch('texture_remaster_ui.verify_engine',return_value=None):
            make=lambda:RemasterDialog(root,raw,applied.append,pool,preferences_path=self.path)
            a=make();old=make();root.update()
            def select(box,value):
                box.current(list(box.cget('values')).index(value));box.event_generate('<<ComboboxSelected>>',when='now')
            select(a.method_box,'AI — Real-ESRGAN');select(a.strength_box,'100%');select(a.tile_box,'128');select(a.target_box,'1K')
            self.assertEqual(rp.load(self.path)['method'],'AI — Real-ESRGAN');self.assertEqual(rp.load(self.path)['ai_strength'],'100%');self.assertEqual(rp.load(self.path)['tile'],'128')
            b=make();self.assertEqual((b.method_box.get(),b.strength_box.get(),b.tile_box.get()),('AI — Real-ESRGAN','100%','128'));b.close()
            old.close() # untouched stale window must not revert the choices
            with patch('texture_remaster_ui.bake',return_value=raw) as bake:
                a.start(True);deadline=time.monotonic()+5
                while a.winfo_exists() and time.monotonic()<deadline:root.update();time.sleep(.02)
                self.assertEqual(applied,[raw]);self.assertTrue(bake.call_args.args[1].ai);self.assertEqual(bake.call_args.args[1].ai_strength,100)
            c=make();self.assertEqual((c.method.get(),c.ai_strength.get(),c.tile.get()),('AI — Real-ESRGAN','100%','128'));c.close()
    def test_explicit_reselection_and_write_failure(self):
        import tkinter as tk
        from texture_remaster_ui import RemasterDialog
        try:root=tk.Tk()
        except tk.TclError:self.skipTest('No display')
        root.withdraw();self.addCleanup(root.destroy)
        raw=encode_dds(Image.new('RGBA',(16,16),'red'))
        with ThreadPoolExecutor(1) as pool:
            make=lambda:RemasterDialog(root,raw,lambda _:None,pool,preferences_path=self.path)
            rp.save(self.path,{'method':'AI — Real-ESRGAN','ai_strength':'100%'})
            old=make();new=make();new.ai_strength.set('50%');new.commit_choice('ai_strength');self.assertEqual(rp.load(self.path)['ai_strength'],'50%')
            old.strength_box.event_generate('<<ComboboxSelected>>',when='now');self.assertEqual(rp.load(self.path)['ai_strength'],'100%')
            with patch.object(rp,'save',side_effect=PermissionError('denied')):
                old.tile.set('64');old.commit_choice('tile');self.assertIn('NOT saved',old.preference_status.get());self.assertIn('tile',old._dirty_preferences)
            old.save_preferences();self.assertEqual(rp.load(self.path)['tile'],'64');self.assertEqual(old.preference_status.get(),'Remaster settings saved.');old.close();new.close()
