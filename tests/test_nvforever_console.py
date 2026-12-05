import os, sys, tempfile, time, threading, unittest
from pathlib import Path
from unittest.mock import patch
from nvforever_backend import Backend, run_process, parse_result, Result

FAKE='''#!/usr/bin/env python3
import sys,json,time
if '--help' in sys.argv:
 print('Usage: fnvtool '+ ' '.join(sys.argv[1:-1]) +' [PATH]');sys.exit(0)
print(json.dumps({'schema':'fnv.pbr.check/1','errors':['missing map'],'args':sys.argv[1:]}))
print('validation diagnostics',file=sys.stderr)
sys.exit(1)
'''
class BackendTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'fnv tool';self.path.write_text(FAKE);self.path.chmod(0o755);self.backend=Backend();self.cancel=threading.Event();self.events=[]
    def emit(self,k,s):self.events.append((k,s))
    @unittest.skipIf(os.name=='nt','POSIX executable fixture')
    def test_probe_nonzero_json_and_spaces(self):
        b=self.backend;b.probe(self.path,'pbr check',self.cancel,self.emit)
        r=b.execute(self.path,'pbr check',['a b/material.json'],self.cancel,self.emit)
        self.assertEqual(r.code,1);data,note=parse_result(r,'fnv.pbr.check/1');self.assertEqual(data['args'][-1],'a b/material.json');self.assertEqual(data['errors'],['missing map']);self.assertIn('validation diagnostics',r.stderr)
    @unittest.skipIf(os.name=='nt','POSIX executable fixture')
    def test_binary_update_requires_rediscovery(self):
        b=self.backend;b.probe(self.path,'pbr check',self.cancel,self.emit);self.path.write_text(FAKE+'\n# changed')
        with self.assertRaisesRegex(ValueError,'local help'):b.execute(self.path,'pbr check',['a'],self.cancel,self.emit)
    def test_missing_and_unsupported(self):
        with self.assertRaises(FileNotFoundError):self.backend.probe(self.path.parent/'missing','pbr check',self.cancel,self.emit)
        for s in ('not json','{"schema":"fnv.pbr.check/2"}','[]'):
            self.assertIsNone(parse_result(Result(1,s,''),'fnv.pbr.check/1')[0])
        self.assertIsNone(parse_result(Result(0,'{"schema":"fnv.pbr.check/1"}','','Cancelled'),'fnv.pbr.check/1')[0])
        self.assertEqual(parse_result(Result(1,'{"schema":"fnv.pbr.check/1","new":1}\nsummary',''),'fnv.pbr.check/1')[0]['new'],1)
    def test_cancel_and_timeout(self):
        argv=[sys.executable,'-c','import time; print("start",flush=True); time.sleep(10)']
        def emit(k,s):
            self.emit(k,s)
            if 'start' in s:self.cancel.set()
        r=run_process(argv,self.cancel,emit,8);self.assertEqual(r.stopped,'Cancelled');self.assertIn('start',r.stdout)
        r=run_process(argv,threading.Event(),self.emit,.15);self.assertEqual(r.stopped,'Timed out')
    def test_output_bound(self):
        with patch('nvforever_backend.OUTPUT_LIMIT',128):
            r=run_process([sys.executable,'-c','print("x"*10000)'],self.cancel,self.emit,3)
        self.assertTrue(r.truncated);self.assertLessEqual(len(r.stdout),128)
    @unittest.skipIf(os.name=='nt','POSIX executable fixture')
    def test_unsupported_help(self):
        self.path.write_text('#!/usr/bin/env python3\nimport sys\nsys.exit(2)\n');r=self.backend.probe(self.path,'pbr check',self.cancel,self.emit);self.assertEqual(r.code,2);self.assertNotIn('pbr check',self.backend.help)

class ConsoleTests(unittest.TestCase):
    def test_gui_optional_reuse_discovery_and_execution(self):
        from app import App
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'NVF_SOFTWARE':'1'}):
            root=Path(d);a=App(root/'settings.json')
            try:
                a.geometry('1100x650');a.update();self.assertFalse(hasattr(a,'nvforever_console'));self.assertFalse(hasattr(a.shell,'console_button'));help_menu=a.nametowidget(a.shell.menubar.entrycget('Help','menu'));help_menu.invoke('NVForever console');w=a.nvforever_console;a.update();self.assertTrue(w.run.instate(['disabled']));self.assertTrue(w.winfo_ismapped())
                w.withdraw();help_menu.invoke('NVForever console');self.assertIs(w,a.nvforever_console)
                if os.name!='nt':
                    exe=root/'fnv tool';exe.write_text(FAKE);exe.chmod(0o755);w.cli.set(str(exe));w.command.set('pbr check');w.read_help();self.wait(a,w);self.assertFalse(w.run.instate(['disabled']));w.insert_arg('C:/My Mods/test.json');w.run_selected();self.wait(a,w);log=w.output.get('1.0','end');self.assertIn('missing map',log);self.assertIn('Exit 1',log);self.assertIn('Validated schema identifier',log)
                    w.cli.set(str(root/'missing'));self.assertTrue(w.run.instate(['disabled']));w.read_help();self.wait(a,w);self.assertIn('could not complete',w.status.get())
                for name in ('World Builder','Characters','Home'):
                    a.select_workflow(name,remember=False);a.update();self.assertFalse(hasattr(a.shell,'console_button'));self.assertEqual(help_menu.entrycget('NVForever console','label'),'NVForever console')
            finally:a.destroy()
    def wait(self,a,w):
        until=time.monotonic()+8
        while w.future is not None and time.monotonic()<until:a.update();time.sleep(.025)
        self.assertIsNone(w.future)
