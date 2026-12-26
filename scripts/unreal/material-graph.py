"""Small graph-building helpers shared by the explicit visual authoring commands."""
import unreal

edit = unreal.MaterialEditingLibrary
library = unreal.EditorAssetLibrary

class Graph:
    def __init__(self, name, reset=False):
        self.material = unreal.load_asset('/Game/Materials/' + name)
        if not self.material:
            self.material = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, '/Game/Materials', unreal.Material, unreal.MaterialFactoryNew())
        elif reset:
            edit.delete_all_material_expressions(self.material)
        self.cursor = 0

    def node(self, kind, **props):
        result = edit.create_material_expression(self.material, kind, self.cursor % 7 * 240, self.cursor // 7 * 220)
        self.cursor += 1
        for key, value in props.items(): result.set_editor_property(key, value)
        return result

    def connect(self, source, target, pin, output=''):
        if not edit.connect_material_expressions(source, output, target, pin):
            raise RuntimeError(f'Material connection failed: {target.get_name()}.{pin}')

    def scalar(self, name, value):
        return self.node(unreal.MaterialExpressionScalarParameter, parameter_name=name, default_value=value)

    def vector(self, name, value):
        return self.node(unreal.MaterialExpressionVectorParameter, parameter_name=name, default_value=unreal.LinearColor(*value, 1))

    def custom(self, code, inputs, dimensions=3):
        pins = []
        for name in inputs:
            pin = unreal.CustomInput(); pin.set_editor_property('input_name', name); pins.append(pin)
        result = self.node(unreal.MaterialExpressionCustom, code=code, inputs=pins,
                           output_type=getattr(unreal.CustomMaterialOutputType, f'CMOT_FLOAT{dimensions}'))
        for name, source in inputs.items(): self.connect(source, result, name)
        return result

    def texture(self, name, path, uv=None, sampler=unreal.MaterialSamplerType.SAMPLERTYPE_COLOR):
        texture = unreal.load_asset(path)
        if not texture: raise RuntimeError('Missing texture: ' + path)
        result = self.node(unreal.MaterialExpressionTextureSampleParameter2D, parameter_name=name, texture=texture, sampler_type=sampler)
        if uv: self.connect(uv, result, 'UVs')
        return result

    def out(self, expression, prop):
        if not edit.connect_material_property(expression, '', getattr(unreal.MaterialProperty, 'MP_' + prop)):
            raise RuntimeError('Material output failed: ' + prop)

    def save(self, tag, version='1'):
        library.set_metadata_tag(self.material, tag, version)
        edit.recompile_material(self.material)
        library.save_loaded_asset(self.material)
