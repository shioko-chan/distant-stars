"""Explicit one-time orbital material upgrade; later editor changes are preserved."""
import hashlib
import json
import math
import runpy
from pathlib import Path
import unreal

Graph = runpy.run_path(str(Path(__file__).with_name('material-graph.py')))['Graph']
edit, library = unreal.MaterialEditingLibrary, unreal.EditorAssetLibrary
root = Path(__file__).resolve().parents[2]
source = root / 'asset-sources/sky'
manifest = json.loads((source / 'nightlights-manifest.json').read_text())
night_path = '/Game/Textures/Solar/T_earth_night'
if not library.does_asset_exist(night_path):
    filename = source / manifest['filename']
    if hashlib.sha256(filename.read_bytes()).hexdigest() != manifest['sha256']:
        raise RuntimeError('Night lights source checksum mismatch')
    task = unreal.AssetImportTask()
    task.filename, task.destination_path, task.destination_name = str(filename), '/Game/Textures/Solar', 'T_earth_night'
    task.automated, task.replace_existing, task.save = True, False, False
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    texture = unreal.load_asset(night_path)
    texture.set_editor_property('srgb', True)
    texture.set_editor_property('power_of_two_mode', unreal.TexturePowerOfTwoSetting.STRETCH_TO_POWER_OF_TWO)
    texture.set_editor_property('max_texture_size', 4096)
    texture.set_editor_property('never_stream', False)
    library.save_loaded_asset(texture)

for name in ['M_Sun', 'M_Earth', 'M_Backdrop']:
    material = unreal.load_asset('/Game/Materials/' + name)
    if library.get_metadata_tag(material, 'DistantStars.OrbitalVisuals') == '1': continue
    g = Graph(name, reset=True)
    g.material.set_editor_property('used_with_instanced_static_meshes', True)
    if name == 'M_Sun':
        g.material.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_UNLIT)
        # Limb coefficient 0.6 is a broad visible-light approximation, not a stellar model.
        emission = g.custom('float mu=saturate(dot(normalize(N),normalize(V))); return Colour*Nits*(1.-Limb*(1.-mu));',
                            dict(N=g.node(unreal.MaterialExpressionPixelNormalWS), V=g.node(unreal.MaterialExpressionCameraVectorWS),
                                 Colour=g.vector('Color',(1,.98,.94)), Limb=g.scalar('LimbDarkening',.6),
                                 Nits=g.scalar('EmissiveNits', 100000/(math.pi*math.sin(math.radians(.533)/2)**2))))
        g.out(emission, 'EMISSIVE_COLOR')
    elif name == 'M_Earth':
        uv = g.node(unreal.MaterialExpressionTextureCoordinate)
        normal = g.node(unreal.MaterialExpressionPixelNormalWS)
        sun = g.node(unreal.MaterialExpressionSkyAtmosphereLightDirection, light_index=0)
        day = g.texture('BaseTexture','/Game/Textures/Solar/T_earth_daymap',uv)
        night = g.texture('NightTexture',night_path,uv)
        cloud = g.texture('CloudTexture','/Game/Textures/Solar/T_earth_clouds',uv)
        # Thin-cloud optical depth approximation at the same geographic UV. The actual
        # elevated cloud shell supplies the lit cloud surface; this mask shades the ground.
        surface = g.custom('return Day * (1.-Cloud.r*Shadow*smoothstep(-.03,.1,dot(normalize(N),normalize(L))));',
                           dict(Day=day,Cloud=cloud,N=normal,L=sun,Shadow=g.scalar('CloudShadowStrength',.4)))
        g.out(surface,'BASE_COLOR')
        emission = g.custom('''float dark=1.-smoothstep(-.12,.06,dot(normalize(N),normalize(L)));
            float lights=saturate((max(Night.r,Night.g)-Night.b*1.35-.018)*3.);
            return Night*lights*dark*(1.-Cloud.r*.85)*Nits;''',
                            dict(N=normal,L=sun,Night=night,Cloud=cloud,Nits=g.scalar('NightLightsNits',40)))
        g.out(emission,'EMISSIVE_COLOR')
        g.out(g.custom('return lerp(.86,.22,saturate((Day.b-max(Day.r,Day.g))*12.));',dict(Day=day),1),'ROUGHNESS')
        g.out(g.scalar('Specular',.32),'SPECULAR')
    else:
        g.material.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_UNLIT)
        g.material.set_editor_property('is_sky',True)
        g.material.set_editor_property('two_sided',True)
        image = g.texture('StarMap','/Game/Textures/Solar/T_sky')
        atmosphere = g.node(unreal.MaterialExpressionSkyAtmosphereViewLuminance)
        g.out(g.custom('return Atmosphere + Image * Nits;',dict(Atmosphere=atmosphere,Image=image,Nits=g.scalar('StarsNits',1.5))), 'EMISSIVE_COLOR')
    g.save('DistantStars.OrbitalVisuals')

# Only update the named photometric controls once, never regenerate the level.
level = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
if not level.load_level('/Game/Maps/Residence'): raise RuntimeError('Missing Residence')
changed = False
for actor in actors.get_all_level_actors():
    if isinstance(actor, unreal.PostProcessVolume) and actor.actor_has_tag('DistantStars.Lighting.PostProcess'):
        if actor.actor_has_tag('DistantStars.OrbitalVisuals'): continue
        settings = actor.get_editor_property('settings')
        for key,value in {'override_lens_flare_intensity':True,'lens_flare_intensity':.08,
                          'override_lens_flare_threshold':True,'lens_flare_threshold':8.}.items():
            settings.set_editor_property(key,value)
        actor.set_editor_property('settings',settings)
        actor.set_editor_property('tags', list(actor.tags) + ['DistantStars.OrbitalVisuals'])
        changed = True
if changed: level.save_current_level()
unreal.log_warning('ORBITAL_VISUALS_READY')
