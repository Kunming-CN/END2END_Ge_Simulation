"""Build/verify the explicit student runtime ZIP; never install or run science.

Committed builds read Git blobs, independent of checkout EOL settings. --worktree
is an explicitly labelled development candidate and cannot be a release receipt.
Only the maintained guide is derived for standalone student use.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
from urllib.parse import urljoin
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = 'tools/student_runtime_manifest.json'
METADATA = 'PACKAGE.json'
STAMP = (1980, 1, 1, 0, 0, 0)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False,
                       allow_nan=False) + '\n').encode('utf-8')


def sha(body):
    return hashlib.sha256(body).hexdigest()


def git(root, *args, data=None):
    return subprocess.check_output(['git', *args], cwd=root, input=data)


def safe_relative(path):
    require(type(path) is str and path and '\\' not in path and ':' not in path,
            'Invalid package path: ' + repr(path))
    pure = PurePosixPath(path)
    require(not pure.is_absolute() and not any(p in ('', '.', '..') for p in path.split('/')),
            'Unsafe package path: ' + path)
    return path


def ordinary_file(root, relative):
    path = root
    for part in PurePosixPath(safe_relative(relative)).parts:
        path = path / part
        info = path.lstat()
        require(not stat.S_ISLNK(info.st_mode) and not
                getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400),
                'Linked package source refused: ' + relative)
    require(path.is_file(), 'Missing package source: ' + relative)
    return path


def tree(root, ref):
    commit = git(root, 'rev-parse', '--verify', '--end-of-options', ref + '^{commit}').decode().strip()
    entries = {}
    for record in git(root, 'ls-tree', '-r', '-z', commit).split(b'\0'):
        if record:
            meta, path = record.split(b'\t', 1)
            mode, kind, oid = meta.decode().split()
            entries[path.decode('utf-8')] = (mode, kind, oid)
    return commit, entries


def blobs(root, entries, paths):
    require(all(p in entries for p in paths), 'Manifest contains uncommitted/missing source paths.')
    require(all(entries[p][0] in ('100644', '100755') and entries[p][1] == 'blob' for p in paths),
            'Package sources must be ordinary Git files.')
    raw = git(root, 'cat-file', '--batch', data=('\n'.join(entries[p][2] for p in paths) + '\n').encode())
    result = {}; cursor = 0
    for path in paths:
        end = raw.index(b'\n', cursor)
        oid, kind, size = raw[cursor:end].decode().split(); size = int(size)
        require(oid == entries[path][2] and kind == 'blob', 'Invalid Git blob response.')
        cursor = end + 1; result[path] = raw[cursor:cursor + size]; cursor += size + 1
    require(cursor == len(raw), 'Unexpected trailing Git blob data.')
    return result


def manifest_paths(manifest):
    require(manifest.get('kind') == 'student_runtime_manifest_v1' and manifest.get('schema_version') == 1,
            'Unsupported student manifest.')
    safe_relative(manifest['archive_root'])
    require('/' not in manifest['archive_root'], 'Archive root must be one directory.')
    paths = [safe_relative(p) for members in manifest['groups'].values() for p in members]
    require(paths and len(set(paths)) == len(paths), 'Empty or duplicate manifest member.')
    for path in paths:
        parts = PurePosixPath(path).parts
        require(not any(p in ('docs', '.local', '.git', '.github', '__pycache__') for p in parts) and
                not any(p.startswith('test_') or p.startswith('diagnose_') for p in parts),
                'Development/results source excluded from student package: ' + path)
    require(MANIFEST in paths and manifest['guide']['path'] in paths,
            'Package must retain its contract and maintained guide.')
    return sorted(paths)


def standalone_guide(body, guide):
    require(guide['derivation'] == 'standalone_guide_v1', 'Unsupported guide derivation.')
    text = body.decode('utf-8-sig').replace('__PAGE_NAVIGATION__', '')
    text = re.sub(r'<section id="advanced-routes" aria-labelledby="advanced-title">.*?</section>',
                           '', text, count=1, flags=re.S)
    text = re.sub(r'<p>[^<]*<a href="#advanced-title">.*?</p>', '', text, count=1, flags=re.S)
    def link(match):
        quote, href = match.groups()
        if href == '#advanced-title':
            href = urljoin(guide['public_base'], 'guide.html#advanced-title')
        return 'href=' + quote + (href if href.startswith(('#', 'http:', 'https:', 'mailto:')) else
                                  urljoin(guide['public_base'], href)) + quote
    text = re.sub(r'href=(["\'])(.*?)\1', link, text)
    return text.encode('utf-8')


def source(root=ROOT, ref='HEAD', worktree=False):
    root = Path(root).resolve(); commit, entries = tree(root, ref)
    contract = (ordinary_file(root, MANIFEST).read_bytes() if worktree else
                blobs(root, entries, [MANIFEST])[MANIFEST])
    manifest = json.loads(contract); paths = manifest_paths(manifest)
    if worktree:
        committed = blobs(root, entries, [p for p in paths if p in entries])
        bodies = {p: ordinary_file(root, p).read_bytes() for p in paths}
    else:
        bodies = committed = blobs(root, entries, [p for p in paths if p != MANIFEST])
        bodies[MANIFEST] = contract
    packaged = dict(bodies); guidepath = manifest['guide']['path']
    packaged[guidepath] = standalone_guide(bodies[guidepath], manifest['guide'])
    records = {}
    changed = []
    for path in paths:
        exact = path in committed and bodies[path] == committed[path]
        if not exact: changed.append(path)
        digest = sha(bodies[path])
        records[path] = {'source_sha256': digest, 'source_bytes': len(bodies[path]),
                         'packaged_sha256': sha(packaged[path]) if path == guidepath else digest, 'packaged_bytes': len(packaged[path]),
                         'git_blob_oid': entries[path][2] if exact else None,
                         'derivation': 'standalone_guide_v1' if path == guidepath else 'exact_git_bytes' if exact else 'candidate_worktree_bytes'}
    metadata = {'kind': 'student_runtime_package_v1', 'schema_version': 1,
                'source_commit': commit, 'source_mode': 'candidate_worktree' if worktree else 'committed_git',
                'manifest_sha256': sha(contract), 'members': records,
                'candidate_changed_paths': changed, 'guide_derivation':
                    'Remove site navigation placeholder and advanced/history routes; resolve non-anchor relative links against public_base.',
                'scope': manifest['scope']}
    packaged[METADATA] = encoded(metadata)
    modes = {p: 0o755 if entries.get(p, ('100644',))[0] == '100755' else 0o644 for p in packaged}
    return manifest, packaged, metadata, modes


def write_archive(path, manifest, bodies, modes):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.partial')
    require(not temporary.exists(), 'An earlier incomplete ZIP exists; inspect before replacing.')
    with zipfile.ZipFile(temporary, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for name, body in sorted(bodies.items()):
            info = zipfile.ZipInfo(manifest['archive_root'] + '/' + name, STAMP)
            info.create_system = 3; info.external_attr = (stat.S_IFREG | modes[name]) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            bundle.writestr(info, body, compresslevel=9)
    temporary.replace(path)


def verify(archive, root=ROOT, ref='HEAD', worktree=False):
    manifest, expected, metadata, modes = source(root, ref, worktree)
    archive = Path(archive); prefix = manifest['archive_root'] + '/'
    with zipfile.ZipFile(archive) as bundle:
        infos = bundle.infolist()
        require(len(infos) == len(expected) and len({i.filename for i in infos}) == len(infos),
                'Unexpected or duplicate package member.')
        for item in infos:
            require(item.filename.startswith(prefix) and not item.is_dir(), 'Invalid package root/member.')
            path = safe_relative(item.filename[len(prefix):])
            require(path in expected, 'Unlisted package member: ' + path)
            require(item.date_time == STAMP and item.create_system == 3 and
                    item.external_attr >> 16 == stat.S_IFREG | modes[path], 'Unstable/linked ZIP member: ' + path)
            body = bundle.read(item)
            if path == METADATA and 'entrypoint_dependencies' in manifest and body != expected[path]:
                # Historic packages recorded the builder's dependency counts.
                legacy = json.loads(body)
                if 'dependency_checks' in legacy and body == encoded(dict(metadata, dependency_checks=legacy['dependency_checks'])):
                    expected[path] = body
            require(body == expected[path], 'Package bytes differ from declared source/derivation: ' + path)
    return receipt(archive, metadata, expected, 'verified')


def receipt(archive, metadata, expected, status):
    archive = Path(archive)
    with archive.open('rb') as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return {'kind': 'student_runtime_receipt_v1', 'status': status,
            'source_commit': metadata['source_commit'], 'source_mode': metadata['source_mode'],
            'release_eligible': metadata['source_mode']=='committed_git', 'archive_file': archive.name,
            'archive_sha256': digest.hexdigest(), 'archive_bytes': archive.stat().st_size,
            'members': len(expected), 'source_files': len(metadata['members']),
            'source_bytes': sum(r['source_bytes'] for r in metadata['members'].values()),
            'manifest_sha256': metadata['manifest_sha256'], 'package_metadata_sha256': sha(expected[METADATA]),
            'candidate_changed_paths': metadata['candidate_changed_paths']}


def build(archive, root=ROOT, ref='HEAD', worktree=False):
    manifest, bodies, metadata, modes = source(root, ref, worktree)
    write_archive(archive, manifest, bodies, modes)
    return receipt(archive, metadata, bodies, 'built')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('build', 'verify'))
    parser.add_argument('archive', type=Path)
    parser.add_argument('--ref', default='HEAD')
    parser.add_argument('--worktree', action='store_true', help='Explicit uncommitted development candidate; never release.')
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    receipt = (build if args.action == 'build' else verify)(args.archive, ref=args.ref, worktree=args.worktree)
    if args.receipt:
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        args.receipt.write_bytes(encoded(receipt))
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    main()
