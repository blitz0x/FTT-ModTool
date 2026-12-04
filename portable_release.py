"""Portable mod archive integrity and transactional distribution sidecars.
Keep the ZIP's virtual Data root compatible with existing mod managers.
Hashes establish integrity, not authenticity or asset redistribution rights.
"""
import hashlib
import json
import re
import stat
import tempfile
import zipfile
from pathlib import Path

from mo2_resources import asset_name, digest, apply_operations


def plugin_name_ok(name):
    from dlc import OFFICIAL
    if (not isinstance(name, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,47}\.(?:esp|esm)', name)
            or name.casefold() in {n.casefold() for n in OFFICIAL}
            or re.fullmatch(r'(con|prn|aux|nul|com[1-9]|lpt[1-9])', Path(name).stem, re.I)):
        raise ValueError('Unsafe or reserved plugin name: '+str(name))


def file_row(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def validate_tree(names):
    """A portable extraction cannot contain both a file and its directory prefix."""
    folded={name.casefold() for name in names}
    for name in folded:
        parts=name.split('/')
        if any('/'.join(parts[:i]) in folded for i in range(1,len(parts))):
            raise ValueError('Archive file/directory collision: '+name)


def manifest(plugin, assets):
    from nvforever_playtest import required_masters
    from diagnostics import VERSION
    plugin_name_ok(plugin.name)
    files = {plugin.name: {'bytes': plugin.stat().st_size, 'sha256': digest(plugin)}}
    for name, raw in sorted(assets.items()):
        asset_name(name)
        files[name] = file_row(raw)
    validate_tree(files)
    return {'schema': 1, 'editor_version': VERSION, 'plugin': plugin.name,
            'required_masters': required_masters(plugin), 'files': files}


def stream_row(stream):
    h = hashlib.sha256(); size = 0
    for chunk in iter(lambda: stream.read(1024*1024), b''):
        h.update(chunk); size += len(chunk)
    return {'bytes': size, 'sha256': h.hexdigest()}


def verify_archive(path, expected):
    """Check exact member inventory, portable paths, CRC and streamed content hashes."""
    if not isinstance(expected, dict) or expected.get('schema') != 1:
        raise ValueError('Unsupported package manifest')
    plugin = expected['plugin']; plugin_name_ok(plugin)
    files = expected['files']
    if not isinstance(files, dict) or plugin not in files:
        raise ValueError('Package manifest has no plugin')
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len({n.casefold() for n in names}) != len(names) or set(names) != set(files):
            raise ValueError('Archive member inventory mismatch or duplicate names')
        validate_tree(names)
        for info in archive.infolist():
            name = info.filename
            if name != plugin: asset_name(name)
            if info.is_dir() or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG):
                raise ValueError('Archive contains a non-regular file: '+name)
            row = files[name]
            if info.file_size != row['bytes']:
                raise ValueError('Archive size mismatch: '+name)
            with archive.open(info) as stream:
                if stream_row(stream) != row:
                    raise ValueError('Archive hash mismatch: '+name)
    if 'archive_sha256' in expected and digest(Path(path)) != expected['archive_sha256']:
        raise ValueError('Archive SHA-256 mismatch')
    return len(files)


