import tkinter as tk
import unittest
from brush_slider import BrushSlider


class BrushSliderTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.geometry('420x100')
        self.var = tk.StringVar(value='8')
        self.commits = []
        self.slider = BrushSlider(self.root, self.var, 64, lambda: self.commits.append(self.var.get()))
        self.slider.pack(fill='x')
        self.root.update()
        self.addCleanup(self.root.destroy)

    def test_visual_geometry(self):
        s = self.slider
        x0, x1, y = s._geometry()
        self.assertLessEqual(x1-x0, 260*s.unit)
        for val in (1, 32, 64):
            s.set(val)
            a,b,c,d = s.coords('thumb')
            self.assertAlmostEqual((a+c)/2, x0+(x1-x0)*(val-1)/63)
            self.assertGreater(d-b, 10)
        self.assertNotEqual(s.itemcget('thumb', 'fill'), s.itemcget('track', 'fill'))
        self.var.set('16')
        self.assertEqual(s.get(), 16)

    def test_pointer_and_wheel(self):
        s = self.slider
        start, end, y = map(round, s._geometry())
        s.event_generate('<Button-1>', x=start, y=y)
        self.assertEqual(s.get(), 1)
        s.event_generate('<B1-Motion>', x=end, y=y)
        self.assertEqual(s.get(), 64)
        s.event_generate('<ButtonRelease-1>', x=end, y=y)
        self.assertEqual(self.commits, ['64'])
        s.event_generate('<MouseWheel>', delta=-120)
        s.event_generate('<Button-5>')
        self.assertEqual(s.get(), 64)

    def test_keyboard(self):
        s = self.slider
        s.focus_force()
        self.root.update()
        s.event_generate('<Right>')
        self.assertEqual(s.get(), 9)
        s.event_generate('<Home>')
        self.assertEqual(s.get(), 1)
        s.event_generate('<Left>')
        self.assertEqual(s.get(), 1)
        s.event_generate('<End>')
        self.assertEqual(s.get(), 64)
        self.assertEqual(self.commits[-1], '64')
