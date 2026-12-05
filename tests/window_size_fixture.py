"""Test helper: explicitly restore normal size before exercising geometry."""
import sys,time

def set_size(window,size):
    if sys.platform=='win32':
        if window.state()=='zoomed':window.state('normal')
    else:
        try:window.attributes('-zoomed',False)
        except Exception:pass
    window.update()
    window.geometry(size)
    end=time.monotonic()+.25
    while time.monotonic()<end:window.update();time.sleep(.01)
    # Width is the critical dimension for responsive toolbar layout.
    expected=int(size.split('x')[0]);available=window.winfo_screenwidth()
    if expected<=available-10 and abs(window.winfo_width()-expected)>3:
        raise AssertionError(f'Window manager did not apply requested width {expected}: {window.winfo_width()}')
