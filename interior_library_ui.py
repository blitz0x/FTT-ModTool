"""Interior catalog adapter for the shared World Builder asset-library layout."""
from world_library_ui import build_library


def build_interior_library(self,library,app,categories):
    build_library(self,library,app,categories,app.renderer if app.use_gl.get() else None,interior=True)
    self.bind('<Control-f>',lambda e:(self.search_entry.focus_set(),self.search_entry.select_range(0,'end'),'break')[-1])
