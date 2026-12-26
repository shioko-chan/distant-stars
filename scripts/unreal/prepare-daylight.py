"""Author daylight materials in place; never reimport or recreate Residence."""
import json
import math
import runpy
from pathlib import Path
import unreal

Graph = runpy.run_path(str(Path(__file__).with_name('material-graph.py')))['Graph']
edit, library = unreal.MaterialEditingLibrary, unreal.EditorAssetLibrary
TAG = 'DistantStars.HabitatDaylight'
changed = []

def save(asset):
    library.set_metadata_tag(asset, TAG, '2')
    if isinstance(asset, unreal.Material):
        edit.recompile_material(asset)
    if not library.save_loaded_asset(asset):
        raise RuntimeError('Cannot save daylight asset: ' + asset.get_path_name())
    changed.append(asset.get_path_name())

collection = unreal.load_asset('/Game/Materials/MPC_HabitatDaylight')
if not collection:
    collection = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        'MPC_HabitatDaylight', '/Game/Materials', unreal.MaterialParameterCollection,
        unreal.MaterialParameterCollectionFactoryNew())
    source = json.loads(Path(unreal.Paths.project_content_dir(), 'SceneData/authoring.json').read_text())
    sun = next(b['position'] for b in source['sky'] if b['id'] == 'sky:sun')
    a, e = math.atan2(sun[0], sun[2]), math.radians(38)
    parameter = unreal.CollectionVectorParameter()
    parameter.set_editor_property('parameter_name', 'SunDirection')
    parameter.set_editor_property('default_value', unreal.LinearColor(
        -math.cos(a)*math.cos(e), math.sin(a)*math.cos(e), math.sin(e), 0))
    collection.set_editor_property('vector_parameters', [parameter])
    save(collection)

parameters = list(collection.get_editor_property('vector_parameters'))
if not any(str(p.get_editor_property('parameter_name')) == 'SolarDirection' for p in parameters):
    source = json.loads(Path(unreal.Paths.project_content_dir(), 'SceneData/authoring.json').read_text())
    sun = next(b['position'] for b in source['sky'] if b['id'] == 'sky:sun')
    length = math.sqrt(sum(v*v for v in sun))
    parameter = unreal.CollectionVectorParameter()
    parameter.set_editor_property('parameter_name', 'SolarDirection')
    parameter.set_editor_property('default_value', unreal.LinearColor(-sun[2]/length, sun[0]/length, sun[1]/length, 0))
    collection.set_editor_property('vector_parameters', parameters + [parameter])
    save(collection)

air = unreal.load_asset('/Game/Materials/M_HabitatAtmosphere')
cap = unreal.load_asset('/Game/Materials/M_HabitatCapInner')
if not air or not cap:
    raise RuntimeError('Run the existing cinematic material authoring before daylight')
for material, old, new in ((air, 'DS_CinematicAtmosphere(', 'DS_DaylightAtmosphere('),
                           (cap, 'DS_CinematicCap(', 'DS_DaylightCap(')):
    if library.get_metadata_tag(material, TAG) == '2':
        continue
    expressions = [node for node in edit.get_material_expressions(material)
                   if isinstance(node, unreal.MaterialExpressionCustom)
                   and (old in node.get_editor_property('code') or new in node.get_editor_property('code'))]
    if len(expressions) != 1:
        raise RuntimeError('Expected one existing cinematic expression: ' + material.get_name())
    node = expressions[0]
    code = node.get_editor_property('code').replace(old, new)
    if material == air and 'SunDirection' not in code:
        pin = unreal.CustomInput()
        pin.set_editor_property('input_name', 'SunDirection')
        node.set_editor_property('inputs', list(node.get_editor_property('inputs')) + [pin])
        code = code.replace('FarZMetres);', 'FarZMetres, SunDirection);')
        g = Graph(material.get_name())
        direction = g.node(unreal.MaterialExpressionCollectionParameter,
                           collection=collection, parameter_name='SunDirection')
        g.connect(direction, node, 'SunDirection')
    if material == cap:
        g = Graph(material.get_name())
        inputs = list(node.get_editor_property('inputs'))
        connections = (
            ('SolarDirection', g.node(unreal.MaterialExpressionCollectionParameter,
                                     collection=collection, parameter_name='SolarDirection')),
            ('WorldCm', g.node(unreal.MaterialExpressionWorldPosition)),
            ('CameraCm', g.node(unreal.MaterialExpressionCameraPositionWS)))
        for name, expression in connections:
            pin = unreal.CustomInput()
            pin.set_editor_property('input_name', name)
            inputs.append(pin)
        # Setting the struct array again would overwrite connections made to an
        # earlier copy. Allocate all pins first, then connect the persisted array.
        node.set_editor_property('inputs', inputs)
        for name, expression in connections:
            g.connect(expression, node, name)
        code = code.replace('HubIntensity, Glow)', 'HubIntensity, SolarDirection, WorldCm, CameraCm, Glow)')
    node.set_editor_property('code', code)
    save(material)

def scalar(instance, name, value):
    if abs(edit.get_material_instance_scalar_parameter_value(instance, name) - value) < 1e-5:
        return False
    edit.set_material_instance_scalar_parameter_value(instance, name, value)
    return True

air_instance = unreal.load_asset('/Game/Residence/Materials/MI_HabitatAtmosphere')
dirty = scalar(air_instance, 'ExtinctionPerKm', .11)
scatter = unreal.LinearColor(4., 6., 9., 1.)
old = edit.get_material_instance_vector_parameter_value(air_instance, 'ScatterNits')
if any(abs(getattr(old, c) - getattr(scatter, c)) > 1e-5 for c in ('r', 'g', 'b')):
    edit.set_material_instance_vector_parameter_value(air_instance, 'ScatterNits', scatter)
    dirty = True
if dirty:
    edit.update_material_instance(air_instance)
    save(air_instance)

for path in library.list_assets('/Game/Residence/Materials', recursive=True):
    instance = unreal.load_asset(path)
    if not isinstance(instance, unreal.MaterialInstanceConstant):
        continue
    parent = instance.get_editor_property('parent').get_name()
    dirty = False
    if library.get_metadata_tag(instance, 'DistantStars.PhotometryRole') == 'window':
        # Night calibration is 250 cd/m2. Static daytime occupancy is 20% of that.
        dirty |= scalar(instance, 'EmissiveNits', 50.)
    if parent == 'M_HabitatCapInner':
        # Equivalent sky radiance behind a transmitting endcap, not window emission.
        dirty |= scalar(instance, 'SurfaceNits', 24000.)
    if dirty:
        edit.update_material_instance(instance)
        save(instance)
for path in library.list_assets('/Game/Cinematic/Urbanism/Materials', recursive=True):
    instance = unreal.load_asset(path)
    if isinstance(instance, unreal.MaterialInstanceConstant) and scalar(instance, 'WindowNits', 4.8):
        edit.update_material_instance(instance)
        save(instance)

if changed:
    Path(unreal.Paths.project_saved_dir(), 'Review/daylight-materials.json').write_text(
        json.dumps(dict(changed=changed, window_day_fraction=.2, extinction_per_km=.11,
                        scatter_nits=[4, 6, 9], endcap_sky_nits=24000), indent=2) + '\n')
unreal.log_warning('HABITAT_DAYLIGHT: ' + (', '.join(changed) if changed else 'unchanged'))
