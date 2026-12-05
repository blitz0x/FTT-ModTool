import unittest,struct,base64,hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
from PIL import Image
from io import BytesIO
from ftt.projects.project_optimize import trim_mips,header_info,analyze
from project_store import write,read
from session import stamp
from background_publish import PublishControl
from core import World


def sample(w=4096,h=2048,fmt=b'DXT5',full=True):
    header=bytearray(128);header[:4]=b'DDS ';struct.pack_into('<I',header,4,124)
    struct.pack_into('<I',header,8,0xa1007);struct.pack_into('<II',header,12,h,w)
    n=max(w,h).bit_length() if full else 1
    struct.pack_into('<I',header,28,n);struct.pack_into('<II',header,76,32,4);header[84:88]=fmt
    struct.pack_into('<I',header,108,0x401008)
    sizes=header_info(header).sizes;struct.pack_into('<I',header,20,sizes[0])
    return bytes(header)+b''.join(bytes([i%256])*s for i,s in enumerate(sizes))


def project(raw,path='textures/face.dds'):
    value=base64.b64encode(raw).decode();w=World(size=1)
    w.project_characters={'falloutnv.esm:000123':{'name':'Test','token':'0123456789ab','source':'FalloutNV.esm','rows':[['private',['Head',path,'FalloutNV.esm',1,0,''],value]],'assets':{path:value},'sliders':{},'bundle':None}}
    return w.__dict__

class OptimizeTests(unittest.TestCase):
    def test_mip_data_preserved_and_decodable(self):
        for fmt in (b'DXT1',b'DXT3',b'DXT5'):
            raw=sample(fmt=fmt);out=trim_mips(raw,2048);info=header_info(out)
            self.assertEqual((info.width,info.height),(2048,1024));self.assertEqual(out[128:],raw[128+header_info(raw).sizes[0]:]);self.assertEqual(len(out),128+sum(info.sizes));self.assertEqual(info.format,fmt.decode())
            with Image.open(BytesIO(out)) as im:self.assertEqual(im.size,(2048,1024));im.load()
    def test_scan_then_apply_aliases_and_no_op(self):
        raw=sample();data=project(raw);before=deepcopy(data);report=analyze(data)
        self.assertEqual(data,before);self.assertEqual(report['eligible'],1);self.assertEqual(report['textures'][0]['references'],2)
        result=analyze(data,apply=True);entry=next(iter(data['project_characters'].values()));self.assertEqual(entry['assets']['textures/face.dds'],entry['rows'][0][2]);self.assertEqual(base64.b64decode(entry['rows'][0][2]),trim_mips(raw,2048));self.assertEqual(result['estimated_binary_savings'],len(raw)-len(trim_mips(raw,2048)));self.assertEqual(analyze(data)['eligible'],0)
    def test_eye_and_paint_protection(self):
        raw=sample();data=project(raw,'textures/eyes.dds');entry=next(iter(data['project_characters'].values()))
        self.assertEqual(analyze(data)['textures'][0]['target_width'],1024)
        entry['face_paint_layers']={'dds_sha256':hashlib.sha256(raw).hexdigest(),'archive':'abc'};before=deepcopy(data)
        self.assertEqual(analyze(data,apply=True)['eligible'],0);self.assertEqual(data,before)
    def test_missing_mips_or_bad_data_skipped(self):
        for raw in (sample(full=False),sample()[:-1],b'not DDS'):
            data=project(raw);before=deepcopy(data);self.assertEqual(analyze(data,apply=True)['eligible'],0);self.assertEqual(data,before)
    def test_persist_compacts_project_and_recovery(self):
        from ftt.projects.project_optimize_ui import persist
        from multiworld import project_content
        with TemporaryDirectory() as td:
            p=Path(td)/'test.ftt';r=Path(td)/'session.ftt';data=project(sample());write(p,data);snapshot={'world':deepcopy(data),'project':str(p),'project_stamp':stamp(p)};write(r,snapshot,'session');size=p.stat().st_size
            prior=deepcopy(snapshot);analyze(snapshot['world'],apply=True)
            committed,recovery_stamp,warnings=persist(snapshot,p,project_content(data)['shared'],r,prior,stamp(r),PublishControl())
            self.assertEqual(warnings,[]);self.assertEqual(read(p),committed['world']);self.assertEqual(read(r,'session')['world'],committed['world']);self.assertLess(p.stat().st_size,size/2);self.assertEqual(recovery_stamp,stamp(r))
    def test_actual_character_export_retains_records_and_uses_smaller_texture(self):
        import test_native_facegen as fixtures
        from ftt.projects.project_characters import capture,key
        from core import Master,export_archive
        from zipfile import ZipFile
        f=fixtures.NativeTests();f.setUp();self.addCleanup(f.doCleanups)
        c=f.c;head=next(r for r in c.resources if r.label.startswith('Head texture'));raw=sample();c.replace_private(head,raw)
        d=capture(c);self.assertFalse(d['error'],d['error']);w=World(size=1,project_characters={key(c):d});w.validate()
        a=f.f.root/'before.zip';b=f.f.root/'after.zip';m=Master(f.f.m.path);export_archive(w,m,a)
        result=analyze(w.__dict__,apply=True);self.assertEqual(result['eligible'],1);export_archive(w,m,b)
        with ZipFile(a) as za,ZipFile(b) as zb:
            self.assertEqual(set(za.namelist()),set(zb.namelist()))
            changed=[name for name in za.namelist() if za.read(name)!=zb.read(name)]
            self.assertEqual(len(changed),1);self.assertTrue(changed[0].endswith('.dds'));self.assertEqual(zb.read(changed[0]),trim_mips(raw,2048))
    def test_home_button_workflow(self):
        from app import App
        from unittest.mock import patch
        from multiworld import project_content
        with TemporaryDirectory() as td:
            p=Path(td)/'test.ftt';data=project(sample());write(p,data)
            with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(Path(td)/'settings.json')
            try:
                a.world=World(**data);a.project=p;a.project_stamp=stamp(p);a._saved_project_content=project_content(deepcopy(data));a.sync(draw=False);a.update()
                panel=a.workflows.storage_stats;self.assertTrue(panel.optimize_button.winfo_exists());self.assertFalse(hasattr(panel,"inspect_button"))
                with patch('ftt.projects.project_optimize_ui.messagebox.askyesno',return_value=True),patch('ftt.projects.project_optimize_ui.messagebox.showinfo'),patch('ftt.projects.project_optimize_ui.show_report'),patch.object(a,'error',side_effect=AssertionError):panel.optimize_button.invoke()
                self.assertEqual(analyze(a.world.__dict__)['eligible'],0);self.assertEqual(read(p),a.world.__dict__);self.assertEqual(a.project_stamp,stamp(p));self.assertEqual(a.undo,[])
            finally:a.destroy()
    def test_cancel_no_disk_changes(self):
        from ftt.projects.project_optimize_ui import persist
        from background_publish import PublishCancelled
        with TemporaryDirectory() as td:
            p=Path(td)/'test.ftt';r=Path(td)/'session.ftt';data=project(sample());write(p,data);snapshot={'world':deepcopy(data),'project':str(p),'project_stamp':stamp(p)};control=PublishControl();control.cancel();analyze(snapshot['world'],apply=True)
            with self.assertRaises(PublishCancelled):persist(snapshot,p,None,r,None,None,control)
            self.assertEqual(read(p),data);self.assertFalse(r.exists())

if __name__=='__main__':unittest.main()
