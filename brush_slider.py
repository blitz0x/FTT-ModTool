"""Theme-independent integer slider with a visible thumb and keyboard support."""
import tkinter as tk
import math


class BrushSlider(tk.Canvas):
    def __init__(self, parent, variable, maximum, on_commit=None, label='', **kwargs):
        self.variable = variable
        self.maximum = maximum
        self.on_commit = on_commit
        self.label = label
        self.dragging = False
        self.hovered = False
        self.focused = False
        # Match normal Windows 96-DPI sizing, and honor higher-DPI Tk setups.
        dpi = float(parent.tk.call('tk', 'scaling')) / (96 / 72)
        self.unit = max(1.0, min(dpi, 3.0))
        super().__init__(parent, height=round(25*self.unit), width=round(100*self.unit),
                         bg='#171b22', highlightthickness=0, bd=0,
                         takefocus=1, cursor='hand2', **kwargs)
        self.trace = variable.trace_add('write', self._changed)
        self.bind('<Configure>', self._changed)
        self.bind('<Enter>', lambda e: self._state('hovered', True))
        self.bind('<Leave>', lambda e: self._state('hovered', False))
        self.bind('<FocusIn>', lambda e: self._state('focused', True))
        self.bind('<FocusOut>', lambda e: self._state('focused', False))
        self.bind('<Button-1>', self._press)
        self.bind('<B1-Motion>', self._move)
        self.bind('<ButtonRelease-1>', self._release)
        for key, delta in (('Left', -1), ('Down', -1), ('Right', 1), ('Up', 1),
                           ('Prior', 5), ('Next', -5)):
            self.bind('<'+key+'>', lambda e, d=delta: self._key(self.get()+d))
        self.bind('<Home>', lambda e: self._key(1))
        self.bind('<End>', lambda e: self._key(self.maximum))
        for seq in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            self.bind(seq, lambda e: 'break')
        self.bind('<Destroy>', self._cleanup, add='+')
        self._draw()

    def get(self):
        try:
            return max(1, min(self.maximum, int(self.variable.get())))
        except (ValueError, tk.TclError):
            return 1

    def set(self, value):
        value = max(1, min(self.maximum, int(round(float(value)))))
        if str(value) != str(self.variable.get()):
            self.variable.set(str(value))

    def _geometry(self):
        width = self.winfo_width()
        height = self.winfo_height()
        if width <= 1: width = self.winfo_reqwidth()
        if height <= 1: height = self.winfo_reqheight()
        inset = 10*self.unit
        # Keep the control compact at large window sizes.
        end = max(inset+1, min(width-inset, inset+260*self.unit))
        return inset, end, height/2

    def _changed(self, *_):
        self._draw()

    def _state(self, key, value):
        setattr(self, key, value)
        self._draw()

    def _draw(self):
        self.delete('all')
        x0, x1, y = self._geometry()
        u = self.unit
        x = x0+(x1-x0)*(self.get()-1)/(self.maximum-1)
        self.create_line(x0, y, x1, y, fill='#394653', width=round(5*u), capstyle='round', tags='track')
        if x > x0:
            self.create_line(x0, y, x, y, fill='#79b7d6', width=round(5*u), capstyle='round', tags='fill')
        if self.focused or self.hovered or self.dragging:
            r = 9*u
            self.create_oval(x-r, y-r, x+r, y+r, outline='#79b7d6', width=max(1, round(u)), tags='halo')
        r = 6.5*u
        self.create_oval(x-r, y-r, x+r, y+r, fill='#d8effb' if self.dragging or self.hovered else '#a9d4e9',
                         outline='#17232d', width=max(1, round(u)), tags='thumb')

    def _from_x(self, x):
        start, end, _ = self._geometry()
        fraction = max(0, min(1, (x-start)/(end-start)))
        self.set(1+math.floor(fraction*(self.maximum-1)+.5))

    def _press(self, event):
        start, end, _ = self._geometry()
        if event.x < start-8*self.unit or event.x > end+8*self.unit:
            return 'break'
        self.focus_set()
        self.dragging = True
        self._from_x(event.x)
        self._draw()
        return 'break'

    def _move(self, event):
        if self.dragging:
            self._from_x(event.x)
        return 'break'

    def _release(self, event):
        if self.dragging:
            self._from_x(event.x)
            self.dragging = False
            self._draw()
            if self.on_commit: self.on_commit()
        return 'break'

    def _key(self, value):
        self.set(value)
        if self.on_commit: self.on_commit()
        return 'break'

    def _cleanup(self, event):
        if event.widget is self:
            try: self.variable.trace_remove('write', self.trace)
            except tk.TclError: pass
