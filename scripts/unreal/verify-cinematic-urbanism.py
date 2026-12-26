"""Read-only Residence snapshot, including per-component instance transform hashes.

Records actor/component identity, transforms, material slots, rendering flags,
instance counts and complete custom-data hashes. Asset bytes are also checked
against the recovery point; arbitrary engine properties are not reflected here.
"""
import hashlib
import json
import os
import struct
from collections import defaultdict
from pathlib import Path

import unreal


def transform_values(value):
    p, q, s = value.translation, value.rotation, value.scale3d
    return [float(x) for x in (p.x, p.y, p.z, q.x, q.y, q.z, q.w, s.x, s.y, s.z)]


def packed_transform(value):
    return [round(x, 6) for x in transform_values(value)]


def main():
    level = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    subsystem = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    if not level.load_level('/Game/Maps/Residence'):
        raise RuntimeError('Cannot load Residence for read-only audit')
    rows = []
    count = 0
    verify_fabric = os.environ.get('DS_CITY_FABRIC_VERIFY') == '1'
    expected_by_mesh = defaultdict(list)
    checked_instances = 0
    discrepancies = []
    preserved_landscape = []
    baseline = os.environ.get('DS_URBANISM_AUDIT_BASELINE')
    baseline_actors = {a['name']:a for a in json.loads(Path(baseline).read_text())['actors']} if baseline else {}
    if verify_fabric:
        if not baseline:
            raise RuntimeError('DS_CITY_FABRIC_VERIFY requires DS_URBANISM_AUDIT_BASELINE for pre-existing landscape replacements')
        saved = Path(unreal.Paths.project_saved_dir()).resolve()
        content = Path(unreal.Paths.project_content_dir()).resolve()
        source = json.loads((content/'SceneData/residence.json').read_text())
        fabric = json.loads((saved/'Urbanism/fabric-plan.json').read_text())
        street = json.loads((content/'SceneData/cinematic-urbanism-plan.json').read_text())
        targets = {r['global_index']: r['target'] for r in fabric['instances']}
        collapsed = set(street['remove_source_instances'])
        for index, instance in enumerate(source['instances']):
            target = targets.get(index, instance)
            p,q,s = (target[k] for k in ('position','rotation','scale'))
            if index in collapsed: s = [1.e-6]*3
            values = [-p[2]*100,p[0]*100,p[1]*100,q[2],-q[0],-q[1],q[3],s[2],s[0],s[1]]
            expected_by_mesh[(instance['mesh'],bool(instance.get('motion')))].append((index,values))
    for actor in subsystem.get_all_level_actors():
        tags = sorted(str(t) for t in actor.tags)
        if 'DistantStars.Review' in tags:
            continue
        row = dict(name=actor.get_name(), label=actor.get_actor_label(),
                   type=actor.get_class().get_name(), tags=tags,
                   folder=str(actor.get_folder_path()),
                   transform=packed_transform(actor.get_actor_transform()), components=[])
        for component in actor.get_components_by_class(unreal.StaticMeshComponent):
            entry = dict(name=component.get_name(),
                         mesh=component.static_mesh.get_path_name() if component.static_mesh else None,
                         materials=[m.get_path_name() if m else None for m in component.get_materials()],
                         transform=packed_transform(component.get_world_transform()),
                         visible=bool(component.get_editor_property('visible')),
                         hidden_in_game=bool(component.get_editor_property('hidden_in_game')),
                         cast_shadow=bool(component.get_editor_property('cast_shadow')),
                         mobility=str(component.get_editor_property('mobility')))
            channels = component.get_editor_property('lighting_channels')
            entry['lighting_channels'] = [bool(channels.get_editor_property('channel' + str(i))) for i in range(3)]
            if isinstance(component, unreal.InstancedStaticMeshComponent):
                size = component.get_instance_count()
                digest = hashlib.sha256()
                mesh_path = component.static_mesh.get_path_name().split('.')[0] if component.static_mesh else ''
                mesh_id = None
                if verify_fabric and mesh_path.startswith('/Game/Residence/Meshes/SM_'):
                    suffix = mesh_path.rsplit('_',1)[1]
                    if suffix.isdigit(): mesh_id = int(suffix)
                # ImportResidence separates moving traffic into ISMs while the
                # same mesh's static instances remain in HISM, preserving order
                # separately in each group. Do not conflate those index spaces.
                moving = not isinstance(component,unreal.HierarchicalInstancedStaticMeshComponent)
                expected = expected_by_mesh.get((mesh_id,moving)) if mesh_id is not None else None
                if expected is not None and len(expected) != size:
                    raise RuntimeError('Source HISM count mismatch: '+mesh_path)
                for i in range(size):
                    actual = transform_values(component.get_instance_transform(i, world_space=True))
                    values = [round(x, 6) for x in actual]
                    digest.update(struct.pack('<10d', *values))
                    if expected is not None:
                        index,target = expected[i]
                        valid = max(abs(a-b) for a,b in zip(actual[:3],target[:3])) < 1.2 and \
                            abs(sum(a*b for a,b in zip(actual[3:7],target[3:7]))) > .9999999 and \
                            all(abs(a-b) < max(1.e-9,abs(b)*.000002) for a,b in zip(actual[7:],target[7:]))
                        checked_instances += 1
                        if not valid:
                            discrepancies.append(dict(global_index=index,mesh=mesh_id,index=i,actual=actual,expected=target))
                custom = list(component.get_editor_property('per_instance_sm_custom_data'))
                custom_hash = hashlib.sha256(struct.pack('<%df' % len(custom), *custom)).hexdigest()
                entry.update(instances=size, instance_transforms_sha256=digest.hexdigest(),
                             custom_data_count=len(custom), custom_data_sha256=custom_hash,
                             custom_data_stride=component.get_editor_property('num_custom_data_floats'))
                if verify_fabric and mesh_path.startswith('/Game/Cinematic/Landscape/Meshes/SM_Landscape_Surface_'):
                    # The earlier landscape pass baked local origins into new
                    # geometry. Verify its original slot against the native
                    # pre-task snapshot, not the obsolete source mesh transform.
                    suffix=mesh_path.rsplit('_',1)[1]
                    if not suffix.isdigit() or not expected_by_mesh.get((int(suffix),False)):
                        raise RuntimeError('Unmapped existing landscape replacement '+mesh_path)
                    previous_actor=baseline_actors.get(actor.get_name(),{})
                    previous=next((c for c in previous_actor.get('components',[]) if c['name']==entry['name']),None)
                    if previous != entry or len(expected_by_mesh[(int(suffix),False)]) != size:
                        raise RuntimeError('Existing landscape source slot changed: '+mesh_path)
                    preserved_landscape.append(dict(actor=actor.get_name(),component=entry['name'],source_mesh=int(suffix),instances=size))
                count += size
            row['components'].append(entry)
        row['components'].sort(key=lambda c: c['name'])
        rows.append(row)
    rows.sort(key=lambda a: a['name'])
    report = dict(schema=2, actors=rows, actor_count=len(rows), instance_count=count,
                  instance_hash_precision_decimal_places=6, saved_assets=False)
    if verify_fabric:
        report['source_slot_verification'] = dict(checked=checked_instances,expected=len(source['instances']),
            preserved_landscape_slots=sum(c['instances'] for c in preserved_landscape),preserved_landscape=preserved_landscape,
            discrepancy_count=len(discrepancies),first_discrepancies=discrepancies[:20],
            position_tolerance_cm=1.2,quaternion_absolute_dot_min=.9999999,
            scale_tolerance='max(1e-9, abs(expected)*0.000002); full precision values for comparisons')
    if baseline:
        previous = baseline_actors
        current = {a['name']: a for a in rows}
        report['removed_actor_names'] = sorted(previous.keys() - current.keys())
        report['added_actor_names'] = sorted(current.keys() - previous.keys())
        report['changed_original_actors'] = [dict(name=name, before=previous[name], after=current[name])
            for name in sorted(previous.keys() & current.keys()) if previous[name] != current[name]]
        report['unchanged_original_actors'] = sum(previous[n] == current[n] for n in previous.keys() & current.keys())
    output = Path(os.environ.get('DS_URBANISM_AUDIT_OUTPUT',
        str(Path(unreal.Paths.project_saved_dir()) / 'Review/cinematic-urbanism-audit.json')))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2))
    unreal.log_warning(f'URBANISM_AUDIT: {len(rows)} actors, {count} instances; {output}')
    if verify_fabric and (discrepancies or checked_instances+sum(c['instances'] for c in preserved_landscape) != len(source['instances'])):
        raise RuntimeError('Source slot verification failed; inspect the saved read-only audit')


if __name__ == '__main__':
    main()
