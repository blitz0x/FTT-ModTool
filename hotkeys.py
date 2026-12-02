"""One shared tool-to-key map for all scene-editing workspaces.

Camera gestures remain in the selected control preset. Tool shortcuts are
intentionally independent of that preset and avoid WASD/QE movement keys.
"""
from dataclasses import dataclass
import sys
import tkinter as tk
from dark_dialogs import messagebox


# Tk uses X-style modifier masks, but their meanings differ by platform.
# Windows: Mod1 (0x08) = Num Lock, Alt = 0x20000. X11: Mod1 = Alt.
# See Tk win/tkWinPointer.c, TkWinGetModifierState.
WINDOWS = sys.platform == 'win32'
SHIFT_MASK = 0x01
CONTROL_MASK = 0x04
TEXT_CLASSES = frozenset(('Entry', 'TEntry', 'Text', 'Spinbox', 'TSpinbox', 'TCombobox'))


def alt_pressed(state):
    return bool(state & (0x20000 if WINDOWS else (0x08 | 0x20000)))


def shortcut_modified(state, *, allow_shift=False):
    # Ignore lock keys and extended-key flags (including Windows numpad/arrows).
    # AltGr is Ctrl+Alt on Windows, and commonly Mod5 on X11.
    mask = CONTROL_MASK | (0 if allow_shift else SHIFT_MASK)
    if not WINDOWS:
        mask |= 0x80 | 0x40  # X11 AltGr / Super
    return bool(state & mask) or alt_pressed(state)


def is_text_input(widget):
    return widget is not None and widget.winfo_class() in TEXT_CLASSES


def bind_scene_history(widget, undo, redo):
    """Scene-local accelerators run before class/toplevel bindings, exactly once."""
    for sequence in ('<Control-z>','<Control-Z>','<Control-y>','<Control-Y>','<Control-Shift-Z>'):
        def invoke(event):
            grab=widget.grab_current()
            if grab is not None and grab.winfo_toplevel() is not widget.winfo_toplevel():return 'break'
            if event.keysym.lower()=='y' or event.state&SHIFT_MASK:redo()
            else:undo()
            return 'break'
        widget.bind(sequence,invoke)


def install_viewport_focus(canvas):
    """Return keyboard focus to the scene on entry from non-text controls.

    Never activate another window, steal focus from an input, or bypass a grab.
    Clicking the viewport explicitly still focuses it when leaving text entry.
    """
    canvas.configure(takefocus=True)
    def enter(event=None):
        try:
            owner = canvas.winfo_toplevel()
            focus = canvas.focus_get()
            grab = canvas.grab_current()
            if grab is not None and grab.winfo_toplevel() is not owner:
                return
            if focus is not None and focus.winfo_toplevel() is owner and not is_text_input(focus):
                canvas.focus_set()
        except tk.TclError:
            pass
    canvas.bind('<Enter>', enter, add='+')


@dataclass(frozen=True)
class ToolBinding:
    key: str
    tool: str
    workspaces: tuple[str, ...]


EDITORS = ('exterior', 'interior')
ALL = EDITORS + ('preview',)
TOOLS = (
    ToolBinding('1', 'Select', ALL),
    ToolBinding('2', 'Move', ALL),
    ToolBinding('3', 'Rotate', ALL),
    ToolBinding('4', 'Scale', ALL),
    ToolBinding('5', 'Place', EDITORS),
    ToolBinding('6', 'Raise', ('exterior',)),
    ToolBinding('7', 'Lower', ('exterior',)),
    ToolBinding('8', 'Flatten', ('exterior',)),
    ToolBinding('9', 'Smooth', ('exterior',)),
    ToolBinding('0', 'Scatter', ('exterior',)),
    ToolBinding('F6', 'Arrival', ('interior',)),
    ToolBinding('F7', 'Paint', ('exterior',)),
    ToolBinding('F8', 'Erase', ('exterior',)),
    ToolBinding('F9', 'Road', ('exterior',)),
)
BY_KEY = {b.key.lower(): b for b in TOOLS}
BY_TOOL = {b.tool: b for b in TOOLS}


def tool_tip(tool, description):
    binding = BY_TOOL.get(tool)
    return f'{description}  •  Shortcut: {binding.key}' if binding else description


def tool_key(event, workspace):
    # Leave modified keys (including AltGr) and text entry alone.
    if shortcut_modified(event.state):
        return None
    widget = getattr(event, 'widget', None)
    if is_text_input(widget):
        return None
    key = event.keysym.lower()
    if key.startswith('kp_') and key[3:].isdigit():
        key = key[3:]
    b = BY_KEY.get(key)
    return b.tool if b and workspace in b.workspaces else None


def dispatch_tool(event, workspace, activate, busy=False):
    tool = tool_key(event, workspace)
    if tool is None:
        return False
    # Never switch tools in the middle of an unfinished edit or camera drag.
    if not busy:
        activate(tool)
    return True


def reference_text():
    rows = ['Shared tool shortcuts (Classic and GECK presets)',
            'Focus the scene viewport before using these keys.', '']
    labels = {'exterior': 'World', 'interior': 'Interiors', 'preview': 'Game Preview'}
    for b in TOOLS:
        where = 'All scene editors' if b.workspaces == ALL else ', '.join(labels[w] for w in b.workspaces)
        rows.append(f'{b.key:>3}   {b.tool} — {where}')
    rows += ['', 'Ctrl+Z: Undo   Ctrl+Y / Ctrl+Shift+Z: Redo (all scene editors)',
             'T: Toggle top-down   C: Focus selection (world/interiors)',
             'Free orbit (camera toolbar): allow looking upward; turn off to restore the downward pitch limit.',
             'F: Snap to ground/floor   Q: Grid snap   Ctrl+Q: Angle snap (world/interiors)',
             'Ctrl+D: Duplicate   Delete: Delete (all scene editors and placed-object lists)',
             'Placed objects: Enter focuses selection; Esc clears selection; Ctrl+A selects all.',
             'Asset library: Enter or double-click starts placement.',
             'Viewport: Esc cancels placement, exits full screen, or returns to Select / clears selection.',
             'R / Shift+R: Rotate placement ghost   Alt: Bypass snap (while placing)',
             'World / Interiors: WASD / arrows move camera; Shift boosts speed; Page Up/Down changes height.',
             'GECK: Select + left drag moves, right drag rotates, S + left drag scales; hold X/Y/Z for an axis.',
             'Ctrl+click toggles scene object selection; Ctrl/Shift in placed-object lists.',
             'World Builder: F11 full screen; F2 hide/show tools; hover left/right edges for inspector/library.',
             'Game Preview: WASD / arrows move; Q/E descend/ascend; F use connected door; F2 toggle toolbar; right-click for object actions.',
             'F1: This reference. Tool keys do not affect text fields.']
    return '\n'.join(rows)


def show_reference(parent):
    messagebox.showinfo('Shared editing shortcuts', reference_text(), parent=parent)
