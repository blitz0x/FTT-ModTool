import io, time, unittest
from types import SimpleNamespace
from PIL import Image
from ftt.materials.texture_paint import TextureStrokeDocument,brush_limit

class TexturePaintTests(unittest.TestCase):
    def document(self,size=(128,128)):
        return TextureStrokeDocument(Image.new('RGBA',size,(100,100,100,177)))
    def test_opacity_once_per_stroke(self):
        d=self.document();d.begin(12,(255,0,0),20)
        for _ in range(25):d.segment((20,20),(40,20));d.segment((40,20),(20,20))
        d.finish();self.assertEqual(d.image.getpixel((30,20)),(131,80,80,177))
        d.begin(12,(255,0,0),20);d.segment((30,20),(30,20));d.finish()
        self.assertEqual(d.image.getpixel((30,20)),(156,64,64,177))
        d.undo();self.assertEqual(d.image.getpixel((30,20)),(131,80,80,177));d.undo();self.assertEqual(d.image.getpixel((30,20)),(100,100,100,177));d.redo();self.assertEqual(d.image.getpixel((30,20)),(131,80,80,177))
    def test_single_pixel_and_zero_opacity(self):
        d=self.document();old=d.image.tobytes();d.begin(1,(255,0,0),0);d.segment((20,20),(20,20));d.finish();self.assertEqual(d.image.tobytes(),old);self.assertEqual(d.revision,0)
        d.begin(1,(255,0,0),100);d.segment((20.1,20.8),(20.1,20.8));d.finish();self.assertEqual(d.image.getpixel((20,20)),(255,0,0,177));self.assertEqual(d.image.getpixel((21,20)),(100,100,100,177))
        self.assertEqual(sum(p[0]==255 for p in d.image.getdata()),1)
    def test_preview_equals_committed_dab(self):
        d=self.document((257,257));old=d.image.tobytes();p=(127.1,128.8);box,preview=d.preview_dab(p,19,(50,240,80),37);self.assertEqual(d.image.tobytes(),old)
        d.begin(19,(50,240,80),37);d.segment(p,p);d.finish();self.assertEqual(d.image.crop(box).tobytes(),preview.tobytes());self.assertGreater(len(d.undo_stack[0][2]),1)
    def test_brush_limits(self):
        self.assertEqual(brush_limit((128,128)),32);self.assertEqual(brush_limit((4096,4096)),512);self.assertEqual(brush_limit((1,1)),1)

class TexturePaintUITests(unittest.TestCase):
    def test_ghost_controls_and_zoom(self):
        import tkinter as tk
        from ftt.materials.texture_paint_ui import TexturePaintStudio
        from unittest.mock import patch
        root=tk.Tk();root.withdraw();buf=io.BytesIO();Image.new('RGBA',(128,128),(100,100,100,177)).save(buf,'PNG');applied=[]
        try:
            d=TexturePaintStudio(root,buf.getvalue(),applied.append);d.geometry('860x620');root.update();d.refresh();root.update()
            self.assertEqual(d.max_brush,32);d.size.set(3);d.opacity.set(20);d.color='#ff0000';self.assertEqual(d.size_label.cget('text'),'3 px');self.assertEqual(d.opacity_label.cget('text'),'20%')
            for widget in (d.size_scale,d.opacity_scale,d.zoom_box,d.undo_btn,d.redo_btn):
                self.assertTrue(widget.winfo_ismapped());self.assertLessEqual(widget.winfo_rootx()+widget.winfo_width(),d.winfo_rootx()+d.winfo_width())
            x,y=d.offset;e=SimpleNamespace(x=x+int(50.5*d.sx),y=y+int(50.5*d.sy));before=d.image.tobytes();d.motion(e);self.assertIsNotNone(d.ghost_photo);self.assertEqual(d.image.tobytes(),before)
            d.start_paint(e);d.paint(e);d.finish_paint(e);self.assertEqual(d.image.getpixel((50,50)),(131,80,80,177));d.leave();self.assertFalse(d.canvas.find_withtag('brush_cursor'));d.undo();self.assertEqual(d.image.tobytes(),before);d.redo()
            d.zoom.set('6400%');d.change_zoom();self.assertLessEqual(d.photo.width(),d.canvas.winfo_width());self.assertLessEqual(d.photo.height(),d.canvas.winfo_height())
            with patch('ftt.materials.texture_paint_ui.encode_dds',side_effect=lambda image:image.tobytes()):d.commit()
            self.assertEqual(len(applied),1);self.assertFalse(d.winfo_exists())
        finally:root.destroy()
