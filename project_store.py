"""FTT transactional project/recovery container (Python 3.10+, SQLite stdlib).

The editor's established JSON-shaped API is unchanged. Binary payloads are
content-addressed, chunked BLOBs on disk; metadata is stored by top-level field.
A verified previous snapshot lets subsequent saves skip unchanged binary data.
"""
import base64
import binascii
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import zlib

MAGIC = b'SQLite format 3\x00'
APP_ID = 0x46545450  # FTTP
VERSION = 1
COMPRESSED_VERSION = 2
CHUNK = 1024 * 1024  # divisible by 4; bound encoding/SQLite work
MARK = '$ftt_blob'
_UNSET = object()


def is_container(path):
    try:
        with Path(path).open('rb') as f:return f.read(len(MAGIC)) == MAGIC
    except FileNotFoundError:return False


def encode(value):
    return json.dumps(value, ensure_ascii=True, separators=(',', ':'), allow_nan=False)


def sections(data, kind):
    if kind == 'project':return {str(k):v for k,v in data.items()}
    if kind == 'session':
        return {**{'world:'+str(k):v for k,v in data['world'].items()},
                **{'session:'+str(k):v for k,v in data.items() if k!='world'}}
    raise ValueError('Unknown FTT container kind')


def unsections(data, kind):
    if kind == 'project':return data
    return {**{k[8:]:v for k,v in data.items() if k.startswith('session:')},
            'world':{k[6:]:v for k,v in data.items() if k.startswith('world:')}}


def binary_path(path):
    # Only schema-defined payload fields, not arbitrary project text.
    root = path[0].removeprefix('world:')
    if root == 'project_characters':
        return ((len(path)==3 and path[2]=='bundle') or
                (len(path)==4 and path[2]=='assets') or
                (len(path)==4 and path[2]=='face_paint_layers' and path[3]=='archive') or
                (len(path)==5 and path[2]=='rows' and path[4]==2))
    if root in ('variant_assets','global_textures'):return len(path)==2
    if root=='pbr_materials':return (len(path)==4 and path[2]=='maps') or (len(path)==3 and path[2]=='albedo') or (len(path)>3 and path[2]=='paint_layers' and path[-1] in ('source','legacy_normal','albedo','orm','normal','height','mask'))
    return root=='shared_bodies' and len(path)==4 and path[2] in ('assets','outfit_assets')


def _check(db, kind):
    if db.execute('PRAGMA application_id').fetchone()[0]!=APP_ID or db.execute('PRAGMA user_version').fetchone()[0] not in (VERSION, COMPRESSED_VERSION):
        raise ValueError('Unsupported FTT project container')
    if db.execute('SELECT kind FROM format').fetchall()!=[(kind,)]:raise ValueError('Wrong FTT container type')


def _schema(db, kind, compressed=False):
    db.executescript(f'''PRAGMA application_id={APP_ID}; PRAGMA user_version={COMPRESSED_VERSION if compressed else VERSION};
    CREATE TABLE format(kind TEXT NOT NULL);
    CREATE TABLE sections(name TEXT PRIMARY KEY, metadata TEXT NOT NULL);
    CREATE TABLE blobs(digest TEXT PRIMARY KEY, codec TEXT NOT NULL, chars INTEGER NOT NULL, chunks INTEGER NOT NULL);
    CREATE TABLE chunks(digest TEXT NOT NULL REFERENCES blobs(digest) ON DELETE CASCADE, seq INTEGER NOT NULL, data BLOB NOT NULL, PRIMARY KEY(digest,seq));
    CREATE TABLE refs(section TEXT NOT NULL REFERENCES sections(name) ON DELETE CASCADE, digest TEXT NOT NULL REFERENCES blobs(digest), PRIMARY KEY(section,digest));
    CREATE INDEX refs_digest ON refs(digest);''')
    db.execute('INSERT INTO format VALUES (?)',(kind,));db.commit()


def _chunks(value):
    for offset in range(0,len(value),CHUNK):yield value[offset:offset+CHUNK]


