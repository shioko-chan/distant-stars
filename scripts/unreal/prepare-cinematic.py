"""Author coherent city lighting and a bounded HDR atmosphere without reimporting Residence.

Run explicitly with unreal:cinematic. Metadata makes this a one-time graph/level migration;
subsequent runs preserve editor adjustments. No assets are purchased or downloaded.
"""
import json
import runpy
from pathlib import Path
import unreal

Graph = runpy.run_path(str(Path(__file__).with_name('material-graph.py')))['Graph']
edit, library = unreal.MaterialEditingLibrary, unreal.EditorAssetLibrary
TAG, VERSION = 'DistantStars.Cinematic', '2'
INCLUDE = '/Project/HabitatCinematic.ush'
changed = []


def tagged(asset):
    return library.get_metadata_tag(asset, TAG) == VERSION


def finish(material):
    library.set_metadata_tag(material, TAG, VERSION)
    edit.recompile_material(material)
    if not library.save_loaded_asset(material):
        raise RuntimeError('Cannot save cinematic material: ' + material.get_path_name())
    changed.append(material.get_path_name())


def included(g, code, inputs):
    expression = g.custom(code, inputs)
    expression.set_editor_property('include_file_paths', [INCLUDE])
    return expression


cap = unreal.load_asset('/Game/Materials/M_HabitatCapInner')
facade = unreal.load_asset('/Game/Materials/M_FacadeLit')
if not cap or not facade:
    raise RuntimeError('Run unreal:surfaces and unreal:materials before unreal:cinematic')

if library.get_metadata_tag(cap, TAG) == '1':
    # Revision 2 fixes the included shader's footprint filtering; keep the authored graph.
    finish(cap)
elif not tagged(cap):
    patterns = [node for node in edit.get_material_expressions(cap)
                if isinstance(node, unreal.MaterialExpressionCustom)
                and 'DS_CAP_INNER(' in node.get_editor_property('code')]
    if len(patterns) != 1:
        raise RuntimeError('Expected one semantic CAP_INNER node; preserve and inspect the existing graph')
    pattern = patterns[0]
    g = Graph('M_HabitatCapInner')
    g.cursor = 42
    inputs = list(pattern.get_editor_property('inputs'))
    for name in ('DistrictContrast', 'HubIntensity'):
        pin = unreal.CustomInput()
        pin.set_editor_property('input_name', name)
        inputs.append(pin)
    pattern.set_editor_property('inputs', inputs)
    code = pattern.get_editor_property('code').replace('DS_CAP_INNER(', 'DS_CinematicCap(')
    if ', Glow)' not in code:
        raise RuntimeError('Unexpected cap output signature; no destructive graph replacement attempted')
    pattern.set_editor_property('code', code.replace(', Glow)', ', DistrictContrast, HubIntensity, Glow)'))
    includes = list(pattern.get_editor_property('include_file_paths'))
    if INCLUDE not in includes:
        pattern.set_editor_property('include_file_paths', includes + [INCLUDE])
    g.connect(g.scalar('DistrictContrast', .82), pattern, 'DistrictContrast')
    g.connect(g.scalar('HubIntensity', .12), pattern, 'HubIntensity')
    finish(cap)

if library.get_metadata_tag(facade, TAG) == '1':
    finish(facade)
