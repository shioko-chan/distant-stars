"""Collapse distant complete buildings and author a masked, low-frequency city shell.

Every old HISM index, instance count and custom datum is preserved. The pending
journal is flushed before any asset or map mutation, and is completed only after
the map saves. No original actor or imported mesh is deleted or reimported.
"""
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import runpy
import struct
import sys

import unreal

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import cinematic_urbanism_layout as layout

ROOT='/Game/Cinematic/Fabric'
TAG='DistantStars.CityFabric'
VERSION='1'
project=HERE.parents[1]
saved=Path(unreal.Paths.project_saved_dir()).resolve()
plan=json.loads((saved/'Urbanism/fabric-plan.json').read_text())
plan_hash=hashlib.sha256(json.dumps(plan,sort_keys=True).encode()).hexdigest()
journal=saved/'Review/city-fabric-recovery.json'
report_path=saved/'Review/city-fabric.json'
library,edit=unreal.EditorAssetLibrary,unreal.MaterialEditingLibrary
actors=unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
level=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
asset_tools=unreal.AssetToolsHelpers.get_asset_tools()


def atomic(path,value):
    temporary=path.with_name(path.name+'.'+str(os.getpid())+'.tmp')
    path.parent.mkdir(parents=True,exist_ok=True)
    with temporary.open('w') as handle:
        json.dump(value,handle,indent=2);handle.flush();os.fsync(handle.fileno())
    os.replace(temporary,path)


def native_transform(record):
    p,q,s=(record[k] for k in ('position','rotation','scale'))
    result=unreal.Transform(location=unreal.Vector(*layout.native(p)),scale=unreal.Vector(s[2],s[0],s[1]))
    # Transform's convenience constructor takes Euler angles. Direct assignment
    # preserves the imported quaternion at the ring-side gimbal singularity.
    result.rotation=unreal.Quat(q[2],-q[0],-q[1],q[3])
    return result


def values(t):
    p,q,s=t.translation,t.rotation,t.scale3d
    return [float(v) for v in (p.x,p.y,p.z,q.x,q.y,q.z,q.w,s.x,s.y,s.z)]


def same(a,b):
    a,b=values(a),values(b)
    return max(abs(x-y) for x,y in zip(a[:3],b[:3]))<1.2 and abs(sum(x*y for x,y in zip(a[3:7],b[3:7])))>.9999999 and all(abs(x-y)<max(1.e-9,abs(y)*2.e-6) for x,y in zip(a[7:],b[7:]))


def custom_hash(component):
    data=list(component.get_editor_property('per_instance_sm_custom_data'))
    return hashlib.sha256(struct.pack('<%df'%len(data),*data)).hexdigest()


def claim(path,kind,factory):
    asset=unreal.load_asset(path) if library.does_asset_exist(path) else None
    if asset:
        if not isinstance(asset,kind) or library.get_metadata_tag(asset,TAG) not in (VERSION,'pending'):
            raise RuntimeError('Unowned fabric asset: '+path)
        return asset
    parent,name=path.rsplit('/',1)
    asset=asset_tools.create_asset(name,parent,kind,factory)
    if not asset: raise RuntimeError('Cannot create fabric asset: '+path)
    library.set_metadata_tag(asset,TAG,'pending')
    return asset


def save(asset):
    library.set_metadata_tag(asset,TAG,VERSION)
    if not library.save_loaded_asset(asset): raise RuntimeError('Cannot save '+asset.get_path_name())


