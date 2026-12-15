#!/usr/bin/env python3
"""Package original import files and committed SQLite files for offline resets."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def build(prepared, sqlite_ref='HEAD', destination=None):
    destination = Path(destination or ROOT / 'assets/reset')
    destination.mkdir(parents=True, exist_ok=True)
    def committed(name):
        return subprocess.run(['git','show',f'{sqlite_ref}:sqlite/{name}'],cwd=ROOT,
                              check=True,capture_output=True).stdout
    snapshot = json.loads(committed('manifest.json'))
    source = json.loads((prepared/'manifest.json').read_text())
    if {r['table']:r['rows'] for r in source} != snapshot['tables']:
        raise ValueError('PostgreSQL import counts differ from the original SQLite snapshot.')
    sqlite_path=destination/'original-sqlite.zip'
    with zipfile.ZipFile(sqlite_path,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for name,metadata in snapshot['files'].items():
            content=committed(name)
            if hashlib.sha256(content).hexdigest()!=metadata['sha256']:
                raise ValueError(f'Original snapshot checksum mismatch: {name}')
            archive.writestr(name,content)
        archive.writestr('manifest.json',json.dumps(snapshot,indent=2)+'\n')
    pg_path=destination/'original-postgres.zip'
    installer=(prepared/'install.sql').read_text()
    files=re.findall(r"^\\copy [\w.]+ FROM '(?:\./)?([^']+)'",installer,re.M)
    if set(files)!={r['file'] for r in source}:
        raise ValueError('PostgreSQL installer and source manifest disagree.')
    with zipfile.ZipFile(pg_path,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for name in ['install.sql','verify.sql','manifest.json',*files]:
            archive.write(prepared/name,name)
    manifest=dict(version=1,tables=snapshot['tables'],total_rows=sum(snapshot['tables'].values()),
                  archives={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [sqlite_path,pg_path]})
    (destination/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(f'Packaged {len(manifest["tables"])} tables / {manifest["total_rows"]:,} rows for both backends.')
    print({p.name:p.stat().st_size for p in [sqlite_path,pg_path]})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepared',type=Path,default=ROOT/'data')
    parser.add_argument('--sqlite-ref',default='HEAD')
    args=parser.parse_args()
    build(args.prepared,args.sqlite_ref)
