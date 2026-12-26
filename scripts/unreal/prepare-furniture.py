"""Bevel existing native wooden/stone furniture using UE's editor modeling tools.

The edited static meshes become authoritative: no generated scene geometry is reimported.
Only small, twelve-triangle boxes with named furniture materials qualify.
"""
import json
from pathlib import Path
import unreal

library = unreal.EditorAssetLibrary
report = []
for path in library.list_assets('/Game/Residence/Meshes', recursive=True):
    mesh = unreal.load_asset(path)
    if not isinstance(mesh, unreal.StaticMesh) or library.get_metadata_tag(mesh, 'DistantStars.FurnitureBevel'):
        continue
    slots = mesh.get_editor_property('static_materials')
    if not slots or not all(s.material_interface and library.get_metadata_tag(s.material_interface, 'DistantStars.SemanticName') in ('wood','marble') for s in slots):
        continue
    if mesh.get_num_triangles(0) != 12:
        continue
    box = mesh.get_bounding_box()
    size = box.max - box.min
    dimensions = [size.x,size.y,size.z]
    if max(dimensions) > 450 or min(dimensions) < 1:
        continue
    bevel_cm = min(.6, min(dimensions) * .12)
    dynamic = unreal.DynamicMesh()
    dynamic, outcome = unreal.GeometryScript_AssetUtils.copy_mesh_from_static_mesh(
        mesh, dynamic, unreal.GeometryScriptCopyMeshFromAssetOptions(), unreal.GeometryScriptMeshReadLOD())
    if outcome != unreal.GeometryScriptOutcomePins.SUCCESS:
        raise RuntimeError('Cannot read furniture: ' + path)
    # The migration preserved Three's per-face vertices. Join only coincident boundary
    # edges before finding geometric creases; UV/normal seams remain separate overlays.
    unreal.GeometryScript_MeshRepair.weld_mesh_edges(dynamic, unreal.GeometryScriptWeldEdgesOptions())
    unreal.GeometryScript_PolyGroups.compute_polygroups_from_angle_threshold(
        dynamic, unreal.GeometryScriptGroupLayer(), 30., 2)
    options = unreal.GeometryScriptMeshBevelOptions()
    options.set_editor_property('bevel_distance', bevel_cm)
    options.set_editor_property('subdivisions', 2)
    options.set_editor_property('infer_material_id', True)
    unreal.GeometryScript_MeshModeling.apply_mesh_polygroup_bevel(dynamic, options)
    if dynamic.get_triangle_count() <= 12:
        raise RuntimeError('Furniture bevel produced no geometry: ' + path)
    copy = unreal.GeometryScriptCopyMeshToAssetOptions()
    copy.set_editor_property('enable_recompute_tangents', True)
    dynamic, outcome = unreal.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(
        dynamic, mesh, copy, unreal.GeometryScriptMeshWriteLOD())
    if outcome != unreal.GeometryScriptOutcomePins.SUCCESS:
        raise RuntimeError('Cannot write furniture: ' + path)
    library.set_metadata_tag(mesh, 'DistantStars.FurnitureBevel', '1')
    library.save_loaded_asset(mesh)
    report.append(dict(asset=path,bevelCentimetres=bevel_cm,triangles=dynamic.get_triangle_count()))
if report:
    Path(unreal.Paths.project_saved_dir(), 'Review/furniture-authoring.json').write_text(json.dumps(report,indent=2))
unreal.log_warning(f'RESIDENCE_FURNITURE: {len(report)} native meshes beveled')