def author_shell():
    Graph=runpy.run_path(str(HERE/'material-graph.py'))['Graph']
    class OwnedGraph(Graph):
        def __init__(self,material): self.material,self.cursor=material,0
    mask_path=ROOT+'/Textures/T_FabricLandMask'
    mask=unreal.load_asset(mask_path) if library.does_asset_exist(mask_path) else None
    if mask and library.get_metadata_tag(mask,TAG)!=VERSION: raise RuntimeError('Unowned land mask')
    task=unreal.AssetImportTask();task.filename=plan['land_mask']['path']
    task.destination_path=ROOT+'/Textures';task.destination_name='T_FabricLandMask'
    task.automated=True;task.replace_existing=bool(mask);task.save=False
    asset_tools.import_asset_tasks([task]);mask=unreal.load_asset(mask_path)
    if not mask: raise RuntimeError('Cannot import fabric land mask')
    mask.set_editor_property('srgb',False)
    mask.set_editor_property('compression_settings',unreal.TextureCompressionSettings.TC_MASKS)
    mask.set_editor_property('max_texture_size',2048);save(mask)
    material=claim(ROOT+'/Materials/M_FarCity',unreal.Material,unreal.MaterialFactoryNew())
    edit.delete_all_material_expressions(material)
    material.set_editor_property('blend_mode',unreal.BlendMode.BLEND_MASKED)
    material.set_editor_property('used_with_nanite',True)
    g=OwnedGraph(material)
    uv=g.node(unreal.MaterialExpressionTextureCoordinate)
    land=g.texture('LandUse',mask_path,uv,unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    density=g.node(unreal.MaterialExpressionComponentMask,r=False,g=False,b=False,a=True)
    g.connect(land,density,'',output='RGBA')
    road=g.texture('Roads','/Game/Cinematic/Urbanism/Textures/T_UrbanRoadMask',uv,unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    base=g.custom('''float2 m=UV*float2(94247.7796077,24000.);
float district=DS_DaylightNoise(m/1500.+float2(3.1,8.2));
float2 cells=m/float2(850.,650.),f=frac(cells),aa=max(fwidth(cells),.005);
float2 roof=smoothstep(.10-aa,.10+aa,f)*(1.-smoothstep(.86-aa,.86+aa,f));
float blocks=roof.x*roof.y;
float3 body=float3(.24,.26,.27)*(.56+.38*district+.18*blocks)*(.64+.36*Density);
return lerp(body,float3(.075,.09,.10),Road.r*.85);''',dict(UV=uv,Road=road,Density=density))
    base.set_editor_property('include_file_paths',['/Project/HabitatCinematic.ush'])
    g.out(g.custom('return Base*.26;',dict(Base=base)),'BASE_COLOR')
    sun=g.node(unreal.MaterialExpressionCollectionParameter,
        collection=unreal.load_asset('/Game/Materials/MPC_HabitatDaylight'),parameter_name='SunDirection')
    g.out(g.custom('''// An area average of unresolved sunlit vertical facades plus windows.
// The roof fraction remains lit normally, including broad structural shadows.
float theta=(UV.x-.5)*6.283185307;
float3 tangent=float3(0.,cos(theta),sin(theta));
float facadeIrradiance=78000.*(.24*abs(dot(tangent,normalize(Sun)))+.24*abs(normalize(Sun).x));
return Base*facadeIrradiance/3.14159265*float3(1.,.96,.91)
    +float3(1.,.73,.44)*1.2*(1.-Road.r);''',dict(Base=base,Road=road,UV=uv,Sun=sun)),'EMISSIVE_COLOR')
    g.out(g.scalar('Roughness',.92),'ROUGHNESS')
    g.out(g.custom('''float arc=(UV.x-.5)*94247.7796077,z=UV.y*24000.-3.5;
float distance=length(float2(30480.*sin(arc/30000.),z));
return step(8000.,distance)*(1.-saturate(Land.r+Land.g+Land.b));''',dict(UV=uv,Land=land),1),'OPACITY_MASK')
    edit.recompile_material(material);save(material)
    existing={a.get_actor_label():a for a in actors.get_all_level_actors() if a.actor_has_tag(TAG)}
    authored=[]
    # 48 subdivisions per eighth-ring match the preserved ground's 384 chords.
    for sector in range(8):
        for half in range(2):
            name=f'SM_FarCity_{sector}_{half}'
            x0=-layout.CIRCUMFERENCE/2+sector*layout.CIRCUMFERENCE/8
            z0=layout.AXIAL_MIN+half*12000.
            points=[];normals=[];uvs=[];triangles=[]
            for iz in range(64):
                for ix in range(48):
                    corners=[(x0+(ix+a)*layout.CIRCUMFERENCE/384,z0+(iz+b)*12000/64)
                             for a,b in ((0,0),(0,1),(1,1),(1,0))]
                    face=[layout.point(x,layout.GROUND+2.,z) for x,z in corners]
                    theta=(corners[0][0]+corners[2][0])/(2*layout.RADIUS)
                    normal=(-math.sin(theta),math.cos(theta),0.)
                    first=len(points);points.extend(face);normals.extend([normal]*4)
                    uvs.extend([((x+layout.CIRCUMFERENCE/2)/layout.CIRCUMFERENCE,(z-layout.AXIAL_MIN)/24000.) for x,z in corners])
                    triangles.extend(((first,first+1,first+2),(first,first+2,first+3)))
            origin=[(min(p[k] for p in points)+max(p[k] for p in points))/2 for k in range(3)]
            buffers=unreal.GeometryScriptSimpleMeshBuffers()
            buffers.set_editor_property('vertices',[unreal.Vector(*layout.native([p[k]-origin[k] for k in range(3)])) for p in points])
            buffers.set_editor_property('normals',[unreal.Vector(-n[2],n[0],n[1]) for n in normals])
            buffers.set_editor_property('uv0',[unreal.Vector2D(*uv) for uv in uvs])
            buffers.set_editor_property('triangles',[unreal.IntVector(*t) for t in triangles])
            dynamic,added=unreal.GeometryScript_MeshEdits.append_buffers_to_mesh(unreal.DynamicMesh(),buffers,material_id=0)
            if any(i<0 for i in unreal.GeometryScript_List.convert_index_list_to_array(added)):raise RuntimeError('Invalid far shell triangles')
            path=ROOT+'/Meshes/'+name
            mesh=unreal.load_asset(path) if library.does_asset_exist(path) else None
            if mesh:
                if library.get_metadata_tag(mesh,TAG)!=VERSION:raise RuntimeError('Unowned shell mesh')
            else:
                mesh=library.duplicate_asset('/Engine/BasicShapes/Plane',path)
                library.set_metadata_tag(mesh,TAG,'pending');library.save_loaded_asset(mesh)
            options=unreal.GeometryScriptCopyMeshToAssetOptions()
            options.set_editor_property('enable_recompute_tangents',True)
            options.set_editor_property('enable_recompute_normals',False)
            options.set_editor_property('replace_materials',True);options.set_editor_property('new_materials',[material])
            options.set_editor_property('apply_nanite_settings',True)
            settings=unreal.MeshNaniteSettings();settings.set_editor_property('enabled',True)
            options.set_editor_property('new_nanite_settings',settings)
            dynamic,outcome=unreal.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(dynamic,mesh,options,unreal.GeometryScriptMeshWriteLOD())
            if outcome!=unreal.GeometryScriptOutcomePins.SUCCESS:raise RuntimeError('Cannot write far shell mesh')
            mesh.set_editor_property('generate_mesh_distance_field',False);save(mesh)
            actor=existing.get(name)
            if not actor: actor=actors.spawn_actor_from_class(unreal.StaticMeshActor,unreal.Vector(*layout.native(origin)))
            actor.set_actor_label(name);actor.set_actor_location(unreal.Vector(*layout.native(origin)),False,False)
            actor.set_folder_path('Cinematic/Fabric');actor.set_editor_property('tags',[TAG])
            component=actor.static_mesh_component;component.set_static_mesh(mesh)
            component.set_mobility(unreal.ComponentMobility.STATIC)
            component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            component.set_editor_property('cast_shadow',False)
            authored.append(dict(actor=actor.get_name(),mesh=path,triangles=len(triangles),origin_source_m=origin))
    if set(existing)-{r['mesh'].rsplit('/',1)[1] for r in authored}:raise RuntimeError('Unexpected owned fabric actor')
    return authored


def main():
    for file,sha in plan['source_hashes'].items():
        if hashlib.sha256((project/file).read_bytes()).hexdigest()!=sha:raise RuntimeError('Source fingerprint drift: '+file)
    if hashlib.sha256(Path(plan['land_mask']['path']).read_bytes()).hexdigest()!=plan['land_mask']['sha256']:raise RuntimeError('Land mask drift')
    if not level.load_level('/Game/Maps/Residence'):raise RuntimeError('Cannot load Residence')
    previous=json.loads(journal.read_text()) if journal.exists() else None
    rebuild=os.environ.get('DS_CITY_FABRIC_REBUILD')=='1'
    owned=[a for a in actors.get_all_level_actors() if a.actor_has_tag(TAG)]
    if previous and previous.get('status')=='complete' and previous['plan_sha256']==plan_hash and owned and not rebuild:
        unreal.log_warning('CITY_FABRIC: unchanged');return
    if previous and (previous['plan_sha256']!=plan_hash or previous.get('status')!='complete') and not rebuild:
        raise RuntimeError('Changed or incomplete fabric plan; inspect recovery before explicit DS_CITY_FABRIC_REBUILD=1')
    if owned and not previous:raise RuntimeError('Missing fabric recovery journal')
    wanted={r['mesh'] for r in plan['instances']};batches={}
    for actor in actors.get_all_level_actors():
        for component in actor.get_components_by_class(unreal.InstancedStaticMeshComponent):
            mesh=component.static_mesh
            if not mesh:continue
            path=mesh.get_path_name().split('.')[0]
            if path.startswith('/Game/Residence/Meshes/SM_'):
                suffix=path.rsplit('_',1)[1]
                if suffix.isdigit() and int(suffix) in wanted:
                    if int(suffix) in batches:raise RuntimeError('Ambiguous old HISM '+path)
                    batches[int(suffix)]=component
    scene=json.loads((project/'unreal/Content/SceneData/residence.json').read_text())
    expected_counts={key:0 for key in wanted}
    for instance in scene['instances']:
        if instance['mesh'] in wanted and not instance.get('motion'):expected_counts[instance['mesh']]+=1
    custom={};counts={};originals=[]
    for key,batch in batches.items():
        counts[key]=batch.get_instance_count()
        if counts[key]!=expected_counts[key]:raise RuntimeError('HISM count drift: '+str(key))
        custom[key]=custom_hash(batch)
    for record in plan['instances']:
        batch=batches.get(record['mesh'])
        if not batch:raise RuntimeError('Missing original batch '+str(record['mesh']))
        actual=batch.get_instance_transform(record['index'],world_space=True)
        if not same(actual,native_transform(record['source'])) and not (previous and same(actual,native_transform(record['target']))):
            raise RuntimeError('Original instance differs from binding '+json.dumps(dict(
                global_index=record['global_index'],actual=values(actual),expected=values(native_transform(record['source'])))))
        originals.append(dict(global_index=record['global_index'],mesh=record['mesh'],index=record['index'],
                              native_before=values(actual),source=record['source'],target=record['target'],mode=record['mode']))
    recovery=dict(schema=1,status='pending',plan_sha256=plan_hash,instances=originals,counts=counts,
                  custom_data_sha256=custom,source_hashes=plan['source_hashes'],prior_actor_count=len(actors.get_all_level_actors()))
    if previous: recovery['instances']=previous['instances']
    atomic(journal,recovery)
    authored=author_shell()
    last={}
    for record in plan['instances']:
        batch=batches[record['mesh']]
        if not batch.update_instance_transform(record['index'],native_transform(record['target']),world_space=True,mark_render_state_dirty=False,teleport=True):
            raise RuntimeError('Failed fabric transform update')
        last[record['mesh']]=record['index']
    for key,batch in batches.items():
        if batch.get_instance_count()!=counts[key] or custom_hash(batch)!=custom[key]:raise RuntimeError('Fabric changed custom data or indices')
        index=last[key];t=batch.get_instance_transform(index,world_space=True)
        batch.update_instance_transform(index,t,world_space=True,mark_render_state_dirty=True,teleport=True)
    if not level.save_current_level():raise RuntimeError('Cannot save city fabric map')
    recovery['status']='complete';atomic(journal,recovery)
    atomic(report_path,dict(schema=1,plan_sha256=plan_hash,actors=authored,
        collapsed_instances=sum(r['mode']=='collapse' for r in plan['instances']),
        shortened_instances=sum(r['mode']=='shorten' for r in plan['instances']),
        counts_preserved=True,custom_data_unchanged=True,original_actors_deleted=0))
    unreal.log_warning('CITY_FABRIC_READY: '+str(len(plan['instances']))+' preserved instance slots; '+str(len(authored))+' shell patches')


if __name__=='__main__':main()
