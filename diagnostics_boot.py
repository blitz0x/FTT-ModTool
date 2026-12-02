"""Initialize diagnostics before importing the application or graphics modules."""
from instance_guard import run_once


def create_app():
    from time import monotonic
    from diagnostics import log
    started = monotonic()
    log.info("Importing editor modules")
    from app import App
    log.info("Editor imports completed in %.3fs", monotonic()-started)
    return App()


if __name__ == '__main__':
    run_once(create_app)
