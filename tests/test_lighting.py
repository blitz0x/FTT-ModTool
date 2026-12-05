import unittest
from unittest.mock import patch
from types import SimpleNamespace as E
from lighting import Light,parse_light,sources,ranked,configure,MAX_LIGHTS
from core import World,Master,record,group,P,z,walk,node_count,export,U
from dlc import load_data,SLOTS
from interiors import new_cell
from meshes import Mesh
from viewport import Camera
import test_core

def light_parts(name='WarmLight',flags=0):
    return [('EDID',z(name)),('DATA',P('<iI4BIffIf',0,384,255,144,32,0,flags,1.,90.,0,0.)),('FMAM',P('<f',1.25))]

class LightTests(unittest.TestCase):
    def setUp(self):
        f=self.f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        path=f.root/'FalloutNV.esm';raw=path.read_bytes();head=next(walk(raw));body=raw[24+len(head.data()):]+group(0,'LIGH',record('LIGH',0x201,light_parts()))
        path.write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000))],1)+body);f.m=Master(path)
    def test_light_index_and_dlc_export(self):
        f=self.f;l=f.m.lights[0x201];self.assertEqual((l.radius,l.rgb,l.fade),(384,(255,144,32),1.25))
        body=group(0,'LIGH',record('LIGH',0x01000201,light_parts('DLC Warm')))
        (f.root/'HonestHearts.esm').write_bytes(record('TES4',0,[('HEDR',P('<fII',1.34,node_count(body),0x1000)),('MAST',z('FalloutNV.esm')),('DATA',P('<Q',0))],1)+body)
        m=load_data(f.root);base=(SLOTS['honesthearts.esm']<<24)|0x201;self.assertEqual(m.lights[base],l)
        w=World(size=1,objects=[dict(slot=0,base=base,x=120,y=180,offset=128)]);c=new_cell(w,'Room');w.interiors.append(c);c['objects'].append(dict(slot=0,base=0x201,x=100,y=200,offset=128,angle=0,scale=1))
        p=f.root/'Light.esm';export(w,m,p);refs=[U('<I',r.fields()['NAME'])[0] for r in walk(p.read_bytes()) if r.typ=='REFR'];self.assertIn(0x01000201,refs);self.assertIn(0x201,refs)
    def test_limits_and_preview_only(self):
        m=self.f.m;self.assertFalse(parse_light(dict(light_parts(flags=32))).active);self.assertIsNone(parse_light({'DATA':b'short'}));objects=[dict(slot=i,base=0x201,x=i*100,y=0,offset=0) for i in range(20)];ghost=dict(base=0x201,x=0,y=0,offset=128)
        items=sources(m,objects,lambda o:o['offset'],ghost);self.assertEqual(len(objects),20);self.assertEqual(len(items),21);self.assertEqual(ranked(items,Camera())[1],21);self.assertEqual(len(ranked(items,Camera())[0]),MAX_LIGHTS)
    def test_editor_light_ghost_and_placement(self):
        from app import App
        f=self.f
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=f.m;a.world=World(size=1,relief=0);a.select_workflow('World Builder');a.sync();a.update();a.pending=f.m.entries[0x201];a.tool.set('Place');a.mode.set('Map');a.coords=lambda e:(1024,1024);e=E(x=100,y=100,state=0);a.hover(e);a.redraw();candidate=dict(a.view.ghost);self.assertEqual(candidate['offset'],128);a.click(e);self.assertEqual({k:v for k,v in a.world.objects[0].items() if k!='slot'},candidate);a.undo_action();self.assertFalse(a.world.objects)
        a.world.interiors.append(new_cell(a.world,'Room'));d=a.open_interiors();a.update();d.asset=f.m.entries[0x201];d.tool.set('Place');d.draw();x,y,_=d.camera.project(4096,4096,0);e=E(x=x,y=y,state=0);d.hover_snap(e);d.draw();self.assertTrue(d.canvas.find_withtag('placement_ghost'));candidate=dict(d.ghost);self.assertEqual(candidate['offset'],128);d.click(e);self.assertEqual({k:v for k,v in d.obj().items() if k!='slot'},candidate);self.assertIn('384',d.light_info.get());d.tool.set('Select');d.draw();x,y,_=d.camera.project(candidate['x'],candidate['y'],128);self.assertEqual(d.pick_object(x,y),0);d.history(False);self.assertFalse(d.cell()['objects']);d.close()

    def test_lights_in_both_gl_editors_and_game_preview(self):
        from app import App
        f=self.f
        with patch.dict('os.environ',{'NVF_SOFTWARE':'0'}):a=App(f.root/'settings.json')
        self.addCleanup(a.destroy)
        if not a.renderer:self.skipTest(a.renderer_error)
        a.game_master=f.m;a.world=World(size=1,relief=0);a.world.objects=[dict(slot=0,base=0x201,x=2048,y=2248,offset=128,angle=0,scale=1)];a.select_workflow('World Builder');a.sync();a.update();a.redraw();self.assertEqual(a.view.light_status,'Lighting 1/1')
        a.night_lighting.set(True);a.redraw();self.assertTrue(a.renderer.lit_scene);a.light_preview.set(False);a.redraw();self.assertEqual(a.view.light_status,'Lighting 0/0');a.night_lighting.set(False);a.redraw();self.assertFalse(a.renderer.lit_scene);a.light_preview.set(True)
        c=new_cell(a.world,'Room');a.world.interiors.append(c);c['objects']=[dict(slot=0,base=0x201,x=4096,y=3896,offset=136,angle=0,scale=1)];d=a.open_interiors();a.update();d.draw();self.assertTrue(a.renderer.lit_scene)
        p=d.open_game_preview();a.update();p.show_tools.set(True);p.toggle_tools();p.draw();self.assertIn('Lighting 1/1',p.status.get());self.assertTrue(p.light_markers);slot,x,y=p.light_markers[0];self.assertEqual(p.pick(x,y),slot);p.close();d.close()

class LightGLTests(unittest.TestCase):
    def test_lighting_color_falloff_and_reset(self):
        from native_gl import Renderer
        try:r=Renderer()
        except Exception as e:self.skipTest(str(e))
        self.addCleanup(r.close);c=Camera(x=0,y=0,z=0,width=160,height=120,extent=200,exaggeration=1,pitch=90,yaw=0);m=Mesh([(-100,-100,0),(100,-100,0),(100,100,0),(-100,100,0)],[(0,1,2),(0,2,3)])
        r.begin(c);r.draw(m);baseline=r.pixel(80,60,120);r.begin(c);self.assertEqual(configure(r,c,[({},Light(200,(255,40,20)),(0,0,40))],.15),'Lighting 1/1');r.draw(m);p=r.pixel(80,60,120);self.assertGreater(p&255,(p>>8)&255);self.assertGreater(p&255,r.pixel(105,60,120)&255);self.assertEqual(r.GetError(),0)
        r.begin(c,pick=True);r.draw(m,pick=37);self.assertEqual(r.pixel(80,60,120),37);r.begin(c);r.draw(m);self.assertEqual(r.pixel(80,60,120),baseline)
        r.begin(c);self.assertEqual(configure(r,c,[],.2),'Lighting 0/0');r.draw(m);self.assertLess(r.pixel(80,60,120)&255,baseline&255)

if __name__=='__main__':unittest.main()
