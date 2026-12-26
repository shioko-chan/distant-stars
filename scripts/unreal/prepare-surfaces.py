"""Seed editable native surface materials. Existing graphs/parameters are preserved."""
import unreal

assets = unreal.AssetToolsHelpers.get_asset_tools()
edit = unreal.MaterialEditingLibrary
library = unreal.EditorAssetLibrary

SURFACES = {
    'M_HabitatCapInner': ('CAP_INNER', 1., 0., 250.),
    'M_HabitatHull': ('HULL', .5, .55, 600.),
    'M_Park': ('PARK', .95, 0., 80.),
    'M_Lake': ('LAKE', .12, 0., 80.),
    'M_Farm': ('FARM', .9, 0., 80.),
    'M_VerticalFarm': ('VERTICAL_FARM', .3, .3, 120.),
}

for name, (function, roughness, metallic, nits) in SURFACES.items():
    if library.does_asset_exist('/Game/Materials/' + name):
        continue
    material = assets.create_asset(name, '/Game/Materials', unreal.Material, unreal.MaterialFactoryNew())
    material.set_editor_property('two_sided', False)
    material.set_editor_property('used_with_instanced_static_meshes', True)
    material.set_editor_property('used_with_nanite', True)
    cursor = [0]

    def node(kind, **properties):
        result = edit.create_material_expression(material, kind, (cursor[0] % 6) * 240, (cursor[0] // 6) * 220)
        cursor[0] += 1
        for key, value in properties.items():
            result.set_editor_property(key, value)
        return result

    def connect(source, target, pin, output=''):
        if not edit.connect_material_expressions(source, output, target, pin):
            raise RuntimeError('Cannot connect surface pin: ' + pin)

    def scalar(name, value):
        return node(unreal.MaterialExpressionScalarParameter, parameter_name=name, default_value=value, group='Surface')

    def vector(name, value):
        return node(unreal.MaterialExpressionVectorParameter, parameter_name=name, default_value=unreal.LinearColor(*value), group='Surface')

    def custom(code, inputs, output=unreal.CustomMaterialOutputType.CMOT_FLOAT3, glow=False):
        pins = []
        for key in inputs:
            pin = unreal.CustomInput(); pin.set_editor_property('input_name', key); pins.append(pin)
        properties = dict(code=code, inputs=pins, output_type=output,
                          include_file_paths=['/Project/HabitatSurfaces.ush'])
        if glow:
            extra = unreal.CustomOutput()
            extra.set_editor_property('output_name', 'Glow')
            extra.set_editor_property('output_type', unreal.CustomMaterialOutputType.CMOT_FLOAT3)
            properties['additional_outputs'] = [extra]
        result = node(unreal.MaterialExpressionCustom, **properties)
        for key, source in inputs.items():
            connect(source, result, key)
        return result

    def product(a, b, output=''):
        result = node(unreal.MaterialExpressionMultiply)
        connect(a, result, 'A', output); connect(b, result, 'B')
        return result

    # Interpolate local attributes from the vertex stage; convert UE cm/Z-up to source metres/Y-up.
    position = node(unreal.MaterialExpressionVertexInterpolator)
    connect(node(unreal.MaterialExpressionPreSkinnedPosition), position, 'VS')
    normal = node(unreal.MaterialExpressionVertexInterpolator)
    connect(node(unreal.MaterialExpressionPreSkinnedNormal), normal, 'VS')
    uv = product(node(unreal.MaterialExpressionTextureCoordinate), scalar('PatternScale', 1.))
    edge = node(unreal.MaterialExpressionTextureCoordinate, coordinate_index=1)
    time = node(unreal.MaterialExpressionTime)
    pattern = custom(f'return DS_{function}(UV, float3(Position.y, Position.z, -Position.x) / 100., '
                     'float3(Normal.y, Normal.z, -Normal.x), Edge.x, Time, LightFraction, WarmTint, CoolTint, Glow);',
                     dict(UV=uv, Position=position, Normal=normal, Edge=edge, Time=time,
                          LightFraction=scalar('LightFraction', 1.), WarmTint=vector('WarmTint', (1., .72, .42, 1.)),
                          CoolTint=vector('CoolTint', (.55, .8, 1., 1.))), glow=True)
    base = product(pattern, vector('SurfaceTint', (1., 1., 1., 1.)))
    edit.connect_material_property(base, '', unreal.MaterialProperty.MP_BASE_COLOR)
    glow = product(pattern, scalar('SurfaceNits', nits), 'Glow')
    edit.connect_material_property(glow, '', unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    edit.connect_material_property(scalar('Roughness', roughness), '', unreal.MaterialProperty.MP_ROUGHNESS)
    edit.connect_material_property(scalar('Metalness', metallic), '', unreal.MaterialProperty.MP_METALLIC)
    if function == 'LAKE':
        waves = custom('return DS_WaterNormal(UV, Time, Strength);',
                       dict(UV=uv, Time=time, Strength=scalar('WaveNormalStrength', .12)))
        edit.connect_material_property(waves, '', unreal.MaterialProperty.MP_NORMAL)
        # F0=((1.333-1)/(1.333+1))^2; UE Specular scales F0 by .08.
        edit.connect_material_property(scalar('Specular', .255), '', unreal.MaterialProperty.MP_SPECULAR)
    edit.recompile_material(material)
    library.save_loaded_asset(material)
unreal.log('DISTANT_STARS_SURFACE_MATERIALS_READY')
