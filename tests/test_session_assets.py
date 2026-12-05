import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace
from core import Entry, World
from asset_browser import Catalog, PAGE_SIZE
from app import App
from session import atomic_text,load_session
import test_core


class CatalogTests(unittest.TestCase):
    def test_categories_and_helpers(self):
        items=[Entry(1,'STAT','1stPerson10mmPistol','','weapons/pistol.nif'),Entry(2,'STAT','House01','','architecture/house.nif'),Entry(3,'STAT','RockLarge','','landscape/rocks/rock.nif'),Entry(4,'CONT','Desk','Desk'),Entry(5,'FURN','Chair','Chair'),Entry(6,'DOOR','Door','Door'),Entry(7,'STAT','COCMarkerHeading',''),Entry(8,'STAT','Mystery','')]
        c=Catalog(SimpleNamespace(entries={a.id:a for a in items}))
        self.assertEqual(c.search(),[])
        self.assertEqual([e.id for e in c.search(category='Buildings & structures')],[2])
        self.assertEqual([e.id for e in c.search(category='Rocks & terrain')],[3])
        self.assertEqual([e.id for e in c.search(category='Containers')],[4])
        self.assertEqual([e.id for e in c.search(category='Other statics')],[8])
        self.assertEqual(c.search('pistol'),[]);self.assertEqual([e.id for e in c.search('pistol',show_helpers=True)],[1])
        self.assertEqual([e.id for e in c.search('0x00000003')],[3]);self.assertEqual([e.id for e in c.search(category='Recently used',recent=[5,2])],[5,2]);self.assertEqual([e.id for e in c.search(category='Favorites',favorites=[4])],[4])
        self.assertEqual([e.id for e in c.search('door')],[6]);self.assertEqual([e.id for e in c.search(category='Doors')],[6])

class SessionTests(unittest.TestCase):
    def test_unnamed_recovery_after_restart(self):
        with TemporaryDirectory() as tmp:
            config=Path(tmp)/'settings.json'; a=App(config)
            try:
                a.world=World(size=1);a.sync();a.name.set('A new valley');a.edid.set('Incomplete ID!');a.size.set('3');a.world.heights[16][16]+=7;a.world.objects.append(dict(slot=0,base=0x101,x=100,y=200,angle=0,offset=0,scale=1));a.focus_arrival();a.view.camera.yaw=120;a.kind.set('Rocks & terrain');a.query.set('rock');a.wire.set(True);self.assertTrue(a.autosave());saved=a.world.heights[16][16]
            finally:a.destroy()
            b=App(config)
            try:
                self.assertEqual(b.name.get(),'A new valley');self.assertEqual(b.edid.get(),'Incomplete ID!');self.assertEqual(b.size.get(),'3');self.assertEqual(b.world.size,1);self.assertEqual(b.world.heights[16][16],saved);self.assertEqual(len(b.world.objects),1);self.assertEqual(b.kind.get(),'Rocks & terrain');self.assertEqual(b.query.get(),'rock');self.assertTrue(b.wire.get());self.assertEqual(b.view.camera.yaw,120);self.assertIsNone(b.project)
            finally:b.destroy()
    def test_named_autosave_and_external_change_protection(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);config=root/'settings.json';p=root/'Valley.nvfw.json';a=App(config)
            try:
                a.world=World(size=1);a.sync()
                with patch('app.filedialog.asksaveasfilename',return_value=str(p)):a.save()
                a.name.set('Changed');self.assertTrue(a.autosave());self.assertEqual(World.load(p).name,'Changed')
                a.edid.set('Invalid ID');self.assertTrue(a.autosave());self.assertEqual(World.load(p).edid,'NVFMT_Dustwater')
                a.edid.set('NewID');external=World(name='External edit',size=1);external.save(p);a.name.set('Recovery edit');self.assertTrue(a.autosave());self.assertEqual(World.load(p).name,'External edit');self.assertIn('changed on disk',a.auto_status.get())
            finally:a.destroy()
            b=App(config)
            try:
                self.assertEqual(b.project,p);self.assertEqual(b.name.get(),'Recovery edit');self.assertTrue(b.autosave());self.assertEqual(World.load(p).name,'External edit')
            finally:b.destroy()
    def test_close_and_project_switch(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);config=root/'settings.json';a=App(config);a.name.set('First world')
            with patch('app.messagebox.askyesno',return_value=True):self.assertTrue(a.new_named_project('Second project',root))
            self.assertEqual(load_session(root/'session.previous.ftt')['world']['name'],'First world');a.name.set('Second world');a.close()
            b=App(config)
            try:self.assertEqual(b.name.get(),'Second world')
            finally:b.destroy()
    def test_recovery_write_failure_blocks_switch(self):
        with TemporaryDirectory() as tmp:
            a=App(Path(tmp)/'settings.json')
            try:
                a.name.set('Retain me')
                with patch('app.write_recovery',side_effect=OSError('disk full')),patch('app.messagebox.askyesno',return_value=True),patch('app.messagebox.showerror') as err:self.assertFalse(a.new_named_project('New',Path(tmp)));err.assert_called_once()
                self.assertEqual(a.name.get(),'Retain me')
            finally:a.destroy()
    def test_asset_pagination_and_preferences(self):
        f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown);config=f.root/'settings.json';a=App(config)
        try:
            a.game_master=f.m
            for i in range(1000,1000+PAGE_SIZE+3):f.m.entries[i]=Entry(i,'STAT',f'Rock{i}','','rock.nif')
            a.refresh_assets();self.assertEqual(a.assets.size(),0);a.kind.set('Rocks & terrain');self.assertEqual(a.assets.size(),PAGE_SIZE);a.turn_page(1);self.assertEqual(a.assets.size(),4);a.assets.selection_set(0);e=a.current_asset();a.toggle_favorite();a.record_used(e);a.kind.set('Favorites');self.assertEqual(a.current_asset(),None);self.assertEqual(a.asset_results,[e])
        finally:a.destroy()
        b=App(config)
        try:self.assertIn(e.id,b.favorites);self.assertEqual(b.recent[0],e.id)
        finally:b.destroy()
