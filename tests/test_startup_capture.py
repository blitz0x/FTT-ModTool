import unittest, tempfile, zipfile, json
from pathlib import Path
from startup_capture import capture

class StartupCaptureTests(unittest.TestCase):
    def test_collect_only_logs_and_match_trace(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);homes={x:root/x for x in ('normal','isolated')}
            for h in homes.values():
                (h/'ftt-launch-logs').mkdir(parents=True);(h/'logs').mkdir();(h/'saves').mkdir()
                (h/'ftt-launch-logs'/'run.log').write_text('launch');(h/'logs'/'engine.log').write_text('engine');(h/'saves'/'secret.fos').write_text('no')
                (h/'NVForever.ini').write_text('[General]\nsCharGenQuest=FTT_Start\nsIntroMovie=\nOther=secret\n')
            (homes['isolated']/'ftt-launch-logs'/'run.script.jsonl').write_text('{}\n')
            dest,count=capture(homes,root/'capture.zip');self.assertEqual(count,5)
            with zipfile.ZipFile(dest) as z:
                self.assertEqual(len(z.namelist()),6);self.assertIn('isolated/launch/run.script.jsonl',z.namelist());self.assertNotIn('normal/launch/run.script.jsonl',z.namelist());self.assertFalse(any('saves' in x or 'ini' in x for x in z.namelist()))
                meta=json.loads(z.read('capture.json'));self.assertEqual(meta['isolated']['launches'][0]['trace'],'run.script.jsonl');self.assertIsNone(meta['normal']['launches'][0]['trace']);self.assertEqual(meta['normal']['current_startup_settings'],{'schargenquest':'FTT_Start','sintromovie':''})
    def test_missing_logs(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with self.assertRaisesRegex(ValueError,'No launch'):capture({'normal':root},root/'capture.zip')
            self.assertFalse((root/'capture.zip').exists())
