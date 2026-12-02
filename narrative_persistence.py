"""Background autosave of a detached project snapshot. No Tk or live world access."""
from pathlib import Path
from io import StringIO
import json
from core import World
from multiworld import project_content
from session import atomic_text, encode_session, stamp, write_project, write_recovery


def background_encode(value):
    # Iterencode still escapes a single large embedded string in one C call.
    # Bound those calls too, including unusually large individual DDS payloads.
    out=StringIO()
    encoder=json.JSONEncoder(ensure_ascii=True,separators=(',',':'),allow_nan=False)
    def emit(v):
        if isinstance(v,str) and len(v)>262144:
            out.write('"')
            for i in range(0,len(v),262144):out.write(encoder.encode(v[i:i+262144])[1:-1])
            out.write('"')
        elif isinstance(v,dict):
            out.write('{')
            for i,(k,item) in enumerate(v.items()):
                if i:out.write(',')
                if not isinstance(k,str):
                    if k is None:k='null'
                    elif k is True:k='true'
                    elif k is False:k='false'
                    elif isinstance(k,(int,float)):k=encoder.encode(k)
                    else:raise TypeError('Invalid JSON key')
                emit(k);out.write(':');emit(item)
            out.write('}')
        elif isinstance(v,(list,tuple)):
            # Small numeric terrain rows can use the fast C encoder safely.
            if len(v)<=1024 and all(type(x) in (int,float,bool,type(None)) for x in v):out.write(encoder.encode(v));return
            out.write('[')
            for i,item in enumerate(v):
                if i:out.write(',')
                emit(item)
            out.write(']')
        else:out.write(encoder.encode(v))
    emit(value)
    return out.getvalue()


def write_snapshot(snapshot, recovery, saved_content, previous_recovery=None, recovery_stamp=...):
    """Return exact persisted baseline; retain recovery on project conflicts."""
    project=Path(snapshot['project']) if snapshot['project'] else None
    written=False;note=''
    if project and project_content(snapshot['world'])!=saved_content:
        try:
            World(**snapshot['world']).validate()
            if stamp(project)!=snapshot['project_stamp']:note=' • project changed on disk'
            else:
                # The shared fields are the only fields containing binary assets.
                prior=saved_content['shared'] if saved_content is not None else None
                write_project(project,snapshot['world'],prior,expected=snapshot['project_stamp'])
                snapshot['project_stamp']=stamp(project);written=True
        except (ValueError,OSError) as exc:note=' • recovery only: '+str(exc)
    try:
        write_recovery(recovery,snapshot,previous_recovery,expected=recovery_stamp)
    except (OSError,ValueError,TypeError) as exc:
        return snapshot,None,written,note,str(exc)
    return snapshot,stamp(recovery),written,note,None


def write_explicit(snapshot, path, expected, previous_content, recovery, previous_recovery, recovery_stamp, *, legacy=False, unchanged=False, control=None):
    """Manual Save transaction on a detached snapshot, never accessing Tk.

    The named project is authoritative. If recovery fails after its commit,
    return the new project baseline separately and report the recovery failure.
    """
    from project_store import migrate
    path=Path(path)
    if not unchanged:
        if control:control.stage('Validating project…')
        World(**snapshot['world']).validate()
        if control:control.stage('Saving project…',commit=True)
        if legacy:path=migrate(path,snapshot['world'],expected=expected)
        else:write_project(path,snapshot['world'],previous_content,expected=expected)
        expected=stamp(path)
    elif stamp(path)!=expected:
        raise OSError('Project changed on disk')
    snapshot['project']=str(path);snapshot['project_stamp']=expected
    try:
        if snapshot!=previous_recovery:
            if control:control.stage('Saving recovery session…',commit=True)
            write_recovery(recovery,snapshot,previous_recovery,expected=recovery_stamp)
            recovery_stamp=stamp(recovery)
        return snapshot,recovery_stamp,None
    except (OSError,ValueError,TypeError) as exc:
        return snapshot,None,str(exc)
