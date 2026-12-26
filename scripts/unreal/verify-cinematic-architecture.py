"""Read-only UE audit: new architecture bounds and unchanged original actors/components."""
import hashlib
import json
import os
from pathlib import Path
import unreal

level = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
if not level.load_level('/Game/Maps/Residence'):
    raise RuntimeError('Cannot load Residence')

def vec(value):
    return [round(value.x, 5), round(value.y, 5), round(value.z, 5)]

def transform(value):
    q = value.rotation
    return dict(position=vec(value.translation), scale=vec(value.scale3d),
                rotation=[round(v, 7) for v in (q.x, q.y, q.z, q.w)])

original, additions = [], []
for actor in actors.get_all_level_actors():
    label = actor.get_actor_label()
    # The existing capture runner explicitly authors these review cameras each run.
    if label.startswith(('Cinema_', 'Review_')):
        continue
    tags = [str(t) for t in actor.tags]
    added = any(t.startswith(('DistantStars.CinematicStructures', 'DistantStars.CinematicSkyline')) for t in tags)
    row = dict(label=label, type=actor.get_class().get_name(), transform=transform(actor.get_actor_transform()), tags=tags)
    components = []
    for mesh in actor.get_components_by_class(unreal.StaticMeshComponent):
        data = dict(name=mesh.get_name(), mesh=mesh.static_mesh.get_path_name() if mesh.static_mesh else None,
                    transform=transform(mesh.get_world_transform()),
                    materials=[m.get_path_name() if m else None for m in mesh.get_materials()])
        if isinstance(mesh, unreal.InstancedStaticMeshComponent):
            data['instances'] = mesh.get_instance_count()
        components.append(data)
    row['components'] = sorted(components, key=lambda c: c['name'])
    if added:
        origin, extent = actor.get_actor_bounds(False)
        row['bounds_center_cm'], row['bounds_extent_cm'] = vec(origin), vec(extent)
        if min(extent.x, extent.y, extent.z) < 0 or not components:
            raise RuntimeError('Invalid architecture actor: ' + label)
        additions.append(row)
    else:
        original.append(row)
original.sort(key=lambda a: (a['label'], a['type'], json.dumps(a['transform'])))
additions.sort(key=lambda a: a['label'])
content = Path(unreal.Paths.project_content_dir())
hashes = {}
for directory in ('Residence', 'Materials'):
    for path in sorted((content / directory).rglob('*.uasset')):
        hashes[str(path.relative_to(content))] = hashlib.sha256(path.read_bytes()).hexdigest()
report = dict(original=original, additions=additions, original_asset_hashes=hashes)
baseline = os.environ.get('DS_ARCHITECTURE_VERIFY_BASELINE')
if baseline:
    before = json.loads(Path(baseline).read_text())
    if before['original'] != original:
        raise RuntimeError('An original actor/component differs from the v3 baseline; inspect audit')
    if before['original_asset_hashes'] != hashes:
        raise RuntimeError('An existing Residence/Materials asset differs from v3')
    if not additions:
        raise RuntimeError('Expected authored architecture actors')
    report['baseline_preserved'] = True
destination = Path(os.environ.get('DS_ARCHITECTURE_AUDIT_OUTPUT',
    str(Path(unreal.Paths.project_saved_dir()) / 'Review/cinematic-architecture-audit.json')))
destination.parent.mkdir(parents=True, exist_ok=True)
destination.write_text(json.dumps(report, indent=2))
unreal.log_warning(f'ARCHITECTURE_AUDIT: {len(original)} original actors, {len(additions)} additions, {len(hashes)} asset hashes; {destination}')
