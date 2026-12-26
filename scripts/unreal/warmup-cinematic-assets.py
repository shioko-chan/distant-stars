"""Finalize derived data for authored cinematic meshes without saving any assets.

Loading a mesh or saving its .uasset does not finish its asynchronous distance-field
work. If a world unload/GC or shutdown cancels that work first, UE can wait for the
worker and discard its result before the DDC write. Keep these meshes referenced
until the public asset-compilation barrier has processed every completed task.
"""
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import unreal


ROOTS = {
    '/Game/Cinematic/Skyline': 'DistantStars.CinematicSkyline',
    '/Game/Cinematic/Structures': 'DistantStars.CinematicStructures',
    '/Game/Cinematic/Urbanism': 'DistantStars.CinematicUrbanism',
    '/Game/Cinematic/Landscape': 'DistantStars.CinematicLandscape',
    '/Game/Cinematic/Fabric': 'DistantStars.CityFabric',
    '/Game/Cinematic/Minerva': 'DistantStars.Minerva',
}
COMMAND = 'Editor.AsyncAssetCompilationFinishAll'


def main():
    started = time.monotonic()
    started_utc = datetime.now(timezone.utc).isoformat()
    library = unreal.EditorAssetLibrary
    content = Path(unreal.Paths.project_content_dir())
    meshes, records = [], []
    counts = {}
    part = os.environ.get('DS_ARCHITECTURE_PART')
    if part and part not in ('structures', 'skyline'):
        raise RuntimeError('DS_ARCHITECTURE_PART must be structures or skyline')
    parts = os.environ.get('DS_CINEMATIC_WARMUP_PARTS')
    selected_parts = set(parts.split(',')) if parts else ({part} if part else {'structures', 'skyline'})
    if not selected_parts or not selected_parts <= {'structures', 'skyline', 'urbanism', 'landscape', 'fabric', 'minerva'}:
        raise RuntimeError('Invalid DS_CINEMATIC_WARMUP_PARTS')

    for root, owner_tag in ROOTS.items():
        if root.rsplit('/', 1)[-1].lower() not in selected_parts:
            continue
        if not library.does_directory_exist(root):
            raise RuntimeError('Missing cinematic assets; run architecture authoring first: ' + root)
        counts[root] = 0
        for path in sorted(library.list_assets(root, recursive=True, include_folder=False)):
            data = library.find_asset_data(path)
            # Query registry metadata before loading. Materials may be dependencies
            # of the selected meshes, but no other asset class is explicitly loaded.
            if str(data.asset_class_path.asset_name) != 'StaticMesh':
                continue
            package = str(data.package_name)
            if not package.startswith(root + '/'):
                raise RuntimeError('Asset escaped the cinematic namespace: ' + package)
            asset_file = content / (package.removeprefix('/Game/') + '.uasset')
            if not asset_file.is_file():
                raise RuntimeError('Cinematic mesh must be saved before warmup: ' + package)
            before_hash = hashlib.sha256(asset_file.read_bytes()).hexdigest()
            mesh = unreal.load_asset(path)
            if not isinstance(mesh, unreal.StaticMesh) or not mesh.get_path_name().startswith(root + '/'):
                raise RuntimeError('Unexpected cinematic mesh or redirect: ' + path)
            owner_version = library.get_metadata_tag(mesh, owner_tag)
            if not owner_version or owner_version == 'building':
                raise RuntimeError('Unowned or incomplete cinematic mesh: ' + path)
            meshes.append(mesh)  # Strong references must outlive the compilation barrier.
            counts[root] += 1
            records.append(dict(asset=mesh.get_path_name(), package=package,
                                owner_tag=owner_tag, owner_version=owner_version,
                                file=str(asset_file), sha256=before_hash))
        if not counts[root]:
            raise RuntimeError('No authored static meshes found: ' + root)

    loaded = time.monotonic()
    unreal.log_warning(f'CINEMATIC_WARMUP: begin; {len(meshes)} referenced meshes; {COMMAND}')
    # UE 5.8 routes this command straight through IConsoleManager even with a null
    # world. It synchronously finishes all registered compilers, including mesh
    # distance fields and their dependent mesh cards, and finalizes their DDC puts.
    # This also works under -nullrhi; it does not load or save Residence.
    unreal.SystemLibrary.execute_console_command(None, COMMAND)
    finished = time.monotonic()

    for record in records:
        after_hash = hashlib.sha256(Path(record['file']).read_bytes()).hexdigest()
        if after_hash != record['sha256']:
            raise RuntimeError('Mesh file changed during read-only warmup: ' + record['package'])

    report = dict(schema=1, started_utc=started_utc, finished_utc=datetime.now(timezone.utc).isoformat(),
                  status='compilation_barrier_completed', command=COMMAND,
                  mesh_count=len(meshes), counts=counts,
                  load_seconds=round(loaded - started, 3),
                  compilation_seconds=round(finished - loaded, 3),
                  total_seconds=round(time.monotonic() - started, 3),
                  asset_files_unchanged=True, saved_assets=False, assets=records,
                  validation='Fresh-process cache reuse must be checked separately in the runtime log.')
    destination = Path(os.environ.get('DS_ARCHITECTURE_WARMUP_OUTPUT',
        str(Path(unreal.Paths.project_saved_dir()) / 'Review/cinematic-assets-warmup.json')))
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2))
    unreal.log_warning(f'CINEMATIC_WARMUP: complete; {len(meshes)} meshes; '
                       f'{report["compilation_seconds"]:.3f}s compilation; '
                       f'asset files unchanged; {destination}')
    # Normal commandlet shutdown drains asynchronous DDC writes. Do not force-kill
    # the process after the completion marker if durable cache reuse is required.


if __name__ == '__main__':
    main()
