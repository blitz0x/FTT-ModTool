"""Share selected authored content as a normal, dependency-closed FTT project.

No new interchange format, original plugins, or whole source-project copies.
"""
from pathlib import Path
from core import World
from ftt.projects.project_start import blank_world
from ftt.projects.project_transfer import transfer_review, items
from project_store import write, is_container
from session import stamp


def prepare(source, selection, master, name='Reusable content', *, connected=False, residents=False):
    return transfer_review(source,blank_world(name),selection,master,connected,residents)


def write_new(path, candidate):
    path=Path(path)
    if path.suffix.lower()!='.ftt':raise ValueError('Use the .ftt project extension.')
    if stamp(path) is not None:raise ValueError('Choose a new filename. Existing projects will not be overwritten.')
    candidate.validate()
    return write(path,candidate.__dict__,expected=None,compressed=True)


def read(path):
    path=Path(path);before=stamp(path)
    if path.suffix.lower()!='.ftt' or not is_container(path):raise ValueError('Choose a portable FTT project (.ftt).')
    source=World.load(path);source.validate()
    if stamp(path)!=before:raise ValueError('Content file changed while reading.')
    return source,before


def import_review(source,destination,master):
    return transfer_review(source,destination,[key for key,_,_ in items(source)],master)
