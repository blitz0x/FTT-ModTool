import unittest
from pathlib import Path
from unittest.mock import patch

class ActiveMaterialToolTests(unittest.TestCase):
    def test_active_mode_stays_synchronized(self):
        from test_asset_workshop import WorkshopTests
        from app import App
        from ftt.records.record_ui import RecordStudio
        from pbr_library import Library
        from test_material_brush import material
        from test_asset_materials import color
        f=WorkshopTests();f.setUp();self.addCleanup(f.doCleanups);f.src.write_bytes(color((200,30,20,255)))
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=App(f.root/'settings.json')
        try:
            lib=Library(Path(a.preferences_path).parent/'MaterialLibrary');lib.save('Example',material());a.game_master=f.f.m;a.sync();s=RecordStudio(a,autoload=False);s.index=f.idx;s.selected=f.row;w=s.asset_workshop();a.update();p=w.open_material_brush();a.update()
            def check(mode):
                self.assertEqual(p.tool.get(),mode)
                self.assertEqual(p.active_tool_label.cget('text'),'Active: '+('Edit polygon' if mode=='Polygon' else mode))
                for name,button in p.mode_buttons.items():self.assertEqual(button.cget('style'),'Accent.TButton' if name==mode else 'TButton')
            check('Paint')
            for mode in ('Select Face','Select Island'):
                p.mode_buttons[mode].invoke();a.update();check(mode)
                p.canvas.event_generate('<Button-3>',x=100,y=100);p.canvas.event_generate('<B3-Motion>',x=130,y=90);p.canvas.event_generate('<ButtonRelease-3>',x=130,y=90);a.update();check(mode)
            p.toggle_paint_tools();a.update();self.assertTrue(p.active_tool_label.winfo_viewable());check('Select Island');p.toggle_paint_tools()
            for mode in ('Erase','Orbit','Paint'):
                p.tool.set(mode);p.change_tool();check(mode)
            p.mode_buttons['Polygon'].invoke();check('Polygon');p.polygon_points=[(.1,.1),(.6,.1)]
            p.set_select_tool('Select Face');check('Polygon');self.assertIn('Draw or edit',p.status.get())
            p.polygon_points.append((.6,.6));p.finish_polygon();check('Paint')
            p.edit_polygon();check('Polygon');p.clear_polygon();check('Paint')
            p.destroy();w.destroy();s.close();a.update()
        finally:a.destroy()
