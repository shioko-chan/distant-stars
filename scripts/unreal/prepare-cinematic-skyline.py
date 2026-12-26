"""Add seven editable rooftop silhouettes without modifying the imported city.

Run in the editor through unreal:architecture. The source rows identify reviewed roofs;
their transforms must still match the native scene before any authoring takes place.
DS_CINEMATIC_REBUILD=1 rebuilds only assets and actors owned by this script.
"""
import hashlib
import json
import math
import os
from pathlib import Path


TAG = 'DistantStars.CinematicSkyline'
VERSION = '1'
ROOT = '/Game/Cinematic/Skyline'
ANCHORS = [
    ('CivicTerraces', 232699, 'terraces'),
    ('OffsetShoulders', 232575, 'shoulders'),
    ('LongGallery', 233266, 'gallery'),
    ('WestServiceHall', 232780, 'service'),
    ('InnerServiceHall', 233225, 'service'),
    ('LeftCoolingHall', 233089, 'cooling'),
    ('RightCoolingHall', 232354, 'cooling'),
]


def roof_parts(role, width, depth):
    """All dimensions are real metres, in native local X=depth, Y=width, Z=up.

    Boxes use a bottom elevation. Every upper block is supported by a lower block;
    only the bottom plinth enters the 30 cm source roof, by 10 cm.
    Material slots: 0=ceramic structure, 1=inhabited facade, 2=dark metal.
    """
    result = []

    def box(name, w, d, height, bottom, material=0, x=0., y=0., cantilever=0.):
        result.append(dict(name=name, center_m=[x, y, bottom + height / 2.],
                           size_m=[d, w, height], material=material, cantilever_m=cantilever))

    def framed_tier(name, w, d, height, bottom, y=0.):
        """A load-bearing facade frame and a solid mechanical floor, in real geometry."""
        lower = height * .44
        box(name + '_lower', w, d, lower, bottom, 1, y=y)
        box(name + '_mechanical_floor', w + .6, d + .6, 3., bottom + lower - .08,
            2, y=y, cantilever=.31)
        box(name + '_upper', w, d, height - lower - 3. + .16,
            bottom + lower + 3. - .16, 1, y=y)
        for side_x in (-1., 1.):
            for side_y in (-1., 1.):
                box(name + f'_corner_{side_x:g}_{side_y:g}', 1.4, 1.4, height,
                    bottom, 0, x=side_x * (d / 2. - .25), y=y + side_y * (w / 2. - .25))
            box(name + f'_centre_pier_{side_x:g}', 1.6, 1.2, height,
                bottom, 0, x=side_x * (d / 2. + .2), y=y)
        box(name + '_cornice', w + .8, d + .8, 2.6, bottom + height - .10,
            0, y=y, cantilever=.41)

    # The modest continuous plinth makes all three silhouettes read as additions to
    # existing roofs. Its margins also keep the unchanged facade/roof edge visible.
    w, d = width * .88, depth * .86
    box('roof_plinth', w, d, 1.6, -.10, 2)
    z = 1.45
    if role == 'terraces':
        # The first render proved a 67 m roof addition vanished among the city
        # needles. A 199 m, three-stage volume gives this one anchor a clear role.
        h = 180.
        for i, (wf, df, hf, offset) in enumerate([
            (.96, .96, .40, 0.), (.75, .73, .34, .055), (.49, .53, .26, .11),
        ]):
            height = h * hf
            framed_tier('terrace_' + str(i + 1), w * wf, d * df, height, z, y=w * offset)
            z += height + 2.4
        box('recessed_roof_core', w * .23, d * .31, 10., z - .10, 2, y=w * .11)
    elif role == 'shoulders':
        box('long_stone_shoulder', w * .96, d * .96, 24., z, 0)
        z += 23.9
        # Different heights and depths keep the pair from becoming a repeated tower.
        framed_tier('high_wing', w * .43, d * .82, 96., z, y=-w * .25)
        framed_tier('low_wing', w * .36, d * .59, 62., z, y=w * .27)
    elif role == 'gallery':
        box('horizontal_gallery', w * .97, d * .96, 15., z, 1)
        box('gallery_cornice', w * .97, d * .96, 2., z + 14.9, 0)
        box('offset_stone_core', w * .28, d * .82, 18., z + 16.8, 0, y=w * .27)
        box('core_roof', w * .28, d * .82, 1.8, z + 34.7, 2, y=w * .27)
    elif role == 'service':
        box('horizontal_service_body', w * .97, d * .80, 13., z, 0)
        box('dark_roof_band', w * .97, d * .80, 1.8, z + 12.9, 2)
        box('offset_equipment_core', w * .29, d * .52, 9., z + 14.6, 2, y=w * .25)
        # Short solid roof fins catch grazing light; no new point/rect lights.
        for i in range(4):
            box('cooling_fin_' + str(i), w * .042, d * .58, 3.2,
                z + 14.6, 0, y=w * (-.36 + i * .105))
    elif role == 'cooling':
        box('cooling_hall', w * .96, d * .92, 15., z, 2)
        box('cooling_hall_cornice', w * .96, d * .92, 1.6, z + 14.9, 0)
        box('cooling_core', w * .38, d * .65, 6., z + 16.4, 0, y=w * .22)
    else:
        raise RuntimeError('Unknown skyline role: ' + role)
    validate_parts(result, width, depth)
    return result


