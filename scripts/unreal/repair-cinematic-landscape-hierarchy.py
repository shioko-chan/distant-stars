"""Repair only owned woodland attachment mobility, without rebuilding assets.

Run with Unreal's PythonScript commandlet. Every level instance world transform
and every Content .uasset is hashed before/after; only Residence.umap may be saved.
"""
import hashlib
import json
from pathlib import Path
import struct


PROJECT = Path(__file__).resolve().parents[2]
TAG = 'DistantStars.CinematicLandscape'
ROOT = '/Game/Cinematic/Landscape'


def main():
    import unreal
    actors=unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    level=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if not level.load_level('/Game/Maps/Residence'):
        raise RuntimeError('Missing Residence level')
    all_actors=actors.get_all_level_actors()
    targets=[]
    for variant in range(4):
        matches=[a for a in all_actors if a.actor_has_tag(TAG) and a.actor_has_tag(TAG+'.Woodland_'+str(variant))]
        if len(matches)!=1:
            raise RuntimeError('Expected exactly one owned Woodland_'+str(variant))
        actor=matches[0]
        components=actor.get_components_by_class(unreal.HierarchicalInstancedStaticMeshComponent)
        if len(components)!=1 or len(actor.get_components_by_class(unreal.StaticMeshComponent))!=1:
            raise RuntimeError('Unexpected woodland component structure')
        component=components[0]
        mesh=component.get_editor_property('static_mesh')
        expected=ROOT+'/Meshes/SM_Landscape_Grove_'+str(variant)
        if not mesh or mesh.get_path_name().split('.')[0]!=expected:
            raise RuntimeError('Refusing woodland mesh outside exact owned mapping')
        root=actor.get_editor_property('root_component')
        if not root:
            raise RuntimeError('Woodland Actor has no root')
        targets.append((actor,root,component))

    def instance_snapshot():
        result={}
        for actor in all_actors:
            for c in actor.get_components_by_class(unreal.InstancedStaticMeshComponent):
                digest=hashlib.sha256()
                count=c.get_instance_count()
                for i in range(count):
                    t=c.get_instance_transform(i,world_space=True)
                    digest.update(struct.pack('<10d',t.translation.x,t.translation.y,t.translation.z,
                        t.rotation.x,t.rotation.y,t.rotation.z,t.rotation.w,
                        t.scale3d.x,t.scale3d.y,t.scale3d.z))
                result[c.get_path_name()]=dict(count=count,world_transforms_sha256=digest.hexdigest())
        return result

    def asset_snapshot():
        result={}
        content=PROJECT/'unreal/Content'
        for path in content.rglob('*.uasset'):
            digest=hashlib.sha256()
            with path.open('rb') as source:
                for block in iter(lambda:source.read(1024*1024),b''):
                    digest.update(block)
            result[str(path.relative_to(content))]=digest.hexdigest()
        return result

    before_instances=instance_snapshot()
    before_assets=asset_snapshot()
    changed=[]
    for actor,root,c in targets:
        needs_root=root.get_editor_property('mobility')!=unreal.ComponentMobility.STATIC
        needs_component=c.get_editor_property('mobility')!=unreal.ComponentMobility.STATIC
        needs_attachment=c!=root and c.get_attach_parent()!=root
        if not (needs_root or needs_component or needs_attachment):
            continue
        if needs_root: root.set_mobility(unreal.ComponentMobility.STATIC)
        if needs_component: c.set_mobility(unreal.ComponentMobility.STATIC)
        if c!=root and c.get_attach_parent()!=root:
            keep=unreal.AttachmentRule.KEEP_WORLD
            if not c.attach_to_component(root,'',keep,keep,keep,False):
                raise RuntimeError('Cannot attach woodland HISM with KeepWorld')
        if root.get_editor_property('mobility')!=unreal.ComponentMobility.STATIC or (c!=root and c.get_attach_parent()!=root):
            raise RuntimeError('Woodland hierarchy repair did not apply')
        changed.append(actor.get_name())
    after_instances=instance_snapshot()
    if before_instances!=after_instances:
        raise RuntimeError('Instance world transforms changed; map was NOT saved')
    if before_assets!=asset_snapshot():
        raise RuntimeError('A mesh/material asset changed; map was NOT saved')
    if changed and not level.save_current_level():
        raise RuntimeError('Cannot save repaired hierarchy')
    if before_instances!=instance_snapshot() or before_assets!=asset_snapshot():
        raise RuntimeError('Post-save preservation validation failed')
    report=dict(changed_actors=changed,map_saved=bool(changed),
                instance_components=len(before_instances),
                instances=sum(v['count'] for v in before_instances.values()),
                all_instance_world_transform_hashes_unchanged=True,
                unchanged_uasset_files=len(before_assets),
                instance_hashes=after_instances,
                note='Only four owned woodland root mobility/attachment properties may change; no geometry, material, instance or light setter used.')
    output=PROJECT/'unreal/Saved/Review/cinematic-landscape-hierarchy-repair.json'
    output.write_text(json.dumps(report,indent=2)+'\n')
    unreal.log_warning('CINEMATIC_LANDSCAPE_HIERARCHY: '+str(len(changed))+' Actors repaired; '
                       +str(report['instances'])+' world instance transforms and '
                       +str(len(before_assets))+' asset hashes unchanged')


if __name__=='__main__':
    main()
