"""Author bevels and physical window frames for the four buildings closest to the room."""
import json
import math
from pathlib import Path
import unreal
library, edit = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary
level=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actors=unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
if not level.load_level('/Game/Maps/Residence'): raise RuntimeError('Missing Residence')
if not any(a.actor_has_tag('DistantStars.FacadeDetail') for a in actors.get_all_level_actors()):
    frame_path='/Game/Residence/Meshes/SM_WindowFrame'
    if not library.does_asset_exist(frame_path):
        frame=library.duplicate_asset('/Engine/BasicShapes/Cube',frame_path)
        dynamic=unreal.DynamicMesh()
        dynamic,outcome=unreal.GeometryScript_AssetUtils.copy_mesh_from_static_mesh(frame,dynamic,unreal.GeometryScriptCopyMeshFromAssetOptions(),unreal.GeometryScriptMeshReadLOD())
        if outcome!=unreal.GeometryScriptOutcomePins.SUCCESS: raise RuntimeError('Cannot read frame mesh')
        unreal.GeometryScript_MeshRepair.weld_mesh_edges(dynamic,unreal.GeometryScriptWeldEdgesOptions())
        unreal.GeometryScript_PolyGroups.compute_polygroups_from_angle_threshold(dynamic,unreal.GeometryScriptGroupLayer(),30.,2)
        options=unreal.GeometryScriptMeshBevelOptions();options.set_editor_property('bevel_distance',.5);options.set_editor_property('subdivisions',2)
        unreal.GeometryScript_MeshModeling.apply_mesh_polygroup_bevel(dynamic,options)
        copy=unreal.GeometryScriptCopyMeshToAssetOptions();copy.set_editor_property('enable_recompute_tangents',True)
        dynamic,outcome=unreal.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(dynamic,frame,copy,unreal.GeometryScriptMeshWriteLOD())
        if outcome!=unreal.GeometryScriptOutcomePins.SUCCESS: raise RuntimeError('Cannot save frame mesh')
        nanite=frame.get_editor_property('nanite_settings');nanite.set_editor_property('enabled',True);frame.set_editor_property('nanite_settings',nanite)
        library.save_loaded_asset(frame)
    frame=unreal.load_asset(frame_path)
    material_path='/Game/Residence/Materials/MI_WindowFrame'
    if not library.does_asset_exist(material_path):
        material=unreal.AssetToolsHelpers.get_asset_tools().create_asset('MI_WindowFrame','/Game/Residence/Materials',unreal.MaterialInstanceConstant,unreal.MaterialInstanceConstantFactoryNew())
        edit.set_material_instance_parent(material,unreal.load_asset('/Game/Materials/M_SceneLit'))
        edit.set_material_instance_vector_parameter_value(material,'Color',unreal.LinearColor(.045,.055,.065,1))
        edit.set_material_instance_scalar_parameter_value(material,'Metalness',.75)
        edit.set_material_instance_scalar_parameter_value(material,'Roughness',.36)
        edit.set_material_usage_override(material,unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES,True,True)
        edit.set_material_usage_override(material,unreal.MaterialUsage.MATUSAGE_NANITE,True,True)
        library.save_loaded_asset(material)
    material=unreal.load_asset(material_path)
    candidates=[]
    for actor in actors.get_all_level_actors():
        for batch in actor.get_components_by_class(unreal.InstancedStaticMeshComponent):
            mat=batch.get_material(0)
            if not isinstance(mat,unreal.MaterialInstanceConstant) or mat.get_editor_property('parent').get_name()!='M_FacadeLit':continue
            for index in range(batch.get_instance_count()):
                transform=batch.get_instance_transform(index,world_space=True)
                candidates.append((transform.translation.length_squared(),transform,batch.static_mesh))
    candidates.sort(key=lambda a:a[0])
    if len(candidates)<4: raise RuntimeError('Expected at least four semantic facade instances')
    report=[]
    for index,(_,transform,mesh) in enumerate(candidates[:4]):
        actor=actors.spawn_actor_from_class(unreal.ResidenceFacadeDetail,transform.translation,transform.rotation.rotator())
        actor.set_actor_label('Near facade window frames '+str(index+1));actor.set_folder_path('Geometry/Facade detail')
        actor.set_editor_property('tags',['DistantStars.FacadeDetail'])
        batch=actor.get_editor_property('frames');batch.set_static_mesh(frame);batch.set_material(0,material)
        bounds=mesh.get_bounding_box();size=bounds.max-bounds.min
        dims=[abs(size.x*transform.scale3d.x),abs(size.y*transform.scale3d.y),abs(size.z*transform.scale3d.z)]
        # Original pane shader uses horizontal 2.7 m and vertical 4.2 m cells.
        # Bars project 8 cm out from the existing opaque facade; there is no second wall layer.
        def bar(position,dimensions):
            batch.add_instance(unreal.Transform(location=unreal.Vector(*position),scale=unreal.Vector(*(d/100 for d in dimensions))),world_space=False)
        for axis in (0,1):
            other=1-axis;span=dims[other];height=dims[2]
            for side in (-1,1):
                normal=side*(dims[axis]/2+4.)
                # Boundaries and centre mullions, matching the source material's phase.
                for cell in range(math.floor(-span/2/270),math.ceil(span/2/270)+1):
                    for fraction in (0.,.5):
                        h=(cell+fraction)*270
                        if abs(h)>span/2-6:continue
                        p=[0.,0.,0.];p[axis]=normal;p[other]=h
                        d=[6.,6.,height];d[axis]=8.
                        bar(p,d)
                for floor in range(math.floor(-height/2/420),math.ceil(height/2/420)+1):
                    z=(floor+.2)*420
                    if abs(z)>height/2-6:continue
                    p=[0.,0.,z];p[axis]=normal
                    d=[6.,6.,8.];d[axis]=8.;d[other]=span
                    bar(p,d)
        report.append({'actor':actor.get_actor_label(),'instances':batch.get_instance_count(),'dimensions_cm':dims})
    if not level.save_current_level(): raise RuntimeError('Cannot save facade frames')
    Path(unreal.Paths.project_saved_dir(),'Review/facade-detail.json').write_text(json.dumps(report,indent=2))
    unreal.log_warning('FACADE_DETAIL: '+str(sum(r['instances'] for r in report))+' frame bars on four near buildings')
else: unreal.log_warning('FACADE_DETAIL: unchanged')
