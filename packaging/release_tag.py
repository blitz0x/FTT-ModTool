"""Validate tag/version and the two completed native artifact inventories."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from diagnostics import VERSION


def validate_tag(ref, version=VERSION):
    if not re.fullmatch(r'\d+\.\d+\.\d+-(?:rc|preview)\.\d+', version):
        raise ValueError('Expected a preview or RC version: '+version)
    if ref.startswith('refs/tags/'):
        if '-rc.' not in version:raise ValueError('Development previews are manual builds only; release tags require an RC source version.')
        if ref != 'refs/tags/v'+version:raise ValueError('Tag must match source version: v'+version)


def verify_assets(folder, version=VERSION):
    folder=Path(folder)
    expected=set()
    for platform, suffix in [('Windows_x64','.exe'), ('Linux_x86_64','.AppImage')]:
        stem=f'FTT_ModTool_{version}_{platform}'
        binary=folder/(stem+suffix)
        checksum=folder/(binary.name+'.sha256')
        smoke=folder/(stem+'-smoke.json')
        build=folder/(stem+'-build.json')
        expected.update(p.name for p in (binary, checksum, smoke, build))
        with binary.open('rb') as stream:
            header=stream.read(16);stream.seek(0);digest=hashlib.file_digest(stream,'sha256').hexdigest()
        if (suffix=='.exe' and header[:2]!=b'MZ') or (suffix=='.AppImage' and (header[:4]!=b'\x7fELF' or header[8:11]!=b'AI\x02')):
            raise ValueError('Incorrect binary type: '+binary.name)
        if checksum.read_text(encoding='ascii').strip()!=f'{digest}  {binary.name}':
            raise ValueError('Checksum mismatch: '+binary.name)
        report=json.loads(smoke.read_text(encoding='utf-8'))
        if report.get('version')!=version or report.get('status')!='passed' or report.get('frozen') is not True or report.get('checks',{}).get('portable_archive') is not True:
            raise ValueError('Packaged smoke evidence failed: '+binary.name)
        evidence=json.loads(build.read_text(encoding='utf-8'))
        if evidence.get('version')!=version or evidence.get('sha256')!=digest or evidence.get('packaged_tests')!=['test_core','test_portable_release']:
            raise ValueError('Build evidence mismatch: '+binary.name)
    if {p.name for p in folder.iterdir()}!=expected:
        raise ValueError('Unexpected or stale release artifacts')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-assets',type=Path)
    args=parser.parse_args()
    validate_tag(os.environ.get('GITHUB_REF',''))
    if args.verify_assets:verify_assets(args.verify_assets)
    print('Build version:',VERSION)


if __name__=='__main__':main()
