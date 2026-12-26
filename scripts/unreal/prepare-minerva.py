"""Derive three Minerva modules and place a bounded set inside approved street plots."""
import hashlib
import json
import math
from pathlib import Path
import sys
import unreal

HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
import cinematic_urbanism_layout as layout
ROOT='/Game/Cinematic/Minerva'
TAG='DistantStars.Minerva'
saved=Path(unreal.Paths.project_saved_dir()).resolve()
stage=json.loads((saved/'Review/minerva-stage.json').read_text())
if stage['status']!='staged':raise RuntimeError('Minerva source staging is incomplete')
plan=json.loads(Path(unreal.Paths.project_content_dir(),'SceneData/cinematic-urbanism-plan.json').read_text())
plan_hash=hashlib.sha256(json.dumps(plan,sort_keys=True).encode()).hexdigest()
output=saved/'Review/minerva.json'
library=unreal.EditorAssetLibrary
actors=unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
level=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
if not level.load_level('/Game/Maps/Residence'):raise RuntimeError('Missing Residence')
existing={a.get_actor_label():a for a in actors.get_all_level_actors() if a.actor_has_tag(TAG)}
previous=json.loads(output.read_text()) if output.exists() else None
if previous and previous['status']=='complete' and previous['plan_sha256']==plan_hash:
    if set(existing)!={a['label'] for a in previous['placements']}:raise RuntimeError('Minerva actor set drifted')
    unreal.log_warning('MINERVA: unchanged')
else:
    if previous or existing:raise RuntimeError('Preserve the existing Minerva layout; inspect before changing its plan')
    changed=[]
    def save(asset):
        library.set_metadata_tag(asset,TAG,'1')
        if not library.save_loaded_asset(asset):raise RuntimeError('Cannot save Minerva derivative')
        changed.append(asset.get_path_name())
    # Runtime texture limits are derived settings. Original 4K files remain intact
    # in asset-sources, and only this selected dependency set is loaded here.
    textures=[]
    for package in stage['packages']:
        asset=unreal.load_asset(package)
        if not asset:raise RuntimeError('Missing selected Minerva dependency '+package)
        if isinstance(asset,unreal.Texture2D):
            textures.append(asset.get_path_name())
            if asset.get_editor_property('max_texture_size')!=2048:
                asset.set_editor_property('max_texture_size',2048);save(asset)
    meshes=[];mesh_reports=[]
    for name in stage['meshes']:
        source='/Game/kb3d_missiontominerva/StaticMeshes/'+name
        path=ROOT+'/Meshes/'+name
        mesh=unreal.load_asset(path) if library.does_asset_exist(path) else None
        if mesh and library.get_metadata_tag(mesh,TAG)!='1':raise RuntimeError('Unowned Minerva mesh derivative '+path)
        if not mesh:mesh=library.duplicate_asset(source,path)
        if not mesh:raise RuntimeError('Cannot derive Minerva module')
        settings=mesh.get_editor_property('nanite_settings');settings.set_editor_property('enabled',True)
        mesh.set_editor_property('nanite_settings',settings)
        mesh.set_editor_property('generate_mesh_distance_field',True);save(mesh)
        box=mesh.get_bounding_box()
        lo=[box.min.x,box.min.y,box.min.z];hi=[box.max.x,box.max.y,box.max.z]
        if min(hi[k]-lo[k] for k in range(3))<=0:raise RuntimeError('Invalid Minerva module bounds')
        meshes.append((mesh,lo,hi))
        mesh_reports.append(dict(asset=path,source=source,bounds_cm=[lo,hi],lods=mesh.get_num_lods(),vertices_lod0=mesh.get_num_vertices(0),nanite=True))
    candidates=[]
    for b in plan['blocks']:
        solids,profile=layout.fabric_masses(b)
        distance=math.hypot(b['arc'],b['axial'])
        if distance>2500. or profile['type'] not in ('Courtyard','Terrace'):continue
        if profile['type']=='Courtyard':
            w,d=b['width']*.46,b['depth']*.46
            anchor=[b['arc'],b['axial']];height=solids[0][2]
        else:
            rect,bottom,height,mat=solids[1]
            w,d=(rect[1]-rect[0])*.85,(rect[3]-rect[2])*.85
            anchor=[(rect[0]+rect[1])/2,(rect[2]+rect[3])/2]
        candidates.append((distance,b,anchor,height,w,d))
    placements=[]
    for _,b,anchor,height,w,d in sorted(candidates,key=lambda x:(x[0],x[1]['id']))[:12]:
        seed=int.from_bytes(hashlib.sha256(b['id'].encode()).digest()[:4],'little')
        choices=meshes[seed%len(meshes):]+meshes[:seed%len(meshes)]
        fitting=[item for item in choices if item[2][1]-item[1][1]<=w*100
                 and item[2][0]-item[1][0]<=d*100 and height+(item[2][2]-item[1][2])/100<=180.]
        if not fitting:continue
        mesh,lo,hi=fitting[0]
        scale=1.  # Preserve authored metre scale and interior storey dimensions.
        theta=anchor[0]/layout.RADIUS
        offset=[(lo[0]+hi[0])*.5*scale,(lo[1]+hi[1])*.5*scale,lo[2]*scale]
        rotated=[offset[0],offset[1]*math.cos(theta)-offset[2]*math.sin(theta),offset[1]*math.sin(theta)+offset[2]*math.cos(theta)]
        base=layout.native(layout.point(anchor[0],layout.ground_height(anchor[0])+height,anchor[1]))
        location=unreal.Vector(*(base[k]-rotated[k] for k in range(3)))
        actor=actors.spawn_actor_from_class(unreal.StaticMeshActor,location)
        transform=unreal.Transform(location=location,scale=unreal.Vector(scale,scale,scale))
        transform.rotation=unreal.Quat(math.sin(theta/2),0.,0.,math.cos(theta/2))
        actor.set_actor_transform(transform,False,False)
        label='Minerva_'+b['id'];actor.set_actor_label(label)
        actor.set_folder_path('Cinematic/Minerva');actor.set_editor_property('tags',[TAG])
        component=actor.static_mesh_component;component.set_static_mesh(mesh)
        component.set_mobility(unreal.ComponentMobility.STATIC)
        component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        component.set_cull_distance(180000.)
        placements.append(dict(label=label,actor=actor.get_name(),mesh=mesh.get_path_name(),uniform_scale=scale,
            source_anchor_m=[anchor[0],height,anchor[1]],max_draw_distance_m=1800.,footprint_m=[(hi[1]-lo[1])*scale/100,(hi[0]-lo[0])*scale/100]))
    if not placements:raise RuntimeError('No Minerva module fits the approved native plots')
    unreal.SystemLibrary.execute_console_command(None,'Editor.AsyncAssetCompilationFinishAll')
    if not level.save_current_level():raise RuntimeError('Cannot save Minerva modules')
    output.write_text(json.dumps(dict(schema=1,status='complete',plan_sha256=plan_hash,meshes=mesh_reports,
        placements=placements,textures=textures,max_texture_size=2048,changed_assets=changed,
        source_manifest_sha256=stage['source_manifest_sha256'],demo_map_imported=False),indent=2)+'\n')
    unreal.log_warning('MINERVA_READY: '+str(len(placements))+' modules in existing plots; 3 mesh assets, 2048px runtime textures, 1800m culling')