def readme(report):
    m = report['package_manifest']
    startup=report.get('new_game_startup')
    extra=['This mod replaces New Game. NVForever currently selects the startup quest through profile settings.', 'If installing outside FTT ModTool, back up NVForever.ini and merge these keys into its existing [General] section:', '[General]', 'sCharGenQuest='+startup, 'sIntroMovie=', 'Restore the previous values when disabling or removing this mod. Do not combine multiple custom starts.', ''] if startup else []
    dependencies=report.get('texture_pack_dependencies',[])
    if dependencies:extra+=['Texture pack requirements (lowest to highest priority):', *dependencies, 'Install the original packs separately in this order, then place this project at higher resource priority than every listed pack. Only project edits are included in the ZIP.', '']
    if report.get('voice_assets'):
        from ftt.narrative.voice_rights import RIGHTS, SHARING, PROJECT_SHARING
        extra += ['Custom dialogue audio — rights and disclosure', RIGHTS, SHARING, PROJECT_SHARING, '']
    return '\n'.join([
        'FTT ModTool — Mod distribution notes', '',
        'Plugin: '+m['plugin'], 'Created with FTT ModTool '+m['editor_version'],
        'Required masters: '+(', '.join(m['required_masters']) or '(none)'),
        'Archive SHA-256: '+m['archive_sha256'], '',
        'Install the ZIP using the NVForever launcher or a compatible mod manager.',
        'Enable the plugin and its required masters. Keep the included resource paths intact.',
        'The editor, Python and GECK are not needed to install this ZIP.',
        'Use a disposable save/profile first. To remove, disable and uninstall the mod using the same manager.',
        'Removing a mod from an existing save can cause persistent changes; keep a pre-install save.', '',
        *extra,
        'Structural and integrity checks passed; in-game compatibility is not certified.',
        'The author must review asset redistribution rights and document the tested NVForever build before sharing.',
        'See the companion report JSON for warnings, dependencies and member hashes.', '',
    ])


def verify_report(path, report_path=None):
    path = Path(path)
    report_path = Path(report_path) if report_path else Path(str(path)+'.report.json')
    report = json.loads(report_path.read_text(encoding='utf-8'))
    expected=report['package_manifest']
    if not isinstance(expected.get('archive_sha256'),str) or not re.fullmatch(r'[0-9a-f]{64}',expected['archive_sha256']):
        raise ValueError('Report is missing the archive SHA-256')
    return verify_archive(path, expected)


def export_bundle(world, master, path, package, control, *, protected=()):
    """Stage all outputs; restore previous archive/report on ordinary commit failures."""
    from core import export, export_archive
    path = Path(path).absolute()
    sidecar = Path(str(path)+'.report.json')
    notes = Path(str(path)+'.README.txt')
    targets = [path, sidecar] + ([notes] if package else [])
    sources = {Path(p).resolve() for p in protected if p is not None}
    sources.update(Path(p).resolve() for p in getattr(master, 'sources', {0: master.path}).values())
    sources.update(Path(p).resolve() for p, _ in getattr(master, 'location_sources', []))
    for target in targets:
        if target.resolve() in sources or target.is_symlink() or (target.exists() and not target.is_file()):
            raise ValueError('Refusing to replace protected or unsafe output: '+str(target))
    # Existing distribution sidecars may be replaced only if they belong to FTT.
    if sidecar.exists():
        try: old = json.loads(sidecar.read_text(encoding='utf-8'))
        except (OSError, ValueError) as exc: raise ValueError('Existing report is not an FTT export report: '+str(sidecar)) from exc
        if not isinstance(old, dict) or not ('validation' in old or 'package_manifest' in old or old.get('ftt_export_report') == 1):
            raise ValueError('Existing report is not an FTT export report: '+str(sidecar))
    if package and notes.exists():
        with notes.open(encoding='utf-8') as stream:
            if stream.readline().strip() != 'FTT ModTool — Mod distribution notes':
                raise ValueError('Existing README is not an FTT distribution README: '+str(notes))
    # A prior interrupted transaction needs manual recovery, not a second overwrite.
    if list(path.parent.glob('nvfmt-rollback-*')):
        raise ValueError('Unresolved export recovery journal in '+str(path.parent))
    control.stage('Building and validating export…')
    with tempfile.TemporaryDirectory(prefix='.ftt-export-', dir=path.parent) as temp:
        stage = Path(temp); staged = stage/path.name
        result = export_archive(world, master, staged) if package else export(world, master, staged)
        result['ftt_export_report'] = 1
        # Avoid collisions when the output filename is itself a conventional sidecar name.
        staged_report = stage/(path.name+'.report.json')
        staged_report.write_text(json.dumps(result, indent=2), encoding='utf-8')
        ops = [(path, staged), (sidecar, staged_report)]
        if package:
            staged_notes = stage/(path.name+'.README.txt')
            staged_notes.write_text(readme(result), encoding='utf-8')
            ops.append((notes, staged_notes))
        control.stage('Writing verified export and distribution notes…', commit=True)
        apply_operations(ops, path.parent, path.parent)
    return result
