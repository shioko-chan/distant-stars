"""Filter subpixel rail highlights without moving or deleting transit geometry."""
import json
import os
from pathlib import Path
import runpy
import unreal

ROOT='/Game/Cinematic/Fabric'
TAG='DistantStars.FarTransit'
VERSION='2'
library,edit=unreal.EditorAssetLibrary,unreal.MaterialEditingLibrary
Graph=runpy.run_path(str(Path(__file__).with_name('material-graph.py')))['Graph']
class OwnedGraph(Graph):
    def __init__(self,material):self.material,self.cursor=material,len(edit.get_material_expressions(material))+3
scene=json.loads(Path(unreal.Paths.project_content_dir(),'SceneData/residence.json').read_text())
meshes={m['id']:m for m in scene['meshes'] if m['name'].startswith('rail-')}
materials={}
changed=[]
def save(asset):
    library.set_metadata_tag(asset,TAG,VERSION)
    if not library.save_loaded_asset(asset):raise RuntimeError('Cannot save far transit '+asset.get_path_name())
    changed.append(asset.get_path_name())
for index in sorted({i for m in meshes.values() for i in m['materials']}):
    original=unreal.load_asset('/Game/Residence/Materials/MI_%03d'%index)
    parent=original.get_editor_property('parent')
    name=parent.get_name()+'_FarTransit';path=ROOT+'/Materials/'+name
    material=unreal.load_asset(path) if library.does_asset_exist(path) else None
    existed=bool(material)
    if material and library.get_metadata_tag(material,TAG) not in ('1',VERSION):raise RuntimeError('Unowned far transit material')
    if not material:
        material=library.duplicate_asset(parent.get_path_name().split('.')[0],path)
        g=OwnedGraph(material)
        fade=g.custom('return 1.-smoothstep(8000.,12000.,length(WorldCm)*.01);',
            dict(WorldCm=g.node(unreal.MaterialExpressionWorldPosition)),1)
        for prop in ('BASE_COLOR','EMISSIVE_COLOR','METALLIC','SPECULAR','ROUGHNESS'):
            key=getattr(unreal.MaterialProperty,'MP_'+prop)
            previous=edit.get_material_property_input_node(material,key)
            if previous:
                code='return lerp(1.,Value,Fade);' if prop=='ROUGHNESS' else 'return Value*Fade;'
                node=g.custom(code,dict(Value=previous,Fade=fade),3 if prop in ('BASE_COLOR','EMISSIVE_COLOR') else 1)
                output=edit.get_material_property_input_node_output_name(material,key)
                if output:g.connect(previous,node,'Value',output)
                g.out(node,prop)
            elif prop=='SPECULAR':g.out(g.custom('return .5*Fade;',dict(Fade=fade),1),'SPECULAR')
        library.set_metadata_tag(material,TAG,'1')
    if library.get_metadata_tag(material,TAG)!=VERSION:
        if existed and os.environ.get('DS_FAR_TRANSIT_REBUILD')!='1':
            raise RuntimeError('Explicit DS_FAR_TRANSIT_REBUILD=1 required for an existing material revision')
        g=OwnedGraph(material)
        world=g.node(unreal.MaterialExpressionWorldPosition)
        sun=g.node(unreal.MaterialExpressionCollectionParameter,
            collection=unreal.load_asset('/Game/Materials/MPC_HabitatDaylight'),parameter_name='SunDirection')
        for prop in ('BASE_COLOR','EMISSIVE_COLOR'):
            node=edit.get_material_property_input_node(material,getattr(unreal.MaterialProperty,'MP_'+prop))
            if not node:continue
            if not isinstance(node,unreal.MaterialExpressionCustom) or node.get_editor_property('code')!='return Value*Fade;':
                raise RuntimeError('Far transit wrapper changed; inspect before updating')
            if prop=='BASE_COLOR':node.set_editor_property('code','return lerp(float3(.047,.050,.051),Value,Fade);')
            else:
                pins=list(node.get_editor_property('inputs'))
                for name in ('WorldCm','Sun'):
                    pin=unreal.CustomInput();pin.set_editor_property('input_name',name);pins.append(pin)
                node.set_editor_property('inputs',pins)
                g.connect(world,node,'WorldCm');g.connect(sun,node,'Sun')
                node.set_editor_property('code','''// Match unresolved painted transit surfaces to the same area-averaged
// facade illumination as the far city, avoiding black subpixel wire silhouettes.
float theta=atan2(WorldCm.y,1500000.-WorldCm.z);
float3 tangent=float3(0.,cos(theta),sin(theta));
float irradiance=78000.*(.24*abs(dot(tangent,normalize(Sun)))+.24*abs(normalize(Sun).x));
float3 farRadiance=float3(.18,.19,.19)*irradiance/3.14159265*float3(1.,.96,.91);
return lerp(farRadiance,Value,Fade);''')
        edit.recompile_material(material);save(material)
    path=ROOT+'/Materials/MI_FarTransit_'+str(index)
    instance=unreal.load_asset(path) if library.does_asset_exist(path) else None
    if instance and library.get_metadata_tag(instance,TAG) not in ('1',VERSION):raise RuntimeError('Unowned far transit instance')
    if not instance:
        instance=library.duplicate_asset(original.get_path_name().split('.')[0],path)
        edit.set_material_instance_parent(instance,material);edit.update_material_instance(instance);save(instance)
    materials[index]=instance
level=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
actors=unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
if not level.load_level('/Game/Maps/Residence'):raise RuntimeError('Cannot load Residence')
bindings=[];dirty=False
for actor in actors.get_all_level_actors():
    for component in actor.get_components_by_class(unreal.StaticMeshComponent):
        mesh=component.static_mesh
        if not mesh:continue
        path=mesh.get_path_name().split('.')[0]
        if not path.startswith('/Game/Residence/Meshes/SM_'):continue
        suffix=path.rsplit('_',1)[1]
        if not suffix.isdigit() or int(suffix) not in meshes:continue
        for slot,index in enumerate(meshes[int(suffix)]['materials']):
            desired=materials[index];current=component.get_material(slot)
            allowed=('/Game/Residence/Materials/MI_%03d'%index,desired.get_path_name().split('.')[0])
            if not current or current.get_path_name().split('.')[0] not in allowed:raise RuntimeError('Artist transit material override')
            if current!=desired:component.set_material(slot,desired);dirty=True
            bindings.append(dict(actor=actor.get_name(),component=component.get_name(),slot=slot,material=desired.get_path_name()))
if dirty and not level.save_current_level():raise RuntimeError('Cannot save far transit filtering')
if changed or dirty:
    Path(unreal.Paths.project_saved_dir(),'Review/far-transit.json').write_text(json.dumps(
        dict(schema=1,changed=changed,bindings=bindings,fade_metres=[8000,12000],geometry_unchanged=True),indent=2)+'\n')
unreal.log_warning('FAR_TRANSIT: '+('updated' if changed or dirty else 'unchanged'))
