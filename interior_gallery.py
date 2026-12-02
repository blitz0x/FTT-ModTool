"""Reuse the virtualized gallery with an independent interior placement context."""
import tkinter as tk
from gallery import Gallery
from interior_assets import INTERIOR_CATEGORIES

class InteriorGalleryHost:
    gallery_categories=INTERIOR_CATEGORIES
    gallery_title='Interior asset gallery'
    gallery_place_label='Place in interior'
    gallery_pref_prefix='interior_gallery'
    allow_scatter=False
    def __init__(self,editor):self.editor=editor
    @property
    def game_master(self):return self.editor.app.game_master
    @property
    def preferences_path(self):return self.editor.app.preferences_path
    @property
    def query(self):return self.editor.query
    @property
    def kind(self):return self.editor.category
    @property
    def show_helpers(self):return self.editor.show_helpers
    @property
    def favorites(self):return self.editor.favorites
    @property
    def asset_matches(self):return self.editor.results
    @property
    def gallery(self):return self.editor.gallery
    @gallery.setter
    def gallery(self,value):self.editor.gallery=value
    @property
    def view(self):return self.editor.app.view
    @property
    def use_textures(self):return self.editor.app.use_textures
    @property
    def mesh_cache(self):return self.editor.app.mesh_cache
    def mesh_for(self,*args):return self.editor.app.mesh_for(*args)
    def refresh_assets(self):self.editor.search_reset()
    def toggle_favorite(self):self.editor.toggle_favorite()
    @property
    def preview_link(self):return self.editor.preview_link
    def current_asset(self):return self.editor.asset
    def large_preview(self):return self.editor.large_preview()

class InteriorGallery(Gallery):
    def __init__(self,editor):
        self.editor=editor
        super().__init__(InteriorGalleryHost(editor),parent=editor)
        # Gallery and interior remain independently usable.
    def sync_selection(self,a):
        return self.editor.select_by_id(a.id)
    def place(self):
        a=self.selected()
        if a and self.sync_selection(a):
            self.editor.place_selected();self.destroy();self.editor.lift();self.editor.canvas.focus_set()
        return 'break'
    def destroy(self):
        if self.closed:return
        super().destroy()
