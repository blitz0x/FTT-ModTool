import unittest,tempfile,json,zipfile,copy
from pathlib import Path
from unittest.mock import patch
from sky import *
from core import sub, fid

class SkyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.path=self.root/'FalloutNV.esm'
        self.colors=bytes((i%256 for i in range(240)));self.cloud=bytes((255-i for i in range(96)))
        parts=[('EDID',z('TestWeather')),('NAM0',self.colors),('PNAM',self.cloud),('DNAM',z('sky\\test.dds')),('SNAM',fid(100)+fid(2)),('SNAM',fid(101)+fid(3))]
        body=group(0,'WTHR',record('WTHR',0x123,parts),record('WTHR',0x456,[('EDID',z('Invalid')),('NAM0',bytes(160))]));self.path.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body)
        self.records,self.version=load_weathers(self.path);self.s=preset();self.s['weather']=[0x123]
    def test_weather_override(self):
        self.assertEqual(list(self.records),[0x123]);s=self.s;s['cloud_layer']=0;s['cloud_texture']=True;blob=build_plugin(s,self.records,self.version);head,r=list(walk(blob));self.assertEqual(r.id,0x123);self.assertEqual(head.fields()['MAST'],z('FalloutNV.esm'));self.assertEqual(U('<I',head.fields()['HEDR'],4)[0],node_count(blob)-1)
        d=r.fields();self.assertEqual(d['DNAM'],z('sky\\nvfmt\\NVFMT_Sky_cloud.dds'));self.assertEqual([v for k,v in fields(r.data()) if k=='SNAM'],[fid(100)+fid(2),fid(101)+fid(3)])
        for key,slot in SLOTS.items():
            for t,c in enumerate(s['colors'][key]):off=(slot*6+t)*4;self.assertEqual(d['NAM0'][off:off+3],bytes(rgb(c)));self.assertEqual(d['NAM0'][off+3],self.colors[off+3])
        self.assertEqual(d['NAM0'][48:72],self.colors[48:72]);self.assertEqual(d['PNAM'][24:],self.cloud[24:]);self.assertEqual(load_colors(r,0),s['colors'])
    def test_interpolation(self):
        s=self.s
        for h,i in [(0,5),(6,0),(9,1),(12,4),(18,2),(21,3),(24,5)]:self.assertEqual(time_colors(s,h)['Upper sky'],rgb(s['colors']['Upper sky'][i]))
        self.assertEqual(time_colors(s,1),time_colors(s,25));self.assertNotEqual(time_colors(s,10),time_colors(s,12))
    def test_dds_and_zip(self):
        s=self.s;s.update(cloud_texture=True,stars_texture=True,star_count=100);p=self.root/'sky.zip';entries=export_zip(s,self.records,self.version,p)
        self.assertEqual(len(entries),3)
        with zipfile.ZipFile(p) as f:
            self.assertIsNone(f.testzip());self.assertIn('NVFMT_Sky.esp',f.namelist());d=f.read('textures/sky/skystars.dds');self.assertEqual(d[:4],b'DDS ');self.assertEqual(U('<II',d,12),(512,1024));self.assertEqual(U('<I',d,28)[0],11);self.assertEqual(U('<I',d,104)[0],0xff000000)
            d=f.read('textures/sky/nvfmt/NVFMT_Sky_cloud.dds');self.assertEqual(U('<II',d,12),(256,256))
        s['weather']=[];s['cloud_texture']=False;self.assertEqual(export_zip(s,{},1.34,p),['textures/sky/skystars.dds'])
    def test_texture_determinism(self):
        s=self.s;a=star_map(s,64,32);self.assertEqual(a,star_map(s,64,32));s['star_seed']+=1;self.assertNotEqual(a,star_map(s,64,32));s['coverage']=0;self.assertEqual(cloud_map(s,8,8),bytes(64));s['coverage']=100;self.assertGreater(sum(cloud_map(s,8,8)),0)
    def test_invalid_export_leaves_original(self):
        p=self.root/'test.zip';p.write_bytes(b'original');s=self.s;s['cloud_layer']=2;s['cloud_texture']=True
        with self.assertRaises(ValueError):export_zip(s,self.records,self.version,p)
        self.assertEqual(p.read_bytes(),b'original');s['name']='../unsafe';self.assertRaises(ValueError,validate,s)
    def test_gui(self):
        from app import App
        from types import SimpleNamespace
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(self.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=SimpleNamespace(path=self.path);d=a.open_sky();a.update();self.assertEqual(len(d.records),1);d.weather.selection_set(0);d.weather_selected();self.assertEqual(d.s['weather'],[0x123]);d.render();self.assertEqual(len(d.images),2);d.set_hour(18);d.render();self.assertEqual(len(d.images),1);d.name.set('CustomSky');d.close();saved=json.loads((self.root/'sky_session.json').read_text());self.assertEqual(saved['name'],'CustomSky');d=a.open_sky();a.update();self.assertEqual(d.name.get(),'CustomSky');self.assertEqual(d.hour.get(),18);d.close()