def validate_parts(parts, width, depth):
    """Reject non-finite, overhanging, floating, or unexpectedly deep additions."""
    prior = []
    for part in parts:
        center, size = part['center_m'], part['size_m']
        if not all(math.isfinite(v) for v in center + size) or min(size) <= 0:
            raise RuntimeError('Invalid geometry: ' + part['name'])
        lo = [center[i] - size[i] / 2. for i in range(3)]
        hi = [center[i] + size[i] / 2. for i in range(3)]
        if abs(center[0]) + size[0] / 2. > depth / 2. - .5 or \
                abs(center[1]) + size[1] / 2. > width / 2. - .5:
            raise RuntimeError('Roof footprint exceeded: ' + part['name'])
        if lo[2] < -.101:
            raise RuntimeError('Excessive roof penetration: ' + part['name'])
        cantilever = part.get('cantilever_m', 0.)
        if cantilever > .5 or cantilever < 0.:
            raise RuntimeError('Excessive structural cantilever: ' + part['name'])
        supported = lo[2] <= .01 or any(
            abs(lo[2] - previous_hi[2]) <= .21
            and all(lo[a] >= previous_lo[a] - .01 - cantilever
                    and hi[a] <= previous_hi[a] + .01 + cantilever
                    for a in (0, 1)) for previous_lo, previous_hi in prior)
        if not supported:
            raise RuntimeError('Unsupported rooftop block: ' + part['name'])
        prior.append((lo, hi))


