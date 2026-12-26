"""Author the reviewed street graph and frontage as a reversible native patch.

CPU prerequisites: export-urbanism-source.cjs, cinematic_urbanism_layout.py.
Only owned /Game/Cinematic/Urbanism assets are created. Existing ground receives
component material overrides; selected complete procedural buildings and their
bridges are collapsed in place, preserving every HISM index and custom datum.
"""
import hashlib
import importlib.util
import json
import math
import os
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cinematic_urbanism_layout as layout

TAG = 'DistantStars.CinematicUrbanism'
ROOT = '/Game/Cinematic/Urbanism'
VERSION = '2'
COLLAPSED_SCALE = 0.000001
SPEC = importlib.util.spec_from_file_location('urban_solid_geometry', HERE/'prepare-cinematic-structures.py')
SOLID = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SOLID)


class UrbanMesh(SOLID.Mesh):
    def block(self, rect, bottom, top, side_material, top_material=None):
        x0,x1,z0,z1=rect
        if min(x1-x0,z1-z0,top-bottom)<=.001: raise ValueError('Invalid urban solid')
        self.component+=1
        corners=[(x0,z0),(x1,z0),(x1,z1),(x0,z1)]
        pts=[tuple(layout.point(x,layout.ground_height(x)+h,z)) for h in (bottom,top) for x,z in corners]
        center=tuple(sum(p[k] for p in pts)/8 for k in range(3))
        for index, ids in enumerate(((0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7))):
            material=top_material if index==1 and top_material is not None else side_material
            face=[pts[i] for i in ids]
            fc=tuple(sum(p[k] for p in face)/4 for k in range(3))
            if SOLID.dot(SOLID.cross(SOLID.sub(face[1],face[0]),SOLID.sub(face[2],face[0])),SOLID.sub(fc,center))<0:
                face.reverse()
            before=len(self.parts[material]['uv'])
            self.face(face,material)
            u,v=math.dist(face[0],face[1]),math.dist(face[1],face[2])
            self.parts[material]['uv'][before:]=[(0.,0.),(u,0.),(u,v),(0.,v)]


def geometry(plan):
    meshes={}
    def bucket(x,z,kind):
        key=f'SM_Urban_{kind}_{0 if x<0 else 1}_{min(4,max(0,int(z//1500)))}'
        if key not in meshes: meshes[key]=UrbanMesh(key)
        return meshes[key]
    # Junctions are full-width paved areas. Straight subdivisions follow the
    # preserved ground's chord surface with a 30 m upper bound on segment length.
    for edge in plan['edges']:
        a,b=plan['nodes'][edge['a']],plan['nodes'][edge['b']]
        w=edge['half_width_m']; length=math.dist(a,b); steps=max(1,math.ceil(length/30))
        for i in range(steps):
            p=[a[k]+(b[k]-a[k])*i/steps for k in (0,1)]
            q=[a[k]+(b[k]-a[k])*(i+1)/steps for k in (0,1)]
            x,z=(p[0]+q[0])/2,(p[1]+q[1])/2
            mesh=bucket(x,z,'Road')
            if p[0]==q[0]:
                road=(p[0]-w,p[0]+w,min(p[1],q[1]),max(p[1],q[1]))
                sidewalk=(p[0]-w-7,p[0]+w+7,min(p[1],q[1]),max(p[1],q[1]))
                strips=[(sidewalk[0],road[0],road[2],road[3]),(road[1],sidewalk[1],road[2],road[3])]
            else:
                road=(min(p[0],q[0]),max(p[0],q[0]),p[1]-w,p[1]+w)
                sidewalk=(road[0],road[1],p[1]-w-7,p[1]+w+7)
                strips=[(road[0],road[1],sidewalk[2],road[2]),(road[0],road[1],road[3],sidewalk[3])]
            # Top-of-road 18 cm and walkway 34 cm, both measured from the actual
            # ground. Their solid skirts enter that ground, with no floating plane.
            mesh.block(sidewalk,-.8,.10,1)
            mesh.block(road,.10,.18,0)
            if min(math.dist(p,a),math.dist(q,b))>w+8:
                for strip in strips:mesh.block(strip,.10,.34,1)
            # Restrained centre markings, interrupted before every true junction.
            if min(math.dist(p,a),math.dist(q,b))>w+12 and i%2==0:
                stripe=(p[0]-.22,p[0]+.22,road[2],road[3]) if p[0]==q[0] else (road[0],road[1],p[1]-.22,p[1]+.22)
                mesh.block(stripe,.18,.195,5)
    adjacency=defaultdict(list)
    for edge in plan['edges']:
        adjacency[edge['a']].append(edge);adjacency[edge['b']].append(edge)
    for index, edges in adjacency.items():
        x,z=plan['nodes'][index];w=max(e['half_width_m'] for e in edges)
        mesh=bucket(x,z,'Road')
        mesh.block((x-w-7,x+w+7,z-w-7,z+w+7),-.8,.10,1)
        mesh.block((x-w,x+w,z-w,z+w),.10,.18,0)
    for block in plan['blocks']:
        x,z=block['arc'],block['axial']
        mesh=bucket(x,z,'Block')
        mesh.block(layout.footprint(block),-1.8,1.,1)
        solids,profile=layout.fabric_masses(block)
        for rect,bottom,top,material in solids:
            mesh.block(rect,bottom,top,material,3)
    reports=[]
    placements={}
    for name,mesh in meshes.items():
        points=[p for part in mesh.parts.values() for p in part['vertices']]
        origin=tuple((min(p[k] for p in points)+max(p[k] for p in points))/2 for k in range(3))
        for part in mesh.parts.values(): part['vertices']=[SOLID.sub(p,origin) for p in part['vertices']]
        reports.append(mesh.validate());placements[name]=origin
    return meshes,placements,reports


