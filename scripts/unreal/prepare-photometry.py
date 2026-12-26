"""Explicit, idempotent photometric authoring for existing residence materials.

Roles come from material properties (facade projection, emission texture, unlit display),
never material array indices. Texture coverage and instance tint still modulate luminance.
"""
import math
import json
from pathlib import Path
import unreal

edit = unreal.MaterialEditingLibrary
library = unreal.EditorAssetLibrary
changed = []
# Static daytime: 20% of the former 250 cd/m2 night window calibration.
NITS = {'window': 50.0, 'city-surface': 80.0, 'warm-fixture': 600.0,
        'accent': 1200.0, 'display': 800.0, 'beacon': 2500.0, 'unlit-dark': 0.1}

def luminance(color):
    return color.r * .2126 + color.g * .7152 + color.b * .0722

def texture_assigned(instance, parameter):
    image = edit.get_material_instance_texture_parameter_value(instance, parameter)
    return image and '/Textures/Residence/' in image.get_path_name()

for name in ['M_SceneLit', 'M_SceneUnlit', 'M_SceneGlass']:
    material = unreal.load_asset('/Game/Materials/' + name)
    if not material:
        raise RuntimeError('Run unreal:prepare before lighting: ' + name)
    if 'EmissiveNits' in [str(p) for p in edit.get_scalar_parameter_names(material)]:
        continue
    previous = edit.get_material_property_input_node(material, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    output = edit.get_material_property_input_node_output_name(material, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    if not previous:
        raise RuntimeError('No emission output in ' + name)
    nits = edit.create_material_expression(material, unreal.MaterialExpressionScalarParameter, 2200, 800)
    nits.set_editor_property('parameter_name', 'EmissiveNits')
    nits.set_editor_property('group', 'Photometry')
    nits.set_editor_property('desc', 'Luminance cd/m2 at unit linear tint and texture value 1')
    nits.set_editor_property('default_value', 1.0)
    product = edit.create_material_expression(material, unreal.MaterialExpressionMultiply, 2450, 800)
    if not edit.connect_material_expressions(previous, output, product, 'A') or not edit.connect_material_expressions(nits, '', product, 'B'):
        raise RuntimeError('Cannot connect luminance in ' + name)
    edit.connect_material_property(product, '', unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    edit.recompile_material(material)
    library.save_loaded_asset(material)
    changed.append(material.get_path_name())

# The old importer discarded the Unlit flag whenever opacity was below one.
# Restore that source property for imported instances still using its generic glass parent.
# This is a general source-ID lookup, with no material-index-specific rendering rules.
source = json.loads(Path(unreal.Paths.project_content_dir(), 'SceneData/residence.json').read_text())
unlit_glass = [m for m in source['materials'] if m['unlit'] and m['opacity'] < 1]
glass_path = '/Game/Materials/M_SceneUnlitGlass'
if unlit_glass and not library.does_asset_exist(glass_path):
    material = library.duplicate_asset('/Game/Materials/M_SceneUnlit', glass_path)
    material.set_editor_property('blend_mode', unreal.BlendMode.BLEND_TRANSLUCENT)
    opacity = edit.create_material_expression(material, unreal.MaterialExpressionScalarParameter, 2400, 1000)
    opacity.set_editor_property('parameter_name', 'Opacity')
    opacity.set_editor_property('default_value', 1)
    edit.connect_material_property(opacity, '', unreal.MaterialProperty.MP_OPACITY)
    edit.recompile_material(material)
    library.save_loaded_asset(material)
    changed.append(material.get_path_name())
for record in unlit_glass:
    instance = unreal.load_asset(f"/Game/Residence/Materials/MI_{record['id']:03d}")
    if instance and instance.get_editor_property('parent').get_name() == 'M_SceneGlass':
        edit.set_material_instance_parent(instance, unreal.load_asset(glass_path))
        edit.update_material_instance(instance)
        library.save_loaded_asset(instance)
        changed.append(instance.get_path_name())

for path in library.list_assets('/Game/Residence/Materials', recursive=True):
    instance = unreal.load_asset(path)
    if not isinstance(instance, unreal.MaterialInstanceConstant):
        continue
    parent_name = instance.get_editor_property('parent').get_name()
    if parent_name not in ('M_SceneLit', 'M_SceneUnlit', 'M_SceneGlass'):
        continue
    emission = edit.get_material_instance_vector_parameter_value(instance, 'Emission')
    color = edit.get_material_instance_vector_parameter_value(instance, 'Color')
    unlit = parent_name == 'M_SceneUnlit'
    role = library.get_metadata_tag(instance, 'DistantStars.PhotometryRole')
    dirty = False
    if not role:
        total = luminance(emission) + (luminance(color) if unlit else 0)
        if total < 1e-6:
            continue
        if edit.get_material_instance_scalar_parameter_value(instance, 'Facade') > .5:
            role = 'window'
        elif texture_assigned(instance, 'EmissionTexture'):
            role = 'city-surface'
        elif unlit:
            role = 'beacon' if max(color.r, color.g, color.b) > 2 else 'unlit-dark' if total < .05 else 'display'
        else:
            role = 'warm-fixture' if emission.r > emission.b * 2 else 'accent'
        # Remove the old unitless gain once. Preserve hue, texture coverage and per-instance tint.
        edit.set_material_instance_vector_parameter_value(instance, 'Emission',
            unreal.LinearColor(emission.r / total, emission.g / total, emission.b / total, emission.a))
        if unlit:
            edit.set_material_instance_vector_parameter_value(instance, 'Color',
                unreal.LinearColor(color.r / total, color.g / total, color.b / total, color.a))
        library.set_metadata_tag(instance, 'DistantStars.PhotometryRole', role)
        dirty = True
    desired = NITS[role]
    if abs(edit.get_material_instance_scalar_parameter_value(instance, 'EmissiveNits') - desired) > .0001:
        edit.set_material_instance_scalar_parameter_value(instance, 'EmissiveNits', desired)
        dirty = True
    if dirty:
        edit.update_material_instance(instance)
        library.save_loaded_asset(instance)
        changed.append(instance.get_path_name())

sun = unreal.load_asset('/Game/Materials/M_Sun')
solar_nits = 100000.0 / (math.pi * math.sin(math.radians(.533) / 2) ** 2)
solar_dirty = False
for expression in edit.get_material_expressions(sun):
    if isinstance(expression, unreal.MaterialExpressionScalarParameter):
        name = str(expression.get_editor_property('parameter_name'))
        if name in ('Radiance', 'EmissiveNits'):
            if name != 'EmissiveNits':
                expression.set_editor_property('parameter_name', 'EmissiveNits')
                expression.set_editor_property('group', 'Photometry')
                solar_dirty = True
            if abs(expression.get_editor_property('default_value') / solar_nits - 1) > 1e-6:
                expression.set_editor_property('default_value', solar_nits)
                solar_dirty = True
if solar_dirty:
    edit.recompile_material(sun)
    library.save_loaded_asset(sun)
    changed.append(sun.get_path_name())

# Orbital clouds sit thousands of kilometres beyond the habitat's local haze.
# Height fog on their distant vertices otherwise creates a false horizontal fog band.
clouds = unreal.load_asset('/Game/Materials/M_Clouds')
if clouds.get_editor_property('use_translucency_vertex_fog'):
    clouds.set_editor_property('use_translucency_vertex_fog', False)
    edit.recompile_material(clouds)
    library.save_loaded_asset(clouds)
    changed.append(clouds.get_path_name())
unreal.log_warning(f'RESIDENCE_PHOTOMETRY: {len(changed)} changed assets; ' + ', '.join(changed))
