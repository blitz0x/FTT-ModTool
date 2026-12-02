"""Responsive startup list owned by the supervisor, not the editor process."""
import tkinter as tk
from startup_status import StartupStatus
from startup_bridge import StartupBridge
from design_ui import configure_theme


class LauncherSplash:
    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        try:
            configure_theme(self.root)
            self.status = StartupStatus(self.root)
            self.status.set('settings', 'Loading', 'Starting the editor and importing application modules…')
            self.root.update()
        except BaseException:
            self.close()
            raise

    def follow(self, process, path):
        bridge = StartupBridge(path)

        def poll():
            # Close only after the real editor has painted, or if startup failed.
            if bridge.ready() or process.poll() is not None:
                self.close()
                return
            for key, value in bridge.read().items():
                if key in self.status.tasks and self.status.tasks[key][:2] != value:
                    self.status.set(key, *value)
            self.status.refresh()
            self.root.after(100, poll)

        self.root.after(0, poll)
        self.root.mainloop()

    def close(self):
        if self.root is not None:
            root, self.root = self.root, None
            root.destroy()
