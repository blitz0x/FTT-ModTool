"""Non-destructive, verified named copies of saved projects and recovery sessions."""
from pathlib import Path
import tempfile
import os
from session import stamp, read_session
from project_store import read, write, is_container
from core import World


def checkpoint(source, target, *, expected, recovery=False, control=None):
    source, target = Path(source).resolve(), Path(target).resolve()
    if target.suffix.lower() != '.ftt':
        raise ValueError('Choose a new .ftt project filename.')
    if source == target or target.exists():
        raise FileExistsError('Choose a new filename; existing projects are never overwritten.')
    if expected is None or stamp(source) != expected:
        raise OSError('Source changed or is missing. Save or reopen it and try again.')
    def stage(label, commit=False):
        if control is not None: control.stage(label, commit=commit)
    stage('Reading and validating saved data')
    if recovery:
        data = read_session(source)[0]['world']
    elif is_container(source):
        data = read(source)
    else:
        data = World.load(source).__dict__
    World(**data).validate()
    if stamp(source) != expected:
        raise OSError('Source changed during verification; no copy created.')
    target.parent.mkdir(parents=True, exist_ok=True)
    # Stage on the same volume and publish only after complete readback.
    with tempfile.TemporaryDirectory(prefix='.ftt-checkpoint-', dir=target.parent) as directory:
        staged = Path(directory) / 'checkpoint.ftt'
        stage('Writing independent project copy')
        write(staged, data, expected=None)
        stage('Verifying all saved content and embedded assets')
        restored = read(staged)
        if restored != data:
            raise ValueError('Checkpoint verification failed: saved content differs.')
        World(**restored).validate()
        if stamp(source) != expected:
            raise OSError('Source changed during copying; no copy created.')
        stage('Finalizing verified copy', commit=True)
        if os.name == 'nt': os.rename(staged, target)
        else: os.link(staged, target)
    return target
