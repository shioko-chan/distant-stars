"""A0 temporary changes only; tool.mjs restores both packages after each capture."""
import json
import math
import os
from pathlib import Path

import unreal

mode = os.environ['DS_DAYLIGHT_PROBE_MODE']
if mode not in ('fog-auto', 'clear-auto', 'fog-fixed', 'clear-fixed', 'angle-28', 'angle-38', 'angle-52'):
    raise RuntimeError('Unknown daylight probe mode: ' + mode)
output = Path(os.environ['DS_DAYLIGHT_PROBE_OUTPUT'])
level = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
edit = unreal.MaterialEditingLibrary
library = unreal.EditorAssetLibrary
if not level.load_level('/Game/Maps/Residence'):
    raise RuntimeError('Missing Residence')
posts = [a for a in actors.get_all_level_actors()
         if a.actor_has_tag('DistantStars.Lighting.PostProcess')]
if len(posts) != 1:
    raise RuntimeError('Expected exactly one tagged exposure volume')
post = posts[0]
settings = post.get_editor_property('settings')
fields = ('override_auto_exposure_min_brightness', 'override_auto_exposure_max_brightness',
          'auto_exposure_min_brightness', 'auto_exposure_max_brightness', 'auto_exposure_bias')
original = {key: settings.get_editor_property(key) for key in fields}
atmosphere = unreal.load_asset('/Game/Residence/Materials/MI_HabitatAtmosphere')
if not atmosphere:
    raise RuntimeError('Missing cinematic atmosphere')
density = edit.get_material_instance_scalar_parameter_value(atmosphere, 'Density')
report = dict(mode=mode, original_exposure=original, original_density=density,
              fixed_ev100=12 if mode.endswith('fixed') else None, material_inputs={})
orbital = [a for a in actors.get_all_level_actors() if isinstance(a, unreal.OrbitalSky)]
if len(orbital) != 1:
    raise RuntimeError('Expected one orbital lighting controller')
report['original_guided_elevation_degrees'] = orbital[0].get_editor_property('habitat_sun_elevation_degrees')

# Inspect the actual saved graph, including the facade derived from M_SceneLit.
for name in ('M_SceneLit', 'M_FacadeLit'):
    material = unreal.load_asset('/Game/Materials/' + name)
    emission = edit.get_material_property_input_node(material, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    visited = set()
    indices = set()
    def walk(node):
        if not node or node.get_path_name() in visited:
            return
        visited.add(node.get_path_name())
        if isinstance(node, unreal.MaterialExpressionPerInstanceCustomData):
            indices.add(node.get_editor_property('data_index'))
        for item in edit.get_inputs_for_material_expression(material, node):
            walk(item)
    walk(emission)
    report['material_inputs'][name] = dict(emission_custom_data_indices=sorted(indices))

source = json.loads(Path(unreal.Paths.project_content_dir(), 'SceneData/authoring.json').read_text())
sun = next(b for b in source['sky'] if b['id'] == 'sky:sun')['position']
length = math.sqrt(sum(v*v for v in sun))
report['sun_at_zero'] = dict(source_position_km=sun,
    axis_angle_degrees=math.degrees(math.acos(abs(sun[2])/length)),
    bottom_elevation_degrees=math.degrees(math.asin(sun[1]/length)),
    maximum_ring_elevation_degrees=math.degrees(math.asin(math.hypot(sun[0], sun[1])/length)))

# Write original values before any mutation. Binary recovery is handled by the launcher.
output.write_text(json.dumps(report, indent=2) + '\n')
if mode.startswith('clear'):
    edit.set_material_instance_scalar_parameter_value(atmosphere, 'Density', 0.)
    edit.update_material_instance(atmosphere)
    if not library.save_loaded_asset(atmosphere):
        raise RuntimeError('Cannot save temporary atmosphere')
if mode.endswith('fixed'):
    for key, value in dict(override_auto_exposure_min_brightness=True,
                           override_auto_exposure_max_brightness=True,
                           auto_exposure_min_brightness=12.,
                           auto_exposure_max_brightness=12.).items():
        settings.set_editor_property(key, value)
    post.set_editor_property('settings', settings)
    if not level.save_current_level():
        raise RuntimeError('Cannot save temporary fixed exposure')
if mode.startswith('angle-'):
    orbital[0].set_editor_property('habitat_sun_elevation_degrees', float(mode.split('-')[1]))
    if not level.save_current_level():
        raise RuntimeError('Cannot save temporary guided elevation')
unreal.log_warning('DAYLIGHT_PROBE: ' + mode)
