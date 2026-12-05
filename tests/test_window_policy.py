import unittest,tkinter as tk,time
from window_policy import EditorWindow,toggle_maximize

class WindowTests(unittest.TestCase):
    def test_resize_and_modal_lifetime(self):
        try:root=tk.Tk()
        except tk.TclError as e:self.skipTest(str(e))
        self.addCleanup(root.destroy);root.geometry('400x300');root.update()
        w=EditorWindow(root);w.geometry('360x240');w.update();
        def settle():
            for _ in range(15):root.update();time.sleep(.02)
        settle();win=w.tk.call('tk','windowingsystem')=='win32'
        def zoomed():return w.state()=='zoomed' if win else bool(w.attributes('-zoomed'))
        if win:w.state('normal')
        else:w.attributes('-zoomed',False)
        settle();self.assertEqual(w.resizable(),(1,1));self.assertFalse(w.transient());w.grab_set();self.assertEqual(w.grab_current(),w)
        self.assertTrue(w.bind('<Control-Shift-M>'));w.geometry('600x400');settle();self.assertEqual(w.winfo_width(),600)
        toggle_maximize(w)
        settle();self.assertTrue(w.winfo_exists())
        if not zoomed() and not win:self.skipTest('No window manager implementing maximize')
        self.assertTrue(zoomed());self.assertGreater(w.winfo_width(),600);self.assertEqual(w.grab_current(),w)
        toggle_maximize(w);settle();self.assertFalse(zoomed());self.assertEqual(w.winfo_width(),600);w.destroy();self.assertIsNone(root.grab_current())

    def test_owner_scope_does_not_grab_sibling(self):
        from window_policy import hold_owner
        root=tk.Tk();self.addCleanup(root.destroy);owner=EditorWindow(root);other=EditorWindow(root);dialog=EditorWindow(owner);root.update()
        calls=[];target=tk.Label(owner,text='Owner');target.pack();sibling=tk.Label(other,text='Other');sibling.pack();target.bind('<ButtonPress-1>',lambda e:calls.append('owner'));sibling.bind('<ButtonPress-1>',lambda e:calls.append('other'));root.update()
        hold_owner(dialog,owner);self.assertIsNone(root.grab_current())
        target.event_generate('<ButtonPress-1>');sibling.event_generate('<ButtonPress-1>');root.update();self.assertEqual(calls,['other'])
        later=tk.Label(owner,text='New');later.pack();later.bind('<ButtonPress-1>',lambda e:calls.append('later'));root.update();later.event_generate('<ButtonPress-1>');root.update();self.assertEqual(calls,['other'])
        dialog.destroy();target.event_generate('<ButtonPress-1>');later.event_generate('<ButtonPress-1>');root.update();self.assertEqual(calls,['other','owner','later']);self.assertIsNone(root.grab_current())
