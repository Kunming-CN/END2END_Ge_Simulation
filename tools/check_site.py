"""Generate the static file inventory used by Control and incremental site builds."""
import hashlib
import json
from pathlib import Path
import re

MANIFEST = 'site-manifest.json'
PRIVATE_PATH = re.compile(r'[A-Za-z]:[\\/]+Users[\\/]|file:///|/home/[^/\s]+/', re.I)
CREDENTIAL = re.compile(r'BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY|gh[pousr]_[A-Za-z0-9]{25,}|sk-proj-[A-Za-z0-9_-]{25,}')


def inventory(site, *, publishing=False):
    site = Path(site)
    entries = []
    for f in site.rglob('*'):
        if f.is_symlink():
            raise ValueError(f'Linked site file: {f}')
        if not f.is_file() or f == site / MANIFEST:
            continue
        name = f.relative_to(site).as_posix()
        data = f.read_bytes()
        if publishing:
            if len(data) >= 95 * 1024**2 or f.suffix.lower() in {'.jls', '.pvsm', '.vtr', '.bin', '.pdf', '.pptx'}:
                raise ValueError('Keep large or private source assets outside docs/: ' + name)
            if f.suffix.lower() in {'.html', '.json', '.md', '.svg', '.csv', '.yaml', '.txt', '.xml', '.js', '.gdml'}:
                text = data.decode('utf-8-sig')
                if PRIVATE_PATH.search(text) or CREDENTIAL.search(text):
                    raise ValueError('Remove private paths or credentials from ' + name)
        entries.append(dict(path=name, bytes=len(data), sha256=hashlib.sha256(data).hexdigest()))
    return summarize(entries)


def summarize(entries):
    entries.sort(key=lambda row: row['path'])
    encoded = json.dumps(entries, sort_keys=True, separators=(',', ':')).encode()
    return dict(schema_version=1, build_id=hashlib.sha256(encoded).hexdigest(),
                file_count=len(entries), total_bytes=sum(r['bytes'] for r in entries),
                html_pages=sum(r['path'].endswith('.html') for r in entries), files=entries)


def saved_snapshot(site):
    # A replacement must preserve edits made outside the generator.
    old = json.loads((site / MANIFEST).read_bytes())
    if inventory(site)['files'] != old['files']:
        raise ValueError('The existing website contains changes outside the generator.')
    return old
