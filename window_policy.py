"""Resizable application windows, with native maximize/restore controls.

Tk transient windows often lose their maximize button. Editor windows have a
Tk parent for lifetime management, but deliberately have no WM transient hint.
Independent workspaces are modeless. Transactional dialogs may explicitly grab input.
"""
import tkinter as tk
import sys

def dark_titlebar(window):
    """Request Windows 10/11 dark non-client rendering when supported."""
    if sys.platform!='win32':return
    try:
        import ctypes
        get_parent=ctypes.windll.user32.GetParent;get_parent.argtypes=[ctypes.c_void_p];get_parent.restype=ctypes.c_void_p
        hwnd=get_parent(window.winfo_id()) or window.winfo_id()
        enabled=ctypes.c_int(1)
        for attr in (20,19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd),attr,ctypes.byref(enabled),ctypes.sizeof(enabled))==0:break
    except (AttributeError,OSError,tk.TclError):pass



def centered_position(rect, width, height):
    left, top, right, bottom = rect
    return (left + max(0, (right-left-width)//2), top + max(0, (bottom-top-height)//2))


def monitor_work_area(owner):
    if sys.platform == 'win32':
        try:
            import ctypes as C
            from ctypes import wintypes as W
            class MonitorInfo(C.Structure):
                _fields_ = [('cbSize', W.DWORD), ('rcMonitor', W.RECT), ('rcWork', W.RECT), ('dwFlags', W.DWORD)]
            u=C.windll.user32
            get_parent=u.GetParent;get_parent.argtypes=[W.HWND];get_parent.restype=W.HWND
            monitor=u.MonitorFromWindow;monitor.argtypes=[W.HWND,W.DWORD];monitor.restype=W.HMONITOR
            get_info=u.GetMonitorInfoW;get_info.argtypes=[W.HMONITOR,C.POINTER(MonitorInfo)];get_info.restype=W.BOOL
            hwnd=get_parent(owner.winfo_id()) or owner.winfo_id()
            info=MonitorInfo();info.cbSize=C.sizeof(info)
            if get_info(monitor(hwnd,2),C.byref(info)):
                r=info.rcWork;return r.left,r.top,r.right,r.bottom
        except (AttributeError,OSError,tk.TclError):pass
    x=owner.winfo_vrootx();y=owner.winfo_vrooty()
    return x,y,x+owner.winfo_vrootwidth(),y+owner.winfo_vrootheight()


def center_dialog(window, owner=None):
    """Center once, after laying out widgets; do not change the dialog size."""
    owner=(owner or window.master).winfo_toplevel()
    window.update_idletasks()
    # Explicit geometry can be larger than the natural requested size.
    w=max(window.winfo_width(),window.winfo_reqwidth());h=max(window.winfo_height(),window.winfo_reqheight())
    x,y=centered_position(monitor_work_area(owner),w,h)
    window.geometry(f'+{x}+{y}')  # explicit + prefix permits signed virtual-desktop coordinates
    return x,y


def toggle_maximize(window):
    try:
        if window.tk.call('tk','windowingsystem') == 'win32':
            window.state('normal' if window.state()=='zoomed' else 'zoomed')
        else:
            window.attributes('-zoomed', not bool(window.attributes('-zoomed')))
    except tk.TclError:
        # Some WMs do not implement zoomed; preserve the restore geometry.
        previous=getattr(window,'_restore_geometry',None)
        if previous:
            window.geometry(previous);window._restore_geometry=None
        else:
            window._restore_geometry=window.geometry()
            window.geometry(f'{window.winfo_screenwidth()}x{window.winfo_screenheight()}+0+0')
    return 'break'


def enable_maximize(window):
    window.resizable(True,True)
    window.bind('<Control-Shift-M>',lambda event:toggle_maximize(window),add='+')
    window.bind('<Control-Shift-m>',lambda event:toggle_maximize(window),add='+')


class EditorWindow(tk.Toplevel):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        enable_maximize(self)
        self.bind('<Map>',lambda e:dark_titlebar(self) if e.widget is self else None,add='+')
        self._centered_once=False
        self.bind('<Map>',self._center_popup,add='+')

    def _center_popup(self,event):
        if event.widget is not self or self._centered_once:return
        self._centered_once=True
        if self.transient() or self.resizable()==(0,0):
            center_dialog(self)



def refresh_on_focus(window, app, callback):
    """Reconcile a workspace after another editor committed a project change."""
    seen = [getattr(app, 'workspace_revision', 0)]
    def check(event=None):
        revision = getattr(app, 'workspace_revision', 0)
        if revision != seen[0] and window.winfo_exists():
            seen[0] = revision
            callback()
    window.bind('<FocusIn>', check, add='+')
    return check


def hold_owner(dialog, owner):
    """Block input to the owning editor only, without an application-wide grab.

    The leading bindtag intercepts input before normal widget/class bindings.
    Child toplevels are independent, including galleries and other editors.
    Newly mapped controls receive the same tag. Destruction removes the hold.
    """
    owner = owner.winfo_toplevel()
    tag = 'NVFHold' + str(dialog).replace('.', '_')
    widgets = set()
    def block(event):
        if dialog.winfo_exists():
            dialog.lift()
            dialog.focus_set()
            return 'break'
    sequences = ('<KeyPress>', '<KeyRelease>', '<ButtonPress>', '<ButtonRelease>', '<MouseWheel>', '<B1-Motion>', '<B2-Motion>', '<B3-Motion>')
    commands = [owner.bind_class(tag, sequence, block) for sequence in sequences]
    def attach(widget):
        if widget.winfo_toplevel() is not owner:
            return
        tags = widget.bindtags()
        if tag not in tags:
            widget.bindtags((tag, *tags));widgets.add(widget)
        for child in widget.winfo_children():
            attach(child)
    attach(owner)
    def mapped(event):
        if event.widget.winfo_toplevel() is owner:
            attach(event.widget)
    mapping = owner.bind('<Map>', mapped, add='+')
    def release(event):
        if event.widget is not dialog:
            return
        try:
            owner.unbind('<Map>', mapping)
            for sequence, command in zip(sequences, commands):
                owner.unbind_class(tag, sequence)
                # bind_class registers Tcl commands on the root, not the owner.
                if command:owner._root().deletecommand(command)
            for widget in widgets:
                if widget.winfo_exists():
                    widget.bindtags(tuple(t for t in widget.bindtags() if t != tag))
        except tk.TclError:
            pass
    dialog.bind('<Destroy>', release, add='+')