def _put_blob(db,value,known,stats):
    h=hashlib.sha256()
    for part in _chunks(value):h.update(part.encode('utf-8'))
    key=h.hexdigest();stats['hashed']+=1
    if key in known:return key
    # Verify canonical base64, including final padding. Noncanonical legacy
    # data is retained verbatim, never silently normalized or discarded.
    codec='base64'
    for part in _chunks(value):
        try:
            raw=base64.b64decode(part,validate=True)
            if base64.b64encode(raw).decode('ascii')!=part:raise ValueError('Noncanonical')
        except (ValueError,UnicodeError,binascii.Error):codec='text';break
    count=(len(value)+CHUNK-1)//CHUNK
    if codec=='base64' and db.execute('PRAGMA user_version').fetchone()[0]==COMPRESSED_VERSION:
        codec='base64-packed'
    db.execute('INSERT INTO blobs VALUES (?,?,?,?)',(key,codec,len(value),count))
    for i,part in enumerate(_chunks(value)):
        raw=base64.b64decode(part,validate=True) if codec in ('base64','base64-packed') else part.encode('utf-8')
        if codec=='base64-packed':
            packed=zlib.compress(raw, 3)
            raw=b'Z'+packed if len(packed)+1<len(raw) else b'R'+raw
        db.execute('INSERT INTO chunks VALUES (?,?,?)',(key,i,raw));stats['binary_bytes_written']+=len(raw)
    known.add(key);return key


def _old_item(value,key):
    if isinstance(value,dict):return value.get(key,_UNSET)
    if isinstance(value,(list,tuple)) and isinstance(key,int) and key<len(value):return value[key]
    return _UNSET


def _pack(db,value,previous,old,path,known,refs,stats,memo):
    if isinstance(value,str) and binary_path(path):
        if isinstance(previous,str) and value==previous and isinstance(old,dict) and set(old)=={MARK} and old[MARK] in known:
            key=old[MARK];stats['reused']+=1
        elif id(value) in memo:
            key=memo[id(value)];stats['reused']+=1
        else:key=_put_blob(db,value,known,stats)
        # All source values remain alive in the detached input throughout the
        # transaction. Alias identity is safe; never trust an arbitrary external
        # digest or cache across transactions.
        memo[id(value)]=key
        refs.add(key);return {MARK:key}
    if isinstance(value,dict):return {k:_pack(db,v,_old_item(previous,k),_old_item(old,str(k)),path+(k,),known,refs,stats,memo) for k,v in value.items()}
    if isinstance(value,(list,tuple)):
        # Most terrain arrays are numeric. Avoid per-vertex recursion.
        if not value or all(type(x) in (int,float,bool,type(None)) for x in value):return value
        return [_pack(db,v,_old_item(previous,i),_old_item(old,i),path+(i,),known,refs,stats,memo) for i,v in enumerate(value)]
    return value


