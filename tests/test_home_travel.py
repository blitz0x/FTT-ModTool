import unittest
from unittest.mock import patch
from test_location_workspace import IntegratedLocations
from multiworld import add,switch,connect
from ftt.travel.door_network import connect as local
from ftt.travel.travel import set_link
from test_travel import link
from test_door_network import door
from ftt.projects.project_explorer import connection_rows

class WorldTravel(unittest.TestCase):
    setUp=IntegratedLocations.setUp
    def populate(self):
        a=self.a;w=a.world;m=a.game_master
        local(w,m,(-1,0),(0,0));set_link(w,m,1,0,link());w.route=dict(cell=0x103,door=0x102,x=100,y=200,z=10,angle=30)
        w=add(w,'Other','OtherExterior',2,relief=0);w.objects=[door(0,1000,1000),door(1,2200,2200)]
        w=switch(w,0);w.objects.append(door(1,2000,2000));connect(w,m,(0,-1,1),(1,-1,0));a.world=w;a.sync();a.update()
    def test_all_types_list_and_open(self):
        a=self.a;self.populate();e=a.workflows.explorer('Connections');a.update();items=e.link_tree.get_children();self.assertEqual(len(items),4);self.assertEqual({e.link_tree.set(k,'kind') for k in items},{'Placed doors','Generated door','World gate','Cross-world'})
        for prefix,tab in [('pair:',0),('generated:',2),('gate:',3)]:
            e.link_tree.selection_set(next(k for k in items if k.startswith(prefix)));n=e.edit_link();a.update();self.assertIs(n.winfo_toplevel(),a);self.assertTrue(n.winfo_ismapped());self.assertEqual(n.tabs.index(n.tabs.select()),tab);self.assertEqual(a.workflows.active,'World Builder');self.assertTrue(n.close());a.update();self.assertTrue(e.winfo_ismapped())
        self.assertEqual(connection_rows(a.world,a.game_master),connection_rows(switch(a.world,1),a.game_master));self.assertFalse(self.errors)
    def test_remove_and_undo(self):
        a=self.a;self.populate();e=a.workflows.explorer('Connections');a.update()
        for prefix in ('pair:','generated:','gate:','cross:'):
            e.link_tree.selection_set(next(k for k in e.link_tree.get_children() if k.startswith(prefix)))
            with patch('ftt.projects.project_explorer.messagebox.askyesno',return_value=True):e.remove_link()
            self.assertEqual(len(e.link_tree.get_children()),3);a.undo_action();e.refresh();self.assertEqual(len(e.link_tree.get_children()),4)
        self.assertFalse(self.errors)
    def test_draft_guard_and_navigation(self):
        a=self.a;self.populate();e=a.workflows.explorer('Connections');a.update();e.link_tree.selection_set(next(k for k in e.link_tree.get_children() if k.startswith('pair:')));n=e.edit_link();a.update();n.distance.set('225')
        with patch('ftt.travel.door_network_ui.messagebox.askyesno',return_value=False):self.assertFalse(a.select_workflow('Home'));self.assertTrue(n.winfo_exists());self.assertEqual(n.distance.get(),'225')
        n.save_pair();self.assertTrue(a.select_workflow('Home'));a.update();self.assertIsNone(a.travel_window);self.assertEqual(a.world.door_links[0]['distance'],225);self.assertFalse(self.errors)
    def test_world_navigation_and_resume_interior(self):
        a=self.a;self.populate();a.geometry('1100x650');i=a.open_interiors(0);a.update();i.camera.x=4321
        # The public Travel action now opens the project-wide list in World Builder.
        e=a.shell.by_title['Travel & connections'].callback();a.update()
        self.assertTrue(e.winfo_ismapped());self.assertFalse(i.winfo_ismapped());self.assertFalse(a.canvas.winfo_ismapped());self.assertEqual(a.workflows.active,'World Builder');self.assertTrue(a.shell.fullscreen_button.instate(['disabled']))
        for b in (e.link_tools,e.link_new,e.link_edit,e.link_remove):self.assertTrue(b.winfo_ismapped());self.assertGreaterEqual(b.winfo_width(),b.winfo_reqwidth())
        # The map and the original per-world travel tools are still available.
        e.link_tools.invoke();a.update();n=a.travel_window;self.assertIsNotNone(n);n.tabs.select(1);a.update();self.assertTrue(n.map.winfo_ismapped());self.assertTrue(n.close());a.update();self.assertTrue(e.winfo_ismapped())
        self.assertTrue(a.select_workflow('World Builder'));a.update();self.assertTrue(i.winfo_ismapped());self.assertFalse(e.winfo_ismapped());self.assertEqual(i.camera.x,4321);self.assertFalse(a.shell.fullscreen_button.instate(['disabled']));self.assertFalse(self.errors)
    def test_switch_world_while_in_connections(self):
        a=self.a;self.populate();i=a.open_interiors(0);a.update();e=a.workflows.show_connections();a.update()
        self.assertTrue(a.switch_exterior(1));a.update();self.assertFalse(i.winfo_exists());self.assertTrue(e.winfo_ismapped());self.assertFalse(a.canvas.winfo_ismapped())
        a.select_workflow('World Builder');a.update();self.assertTrue(a.canvas.winfo_ismapped());self.assertFalse(e.winfo_ismapped());self.assertFalse(self.errors)
    def test_home_and_assets_no_standalone_ai_setup(self):
        a=self.a
        def labels(w):
            result=[]
            if w.winfo_class() in ('TButton','TLabel','TLabelframe') and w.winfo_ismapped():result.append(str(w.cget('text')))
            for child in w.winfo_children():result.extend(labels(child))
            return result
        for mode in ('Home','Assets & records','Characters'):
            a.select_workflow(mode);a.update();texts=labels(a.workflows.panel)
            self.assertFalse(any('AI setup' in x or 'Optional add-ons' in x for x in texts))
        a.select_workflow('Home');a.update();self.assertNotIn('Connections',a.workflows.home_explorer.pages);self.assertFalse(self.errors)
