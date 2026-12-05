"""Verify that all location adapters expose one shared sidebar structure."""
import unittest
from tkinter import ttk
from copy import deepcopy
from test_world_toolbar import descendants
from interiors import new_cell
import test_original_workspace

class SidebarParity(unittest.TestCase):
    setUp=test_original_workspace.Integration.setUp
    app=test_original_workspace.Integration.app

    def check_layout(self,a,s):
        tabs=s.inspector.tabs
        self.assertEqual([tabs.tab(i,'text') for i in tabs.tabs()],['Objects','Location'])
        tabs.select(0);s.right_tabs.select(0);a.update()
        self.assertTrue(s.search_entry.winfo_ismapped())
        self.assertTrue(s.assets.winfo_ismapped())
        self.assertTrue(s.place_button.winfo_ismapped())
        self.assertEqual(s.place_button.cget('text'),'Place selected asset')
        self.assertTrue(s.prev_page.winfo_ismapped())
        self.assertTrue(s.next_page.winfo_ismapped())
        self.assertTrue(s.assets.cget('xscrollcommand'))
        self.assertTrue(s.assets.cget('yscrollcommand'))
        self.assertTrue(any(w.cget('text')=='OBJECT TRANSFORM' for w in descendants(s.inspector.content) if isinstance(w,ttk.Label)))
        before=deepcopy(a.world.__dict__)
        tabs.select(1);a.update();self.assertTrue(s.inspector.location_content.winfo_ismapped());self.assertFalse(s.inspector.content.winfo_ismapped())
        tabs.select(0);a.update();self.assertEqual(before,a.world.__dict__)
        self.assertFalse(self.errors)

    def test_all_location_types(self):
        a=self.app();a.geometry('1920x1080');a.locations.open((a.world.world_slot,-1));a.update();self.check_layout(a,a)
        c=new_cell(a.world,'Sidebar parity room');a.world.interiors.append(c);a.locations.open((a.world.world_slot,c['slot']));a.update();self.check_layout(a,a.interior_window)
        for cid in (0x103,0x106):
            a.set_original_area_included(cid,True);self.assertTrue(a.locations.open((-1,cid)));a.update();self.check_layout(a,a.locations.original_editor.scene)

    def test_small_library_and_group_selection(self):
        a=self.app();c=new_cell(a.world,'Sidebar selection');a.world.interiors.append(c);a.locations.open((a.world.world_slot,c['slot']));d=a.interior_window;a.geometry('1100x650');a.update();d.right_tabs.select(0);a.update()
        self.assertGreater(d.assets.winfo_height(),30)
        self.assertTrue(d.place_button.winfo_ismapped())
        d.right_tabs.select(1);a.update();self.assertTrue(d.selection_bar.winfo_ismapped());self.assertTrue(all(b.winfo_ismapped() for b in d.object_actions.values()));self.assertGreater(d.objects.winfo_height(),20)
        d.right_tabs.select(0);a.update()
        self.assertTrue(any(w.cget('text')=='Options' and w.winfo_ismapped() for w in descendants(d.right_tabs) if isinstance(w,ttk.Menubutton)))
        d.cell()['objects']=[dict(slot=i,base=0x101,x=100+i*30,y=100,offset=0,angle=0,scale=1) for i in range(2)];d.refresh();d.all_objects();self.assertEqual(set(d.selection_keys()),{0,1});d.clear_selection();self.assertEqual(d.selection_keys(),());self.assertFalse(self.errors)

    def test_compact_layout_all_locations(self):
        a=self.app();c=new_cell(a.world,'Compact room');a.world.interiors.append(c)
        locations=((a.world.world_slot,-1),(a.world.world_slot,c['slot']),(-1,0x103),(-1,0x106))
        for width,height in ((1100,650),(1500,850),(1920,1080),(1100,650)):
            a.geometry(f'{width}x{height}');a.update()
            for loc in locations:
                if loc[0]==-1:a.set_original_area_included(loc[1],True)
                self.assertTrue(a.locations.open(loc));a.update()
                s=a if loc[1]==-1 else a.interior_window if loc[0]!=-1 else a.locations.original_editor.scene
                s.right_tabs.select(0);a.update()
                self.assertGreater(s.canvas.winfo_height(),100,(width,loc))
                self.assertGreater(s.assets.winfo_height(),30,(width,loc))
                for b in (s.search_entry,s.category_box,s.place_button,s.prev_page,s.next_page,s.favorite_button):
                    self.assertTrue(b.winfo_ismapped(),(width,loc,str(b)))
                    self.assertIs(a.winfo_containing(b.winfo_rootx()+b.winfo_width()//2,b.winfo_rooty()+b.winfo_height()//2),b)
                controls=[w for w in descendants(s.right_tabs) if isinstance(w,ttk.Menubutton) and w.cget('text')=='Options']
                self.assertEqual(len(controls),1);self.assertTrue(controls[0].winfo_ismapped())
        self.assertFalse(self.errors)
