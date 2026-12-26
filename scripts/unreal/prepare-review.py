"""Update only tagged review cameras; preserve scene geometry, lighting and artist edits."""
import json
import math
import os
from pathlib import Path
import unreal

config = json.loads(Path(os.environ.get('DS_REVIEW_CAMERAS', Path(__file__).with_name('review-cameras.json'))).read_text())
level = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
if not level.load_level(config.get('map','/Game/Maps/Residence')):
    raise RuntimeError('Missing native Residence level; run unreal:prepare first')
existing = actors.get_all_level_actors()
changed = False

def native(values):
    x, y, z = values
    units=config.get('units',100)
    return unreal.Vector(-z * units, x * units, y * units)

for entry in config['cameras']:
    name = entry['name']
    matches = [actor for actor in existing if actor.actor_has_tag(name)]
    if len(matches) > 1:
        raise RuntimeError('Duplicate review camera tag: ' + name)
    position, target = native(entry['position']), native(entry['target'])
    rotation = unreal.MathLibrary.find_look_at_rotation(position, target)
    if matches:
        actor = matches[0]
        if not isinstance(actor, unreal.CameraActor):
            raise RuntimeError('Review tag belongs to a non-camera actor: ' + name)
    else:
        actor = actors.spawn_actor_from_class(unreal.CameraActor, position, rotation)
        actor.set_editor_property('tags', ['DistantStars.Review', name])
        changed = True
    if actor.get_actor_label() != name:
        actor.set_actor_label(name); changed = True
    if str(actor.get_folder_path()) != 'Review':
        actor.set_folder_path('Review'); changed = True
    current_position, current_rotation = actor.get_actor_location(), actor.get_actor_rotation()
    moved = any(abs(getattr(current_position, key) - getattr(position, key)) > 0.001 for key in ('x', 'y', 'z'))
    turned = any(abs((getattr(current_rotation, key) - getattr(rotation, key) + 180) % 360 - 180) > 0.001 for key in ('pitch', 'yaw', 'roll'))
    if moved or turned:
        actor.set_actor_location_and_rotation(position, rotation, False, False); changed = True
    camera = actor.get_component_by_class(unreal.CameraComponent)
    fov = math.degrees(2 * math.atan(math.tan(math.radians(entry['fov']) / 2) * config['width'] / config['height']))
    properties = {
        'field_of_view': fov,
        'aspect_ratio': config['width'] / config['height'],
        'constrain_aspect_ratio': False,
        'override_aspect_ratio_axis_constraint': True,
        'aspect_ratio_axis_constraint': unreal.AspectRatioAxisConstraint.ASPECT_RATIO_MAINTAIN_YFOV,
    }
    if 'exposureEV' in entry:
        settings=camera.get_editor_property('post_process_settings')
        if not settings.get_editor_property('override_auto_exposure_min_brightness') or abs(settings.get_editor_property('auto_exposure_min_brightness')-entry['exposureEV'])>.001:
            for key,value in {'override_auto_exposure_min_brightness':True,'override_auto_exposure_max_brightness':True,
                              'auto_exposure_min_brightness':entry['exposureEV'],'auto_exposure_max_brightness':entry['exposureEV'],
                              'override_local_exposure_highlight_contrast_scale':True,'local_exposure_highlight_contrast_scale':1.,
                              'override_local_exposure_shadow_contrast_scale':True,'local_exposure_shadow_contrast_scale':1.}.items():
                settings.set_editor_property(key,value)
            camera.set_editor_property('post_process_settings',settings)
            camera.set_editor_property('post_process_blend_weight',1.)
            changed=True
    for key, value in properties.items():
        previous = camera.get_editor_property(key)
        equal = abs(previous - value) < 0.00001 if isinstance(value, float) else previous == value
        if not equal:
            camera.set_editor_property(key, value); changed = True
if changed and not level.save_current_level():
    raise RuntimeError('Unable to save review cameras')
unreal.log_warning('REVIEW_CAMERAS: ' + ('updated' if changed else 'unchanged') + f", count={len(config['cameras'])}")
