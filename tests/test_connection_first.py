import unittest
from unittest.mock import patch
from core import World
from interiors import new_cell
from ftt.travel.door_network import connect,pairs,arrival
from ftt.travel.travel_door_picker import DoorPicker
from test_door_network import door
import test_core

class ConnectionFirstTests(unittest.TestCase):
    def setUp(self):
        f=self.f=test_core.Tests();f.setUp();self.addCleanup(f.tearDown)
        from app import App
        with patch.dict('os.environ',{'NVF_SOFTWARE':'1'}):a=self.a=App(f.root/'settings.json')
        self.addCleanup(a.destroy);a.game_master=f.m;w=a.world=World(size=2,objects=[door(29)]);w.name='Demo Basin';c=new_cell(w,'test');c['objects']=[door(23,4000,4000)];w.interiors.append(c);a.sync();a.update()
    def test_two_doors_one_saved_connection_and_filter(self):
        a=self.a;connect(a.world,a.game_master,(-1,29),(0,23));n=a.open_door_network();a.update();self.assertEqual(len(n.overview.get_children()),1);self.assertEqual(n.keys,[(-1,29),(0,23)]);self.assertIn('1 connection · 0 unconnected doors',n.summary.get());self.assertTrue(n.link_btn.instate(['disabled']));n.query.set('test');self.assertEqual(len(n.overview.get_children()),1);n.filter.set('Unconnected');self.assertFalse(n.overview.get_children());self.assertEqual(n.keys,[(-1,29),(0,23)]);n.filter.set('All');n.query.set('');n.toggle_advanced();a.update();n.distance.set('185');self.assertFalse(n.link_btn.instate(['disabled']));n.advanced_dialog.tk.call(n.advanced_dialog.protocol('WM_DELETE_WINDOW'));a.update();# save through the same commit path
        n.save_pair();self.assertEqual(pairs(a.world)[(-1,29)][1]['distance'],185);self.assertFalse(n.pair_dirty());n.close()
    def test_create_using_picker_and_cancel(self):
        a=self.a;n=a.open_door_network();a.update();self.assertEqual(n.keys,[(-1,29),None]);n.pick_door(1);a.update();d=next(c for c in n.winfo_children() if isinstance(c,DoorPicker));self.assertEqual(list(d.items),['0:23']);self.assertFalse(d.use.instate(['disabled']));d.accept();a.update();self.assertEqual(n.keys,[(-1,29),(0,23)]);self.assertTrue(n.pair_dirty());self.assertFalse(a.world.door_links)
        with patch('ftt.travel.door_network_ui.messagebox.askyesno',return_value=False):self.assertFalse(n.close())
        n.link_btn.invoke();a.update();self.assertEqual(len(a.world.door_links),1);self.assertFalse(n.pair_dirty());self.assertEqual(len(n.overview.get_children()),1);n.close()
    def test_larger_project_deduplicates_and_filters_destination(self):
        a=self.a;w=a.world;w.objects.append(door(30,2600,1800));w.interiors[0]['objects'].append(door(24,4600,4000));connect(w,a.game_master,(-1,29),(0,23));connect(w,a.game_master,(-1,30),(0,24))
        for i in range(30):
            c=new_cell(w,f'Room {i:02}');c['objects']=[door(0,4000,4000),door(1,4600,4000)];w.interiors.append(c)
        for i in range(1,30):connect(w,a.game_master,(i,1),(i+1,0))
        n=a.open_door_network((-1,29));a.update();self.assertEqual(len(n.overview.get_children()),33);n.filter.set('Connected');self.assertEqual(len(n.overview.get_children()),31);n.filter.set('Unconnected');self.assertEqual(len(n.overview.get_children()),2);n.filter.set('All');n.query.set('Room 29');self.assertEqual(len(n.overview.get_children()),2);n.query.set('');n.pick_door(1);a.update();d=next(c for c in n.winfo_children() if isinstance(c,DoorPicker));self.assertTrue(all(k[0]!=-1 for k in d.items.values()));self.assertEqual(len(d.items),3);d.include.set(True);self.assertEqual(len(d.items),62);d.close();n.close()
    def test_small_window_all_controls_fit(self):
        a=self.a;connect(a.world,a.game_master,(-1,29),(0,23));old=a.tk.call('tk','scaling');self.addCleanup(lambda:a.tk.call('tk','scaling',old));a.tk.call('tk','scaling',2.0);n=a.open_door_network();a.geometry('1100x800');a.update();a.update_idletasks();a.update()
        for b in [n.new_btn,n.link_btn,n.advanced_btn,n.unlink_btn,n.close_btn,*[b for group in n.endpoint_buttons for b in group]]:
            self.assertTrue(b.winfo_ismapped(),b.cget('text'));self.assertGreaterEqual(b.winfo_height(),b.winfo_reqheight(),b.cget('text'));self.assertGreaterEqual(b.winfo_width(),b.winfo_reqwidth(),b.cget('text'))
        n.close()