elif not tagged(facade):
    g = Graph('M_FacadeLit')
    g.cursor = 56
    previous = edit.get_material_property_input_node(facade, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    previous_output = edit.get_material_property_input_node_output_name(facade, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    if not previous:
        raise RuntimeError('Missing authored facade emissive output')

    def interpolated(expression):
        result = g.node(unreal.MaterialExpressionVertexInterpolator)
        g.connect(expression, result, 'VS')
        return result

    result = included(g,
        'return DS_CinematicFacade(Value, Position, Normal, Seed, DistrictContrast, LitCoverage);',
        dict(Value=previous, Position=g.node(unreal.MaterialExpressionWorldPosition),
             Normal=interpolated(g.node(unreal.MaterialExpressionVertexNormalWS)),
             Seed=interpolated(g.node(unreal.MaterialExpressionPerInstanceRandom)),
             DistrictContrast=g.scalar('DistrictContrast', .72),
             LitCoverage=g.scalar('LitCoverage', .58)))
    # Retain a non-default output pin if an artist added one to the existing emission graph.
    if previous_output:
        g.connect(previous, result, 'Value', previous_output)
    g.out(result, 'EMISSIVE_COLOR')
    finish(facade)

atmosphere_path = '/Game/Materials/M_HabitatAtmosphere'
atmosphere = unreal.load_asset(atmosphere_path)
if not atmosphere:
    g = Graph('M_HabitatAtmosphere')
    atmosphere = g.material
    atmosphere.set_editor_property('material_domain', unreal.MaterialDomain.MD_POST_PROCESS)
    atmosphere.set_editor_property('blendable_location', unreal.BlendableLocation.BL_SCENE_COLOR_BEFORE_DOF)
    atmosphere.set_editor_property('disable_pre_exposure_scale', False)
    atmosphere.set_editor_property('blendable_priority', 0)
    scene = g.node(unreal.MaterialExpressionSceneTexture,
                   scene_texture_id=unreal.SceneTextureId.PPI_POST_PROCESS_INPUT0, filtered=False)
    result = included(g,
        'return DS_CinematicAtmosphere(Scene.rgb, Camera, Surface, ExtinctionPerKm, '
        'ScatterNits, Density, RadiusMetres, CenterYMetres, NearZMetres, FarZMetres);',
        dict(Scene=scene,
             Camera=g.node(unreal.MaterialExpressionCameraPositionWS),
             Surface=g.node(unreal.MaterialExpressionWorldPosition,
                 world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_DEFAULT),
             ExtinctionPerKm=g.scalar('ExtinctionPerKm', .055),
             ScatterNits=g.vector('ScatterNits', (.8, 1.15, 1.45)),
             Density=g.scalar('Density', 1.),
             RadiusMetres=g.scalar('RadiusMetres', 15280.),
             CenterYMetres=g.scalar('CenterYMetres', 15000.),
             NearZMetres=g.scalar('NearZMetres', -3.5),
             FarZMetres=g.scalar('FarZMetres', 23996.5)))
    g.out(result, 'EMISSIVE_COLOR')
    finish(atmosphere)
elif library.get_metadata_tag(atmosphere, TAG) == '1':
    # Migrate only the v1 factory default. Artist changes and MI overrides are preserved.
    for expression in edit.get_material_expressions(atmosphere):
        if isinstance(expression, unreal.MaterialExpressionVectorParameter) and str(expression.get_editor_property('parameter_name')) == 'ScatterNits':
            value = expression.get_editor_property('default_value')
            if all(abs(current - original) < 1.e-5 for current, original in
                   zip((value.r, value.g, value.b), (1.8, 2.65, 3.5))):
                expression.set_editor_property('default_value', unreal.LinearColor(.8, 1.15, 1.45, 1.))
    finish(atmosphere)
elif not tagged(atmosphere):
    raise RuntimeError('An unrecognised M_HabitatAtmosphere exists; preserve and inspect it before authoring')

instance_path = '/Game/Residence/Materials/MI_HabitatAtmosphere'
instance = unreal.load_asset(instance_path)
if not instance:
    instance = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        'MI_HabitatAtmosphere', '/Game/Residence/Materials',
        unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    edit.set_material_instance_parent(instance, atmosphere)
    library.set_metadata_tag(instance, TAG, VERSION)
    edit.update_material_instance(instance)
    if not library.save_loaded_asset(instance):
        raise RuntimeError('Cannot save atmosphere instance')
    changed.append(instance.get_path_name())

level = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
if not level.load_level('/Game/Maps/Residence'):
    raise RuntimeError('Missing Residence level')
existing = actors.get_all_level_actors()
volume_tag = 'DistantStars.CinematicAtmosphere.PostProcess'
volumes = [actor for actor in existing if actor.actor_has_tag(volume_tag)]
if len(volumes) > 1:
    raise RuntimeError('Duplicate cinematic atmosphere volumes')
level_changed = False
if not volumes:
    volume = actors.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 0))
    volume.set_actor_label('Habitat bounded atmosphere')
    volume.set_folder_path('Lighting')
    volume.set_editor_property('tags', [volume_tag])
    volume.set_editor_property('unbound', True)
    volume.set_editor_property('priority', 11.)
    volume.add_or_update_blendable(instance, 1.)
    level_changed = True
elif not isinstance(volumes[0], unreal.PostProcessVolume):
    raise RuntimeError('Cinematic atmosphere tag is owned by a different actor class')

# The former central sphere missed long near-wall rays and would double-attenuate the axis.
# Disable only that authored medium. ResidenceLighting honours this tag on future reruns.
orbital = [actor for actor in existing if isinstance(actor, unreal.OrbitalSky)]
if len(orbital) != 1:
    raise RuntimeError('Expected the existing OrbitalSky actor')
orbital = orbital[0]
if not orbital.actor_has_tag('DistantStars.CinematicAtmosphere'):
    for component in orbital.get_components_by_class(unreal.LocalFogVolumeComponent):
        component.set_editor_property('radial_fog_extinction', 0.)
        component.set_editor_property('height_fog_extinction', 0.)
    orbital.set_editor_property('tags', list(orbital.tags) + ['DistantStars.CinematicAtmosphere'])
    level_changed = True
# The analytic pass also replaces the volumetric grid on the authored habitat fog.
for actor in existing:
    if isinstance(actor, unreal.ExponentialHeightFog) and actor.actor_has_tag('DistantStars.Lighting.HabitatFog'):
        fog = actor.get_component_by_class(unreal.ExponentialHeightFogComponent)
        if fog.get_editor_property('enable_volumetric_fog'):
            fog.set_editor_property('enable_volumetric_fog', False)
            level_changed = True
if level_changed:
    if not level.save_current_level():
        raise RuntimeError('Cannot save cinematic atmosphere in Residence')
    changed.append('/Game/Maps/Residence')

scatter = edit.get_material_instance_vector_parameter_value(instance, 'ScatterNits')
report = dict(version=VERSION, changed=changed,
    atmosphere=dict(center_y_metres=15000, radius_metres=15280, near_z_metres=-3.5,
                    far_z_metres=23996.5,
                    extinction_per_km=edit.get_material_instance_scalar_parameter_value(instance, 'ExtinctionPerKm'),
                    scatter_nits=[scatter.r, scatter.g, scatter.b], integration='analytic finite cylinder',
                    stage='SceneColorBeforeDOF', pre_exposure='standard UE input/output conversion'),
    limitations=['Homogeneous artistic medium, not a fluid simulation or multi-scattering solution',
                 'AfterDOF translucency has no separate atmosphere depth integration',
                 'Perspective cameras only'])
if changed:
    output = Path(unreal.Paths.project_saved_dir()) / 'Review/cinematic-authoring.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2))
unreal.log_warning('CINEMATIC_AUTHORING: ' + (', '.join(changed) if changed else 'unchanged'))