def _get_blob(db,key,cache):
    if key in cache:return cache[key]
    row=db.execute('SELECT codec,chars,chunks FROM blobs WHERE digest=?',(key,)).fetchone()
    if row is None:raise ValueError('Missing FTT asset '+key)
    codec,chars,count=row
    if codec not in ('base64','base64-packed','text'):raise ValueError('Unsupported FTT asset codec')
    parts=[];h=hashlib.sha256();n=0
    for i,(seq,raw) in enumerate(db.execute('SELECT seq,data FROM chunks WHERE digest=? ORDER BY seq',(key,))):
        if seq!=i:raise ValueError('Missing FTT asset chunk')
        if codec=='base64-packed':
            if raw[:1]==b'R':raw=raw[1:]
            elif raw[:1]==b'Z':
                try:
                    decoder=zlib.decompressobj();raw=decoder.decompress(raw[1:],CHUNK*3//4+1)
                    if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:raise ValueError('Invalid compressed FTT chunk')
                except zlib.error as exc:raise ValueError('Invalid compressed FTT chunk') from exc
            else:raise ValueError('Invalid FTT chunk encoding')
            if len(raw)>CHUNK*3//4:raise ValueError('Compressed FTT chunk exceeds limit')
        part=base64.b64encode(raw).decode('ascii') if codec in ('base64','base64-packed') else raw.decode('utf-8')
        parts.append(part);h.update(part.encode('utf-8'));n+=1
    if n!=count or sum(map(len,parts))!=chars or h.hexdigest()!=key:raise ValueError('FTT asset checksum mismatch')
    value=''.join(parts);cache[key]=value;return value


def _unpack(db,v,path,cache):
    if binary_path(path) and isinstance(v,dict) and set(v)=={MARK}:return _get_blob(db,v[MARK],cache)
    if isinstance(v,dict):return {k:_unpack(db,item,path+(k,),cache) for k,item in v.items()}
    if isinstance(v,list):
        if not v or all(type(x) in (int,float,bool,type(None)) for x in v):return v
        return [_unpack(db,item,path+(i,),cache) for i,item in enumerate(v)]
    return v


def read(path,kind='project'):
    db=None
    try:
        path=Path(path).resolve()
        # A hot rollback journal after a crash needs a writable open to
        # restore the last committed transaction. Normal reads stay read-only.
        mode='rw' if Path(str(path)+'-journal').exists() else 'ro'
        db=sqlite3.connect(path.as_uri()+'?mode='+mode,uri=True)
        db.execute('BEGIN');_check(db,kind);cache={}
        values={name:_unpack(db,json.loads(text),(name,),cache) for name,text in db.execute('SELECT name,metadata FROM sections')}
        return unsections(values,kind)
    except sqlite3.Error as exc:raise OSError('Cannot read FTT container: '+str(exc)) from exc
    finally:
        if db is not None:db.close()


def _project_previous(db, content):
    """Rebuild the exact saved layout from the canonical location baseline.

    The active exterior in memory may differ from the one stored on disk.
    Read the persisted slot under the same transaction as the update.
    """
    row=db.execute("SELECT metadata FROM sections WHERE name='world_slot'").fetchone()
    if row is None:return content['shared']
    slot=json.loads(row[0]);locations=content['locations']
    if type(slot) is not int or str(slot) not in locations:return content['shared']
    return {**locations[str(slot)],**content['shared'],'world_slot':slot,
            'other_worlds':{k:v for k,v in locations.items() if k!=str(slot)}}


_BINARY_ROOTS={'project_characters','variant_assets','global_textures','pbr_materials','shared_bodies'}


def write(path,data,kind='project',previous=None,*,expected=_UNSET,compressed=False,previous_content=None):
    """Write changed metadata and new assets in one transaction.

    previous must be the exact successfully saved baseline for this file; do
    not supply a recovery snapshot as the named project's baseline on conflict.
    expected is the caller's file stamp, checked again under the write lock.
    previous_content is a detached canonical named-project baseline; only use
    it with the exact saved file stamp, never a recovery or another project.
    """
    from session import stamp
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    existing=path.exists();temp=None;db=None
    stats={'hashed':0,'reused':0,'binary_bytes_written':0,'sections_written':0,'metadata_reads':0,'sections_encoded':0}
    try:
        if existing and not is_container(path):raise ValueError('Refusing to replace a non-FTT file: '+str(path))
        if expected is not _UNSET and stamp(path)!=expected:raise OSError('Project changed on disk')
        if not existing:
            fd,name=tempfile.mkstemp(prefix='.ftt-',suffix='.tmp',dir=path.parent);os.close(fd);temp=Path(name)
        db=sqlite3.connect(temp or path,timeout=5)
        db.execute('PRAGMA foreign_keys=ON');db.execute('PRAGMA journal_mode=DELETE');db.execute('PRAGMA synchronous=FULL')
        if not existing:_schema(db,kind,compressed)
        db.execute('BEGIN IMMEDIATE');_check(db,kind)
        if expected is not _UNSET and stamp(path)!=expected:raise OSError('Project changed on disk')
        if previous_content is not None:
            if kind!='project' or previous is not None or expected is _UNSET:raise ValueError('Canonical baseline requires a stamped named project')
            if existing:previous=_project_previous(db,previous_content)
        old={r[0] for r in db.execute('SELECT name FROM sections')};known=None
        incoming=sections(data,kind);prior=sections(previous,kind) if previous is not None else {};memo={}
        for name in old-incoming.keys():db.execute('DELETE FROM sections WHERE name=?',(name,))
        for name,value in incoming.items():
            prev=prior.get(name,_UNSET)
            if name in old and prev is not _UNSET and value==prev:continue
            old_text=None
            if name in old:
                old_text=db.execute('SELECT metadata FROM sections WHERE name=?',(name,)).fetchone()[0];stats['metadata_reads']+=1
            refs=set()
            if name.removeprefix('world:') in _BINARY_ROOTS:
                if known is None:known={r[0] for r in db.execute('SELECT digest FROM blobs')}
                packed=_pack(db,value,prev,json.loads(old_text) if old_text is not None else _UNSET,(name,),known,refs,stats,memo)
            else:
                # No binary payload paths can occur in these sections. The C
                # JSON encoder handles numeric terrain directly; no recursive
                # metadata copy or old JSON decode is needed.
                packed=value
            text=encode(packed);stats['sections_encoded']+=1
            if old_text==text:continue
            db.execute('INSERT INTO sections VALUES (?,?) ON CONFLICT(name) DO UPDATE SET metadata=excluded.metadata',(name,text));stats['sections_written']+=1
            db.execute('DELETE FROM refs WHERE section=?',(name,));db.executemany('INSERT INTO refs VALUES (?,?)',((name,key) for key in refs))
        # Free orphaned pages for reuse; no full-file VACUUM on an edit/save.
        db.execute('DELETE FROM blobs WHERE NOT EXISTS (SELECT 1 FROM refs WHERE refs.digest=blobs.digest)')
        db.commit();db.close();db=None
        if temp is not None:
            # Hard link is atomic and cannot overwrite an existing destination.
            # NTFS and normal Linux file systems support it. On other file
            # systems fail safely rather than replacing an unrelated file.
            if os.name=='nt':os.rename(temp,path) # refuses an existing destination on Windows
            else:os.link(temp,path)
        return stats
    except sqlite3.Error as exc:raise OSError('Cannot save FTT container: '+str(exc)) from exc
    finally:
        if db is not None:db.close()  # rolls back an incomplete transaction
        if temp is not None:temp.unlink(missing_ok=True)


def migrate(path,world,*,expected=_UNSET):
    """Create a new sibling file without changing the legacy source."""
    from session import stamp
    source=Path(path)
    if expected is not _UNSET and stamp(source)!=expected:raise OSError('Legacy project changed on disk')
    name=source.name[:-10] if source.name.lower().endswith('.nvfw.json') else source.stem
    target=source.with_name(name+'.ftt');i=2
    while target.exists():target=source.with_name(f'{name}-{i}.ftt');i+=1
    write(target,world,expected=None)
    if expected is not _UNSET and stamp(source)!=expected:
        # Keep the converted copy available for inspection, but do not switch.
        raise OSError('Legacy project changed during conversion; converted copy retained: '+str(target))
    return target


def compact(path,kind='project',*,expected=_UNSET):
    """Explicit maintenance only; never called by editing or autosave."""
    from session import stamp
    path=Path(path);db=None
    try:
        if expected is not _UNSET and stamp(path)!=expected:raise OSError('Project changed on disk')
        before=path.stat().st_size
        db=sqlite3.connect(path.resolve().as_uri()+'?mode=rw',uri=True,timeout=5)
        _check(db,kind)
        if expected is not _UNSET and stamp(path)!=expected:raise OSError('Project changed on disk')
        db.execute('PRAGMA synchronous=FULL')
        db.execute('VACUUM');db.close();db=None
        return before,path.stat().st_size
    except sqlite3.Error as exc:raise OSError('Cannot compact FTT container: '+str(exc)) from exc
    finally:
        if db is not None:db.close()


def compressed_copy(source,target,*,expected=_UNSET,control=None):
    """Read, verify and create a new compressed container; never change source."""
    from session import stamp
    source,target=Path(source),Path(target)
    if target.exists() or source.resolve()==target.resolve():raise ValueError('Choose a new project filename.')
    before=stamp(source)
    if expected is not _UNSET and before!=expected:raise OSError('Project changed on disk')
    if control:control.stage('Reading saved project…')
    data=read(source)
    if stamp(source)!=before:raise OSError('Project changed while reading')
    # Stage privately; verify content before exposing the new filename.
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.ftt-copy-',dir=target.parent) as folder:
        staged=Path(folder)/'compressed.ftt'
        if control:control.stage('Compressing project assets without changing them…')
        write(staged,data,expected=None,compressed=True)
        if control:control.stage('Verifying every saved asset…')
        if read(staged)!=data:raise ValueError('Compressed project verification failed')
        if stamp(source)!=before:raise OSError('Project changed during compression')
        if control:control.stage('Saving verified compressed copy…',commit=True)
        if os.name=='nt':os.rename(staged,target)
        else:os.link(staged,target)
    return before[1],target.stat().st_size
