"""Shared navigation sidebar: everyday actions first, technical controls on tabs."""
from tkinter import ttk
from design_ui import ScrollPanel

class NavigationControls(ttk.Notebook):
    def __init__(self, parent):
        super().__init__(parent, style='World.TNotebook', width=280)
        self.panels = {}
        for title in ('Build', 'Settings', 'Advanced'):
            panel = ScrollPanel(self, width=280, padding=6)
            self.add(panel, text=title)
            self.panels[title] = panel
        self.build = self.panels['Build'].content
        self.settings = self.panels['Settings'].content
        self.advanced = self.panels['Advanced'].content

    def finish(self):
        for panel in self.panels.values():
            panel.bind_children()
            panel.request_layout()


def heading(parent, text):
    ttk.Label(parent, text=text, style='Section.TLabel').pack(anchor='w', pady=(8, 3))


def hint(parent, text):
    ttk.Label(parent, text=text, style='Hint.TLabel', wraplength=242, justify='left').pack(fill='x', pady=(3, 6))


def action(parent, app, text, command, primary=False):
    button = app.button(parent, text, command)
    if primary:
        button.configure(style='Accent.TButton')
    button.pack(fill='x', pady=2)
    return button


def wrapped_label(parent, **kwargs):
    """Keep explanatory text within its allocated width when resizing."""
    label = ttk.Label(parent, justify='left', **kwargs)
    def fit(event):
        width = max(80, event.width - 8)
        if int(label.cget('wraplength')) != width:
            label.configure(wraplength=width)
    label.bind('<Configure>', fit, add='+')
    label.pack(fill='x')
    return label
