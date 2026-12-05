import base64, tempfile, unittest, random, sqlite3
from contextlib import closing
from pathlib import Path
from project_store import write,read,compressed_copy,compact
from storage_stats import measure
from session import stamp
from background_publish import PublishControl,PublishCancelled

class CompressedTests(unittest.TestCase):
    def test_lossless_copy_incremental_and_conflicts(self):
        with tempfile.TemporaryDirectory() as folder:
            a=Path(folder)/'old.ftt';b=Path(folder)/'new.ftt'
            mesh=base64.b64encode(b'\x00\x01\x02\x03'*1024*1024).decode()
            noise=base64.b64encode(random.Random(42).randbytes(1024*1024)).decode()
            d={'shared_bodies':{'female':{'assets':{'mesh.nif':mesh},'outfit_assets':{'armor.nif':mesh,'noise.nif':noise}}},'objects':[]}
            write(a,d);old=a.read_bytes();before,after=compressed_copy(a,b,expected=stamp(a));self.assertLess(after,before/2);self.assertEqual(a.read_bytes(),old);self.assertEqual(read(b),d)
            print(f'Synthetic lossless copy: {before:,} -> {after:,} bytes')
            self.assertEqual(measure(b).disk,after)
            changed={**d,'objects':[1]};stats=write(b,changed,previous=d,expected=stamp(b));self.assertEqual(stats['binary_bytes_written'],0);self.assertEqual(read(b),changed)
            changed2={**changed,'shared_bodies':{'female':{'assets':{'x.nif':base64.b64encode(b'x'*100000).decode()}}}};write(b,changed2,previous=changed);compact(b);self.assertEqual(read(b),changed2)
            with self.assertRaises(ValueError):compressed_copy(a,b)
            with self.assertRaises(OSError):compressed_copy(a,Path(folder)/'bad.ftt',expected=[0,0])
            c=PublishControl();c.cancel()
            with self.assertRaises(PublishCancelled):compressed_copy(a,Path(folder)/'cancel.ftt',control=c)
            self.assertFalse((Path(folder)/'cancel.ftt').exists())
            with closing(sqlite3.connect(b)) as db:
                db.execute("UPDATE chunks SET data=?",(b'Zbad',));db.commit()
            with self.assertRaises(ValueError):read(b)

    def test_global_inventory_and_empty_export_confirmation(self):
        from ftt.projects.project_optimize import global_mesh_inventory
        from app import App
        from types import SimpleNamespace
        from unittest.mock import patch
        raw=base64.b64encode(b'abc').decode()
        report=global_mesh_inventory({'shared_bodies':{'female':{'assets':{'body.nif':raw},'outfit_assets':{'armor.nif':raw}}}})
        self.assertEqual(report['uncompressed_bytes'],3);self.assertEqual(report['meshes'][0]['references'],2)
        fake=SimpleNamespace(world=SimpleNamespace(export_exclusions=['something']))
        with patch('background_publish.run_project_check',return_value=(None,[],[])),patch('app.messagebox.askyesno') as ask:
            self.assertTrue(App.confirm_export_selection(fake,None));ask.assert_not_called()
        with patch('background_publish.run_project_check',return_value=(None,['warning'],[])),patch('app.messagebox.askyesno',return_value=False) as ask:
            self.assertFalse(App.confirm_export_selection(fake,None));ask.assert_called_once()
