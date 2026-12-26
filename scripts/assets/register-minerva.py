#!/usr/bin/env python3
"""Validate and register the user-supplied Minerva Unreal archive, without login.

Keeps originals in asset-sources; never copies a demo map into the game project.
Repeat runs validate all CRCs and preserve unchanged files and manifest bytes.
"""
import hashlib
import json
import os
from pathlib import Path
import runpy
import zipfile

helpers = runpy.run_path(str(Path(__file__).with_name('source-assets.py')))
root = helpers['ROOT'] / 'asset-sources/city/kitbash3d/minerva'
archives = sorted((root / 'archives').glob('*.zip'))
if len(archives) != 1:
    raise SystemExit('Expected exactly one user-supplied Minerva ZIP in ' + str(root / 'archives'))
archive = archives[0]
digest, valid_file = helpers['digest'], helpers['valid_file']
files = [dict(path=str(archive.relative_to(root)), bytes=archive.stat().st_size, sha256=digest(archive))]
if not files[0]['bytes']:
    raise SystemExit('Empty Minerva archive')
target = root / 'original'
written = 0
excluded_empty_configs = []
with zipfile.ZipFile(archive) as bundle:
    for member in bundle.infolist():
        destination = target / member.filename
        if not destination.resolve().is_relative_to(target.resolve()):
            raise SystemExit('Archive path escapes original directory: ' + member.filename)
        if member.is_dir():
            continue
        # ZipFile.read validates each CRC before the file can become an import source.
        data = bundle.read(member)
        if not data:
            if member.filename.startswith('Config/') and member.filename.endswith('.ini'):
                excluded_empty_configs.append(member.filename)
                continue  # Empty demo-project defaults are not runtime assets.
            raise SystemExit('Empty Minerva asset: ' + member.filename)
        sha = hashlib.sha256(data).hexdigest()
        if not valid_file(destination, len(data), sha):
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_suffix(destination.suffix + '.tmp')
            temporary.write_bytes(data)
            os.replace(temporary, destination)
            written += 1
        files.append(dict(path=str(destination.relative_to(root)), bytes=len(data), sha256=sha))
for evidence in sorted((root / 'license').glob('*.html')):
    files.append(dict(path=str(evidence.relative_to(root)), bytes=evidence.stat().st_size, sha256=digest(evidence)))
manifest = dict(schema=1, provider='KitBash3D', id='mission-to-minerva',
                source='https://kitbash3d.com/products/mission-to-minerva',
                license='KitBash3D EULA; free kit, not CC0',
                license_url='https://kitbash3d.com/pages/licenses',
                provenance='User supplied the archive on 2026-10-23 (Australia/Sydney). '
                           'Exact download date and account receipt are not recorded.',
                excluded_empty_project_configs=excluded_empty_configs,
                assets=[dict(id='mission-to-minerva', files=files)])
path = root / 'manifest.json'
text = json.dumps(manifest, indent=2) + '\n'
if not path.exists() or path.read_text() != text:
    temporary = path.with_suffix('.json.tmp')
    temporary.write_text(text)
    os.replace(temporary, path)
readme = root / 'README.md'
if not readme.exists():
    readme.write_text('''# Mission to Minerva source

Source: [KitBash3D Mission to Minerva](https://kitbash3d.com/products/mission-to-minerva).
License: [KitBash3D EULA](https://kitbash3d.com/pages/licenses), a $0 kit, not CC0.
The official product and licensing pages were checked on 2026-10-23 (Australia/Sydney).
The user supplied this archive that day. Exact download time and account receipt were not supplied.
No account login or additional purchase was performed.

Intended use: selected habitat building modules; no standalone asset redistribution or AI training.
Archive metadata reports kit version 6.1.0 and Unreal Engine association 5.2.
The filename's `6.x` denotes the kit version, not Unreal Engine 6.

`archives/` preserves the supplied ZIP; `original/` is its CRC-validated extraction.
Empty demo-project INI defaults are excluded and listed in the manifest. They are
not delivered runtime assets; empty meshes, textures or materials cause failure.
Every file has a measured byte count and SHA-256 in `manifest.json`.
The demo project and map are source references, not replacements for Residence.
Any runtime derivatives must record selected meshes, scale, materials, LOD and culling policy here.

Reproduce: `python scripts/assets/register-minerva.py`, then
`python scripts/assets/source-assets.py verify asset-sources/city/kitbash3d/minerva/manifest.json`.
''')
print('%s: %d validated files, %d extracted files written; archive sha256 %s' %
      ('saved' if written else 'kept', len(files), written, files[0]['sha256']))
