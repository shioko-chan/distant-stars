"""One-time, non-destructive addition of CC0 near-field ground detail to native graphs."""
import json
from pathlib import Path
import unreal

edit = unreal.MaterialEditingLibrary
library = unreal.EditorAssetLibrary
assets = unreal.AssetToolsHelpers.get_asset_tools()
root = Path(__file__).resolve().parents[2] / 'asset-sources/surfaces'
manifest = json.loads((root / 'manifest.json').read_text())
for material_name, asset_name, metres in [('M_Park', 'aerial_grass_rock', 15.), ('M_Farm', 'brown_mud_leaves_01', 1.3)]:
    material = unreal.load_asset('/Game/Materials/' + material_name)
    revision=asset_name+'-emission-v2'
    if library.get_metadata_tag(material,'DistantStars.GroundDetail') == revision: continue
    existing_detail=library.get_metadata_tag(material,'DistantStars.GroundDetail') == asset_name
    textures = {}
    for slot in ['diff', 'nor_gl', 'rough']:
        record = next(f for f in manifest['files'] if f['asset'] == asset_name and f['slot'] == slot)
        destination = f'/Game/Textures/Surfaces/T_{asset_name}_{slot}'
        if not library.does_asset_exist(destination):
            task = unreal.AssetImportTask()
            task.filename = str(root / record['path'])
            task.destination_path, task.destination_name = destination.rsplit('/', 1)
            task.automated, task.replace_existing, task.save = True, False, False
            assets.import_asset_tasks([task])
            texture = unreal.load_asset(destination)
            if not texture:
                raise RuntimeError('Missing ground texture: ' + destination)
            texture.set_editor_property('srgb', slot == 'diff')
            texture.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_NORMALMAP if slot == 'nor_gl'
                                        else unreal.TextureCompressionSettings.TC_MASKS if slot == 'rough' else unreal.TextureCompressionSettings.TC_DEFAULT)
            texture.set_editor_property('flip_green_channel', slot == 'nor_gl')
            texture.set_editor_property('never_stream', False)
            library.save_loaded_asset(texture)
        textures[slot] = unreal.load_asset(destination)
    cursor = [0]
    def node(kind, **props):
        result = edit.create_material_expression(material, kind, 1800 + cursor[0] % 5 * 220, 1800 + cursor[0] // 5 * 200)
        cursor[0] += 1
        for key, value in props.items():
            result.set_editor_property(key, value)
        return result
    def connect(source, dest, pin, output=''):
        if not edit.connect_material_expressions(source, output, dest, pin):
            raise RuntimeError('Cannot connect ground detail: ' + pin)
    def parameter(name, value):
        return node(unreal.MaterialExpressionScalarParameter, parameter_name=name, default_value=value, group='Ground detail')
    def custom(code, inputs, output=unreal.CustomMaterialOutputType.CMOT_FLOAT3):
        pins = []
        for name in inputs:
            pin = unreal.CustomInput(); pin.set_editor_property('input_name', name); pins.append(pin)
        result = node(unreal.MaterialExpressionCustom, code=code, inputs=pins, output_type=output)
        for name, source in inputs.items():
            connect(source, result, name)
        return result
    uv = custom('return UV / max(Metres, .01);', dict(UV=node(unreal.MaterialExpressionTextureCoordinate), Metres=parameter('DetailTileMetres', metres)), unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    fade = custom('return 1. - smoothstep(2000., max(2100., Distance * 100.), Depth);',
                  dict(Depth=node(unreal.MaterialExpressionPixelDepth), Distance=parameter('DetailFadeMetres', 80.)), unreal.CustomMaterialOutputType.CMOT_FLOAT1)
    samples = {}
    for slot in textures:
        sample = node(unreal.MaterialExpressionTextureSampleParameter2D, parameter_name='Detail_' + slot, texture=textures[slot],
                      sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL if slot == 'nor_gl'
                      else unreal.MaterialSamplerType.SAMPLERTYPE_MASKS if slot == 'rough' else unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
        connect(uv, sample, 'UVs'); samples[slot] = sample
    # These large surfaces retain the source's self-lit canopy / grow-light approximation.
    # Apply albedo detail to that radiance too, otherwise emission hides all near-field texture
    # inside the shadowed cylinder. Geometric normals still affect real direct and indirect light.
    emission = edit.get_material_property_input_node(material, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    detailed_emission = custom('return Emission * lerp(1., clamp(Detail * 3., .3, 1.8), saturate(Fade * Strength));',
                              dict(Emission=emission, Detail=samples['diff'], Fade=fade, Strength=parameter('DetailColorStrength', .45)))
    edit.connect_material_property(detailed_emission, '', unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    if not existing_detail:
        previous = edit.get_material_property_input_node(material, unreal.MaterialProperty.MP_BASE_COLOR)
        base = custom('return Base * lerp(1., clamp(Detail * 3., .3, 1.8), saturate(Fade * Strength));',
                      dict(Base=previous, Detail=samples['diff'], Fade=fade, Strength=parameter('DetailColorStrength', .45)))
        edit.connect_material_property(base, '', unreal.MaterialProperty.MP_BASE_COLOR)
        normal = custom('return normalize(lerp(float3(0,0,1), Normal, saturate(Fade * Strength)));',
                        dict(Normal=samples['nor_gl'], Fade=fade, Strength=parameter('DetailNormalStrength', .5)))
        edit.connect_material_property(normal, '', unreal.MaterialProperty.MP_NORMAL)
        old_roughness = edit.get_material_property_input_node(material, unreal.MaterialProperty.MP_ROUGHNESS)
        roughness = custom('return lerp(Roughness, clamp(Detail.r, .45, 1.), Fade);',
                           dict(Roughness=old_roughness, Detail=samples['rough'], Fade=fade), unreal.CustomMaterialOutputType.CMOT_FLOAT1)
        edit.connect_material_property(roughness, '', unreal.MaterialProperty.MP_ROUGHNESS)
    library.set_metadata_tag(material, 'DistantStars.GroundDetail', revision)
    edit.recompile_material(material)
    library.save_loaded_asset(material)
unreal.log('DISTANT_STARS_GROUND_DETAIL_READY')
