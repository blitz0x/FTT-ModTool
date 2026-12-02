"""Shared selection-driven asset previews; one non-modal popup per workspace."""
from window_policy import EditorWindow
import tkinter as tk
from tkinter import ttk
from mesh_view import Preview
from viewport import Camera


class PreviewLink:
    def __init__(self, owner, app):
        self.owner, self.app = owner, app
        self.asset = None
        self.popup = self.popup_view = None

    def show(self, view, asset):
        """Update only when the selected record, mesh result or renderer changes."""
        app = self.app
        renderer = app.view.renderer
        mesh = None
        message = 'Select an asset to preview'
        if asset is not None:
            mesh = app.mesh_for(asset.id, True)
            if asset.id in app.mesh_cache:
                message = app.mesh_cache[asset.id][1] or 'Model unavailable'
            else:
                message = 'Loading model…'
        if asset is not None and asset.typ=='LIGH':
            from lighting import description
            message=description(app.game_master,asset.id) or 'Light preset · no supported model'
        key = (id(app.game_master), asset.id if asset else None, id(mesh), message,
               id(renderer), bool(app.use_textures.get()))
        if getattr(view, '_selection_key', None) == key:
            return
        view._selection_key = key
        view.renderer = renderer
        view.set(mesh, message)

    def select(self, asset, inline):
        self.asset = asset
        self.show(inline, asset)
        self.refresh_popup()

    def refresh_popup(self):
        if self.popup is None or not self.popup.winfo_exists():
            return
        title = (self.asset.name or self.asset.edid) if self.asset else 'No asset selected'
        self.popup.title(title + ' — Live 3D preview')
        self.popup_label.configure(text=(f'{title}  ·  {self.asset.edid}' if self.asset else 'Select an asset in the library'))
        self.show(self.popup_view, self.asset)

    def open(self, asset):
        self.asset = asset
        if self.popup is None or not self.popup.winfo_exists():
            d = self.popup = EditorWindow(self.owner)
            d.geometry('720x620'); d.minsize(300, 240)
            d.resizable(True, True); d.configure(bg='#171c23')
            header = ttk.Frame(d, padding=(8, 6)); header.pack(fill='x')
            self.popup_label = ttk.Label(header, text='', style='Section.TLabel', wraplength=440)
            ttk.Button(header, text='Reset view', command=lambda:self.reset(self.popup_view)).pack(side='right')
            self.popup_label.pack(side='left', fill='x', expand=True)
            c = tk.Canvas(d, bg='#10151b', highlightthickness=0)
            c.pack(fill='both', expand=True)
            self.popup_view = Preview(c, self.app.view.renderer)
            d.mesh_preview = self.popup_view
            ttk.Label(d, text='Live selection · Drag to rotate · Wheel to zoom', style='Hint.TLabel', padding=6).pack(fill='x')
            d.protocol('WM_DELETE_WINDOW', self.close)
            d.bind('<Escape>', lambda e:(self.close(), 'break')[1])
            # Do not take a grab: the library must remain interactive.
        self.refresh_popup()
        self.popup.deiconify(); self.popup.lift()
        return self.popup

    @staticmethod
    def reset(view):
        mesh = view.mesh
        # Force Preview.set to recalculate the camera, even for the same mesh.
        view.mesh = None
        view.camera = Camera(exaggeration=1)
        view.set(mesh, view.message)

    def close(self):
        d = self.popup
        self.popup = self.popup_view = None
        if d is not None and d.winfo_exists():
            d.destroy()
