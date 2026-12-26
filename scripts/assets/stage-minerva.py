#!/usr/bin/env python3
"""Stage a checksum-verified subset for native derivation; never import its demo map."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'asset-sources/city/kitbash3d/minerva'
CONTENT=ROOT/'unreal/Content'
OUTPUT=ROOT/'unreal/Saved/Review/minerva-stage.json'
MESHES=('SM_KB3D_MTM_BldgMdFamilyHousing_A_MainModule01',
        'SM_KB3D_MTM_BldgMdFamilyHousing_A_MainModule02',
        'SM_KB3D_MTM_BldgLgCommunityCenter_A_Building_01a')

def sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as handle:
        for data in iter(lambda:handle.read(1<<20),b''):digest.update(data)
    return digest.hexdigest()

manifest=json.loads((SOURCE/'manifest.json').read_text())
registered={f['path']:f for a in manifest['assets'] for f in a['files']}
queue=['/Game/kb3d_missiontominerva/StaticMeshes/'+name for name in MESHES]
packages={}
while queue:
    package=queue.pop()
    if package in packages:continue
    relative=package.removeprefix('/Game/')+'.uasset'
    original=SOURCE/'original/Content'/relative
    entry=registered.get(str(original.relative_to(SOURCE)))
    if not entry or not original.is_file() or original.stat().st_size!=entry['bytes'] or sha(original)!=entry['sha256']:
        raise SystemExit('Unverified Minerva package: '+package)
    packages[package]=dict(source=str(original),destination=str(CONTENT/relative),source_sha256=entry['sha256'],bytes=entry['bytes'])
    queue.extend(sorted(set(v.decode() for v in re.findall(rb'/Game/[A-Za-z0-9_/]+',original.read_bytes()))-packages.keys()))
previous=json.loads(OUTPUT.read_text()) if OUTPUT.exists() else None
if previous:
    if previous['packages']!=packages:raise SystemExit('Minerva source selection changed; inspect existing derivatives before restaging')
    if previous['status']=='staged':
        if not all(Path(p['destination']).is_file() for p in packages.values()):raise SystemExit('A staged runtime dependency is missing')
        print('kept: %d staged Minerva packages'%len(packages));raise SystemExit(0)
for package,entry in packages.items():
    destination=Path(entry['destination'])
    if destination.exists() and (not previous or sha(destination)!=entry['source_sha256']):
        raise SystemExit('Preserving existing unowned/modified runtime package: '+package)
result=dict(schema=1,status='pending',meshes=list(MESHES),packages=packages,
            source_manifest_sha256=sha(SOURCE/'manifest.json'),demo_map_imported=False)
def write():
    temporary=OUTPUT.with_suffix('.json.tmp');temporary.parent.mkdir(parents=True,exist_ok=True)
    with temporary.open('w') as handle:
        json.dump(result,handle,indent=2);handle.flush();os.fsync(handle.fileno())
    os.replace(temporary,OUTPUT)
write()
for entry in packages.values():
    destination=Path(entry['destination'])
    if destination.exists():continue
    destination.parent.mkdir(parents=True,exist_ok=True)
    temporary=destination.with_suffix('.uasset.tmp');shutil.copyfile(entry['source'],temporary)
    if sha(temporary)!=entry['source_sha256']:raise SystemExit('Staged copy checksum failed')
    os.replace(temporary,destination)
result['status']='staged';write()
print('staged: %d Minerva dependency packages, %.1f MB'%(len(packages),sum(p['bytes'] for p in packages.values())/1e6))
