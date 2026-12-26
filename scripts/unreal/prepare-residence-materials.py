"""Explicit native material authoring; run once per semantic version, preserve subsequent edits."""
import json
from pathlib import Path
import unreal

edit = unreal.MaterialEditingLibrary
library = unreal.EditorAssetLibrary
content = Path(unreal.Paths.project_content_dir()).resolve()
source = json.loads((content / 'SceneData/material-semantics.json').read_text())

for name in ['M_SceneLit', 'M_SceneUnlit', 'M_SceneGlass', 'M_SceneUnlitGlass']:
    material = unreal.load_asset('/Game/Materials/' + name)
    if library.get_metadata_tag(material, 'DistantStars.NativeMaterial') == '1':
        continue
    material.set_editor_property('two_sided', False)
    if material.get_editor_property('blend_mode') == unreal.BlendMode.BLEND_OPAQUE:
        material.set_editor_property('used_with_nanite', True)
    library.set_metadata_tag(material, 'DistantStars.NativeMaterial', '1')
    edit.recompile_material(material)
    library.save_loaded_asset(material)

# The facade is a solid five-face building shell, not alpha-cutout foliage or a decal.
# Keep opaque early-Z; restore the lost pane mask, roof exclusion and filtered window coverage.
facade_path = '/Game/Materials/M_FacadeLit'
if not library.does_asset_exist(facade_path):
    material = library.duplicate_asset('/Game/Materials/M_SceneLit', facade_path)
    cursor = [0]
    def node(kind, **props):
        result = edit.create_material_expression(material, kind, 2000 + cursor[0] % 5 * 240, 1400 + cursor[0] // 5 * 220)
        cursor[0] += 1
        for key, value in props.items(): result.set_editor_property(key, value)
        return result
    def connect(source, dest, pin, output=''):
        if not edit.connect_material_expressions(source, output, dest, pin): raise RuntimeError('Facade pin: ' + pin)
    def custom(code, inputs, scalar=False):
        pins = []
        for name in inputs:
            pin = unreal.CustomInput(); pin.set_editor_property('input_name', name); pins.append(pin)
        result = node(unreal.MaterialExpressionCustom, code=code, inputs=pins,
                      output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT1 if scalar else unreal.CustomMaterialOutputType.CMOT_FLOAT3)
        for name, value in inputs.items(): connect(value, result, name)
        return result
    def interpolator(source):
        result = node(unreal.MaterialExpressionVertexInterpolator); connect(source, result, 'VS'); return result
    scale = node(unreal.MaterialExpressionPerInstanceCustomData3Vector, data_index=3, const_default_value=unreal.LinearColor(1,1,1,1))
    position = node(unreal.MaterialExpressionMultiply)
    connect(node(unreal.MaterialExpressionPreSkinnedPosition), position, 'A'); connect(scale, position, 'B')
    position = interpolator(position)
    normal = interpolator(node(unreal.MaterialExpressionPreSkinnedNormal))
    seed = interpolator(node(unreal.MaterialExpressionPerInstanceRandom))
    mask = custom('''float wall = 1. - step(.5, abs(N.z));
        float2 metres = float2(abs(N.y) > .5 ? -P.x : P.y, P.z) / 100.;
        float2 cells = metres / float2(2.7, 4.2), pane = frac(cells);
        float glass = smoothstep(.035,.065,pane.x) * (1.-smoothstep(.935,.965,pane.x));
        glass *= smoothstep(.18,.22,pane.y) * (1.-smoothstep(.97,.995,pane.y));
        glass *= smoothstep(.008,.019,abs(pane.x-.5));
        float detail = 1.-smoothstep(.2,.6,max(fwidth(cells.x),fwidth(cells.y)));
        return float3(lerp(.66,glass,detail),wall,Seed);''', dict(P=position,N=normal,Seed=seed))
    for prop, code in [
        (unreal.MaterialProperty.MP_BASE_COLOR, 'return lerp(float3(.033,.038,.041), Value, Mask.y);'),
        (unreal.MaterialProperty.MP_EMISSIVE_COLOR, 'return Value * Mask.x * Mask.y * (.55 + .65 * Mask.z);'),
    ]:
        old = edit.get_material_property_input_node(material, prop)
        new = custom(code, dict(Value=old,Mask=mask))
        edit.connect_material_property(new, '', prop)
    rough = custom('return lerp(.96,lerp(.82,.34 + .055*Mask.z,Mask.x),Mask.y);', dict(Mask=mask), True)
    metal = custom('return lerp(.18,.02,Mask.x)*Mask.y;', dict(Mask=mask), True)
    edit.connect_material_property(rough,'',unreal.MaterialProperty.MP_ROUGHNESS)
    edit.connect_material_property(metal,'',unreal.MaterialProperty.MP_METALLIC)
    edit.recompile_material(material); library.save_loaded_asset(material)

report = []
for record in source['materials']:
    instance = unreal.load_asset(f"/Game/Residence/Materials/MI_{record['id']:03d}")
    if instance and library.get_metadata_tag(instance, 'DistantStars.Pattern') == 'city-lake-v1' and library.get_metadata_tag(instance, 'DistantStars.WaterDielectric') != '1':
        edit.set_material_instance_scalar_parameter_value(instance, 'Metalness', 0.)
        library.set_metadata_tag(instance, 'DistantStars.WaterDielectric', '1')
        edit.update_material_instance(instance); library.save_loaded_asset(instance)
    if not instance or library.get_metadata_tag(instance, 'DistantStars.NativeMaterial') == '1':
        continue
    overrides = instance.get_editor_property('base_property_overrides')
    overrides.set_editor_property('override_two_sided', True)
    overrides.set_editor_property('two_sided', record['side'] == 2)
    instance.set_editor_property('base_property_overrides', overrides)
    edit.set_material_instance_scalar_parameter_value(instance, 'NormalStrength', record['normalStrength'])
    if record.get('projection') == 'facade':
        edit.set_material_instance_parent(instance, unreal.load_asset(facade_path))
    # These are opaque architectural glazing over a solid shell. Dielectric reflectance,
    # smoothness and tint produce glass without another giant translucent geometry pass.
    if record['name'].startswith('KB3D_NEC_Glass'):
        edit.set_material_instance_scalar_parameter_value(instance, 'Metalness', 0.)
        edit.set_material_instance_scalar_parameter_value(instance, 'Roughness', .16)
        edit.set_material_instance_scalar_parameter_value(instance, 'NormalStrength', .12)
    if library.get_metadata_tag(instance, 'DistantStars.Pattern'):
        edit.set_material_instance_vector_parameter_value(instance, 'SurfaceTint', unreal.LinearColor(*record['color'],1))
    for usage in [unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES, unreal.MaterialUsage.MATUSAGE_NANITE]:
        # Avoid compilation at first visible use (and absent permutations in a cooked package).
        if usage != unreal.MaterialUsage.MATUSAGE_NANITE or record['opacity'] == 1:
            edit.set_material_usage_override(instance, usage, True, True)
    library.set_metadata_tag(instance, 'DistantStars.NativeMaterial', '1')
    library.set_metadata_tag(instance, 'DistantStars.SemanticName', record['name'])
    edit.update_material_instance(instance); library.save_loaded_asset(instance)
    report.append(dict(asset=instance.get_path_name(),name=record['name'],twoSided=record['side']==2,normalStrength=record['normalStrength']))

# glTF packs roughness in G, metalness in B; both must be sampled in linear space.
for record in source['materials']:
    for slot in ['roughnessMap','metalnessMap']:
        if slot not in record: continue
        texture = unreal.load_asset('/Game/Textures/Residence/T_' + Path(record[slot]).stem.replace('-','_') + '_linear')
        if texture.get_editor_property('srgb'):
            texture.set_editor_property('srgb', False); library.save_loaded_asset(texture)
output = Path(unreal.Paths.project_saved_dir()) / 'Review/material-authoring.json'
if report:
    output.write_text(json.dumps(report,indent=2))
unreal.log_warning(f'RESIDENCE_MATERIALS: {len(report)} instances updated')
