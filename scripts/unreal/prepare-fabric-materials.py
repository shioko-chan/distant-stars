"""Constrain legacy instance colours and keep facade metres after HISM resizing.

The six stored custom floats remain untouched. Decorative RGB is clamped at the
material boundary; structural and window colours do not consume instance RGB.
"""
import json
from pathlib import Path
import runpy
import sys
import unreal

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import cinematic_urbanism_layout as layout
Graph=runpy.run_path(str(HERE/'material-graph.py'))['Graph']
edit,library=unreal.MaterialEditingLibrary,unreal.EditorAssetLibrary
TAG='DistantStars.FabricMaterials'
changed=[]


def consumers(material,source,nodes):
    result=[]
    for node in nodes:
        inputs=list(edit.get_inputs_for_material_expression(material,node))
        names=list(edit.get_material_expression_input_names(node))
        if len(inputs)!=len(names):raise RuntimeError('Material pin reflection mismatch: '+node.get_name())
        result.extend((node,name) for name,value in zip(names,inputs) if value==source)
    return result


def custom_indices(material,node,seen=None):
    seen=set() if seen is None else seen
    if not node or node in seen:return set()
    seen.add(node)
    if isinstance(node,unreal.MaterialExpressionPerInstanceCustomData):
        return {node.get_editor_property('data_index')}
    result=set()
    for value in edit.get_inputs_for_material_expression(material,node):result|=custom_indices(material,value,seen)
    return result


def save(asset):
    library.set_metadata_tag(asset,TAG,'1')
    if isinstance(asset,unreal.Material):
        edit.delete_unused_expressions(asset)
        edit.recompile_material(asset)
    if not library.save_loaded_asset(asset):raise RuntimeError('Cannot save fabric material '+asset.get_path_name())
    changed.append(asset.get_path_name())


for name in ('M_SceneLit','M_SceneUnlit','M_SceneGlass','M_SceneUnlitGlass','M_FacadeLit'):
    material=unreal.load_asset('/Game/Materials/'+name)
    if not material:raise RuntimeError('Missing existing scene material '+name)
    if library.get_metadata_tag(material,TAG)=='1':continue
    nodes=list(edit.get_material_expressions(material))
    tints=[n for n in nodes if isinstance(n,unreal.MaterialExpressionVertexInterpolator)
           and custom_indices(material,n)=={0,1,2}]
    if len(tints)!=1:raise RuntimeError('Expected one semantic RGB interpolator in '+name)
    links=consumers(material,tints[0],nodes)
    if len(links)<2:raise RuntimeError('Expected base and emissive tint consumers in '+name)
    g=Graph(name);g.cursor=len(nodes)+3
    colour=g.custom('return lerp(float3(1.,1.,1.),clamp(Tint,0.,1.6),saturate(Decorative));',
                    dict(Tint=tints[0],Decorative=g.scalar('DecorativeInstanceColor',0.)))
    for node,pin in links:g.connect(colour,node,pin)
    if name=='M_FacadeLit':
        world=g.node(unreal.MaterialExpressionWorldPosition)
        normal=g.node(unreal.MaterialExpressionVertexNormalWS)
        projected=[n for n in nodes if isinstance(n,unreal.MaterialExpressionCustom)
                   and ('horizontal / 2160.' in n.get_editor_property('code') or 'horizontal / 8640.' in n.get_editor_property('code'))]
        if len(projected)!=2:raise RuntimeError('Legacy facade projections changed; inspect before rewriting')
        for node in projected:
            emission='8640.' in node.get_editor_property('code')
            pins=list(node.get_editor_property('inputs'))
            for key in ('WorldCm','WorldNormal'):
                pin=unreal.CustomInput();pin.set_editor_property('input_name',key);pins.append(pin)
            node.set_editor_property('inputs',pins)
            g.connect(world,node,'WorldCm');g.connect(normal,node,'WorldNormal')
            code='''float3 p=float3(WorldCm.y,WorldCm.z,-WorldCm.x)*.01;
float3 n=float3(WorldNormal.y,WorldNormal.z,-WorldNormal.x);
float theta=atan2(p.x,15000.-p.y),h=15000.-length(p.xy-float2(0.,15000.));
float horizontal=abs(dot(n.xy,float2(cos(theta),sin(theta))))>.5?p.z:theta*15000.;
'''
            # Eight windows/floors in the base atlas, thirty-two in its light atlas.
            # This remains 2.7 m / 4.2 m after height edits, without changing data 3–5.
            code+=('return float2(horizontal/86.4,-(h+240.)/134.4);' if emission else
                   'return float2(horizontal/21.6,-(h+240.)/33.6);')
            node.set_editor_property('code',code)
        patterns=[n for n in nodes if isinstance(n,unreal.MaterialExpressionCustom)
                  and 'DS_CinematicFacade(' in n.get_editor_property('code')]
        if len(patterns)!=1:raise RuntimeError('Missing cinematic facade occupancy node')
        normal_pixel=g.node(unreal.MaterialExpressionVertexInterpolator);g.connect(normal,normal_pixel,'VS')
        g.connect(world,patterns[0],'Position');g.connect(normal_pixel,patterns[0],'Normal')
        emissions=[n for n in nodes if isinstance(n,unreal.MaterialExpressionVectorParameter)
                   and str(n.get_editor_property('parameter_name'))=='Emission']
        if len(emissions)!=1:raise RuntimeError('Missing legacy window emission parameter')
        links=consumers(material,emissions[0],nodes)
        temperature=g.custom('return clamp(K,2700.,4200.);',dict(K=g.scalar('WindowKelvin',3300.)),1)
        tint=g.node(unreal.MaterialExpressionBlackBody);g.connect(temperature,tint,'Temp')
        neutral=g.custom('''float3 weights=float3(.2126,.7152,.0722);
return Tint/max(dot(Tint,weights),.0001)*max(dot(Value,weights),0.);''',dict(Value=emissions[0],Tint=tint))
        for node,pin in links:g.connect(neutral,node,pin)
    save(material)

