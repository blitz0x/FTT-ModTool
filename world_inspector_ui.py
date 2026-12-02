"""Shared scrollable inspector tabs for World Builder location editors."""
from tkinter import ttk
from design_ui import ScrollPanel

class InspectorTabs(ttk.Frame):
    def __init__(self,parent):
        super().__init__(parent)
        self.tabs=ttk.Notebook(self);self.tabs.pack(fill='both',expand=True)
        self.objects=ScrollPanel(self.tabs,width=214,padding=6)
        self.location=ScrollPanel(self.tabs,width=214,padding=6)
        self.tabs.add(self.objects,text='Objects');self.tabs.add(self.location,text='Location')
        self.content=self.objects.content
        self.location_content=self.location.content
    def bind_children(self):
        self.objects.bind_children();self.location.bind_children()
