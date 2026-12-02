"""Local, non-blocking presentation of the bundled community license."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from window_policy import EditorWindow

NOTICE = 'By using this software, you agree to the'
LINK = 'FTT ModTool Community License.'
DOCUMENTS = ('LICENSE.txt', 'COPYRIGHT.txt', 'THIRD_PARTY_NOTICES.txt')


def read_document(name):
    if name not in DOCUMENTS:
        raise ValueError('Unknown license document')
    return Path(__file__).resolve().with_name(name).read_text(encoding='utf-8')


def show_license(app):
    current = getattr(app, 'community_license_window', None)
    if current is not None and current.winfo_exists():
        current.deiconify(); current.lift(); current.focus_set()
        return current
    win = EditorWindow(app)
    app.community_license_window = win
    win.title('FTT ModTool — License & attribution')
    win.geometry('800x620'); win.minsize(480, 350)
    outer = ttk.Frame(win, padding=12); outer.pack(fill='both', expand=True)
    ttk.Label(outer, text='FTT ModTool Community License', style='Title.TLabel').pack(anchor='w', pady=(0, 5))
    ttk.Label(outer, text='Free to use and modify under the bundled terms. No activation or online checks.', wraplength=440).pack(anchor='w', pady=(0, 8))
    ttk.Button(outer, text='Close', command=win.destroy).pack(side='bottom', anchor='e', pady=(8, 0))
    tabs = ttk.Notebook(outer); tabs.pack(fill='both', expand=True)
    win.license_texts = {}
    for name, label in zip(DOCUMENTS, ('License terms', 'Attribution', 'Third-party notices')):
        frame = ttk.Frame(tabs); tabs.add(frame, text=label)
        text = tk.Text(frame, wrap='word', padx=12, pady=10, width=60, height=15, font=('Segoe UI', 10))
        scroll = ttk.Scrollbar(frame, command=text.yview); text.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y'); text.pack(fill='both', expand=True)
        try:
            content = read_document(name)
        except OSError:
            content = f'{name} is missing or unreadable. Obtain a complete distribution before relying on its terms.'
        text.insert('1.0', content); text.configure(state='disabled')
        win.license_texts[name] = text
    win.bind('<Escape>', lambda event: win.destroy())
    return win


def add_notice(app, parent):
    # Separate from the dynamic status text so a long asset path cannot hide it.
    frame = ttk.Frame(parent)
    frame.pack(side="left", padx=(0, 12))
    inner = ttk.Frame(frame); inner.pack(anchor='center')
    ttk.Label(inner, text=NOTICE).pack(side='left')
    style = ttk.Style(app)
    style.configure('LicenseLink.TButton', padding=(3, 0), foreground='#79b7d6', font=('Segoe UI', 10, 'underline'))
    link = ttk.Button(inner, text=LINK, style='LicenseLink.TButton', command=lambda: show_license(app), cursor='hand2')
    link.pack(side='left', padx=(3, 0))
    return frame, link