scene=json.loads(Path(unreal.Paths.project_content_dir(),'SceneData/residence.json').read_text())
decorative={m for mesh in scene['meshes']
            if mesh['name'] in ('neon','advert') or any(s in mesh['name'].lower() for s in ('cloth','fabric','curtain','cushion'))
            for m in mesh['materials']}
for record in scene['materials']:
    path='/Game/Residence/Materials/MI_%03d'%record['id']
    instance=unreal.load_asset(path)
    if not isinstance(instance,unreal.MaterialInstanceConstant):continue
    parent=instance.get_editor_property('parent')
    if not parent or library.get_metadata_tag(parent,TAG)!='1':continue
    value=1. if record['id'] in decorative else 0.
    if abs(edit.get_material_instance_scalar_parameter_value(instance,'DecorativeInstanceColor')-value)>.00001:
        edit.set_material_instance_scalar_parameter_value(instance,'DecorativeInstanceColor',value)
        edit.update_material_instance(instance);save(instance)
# Pale ceramic cladding distinguishes the six-type landmark silhouettes in
# daylight. This is a reflectance change, not extra emissive window energy.
landmark=unreal.load_asset('/Game/Cinematic/Urbanism/Materials/MI_UrbanLandmarkArch')
if not landmark:raise RuntimeError('Missing authored LandmarkArch material')
current=edit.get_material_instance_vector_parameter_value(landmark,'Tint')
if max(abs(a-b) for a,b in zip((current.r,current.g,current.b),layout.LANDMARK_CLADDING))>.00001:
    edit.set_material_instance_vector_parameter_value(landmark,'Tint',unreal.LinearColor(*layout.LANDMARK_CLADDING,1.))
    edit.update_material_instance(landmark);save(landmark)
if changed:
    Path(unreal.Paths.project_saved_dir(),'Review/fabric-materials.json').write_text(json.dumps(
        dict(schema=1,changed=changed,stored_custom_data_modified=False,decorative_rgb_cap=1.6,
             structural_instance_rgb=False,window_kelvin=[2700,4200],legacy_window_width_m=2.7,legacy_floor_height_m=4.2),indent=2)+'\n')
unreal.log_warning('FABRIC_MATERIALS: '+(', '.join(changed) if changed else 'unchanged'))