def main():
    import unreal

    library, edit = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary
    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    level = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    rebuild = os.environ.get('DS_CINEMATIC_REBUILD') == '1'
    if not level.load_level('/Game/Maps/Residence'):
        raise RuntimeError('Missing Residence level; do not reimport the city')
    existing = list(actors.get_all_level_actors())
    owned = [a for a in existing if a.actor_has_tag(TAG)]
    expected_tags = {TAG + '.' + name for name, _, _ in ANCHORS}
    if owned and not rebuild:
        found = [str(t) for a in owned for t in a.tags if str(t) in expected_tags]
        if len(owned) != len(ANCHORS) or set(found) != expected_tags or len(found) != len(ANCHORS):
            raise RuntimeError('Incomplete skyline authoring; inspect or explicitly use DS_CINEMATIC_REBUILD=1')
        unreal.log_warning('CINEMATIC_SKYLINE: unchanged; preserving all authored actors and assets')
        return
    for actor in owned:
        component = actor.get_component_by_class(unreal.StaticMeshComponent)
        if not isinstance(actor, unreal.StaticMeshActor) or not component or not component.static_mesh \
                or not component.static_mesh.get_path_name().startswith(ROOT + '/'):
            raise RuntimeError('Skyline tag on an unexpected actor; preserving it')

    source_path = Path(unreal.Paths.project_content_dir()) / 'SceneData/residence.json'
    source = json.loads(source_path.read_text())
    selected = {index for _, index, _ in ANCHORS}
    references, ordinals = {}, {}
    for index, instance in enumerate(source['instances']):
        mesh = instance['mesh']
        ordinal = ordinals.get(mesh, 0)
        ordinals[mesh] = ordinal + 1
        if index in selected:
            if mesh != 137 or instance.get('motion'):
                raise RuntimeError('Reviewed roof source changed: ' + str(index))
            references[index] = (instance, ordinal)

    def xyz(vector):
        return [float(vector.x), float(vector.y), float(vector.z)]

    def transform_record(transform):
        q = transform.rotation
        return dict(position_cm=xyz(transform.translation),
                    rotation_xyzw=[q.x, q.y, q.z, q.w], scale=xyz(transform.scale3d))

    def expected_transform(instance):
        p, q, s = instance['position'], instance['rotation'], instance['scale']
        return unreal.Transform(location=unreal.Vector(-p[2] * 100., p[0] * 100., p[1] * 100.),
                                rotation=unreal.Quat(q[2], -q[0], -q[1], q[3]).rotator(),
                                scale=unreal.Vector(s[2], s[0], s[1]))

    def same_transform(a, b):
        # Quaternions q and -q represent the same orientation.
        qa, qb = a.rotation, b.rotation
        dot = abs(qa.x * qb.x + qa.y * qb.y + qa.z * qb.z + qa.w * qb.w)
        return max(abs(x - y) for x, y in zip(xyz(a.translation), xyz(b.translation))) < 1. \
            and max(abs(x - y) for x, y in zip(xyz(a.scale3d), xyz(b.scale3d))) < 1.e-4 \
            and dot > .9999999

    batches = []
    for actor in existing:
        if actor in owned:
            continue
        for batch in actor.get_components_by_class(unreal.InstancedStaticMeshComponent):
            mesh = batch.static_mesh
            if mesh and mesh.get_path_name().split('.')[0] == '/Game/Residence/Meshes/SM_137':
                batches.append((actor, batch))
    if not batches or len(references) != len(ANCHORS):
        raise RuntimeError('Cannot locate the seven reviewed source roofs')
    # Read once, then check every match in Python. Even a successful ordinal hint
    # must not hide a duplicate instance added later at the same transform.
    batch_transforms = {batch.get_path_name(): [batch.get_instance_transform(i, world_space=True)
                                               for i in range(batch.get_instance_count())]
                        for _, batch in batches}

    plans = []
    for name, source_index, role in ANCHORS:
        reference, hint = references[source_index]
        expected = expected_transform(reference)
        matches = []
        for owner, batch in batches:
            transforms = batch_transforms[batch.get_path_name()]
            # A source ordinal is only a lookup hint, never an identity.
            order = [hint] + [i for i in range(len(transforms)) if i != hint] \
                if hint < len(transforms) else range(len(transforms))
            for index in order:
                if same_transform(transforms[index], expected):
                    matches.append((owner, batch, index))
        if len(matches) != 1:
            raise RuntimeError(f'{name}: expected one unchanged roof, found {len(matches)}; no city edits attempted')
        owner, batch, index = matches[0]
        mesh = batch.static_mesh
        transform = batch.get_instance_transform(index, world_space=True)
        bounds, scale = mesh.get_bounding_box(), transform.scale3d
        if min(xyz(scale)) <= 0 or mesh.get_num_triangles(0) != 12:
            raise RuntimeError(name + ': roof is no longer a positive-scale solid box')
        extent = bounds.max - bounds.min
        # Source SM_137 is a unit box converted to centimetres. An edited shared
        # mesh must be explicitly reviewed before it becomes a support surface.
        if any(abs(v - 100.) > .1 for v in xyz(extent)):
            raise RuntimeError(name + ': reviewed roof mesh bounds changed')
        center = (bounds.min + bounds.max) * .5
        roof_local = unreal.Vector(center.x, center.y, bounds.max.z)
        roof_world = unreal.MathLibrary.transform_location(transform, roof_local)
        depth, width = extent.x * scale.x / 100., extent.y * scale.y / 100.
        if (roof_world - unreal.Vector(0., 0., 0.)).length() < 25000.:
            raise RuntimeError(name + ': roof entered the protected residence zone')
        parts = roof_parts(role, width, depth)
        plans.append(dict(name=name, role=role, source_index=source_index,
                          owner=owner, batch=batch, instance_index=index, mesh=mesh,
                          transform=transform, roof_world=roof_world,
                          width=width, depth=depth, parts=parts,
                          original_count=batch.get_instance_count()))

    def claim(path, asset_class, factory):
        asset = unreal.load_asset(path)
        if asset:
            if library.get_metadata_tag(asset, TAG) != VERSION:
                raise RuntimeError('Unowned asset at skyline path: ' + path)
            return asset
        parent, name = path.rsplit('/', 1)
        asset = asset_tools.create_asset(name, parent, asset_class, factory)
        if not asset:
            raise RuntimeError('Cannot create skyline asset: ' + path)
        library.set_metadata_tag(asset, TAG, VERSION)
        return asset

    # Check every destination before writing or replacing any existing asset.
    paths = [ROOT + '/' + name for name in
             ('M_SkylineSurface', 'MI_SkylineCeramic', 'MI_SkylineFacade', 'MI_SkylineMetal')]
    paths += [ROOT + '/SM_' + plan['name'] for plan in plans]
    for path in paths:
        asset = unreal.load_asset(path)
        if asset and library.get_metadata_tag(asset, TAG) != VERSION:
            raise RuntimeError('Unowned skyline destination: ' + path)

    material = claim(ROOT + '/M_SkylineSurface', unreal.Material, unreal.MaterialFactoryNew())
    edit.delete_all_material_expressions(material)
    material.set_editor_property('two_sided', False)
    material.set_editor_property('used_with_nanite', True)
    cursor = [0]

    def node(kind, **properties):
        result = edit.create_material_expression(material, kind, cursor[0] % 6 * 230, cursor[0] // 6 * 180)
        cursor[0] += 1
        for key, value in properties.items():
            result.set_editor_property(key, value)
        return result

    def connect(a, b, pin, output=''):
        if not edit.connect_material_expressions(a, output, b, pin):
            raise RuntimeError('Cannot connect skyline material: ' + pin)

    def scalar(name, value):
        return node(unreal.MaterialExpressionScalarParameter, parameter_name=name, default_value=value)

    def vector(name, value):
        return node(unreal.MaterialExpressionVectorParameter, parameter_name=name,
                    default_value=unreal.LinearColor(*value, 1.))

    def interpolated(kind):
        result = node(unreal.MaterialExpressionVertexInterpolator)
        connect(node(kind), result, 'VS')
        return result

    # Vertices are baked at their actual centimetre dimensions and actor scale is
    # exactly one. Local coordinates therefore retain fixed physical window sizes.
    inputs = dict(Position=interpolated(unreal.MaterialExpressionPreSkinnedPosition),
                  Normal=interpolated(unreal.MaterialExpressionPreSkinnedNormal),
                  Tint=vector('SurfaceTint', (.58, .60, .58)),
                  Windows=scalar('Windows', 0.), WindowNits=scalar('WindowNits', 65.))
    pins = []
    for name in inputs:
        pin = unreal.CustomInput()
        pin.set_editor_property('input_name', name)
        pins.append(pin)
    glow = unreal.CustomOutput()
    glow.set_editor_property('output_name', 'Glow')
    glow.set_editor_property('output_type', unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    surface = node(unreal.MaterialExpressionCustom,
                   code='return DS_SkylineSurface(Position / 100., Normal, Tint, Windows, WindowNits, Glow);',
                   inputs=pins, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
                   additional_outputs=[glow], include_file_paths=['/Project/SkylineArchitecture.ush'])
    for name, expression in inputs.items():
        connect(expression, surface, name)
    for expression, output, prop in [
        (surface, '', unreal.MaterialProperty.MP_BASE_COLOR),
        (surface, 'Glow', unreal.MaterialProperty.MP_EMISSIVE_COLOR),
        (scalar('Roughness', .55), '', unreal.MaterialProperty.MP_ROUGHNESS),
        (scalar('Metalness', .14), '', unreal.MaterialProperty.MP_METALLIC),
    ]:
        if not edit.connect_material_property(expression, output, prop):
            raise RuntimeError('Cannot connect skyline material output')
    edit.recompile_material(material)
    if not library.save_loaded_asset(material):
        raise RuntimeError('Cannot save skyline material')

    materials = []
    for name, tint, roughness, metalness, windows in [
        ('MI_SkylineCeramic', (.58, .60, .58), .67, .04, 0.),
        ('MI_SkylineFacade', (.18, .24, .27), .48, .18, 1.),
        ('MI_SkylineMetal', (.18, .14, .10), .53, .48, 0.),
    ]:
        instance = claim(ROOT + '/' + name, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        edit.set_material_instance_parent(instance, material)
        edit.set_material_instance_vector_parameter_value(instance, 'SurfaceTint', unreal.LinearColor(*tint, 1.))
        for parameter, value in [('Roughness', roughness), ('Metalness', metalness), ('Windows', windows)]:
            edit.set_material_instance_scalar_parameter_value(instance, parameter, value)
        edit.update_material_instance(instance)
        if not library.save_loaded_asset(instance):
            raise RuntimeError('Cannot save skyline material instance')
        materials.append(instance)

    for plan in plans:
        path = ROOT + '/SM_' + plan['name']
        mesh = unreal.load_asset(path)
        if not mesh:
            mesh = library.duplicate_asset('/Engine/BasicShapes/Cube', path)
            if not mesh:
                raise RuntimeError('Cannot create skyline mesh: ' + path)
            library.set_metadata_tag(mesh, TAG, VERSION)
        dynamic = unreal.DynamicMesh()
        for part in plan['parts']:
            options = unreal.GeometryScriptPrimitiveOptions()
            options.set_editor_property('material_id', part['material'])
            dimensions = [v * 100. for v in part['size_m']]
            unreal.GeometryScript_Primitives.append_box(
                dynamic, options,
                unreal.Transform(location=unreal.Vector(*(v * 100. for v in part['center_m']))),
                *dimensions, origin=unreal.GeometryScriptPrimitiveOriginMode.CENTER)
        # A real 12 cm edge break, independent of module width/height. Mesh scale
        # stays one, so the bevel is never stretched into a metre-wide chamfer.
        bevel = unreal.GeometryScriptMeshBevelOptions()
        bevel.set_editor_property('bevel_distance', 12.)
        bevel.set_editor_property('subdivisions', 2)
        bevel.set_editor_property('infer_material_id', True)
        unreal.GeometryScript_MeshModeling.apply_mesh_polygroup_bevel(dynamic, bevel)
        copy = unreal.GeometryScriptCopyMeshToAssetOptions()
        copy.set_editor_property('enable_recompute_tangents', True)
        copy.set_editor_property('replace_materials', True)
        copy.set_editor_property('new_materials', materials)
        dynamic, outcome = unreal.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(
            dynamic, mesh, copy, unreal.GeometryScriptMeshWriteLOD())
        if outcome != unreal.GeometryScriptOutcomePins.SUCCESS:
            raise RuntimeError('Cannot save skyline mesh geometry: ' + path)
        nanite = mesh.get_editor_property('nanite_settings')
        nanite.set_editor_property('enabled', True)
        mesh.set_editor_property('nanite_settings', nanite)
        mesh.set_editor_property('generate_mesh_distance_field', True)
        library.set_metadata_tag(mesh, TAG + '.SourceIndex', str(plan['source_index']))
        if not library.save_loaded_asset(mesh):
            raise RuntimeError('Cannot save skyline mesh: ' + path)
        plan['new_mesh'] = mesh

    # Asset and geometry validation precede actor removal. Original city actors,
    # meshes, material assignments, HISM indices and custom data are never changed.
    for actor in owned:
        if not actors.destroy_actor(actor):
            raise RuntimeError('Cannot replace owned skyline actor')
    report = []
    for plan in plans:
        actor = actors.spawn_actor_from_class(unreal.StaticMeshActor, plan['roof_world'],
                                             plan['transform'].rotation.rotator())
        if not actor:
            raise RuntimeError('Cannot spawn skyline actor')
        actor.set_actor_label('Cinematic skyline ' + plan['name'])
        actor.set_folder_path('Geometry/Cinematic skyline')
        actor.set_editor_property('tags', [TAG, TAG + '.' + plan['name'], TAG + '.Version.' + VERSION])
        component = actor.get_component_by_class(unreal.StaticMeshComponent)
        component.set_mobility(unreal.ComponentMobility.STATIC)
        component.set_static_mesh(plan['new_mesh'])
        component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        component.set_editor_property('cast_shadow', True)
        actual = plan['batch'].get_instance_transform(plan['instance_index'], world_space=True)
        if plan['batch'].get_instance_count() != plan['original_count'] or not same_transform(actual, plan['transform']):
            raise RuntimeError('Unexpected source instance change during skyline authoring')
        parts = plan['parts']
        record = dict(name=plan['name'], role=plan['role'], actor=actor.get_path_name(),
                      source_global_index=plan['source_index'],
                      source_owner=plan['owner'].get_path_name(), source_component=plan['batch'].get_path_name(),
                      source_mesh=plan['mesh'].get_path_name(), instance_index_hint=plan['instance_index'],
                      source_transform=transform_record(plan['transform']),
                      roof_world_cm=xyz(plan['roof_world']), footprint_m=[plan['width'], plan['depth']],
                      height_m=max(p['center_m'][2] + p['size_m'][2] / 2. for p in parts),
                      geometry=parts, mesh=plan['new_mesh'].get_path_name(), collision='NoCollision')
        record['source_fingerprint'] = hashlib.sha256(
            json.dumps(record['source_transform'], sort_keys=True).encode()).hexdigest()
        report.append(record)
    if not level.save_current_level():
        raise RuntimeError('Cannot save cinematic skyline actors')
    report_path = Path(unreal.Paths.project_saved_dir()) / 'Review/cinematic-skyline.json'
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(dict(version=VERSION, actor_count=len(report), anchors=report), indent=2))
    unreal.log_warning(f'CINEMATIC_SKYLINE: {len(report)} anchored groups, '
                       f'{sum(len(p["parts"]) for p in plans)} solid modules; original city preserved')


if __name__ == '__main__':
    main()
