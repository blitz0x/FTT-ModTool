import unittest,tempfile,zipfile,json
from pathlib import Path
from unittest.mock import patch
from sky_import import *
from sky import preset,validate,export_zip,export_settings

class SkyImportTests(unittest.TestCase):
    def setUp(self):
        try:self.Image,_,_=pillow()
        except ValueError:self.skipTest('Optional Pillow image support not installed')
    def image(self,w=512,h=256):
        return self.Image.frombytes('RGBA',(w,h),bytes(v for y in range(h) for x in range(w) for v in (x%256,y%256,(x+y)%256,255)))
    def test_seam_and_center(self):
        a=self.image();b=seamless(a,'Both axes',15);w,h=a.size
        self.assertEqual(b.crop((0,0,1,h)).tobytes(),b.crop((w-1,0,w,h)).tobytes());self.assertEqual(b.crop((0,0,w,1)).tobytes(),b.crop((0,h-1,w,h)).tobytes());self.assertEqual(b.getpixel((w//2,h//2)),a.getpixel((w//2,h//2)))
        c=seamless(a,'Horizontal only',15);self.assertEqual(c.crop((0,0,1,h)).tobytes(),c.crop((w-1,0,w,h)).tobytes());self.assertNotEqual(c.getpixel((w//2,0)),c.getpixel((w//2,h-1)))
        self.assertEqual(seamless(a,'Already seamless',15).tobytes(),a.tobytes())
    def test_import_and_dds(self):
        im=self.Image.new('RGB',(512,256),(30,90,180)).convert('RGBA');a=process(im,False,'Stars',(512,256),'Both axes',15,'Automatic');self.assertEqual(a.getpixel((20,20)),(30,90,180,180));t=pack_tile(a,'galaxy.png','Both axes',15,'Automatic');validate_tile(t,'Stars');raw,w,h=decode_tile(t);self.assertEqual(raw,a.tobytes());d=dds_rgba(t);self.assertEqual(d[:4],b'DDS ');self.assertEqual(struct.unpack_from('<II',d,12),(256,512));self.assertEqual(d[128:132],bytes((180,90,30,180)));self.assertEqual(struct.unpack_from('<I',d,28)[0],10);self.assertEqual(len(preview_tile(t,128,64)),128*64*4)
        import io
        with self.Image.open(io.BytesIO(d)) as check:self.assertEqual(check.convert('RGBA').getpixel((0,0)),(30,90,180,180))
    def test_cloud_alpha(self):
        im=self.Image.new('RGBA',(256,256),(200,100,50,75));a=process(im,True,'Cloud',(256,256),'Both axes',15,'Automatic');self.assertEqual(a.getpixel((128,128)),(200,100,50,75));a=process(im,True,'Cloud',(256,256),'Both axes',15,'Opaque');self.assertEqual(a.getpixel((128,128))[3],255)
        with self.assertRaises(ValueError):process(im,False,'Cloud',(256,256),'Both axes',15,'Source alpha')
    def test_scope_and_embedded_export(self):
        s=preset();s.update(weather=[0x123],weather_enabled=False,cloud_texture=True,stars_texture=True,star_import=pack_tile(self.image(),'night.png','Horizontal only',15,'Opaque'));before=s.copy()
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'sky.zip';self.assertEqual(export_zip(s,{},1.34,p),['textures/sky/skystars.dds']);self.assertEqual(s,before)
            with zipfile.ZipFile(p) as z:self.assertEqual(z.read('textures/sky/skystars.dds'),dds_rgba(s['star_import']))
        t=json.loads(json.dumps(s));self.assertEqual(decode_tile(t['star_import']),decode_tile(s['star_import']));t['star_import']['data']='not base64';self.assertRaises(ValueError,decode_tile,t['star_import'])
    def test_gui_import_persistence(self):
        from app import App
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'settings.json'
            with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(path)
            try:
                d=a.open_sky();a.update();tile=pack_tile(self.image(),'night.png','Horizontal only',15,'Opaque');d.accept_import('Stars',tile);d.stars_only();d.render();self.assertIn('global night-sky DDS',d.export_summary.get());self.assertIsNotNone(d.import_star_cache);self.assertTrue(d.close());d=a.open_sky();a.update();self.assertEqual(d.s['star_import'],tile);self.assertFalse(d.weather_enabled.get());d.remove_import('star_import');d.render();self.assertIsNone(d.import_star_cache);d.close()
            finally:a.destroy()
    def test_import_dialog(self):
        from app import App
        from sky_import_ui import TextureImport
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(Path(tmp)/'settings.json')
            try:
                d=a.open_sky();a.update();dlg=TextureImport(d,'Cloud','sample.png',self.image(256,256),True);dlg.size.set('256x256');dlg.update_preview();self.assertIsNotNone(dlg.tile);dlg.apply();self.assertEqual(d.s['cloud_import']['width'],256);self.assertTrue(d.cloud_texture.get());d.close()
            finally:a.destroy()
