"""Validate the Windows launcher environment without installing anything."""
import io
import sys

def check():
    if sys.version_info < (3,10):return 'Python 3.10 or newer is required.'
    try:import tkinter
    except ImportError:return 'Tkinter is missing. Reinstall Python with Tcl/Tk support enabled.'
    try:
        import numpy
        from PIL import Image,ImageTk
        buffer=io.BytesIO();Image.new('RGBA',(4,4)).save(buffer,format='DDS',pixel_format='DXT5')
        if buffer.getvalue()[84:88]!=b'DXT5':raise ValueError('DDS encoding unavailable')
    except (ImportError,ValueError,OSError):return 'Image support is missing or outdated. Run Install_Image_Support.bat, then launch again.'
    return None

if __name__=='__main__':
    error=check()
    if error:print(error,file=sys.stderr);sys.exit(1)
    print('FTT ModTool: Python, Tk and image support ready.')