def author(plan, source, meshes, origins, geometry_report):
    import unreal
    level=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    actors=unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    library=unreal.EditorAssetLibrary;edit=unreal.MaterialEditingLibrary
    asset_tools=unreal.AssetToolsHelpers.get_asset_tools()
    project=HERE.parents[1]
    saved=Path(unreal.Paths.project_saved_dir()).resolve()
    recovery_path=saved/'Review/cinematic-urbanism-recovery.json'
    report_path=saved/'Review/cinematic-urbanism.json'
    plan_hash=hashlib.sha256(json.dumps(plan,sort_keys=True).encode()).hexdigest()
    rebuild=os.environ.get('DS_CINEMATIC_REBUILD')=='1' or os.environ.get('DS_URBANISM_REBUILD')=='1'
    if plan['source_fingerprint']!=source['source_hashes']:
        raise RuntimeError('Urban plan and source fingerprints do not match')
    if hashlib.sha256(Path(plan['road_mask']['path']).read_bytes()).hexdigest()!=plan['road_mask']['sha256']:
        raise RuntimeError('Urban road mask changed after CPU validation')
    for file,expected in source['source_hashes'].items():
        if hashlib.sha256((project/file).read_bytes()).hexdigest()!=expected:
            raise RuntimeError('Urban source fingerprint changed: '+file)
    if not level.load_level('/Game/Maps/Residence'): raise RuntimeError('Missing Residence')
    previous=json.loads(recovery_path.read_text()) if recovery_path.exists() else None
    owned_actors=[a for a in actors.get_all_level_actors() if a.actor_has_tag(TAG)]
    existing_by_label={a.get_actor_label():a for a in owned_actors}
    if len(existing_by_label)!=len(owned_actors) or set(existing_by_label)-set(meshes):
        raise RuntimeError('Owned urban actor labels drifted; no actor deletion is allowed')
    if owned_actors and not rebuild:
        if not previous or previous.get('status')!='complete' or previous['plan_sha256']!=plan_hash or previous.get('author_version','1')!=VERSION: raise RuntimeError('Urban plan changed or incomplete; explicit DS_URBANISM_REBUILD=1 required')
        unreal.log_warning('CINEMATIC_URBANISM: unchanged; existing native patch preserved')
        return
    if owned_actors and not previous: raise RuntimeError('Missing urban instance recovery manifest')
    source_scene=json.loads((project/'unreal/Content/SceneData/residence.json').read_text())
    by_mesh={}
    ground_ids=[m['id'] for m in source_scene['meshes'] if m['name']=='urban-ground']
    selected_globals=set(plan['remove_source_instances'])
    wanted_meshes=set(source_scene['instances'][i]['mesh'] for i in selected_globals)|set(ground_ids)
    if previous:wanted_meshes.update(r['mesh'] for r in previous['instances'])
    for actor in actors.get_all_level_actors():
        for component in actor.get_components_by_class(unreal.InstancedStaticMeshComponent):
            mesh=component.static_mesh
            if mesh:
                path=mesh.get_path_name().split('.')[0]
                if path.startswith('/Game/Residence/Meshes/SM_'):
                    suffix=path.rsplit('_',1)[1]
                    if suffix.isdigit() and int(suffix) in wanted_meshes:
                        if int(suffix) in by_mesh: raise RuntimeError('Ambiguous original HISM '+path)
                        by_mesh[int(suffix)]=component
    original_records={}
    ordinals=defaultdict(int)
    for global_index,instance in enumerate(source_scene['instances']):
        mesh=instance['mesh'];ordinal=ordinals[mesh];ordinals[mesh]+=1
        if global_index in selected_globals:
            if instance.get('motion'): raise RuntimeError('Moving instance selected by urban patch')
            original_records[global_index]=dict(global_index=global_index,mesh=mesh,index=ordinal,source=instance)
    def expected(instance):
        p,q,s=instance['position'],instance['rotation'],instance['scale']
        result=unreal.Transform(location=unreal.Vector(*layout.native(p)),scale=unreal.Vector(s[2],s[0],s[1]))
        result.rotation=unreal.Quat(q[2],-q[0],-q[1],q[3])
        return result
    def values(t):
        return dict(position=[t.translation.x,t.translation.y,t.translation.z],
                    rotation=[t.rotation.x,t.rotation.y,t.rotation.z,t.rotation.w],
                    scale=[t.scale3d.x,t.scale3d.y,t.scale3d.z])
    def same(a,b,collapsed=False):
        aa,bb=values(a),values(b)
        target=[COLLAPSED_SCALE]*3 if collapsed else bb['scale']
        return max(abs(x-y) for x,y in zip(aa['position'],bb['position']))<1.2 and \
            abs(sum(x*y for x,y in zip(aa['rotation'],bb['rotation'])))>.9999999 and \
            all(abs(x-y)<max(.00002,abs(y)*.000002) for x,y in zip(aa['scale'],target))
    previous_records={r['global_index']:r for r in previous['instances']} if previous else {}
    union={**previous_records,**original_records}
    custom_before={};counts={}
    # All checks precede any asset, actor or old-instance mutation.
    for global_index,record in union.items():
        mesh,index=record['mesh'],record['index'];batch=by_mesh.get(mesh)
        if not batch or batch.get_instance_count()!=ordinals[mesh]: raise RuntimeError('Original HISM count changed '+str(mesh))
        actual=batch.get_instance_transform(index,world_space=True);wanted=expected(record['source'])
        if not same(actual,wanted) and not (global_index in previous_records and same(actual,wanted,True)):
            raise RuntimeError('Original instance was edited; refusing to overwrite '+str(global_index))
        if mesh not in counts:
            counts[mesh]=batch.get_instance_count()
            custom_before[mesh]=hashlib.sha256(repr(list(batch.get_editor_property('per_instance_sm_custom_data'))).encode()).hexdigest()
    if len(ground_ids)!=16 or any(i not in by_mesh for i in ground_ids): raise RuntimeError('Expected sixteen original ground components')
    for i in ground_ids:
        mat=by_mesh[i].get_material(0)
        if not mat or mat.get_path_name().split('.')[0] not in ('/Game/Residence/Materials/MI_020',ROOT+'/Materials/M_UrbanGround'):
            raise RuntimeError('Ground component has artist material override: '+str(i))
    def claim(path,cls,factory):
        item=unreal.load_asset(path)
        if item:
            if library.get_metadata_tag(item,TAG) not in ('1',VERSION,'building'): raise RuntimeError('Unowned urban asset '+path)
            return item
        parent,name=path.rsplit('/',1)
        item=asset_tools.create_asset(name,parent,cls,factory)
        if not item: raise RuntimeError('Cannot create '+path)
        library.set_metadata_tag(item,TAG,'building');return item
    # Validate the complete owned namespace before rebuilding any asset.
    for path in library.list_assets(ROOT,recursive=True,include_folder=False) if library.does_directory_exist(ROOT) else []:
        asset=unreal.load_asset(path)
        if library.get_metadata_tag(asset,TAG) not in ('1',VERSION,'building'): raise RuntimeError('Unowned asset inside urban namespace '+path)
    # Journal before the first owned asset overwrite as well as before map edits.
    # A failed rebuild must not leave a stale "complete" idempotency marker.
    recovery=dict(schema=1,status='pending',author_version=VERSION,plan_sha256=plan_hash,instances=list(union.values()),
                  active_global_indices=sorted(original_records),
                  custom_data_sha256=custom_before,counts=counts,ground_components=ground_ids,
                  collapse_scale=COLLAPSED_SCALE,source_hashes=source['source_hashes'])
    recovery_path.parent.mkdir(parents=True,exist_ok=True)
    def write_recovery():
        temporary=recovery_path.with_name(recovery_path.name+'.'+str(os.getpid())+'.tmp')
        with temporary.open('w') as handle:
            json.dump(recovery,handle,indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary,recovery_path)
    write_recovery()
    def save(asset):
        library.set_metadata_tag(asset,TAG,VERSION)
        if not library.save_loaded_asset(asset): raise RuntimeError('Cannot save urban asset '+asset.get_path_name())
    class Graph:
        def __init__(self,material): self.m=material;self.i=0;edit.delete_all_material_expressions(material)
        def node(self,cls,**props):
            n=edit.create_material_expression(self.m,cls,self.i%6*240,self.i//6*180);self.i+=1
            for k,v in props.items():n.set_editor_property(k,v)
            return n
        def scalar(self,name,value):return self.node(unreal.MaterialExpressionScalarParameter,parameter_name=name,default_value=value)
        def vector(self,name,value):return self.node(unreal.MaterialExpressionVectorParameter,parameter_name=name,default_value=unreal.LinearColor(*value,1))
        def custom(self,code,**inputs):
            pins=[]
            for name in inputs:
                pin=unreal.CustomInput();pin.set_editor_property('input_name',name);pins.append(pin)
            n=self.node(unreal.MaterialExpressionCustom,code=code,inputs=pins,output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
                        include_file_paths=['/Project/HabitatCinematic.ush'])
            for name,value in inputs.items():
                if not edit.connect_material_expressions(value,'',n,name):raise RuntimeError('Urban graph input '+name)
            return n
        def output(self,node,prop):
            if not edit.connect_material_property(node,'',getattr(unreal.MaterialProperty,'MP_'+prop)):raise RuntimeError('Urban graph output')
    mat=claim(ROOT+'/Materials/M_UrbanSurface',unreal.Material,unreal.MaterialFactoryNew())
    mat.set_editor_property('used_with_nanite',True);g=Graph(mat)
    uv=g.node(unreal.MaterialExpressionTextureCoordinate)
    tint=g.vector('Tint',(.27,.29,.28));windows=g.scalar('Windows',0.);radiance=g.scalar('SurfaceNits',.6)
    window_nits=g.scalar('WindowNits',4.8)
    window_width=g.scalar('WindowWidth',3.6);floor_height=g.scalar('FloorHeight',4.2)
    occupancy=g.scalar('Occupancy',.52)
    temperature=g.scalar('WindowKelvin',3600.)
    window_tint=g.node(unreal.MaterialExpressionBlackBody)
    if not edit.connect_material_expressions(temperature,'',window_tint,'Temp'):raise RuntimeError('Black-body temperature input')
    common='''float2 grid=UV/float2(WindowWidth,FloorHeight); float2 f=frac(grid); float2 aa=max(fwidth(grid),.001);
float pane=smoothstep(.16-aa.x,.16+aa.x,f.x)*(1.-smoothstep(.84-aa.x,.84+aa.x,f.x))*smoothstep(.22-aa.y,.22+aa.y,f.y)*(1.-smoothstep(.80-aa.y,.80+aa.y,f.y));
float resolved=1.-smoothstep(.16,.70,max(aa.x,aa.y));
// Coherent four-window apartments in three-floor bands, with type-specific
// occupancy and floor variation. There is no independent per-window random value.
float2 bays=grid/float2(4.,3.); float2 bayAA=max(fwidth(bays),.001);
float bayResolved=1.-smoothstep(.12,.65,max(bayAA.x,bayAA.y));
float groupHash=DS_DaylightHash(int2(floor(bays)));
float coverage=saturate(Occupancy*(.85+.15*cos(floor(bays.y)*.63)));
float occupied=step(1.-coverage,groupHash)*.9;
float filteredOccupancy=lerp(coverage*.9,occupied,bayResolved);
// Subpixel windows conserve their area-averaged surface and light. Fading the
// entire pane to zero made the kilometre-scale street walls go completely dark.
float glass=lerp(.68*.58,pane,resolved)*Windows;
float litGlass=lerp(.68*.58*filteredOccupancy,pane*occupied,resolved)*Windows;
float2 bayEdge=min(frac(bays),1.-frac(bays));
float2 frame=1.-smoothstep(.018-bayAA,.018+bayAA,bayEdge);
float structure=max(frame.x,frame.y)*bayResolved*Windows;
float wallTone=1.-structure*.18;'''
    inputs=dict(UV=uv,Tint=tint,Windows=windows,WindowWidth=window_width,FloorHeight=floor_height,Occupancy=occupancy)
    g.output(g.custom(common+'return lerp(Tint*wallTone,float3(.025,.042,.052),glass*.77);',**inputs),'BASE_COLOR')
    g.output(g.custom(common+'return Tint*wallTone*SurfaceNits+litGlass*WindowNits*WindowTint;',**inputs,SurfaceNits=radiance,WindowNits=window_nits,WindowTint=window_tint),'EMISSIVE_COLOR')
    g.output(g.scalar('Roughness',.71),'ROUGHNESS');g.output(g.scalar('Metallic',.08),'METALLIC')
    edit.recompile_material(mat);save(mat)
    materials=[]
    for name,color,win,nits,rough in [('Asphalt',(.085,.10,.115),0,.65,.88),('Paving',(.32,.32,.29),0,1.2,.8),
                                      ('Stone',(.33,.35,.34),1,1.6,.70),('Roof',(.16,.18,.18),0,1.2,.79),
                                      ('Brick',(.25,.22,.18),1,1.3,.74),('Markings',(.50,.46,.33),0,2.,.73)]:
        mi=claim(ROOT+'/Materials/MI_Urban'+name,unreal.MaterialInstanceConstant,unreal.MaterialInstanceConstantFactoryNew())
        edit.set_material_instance_parent(mi,mat);edit.set_material_instance_vector_parameter_value(mi,'Tint',unreal.LinearColor(*color,1))
        for key,value in [('Windows',win),('SurfaceNits',nits),('Roughness',rough)]:edit.set_material_instance_scalar_parameter_value(mi,key,value)
        edit.update_material_instance(mi);save(mi);materials.append(mi)
    for profile,color in zip(layout.FABRIC_TYPES,((.34,.32,.28),(.32,.35,.36),(.28,.31,.33),(.30,.25,.20),(.33,.32,.27),layout.LANDMARK_CLADDING)):
        mi=claim(ROOT+'/Materials/MI_Urban'+profile['name'],unreal.MaterialInstanceConstant,unreal.MaterialInstanceConstantFactoryNew())
        edit.set_material_instance_parent(mi,mat)
        edit.set_material_instance_vector_parameter_value(mi,'Tint',unreal.LinearColor(*color,1))
        for key,value in [('Windows',1.),('SurfaceNits',1.4),('Roughness',.75),('WindowNits',4.8),
                          ('WindowWidth',profile['window']),('FloorHeight',profile['floor']),
                          ('Occupancy',profile['occupancy']),('WindowKelvin',profile['kelvin'])]:
            edit.set_material_instance_scalar_parameter_value(mi,key,value)
        edit.update_material_instance(mi);save(mi);materials.append(mi)
    mask_path=ROOT+'/Textures/T_UrbanRoadMask'
    mask=unreal.load_asset(mask_path)
    task=unreal.AssetImportTask();task.filename=plan['road_mask']['path'];task.destination_path=ROOT+'/Textures';task.destination_name='T_UrbanRoadMask'
    task.automated=True;task.replace_existing=bool(mask);task.save=False;asset_tools.import_asset_tasks([task]);mask=unreal.load_asset(mask_path)
    if not mask: raise RuntimeError('Cannot import unique whole-ring road mask')
    library.set_metadata_tag(mask,TAG,VERSION);mask.set_editor_property('srgb',False)
    mask.set_editor_property('compression_settings',unreal.TextureCompressionSettings.TC_MASKS)
    mask.set_editor_property('max_texture_size',8192);mask.set_editor_property('never_stream',False);save(mask)
    ground=claim(ROOT+'/Materials/M_UrbanGround',unreal.Material,unreal.MaterialFactoryNew());g=Graph(ground)
    ground.set_editor_property('used_with_instanced_static_meshes',True)
    uv=g.node(unreal.MaterialExpressionTextureCoordinate)
    atlas=g.node(unreal.MaterialExpressionCustom,code='return float2((UV.x*8192.+47123.8898038469)/94247.7796076938,(UV.y*8192.+3.5)/24000.);',
                 inputs=[],output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    pin=unreal.CustomInput();pin.set_editor_property('input_name','UV');atlas.set_editor_property('inputs',[pin]);edit.connect_material_expressions(uv,'',atlas,'UV')
    sample=g.node(unreal.MaterialExpressionTextureSampleParameter2D,parameter_name='RoadMap',texture=mask,sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    edit.connect_material_expressions(atlas,'',sample,'UVs')
    base=g.custom('''float2 m=UV*8192.; float grain=.95+.10*frac(sin(dot(floor(m/96.),float2(12.9898,78.233)))*43758.5453);
float3 base=float3(.185,.205,.215)*grain; base=lerp(base,float3(.30,.30,.27),saturate(Map.g-Map.r));
return lerp(base,float3(.085,.10,.115),Map.r);''',UV=uv,Map=sample)
    g.output(base,'BASE_COLOR');g.output(g.custom('return Base*.55;',Base=base),'EMISSIVE_COLOR');g.output(g.scalar('Roughness',.88),'ROUGHNESS')
    edit.recompile_material(ground);save(ground)
    native_meshes={}
    for name,mesh_data in meshes.items():
        path=ROOT+'/Meshes/'+name;mesh=unreal.load_asset(path)
        if not mesh:
            mesh=library.duplicate_asset('/Engine/BasicShapes/Cube',path)
            if not mesh:raise RuntimeError('Cannot create urban mesh '+path)
            library.set_metadata_tag(mesh,TAG,'building')
            if not library.save_loaded_asset(mesh):raise RuntimeError('Cannot persist urban mesh ownership '+path)
        dynamic=unreal.DynamicMesh()
        for material,part in mesh_data.parts.items():
            buffers=unreal.GeometryScriptSimpleMeshBuffers()
            buffers.set_editor_property('vertices',[unreal.Vector(*layout.native(p)) for p in part['vertices']])
            buffers.set_editor_property('normals',[unreal.Vector(-n[2],n[0],n[1]) for n in part['normals']])
            buffers.set_editor_property('uv0',[unreal.Vector2D(*uv) for uv in part['uv']])
            buffers.set_editor_property('triangles',[unreal.IntVector(*t) for t in part['triangles']])
            dynamic,added=unreal.GeometryScript_MeshEdits.append_buffers_to_mesh(dynamic,buffers,material_id=material)
            if any(i<0 for i in unreal.GeometryScript_List.convert_index_list_to_array(added)):raise RuntimeError('Invalid urban triangles '+name)
        copy=unreal.GeometryScriptCopyMeshToAssetOptions();copy.set_editor_property('enable_recompute_tangents',True)
        copy.set_editor_property('replace_materials',True);copy.set_editor_property('new_materials',materials)
        copy.set_editor_property('enable_recompute_normals',False)
        copy.set_editor_property('apply_nanite_settings',True)
        settings=unreal.MeshNaniteSettings();settings.set_editor_property('enabled',True);copy.set_editor_property('new_nanite_settings',settings)
        dynamic,outcome=unreal.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(dynamic,mesh,copy,unreal.GeometryScriptMeshWriteLOD())
        if outcome!=unreal.GeometryScriptOutcomePins.SUCCESS:raise RuntimeError('Cannot write urban mesh '+name)
        nanite=mesh.get_editor_property('nanite_settings');nanite.set_editor_property('enabled',True);mesh.set_editor_property('nanite_settings',nanite)
        mesh.set_editor_property('generate_mesh_distance_field',True);save(mesh);native_meshes[name]=mesh
    # The persisted union also retains the previous approved subset throughout
    # rebuild. Existing mesh/material asset files are never rewritten.
    for record in previous_records.values():
        if not by_mesh[record['mesh']].update_instance_transform(record['index'],expected(record['source']),world_space=True,mark_render_state_dirty=False,teleport=True):
            raise RuntimeError('Cannot restore prior urban instance')
    for record in original_records.values():
        transform=expected(record['source']);transform.scale3d=unreal.Vector(COLLAPSED_SCALE,COLLAPSED_SCALE,COLLAPSED_SCALE)
        if not by_mesh[record['mesh']].update_instance_transform(record['index'],transform,world_space=True,mark_render_state_dirty=False,teleport=True):
            raise RuntimeError('Cannot collapse urban replacement instance')
    for mesh,before in custom_before.items():
        batch=by_mesh[mesh]
        if batch.get_instance_count()!=counts[mesh] or hashlib.sha256(repr(list(batch.get_editor_property('per_instance_sm_custom_data'))).encode()).hexdigest()!=before:
            raise RuntimeError('Urbanism changed instance indices or custom data')
        # The last public transform update marks each affected render state dirty.
        last=next(r for r in union.values() if r['mesh']==mesh)
        t=batch.get_instance_transform(last['index'],world_space=True)
        batch.update_instance_transform(last['index'],t,world_space=True,mark_render_state_dirty=True,teleport=True)
    for mesh in ground_ids:by_mesh[mesh].set_material(0,ground)
    authored=[]
    for name,mesh in native_meshes.items():
        actor=existing_by_label.get(name)
        if not actor: actor=actors.spawn_actor_from_class(unreal.StaticMeshActor,unreal.Vector(*layout.native(origins[name])))
        actor.set_actor_location(unreal.Vector(*layout.native(origins[name])),False,False)
        actor.set_actor_label(name);actor.set_folder_path('Cinematic/Urbanism');actor.set_editor_property('tags',[TAG])
        component=actor.static_mesh_component;component.set_static_mesh(mesh);component.set_mobility(unreal.ComponentMobility.STATIC)
        component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        authored.append(dict(actor=actor.get_path_name(),mesh=mesh.get_path_name(),origin_source_m=origins[name]))
    if not level.save_current_level():raise RuntimeError('Cannot save urbanism patch')
    recovery['status']='complete'
    write_recovery()
    report=dict(schema=2,author_version=VERSION,plan_sha256=plan_hash,validation=plan['validation'],actors=authored,
                fabric_profiles=[dict(id=b['id'],**layout.fabric_masses(b)[1]) for b in plan['blocks']],
                original_actors_deleted=0,
                geometry=geometry_report,protected_seeds=plan['protected_seeds'],source_hashes=source['source_hashes'],
                old_assets_saved=False,instance_count_preserved=True,custom_data_unchanged=True,
                collapsed_instances=len(original_records),ground_overrides=len(ground_ids),recovery_manifest=str(recovery_path))
    report_path.write_text(json.dumps(report,indent=2))
    unreal.log_warning('CINEMATIC_URBANISM_READY '+json.dumps(dict(meshes=len(meshes),blocks=len(plan['blocks']),collapsed=len(original_records))))


def main():
    project=HERE.parents[1]
    plan=json.loads((project/'unreal/Content/SceneData/cinematic-urbanism-plan.json').read_text())
    source=json.loads((project/'unreal/Saved/Urbanism/source.json').read_text())
    meshes,origins,report=geometry(plan)
    if '--validate-geometry' in sys.argv:
        result=dict(meshes=len(meshes),triangles=sum(r['triangles'] for r in report),geometry=report)
        (project/'unreal/Saved/Urbanism/geometry-check.json').write_text(json.dumps(result,indent=2))
        print('CINEMATIC_URBANISM_GEOMETRY_READY '+json.dumps(dict(meshes=result['meshes'],triangles=result['triangles'])))
    else:author(plan,source,meshes,origins,report)


if __name__=='__main__':main()
