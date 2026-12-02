"""Small, optional launcher-to-editor startup status channel (no Tk dependency)."""
import json
import os
from pathlib import Path

ENV = 'NVF_STARTUP_PROGRESS'


class StartupBridge:
    def __init__(self, path=None):
        self.path = Path(path) if path else None

    @classmethod
    def from_environment(cls):
        return cls(os.environ.get(ENV))

    def report(self, tasks):
        if self.path is None:
            return
        temporary = self.path.with_suffix('.tmp')
        try:
            temporary.write_text(json.dumps({k: v[:2] for k, v in tasks.items()}), encoding='utf-8')
            os.replace(temporary, self.path)
        except OSError:
            # Telemetry must never prevent application startup.
            pass

    def read(self):
        if self.path is None:
            return {}
        try:
            return json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    @property
    def ready_path(self):
        return self.path.with_suffix('.ready')

    def finish(self):
        if self.path is not None:
            try:
                self.ready_path.touch()
            except OSError:
                pass
            self.path = None

    def ready(self):
        return self.path is not None and self.ready_path.exists()
