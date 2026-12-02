"""Application-owned plugin index. Worker never accesses Tk widgets."""
from concurrent.futures import Future
from pathlib import Path
import json
import threading
from records import Index, game_paths


def default_paths(root, preferences_path):
    root = Path(root).resolve()
    try:
        saved = json.loads(Path(preferences_path).with_name('record_session.json').read_text(encoding='utf8'))
        paths = [Path(p).resolve() for p in saved.get('paths', [])]
        # Do not accidentally index the previous installation after changing Data folders.
        if paths and paths[0].parent == root and paths[0].name.lower() == 'falloutnv.esm':
            return paths
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return game_paths(root)


class RecordIndexService:
    def __init__(self):
        self.key = None
        self.future = None

    def request(self, paths, force=False):
        paths = tuple(Path(p).resolve() for p in paths)
        try:
            if not paths:
                raise ValueError('No game plugins found in Data folder.')
            key = tuple((p, p.stat().st_mtime_ns, p.stat().st_size) for p in paths)
        except (OSError, ValueError) as exc:
            future = Future(); future.set_exception(exc); return future
        if self.key == key and self.future is not None:
            if not self.future.done() or (not force and self.future.exception() is None):
                return self.future
        future = Future()
        self.key, self.future = key, future
        def work():
            try:
                result = Index(paths)
                # Detect an earlier source changing while later plugins are read.
                if any((p.stat().st_mtime_ns, p.stat().st_size) != (mtime, size) for p, mtime, size in key):
                    raise ValueError('Plugin files changed during indexing. Reload sources.')
                future.set_result(result)
            except Exception as exc:
                future.set_exception(exc)
        threading.Thread(target=work, name='RecordIndex', daemon=True).start()
        return future
