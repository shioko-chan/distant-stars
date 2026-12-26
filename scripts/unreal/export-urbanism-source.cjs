/** CPU-only reconstruction of the imported city's building identities.
 * No Unreal process or asset writes. Stable source indices remain lookup hints:
 * an editor consumer must verify current native transforms before any mutation.
 */
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const { execFileSync } = require('child_process');
const esbuild = require('esbuild');
const THREE = require('three');
const root = path.resolve(__dirname, '../..');
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const provenance = [];
const currentHashes = {
    'src/presentation/cityLayout.ts': '1b8d071d967b118b702fde0bdcbed969f5c5a476cd1a4cef3fa3eedb457c7c2c',
    'src/presentation/cityMassing.ts': '0a847d9f84ac2f053d5ae99758f13d59d8437b9c7076ed0f09d846f75f9834f2',
    'src/presentation/cityLandUse.ts': 'bbc68c1151477ca57057509ba605d452eba4020b198fa671b2403de4aed164f3',
    'src/presentation/cityTransit.ts': '589331544893d1cb3b5918b1c5881b39fd7d4e63f82df6da616c7ba37c73cfd8',
    'src/presentation/habitatFrame.ts': 'c29a07406f6f050cc63f158ae97ef196724b61218ca13943539ea62f866f7d13',
    'src/simulation/rng.ts': '0e6130145c3152ab7e95e9db046c381da77a217d8bb7a33215ddaa3409bec616',
};
for (const [name, expected] of Object.entries(currentHashes)) {
    const actual = hash(fs.readFileSync(path.join(root, name)));
    if (actual !== expected) throw Error('Imported-layout source changed; review identity reconstruction: ' + name);
    provenance.push({ path: name, sha256: actual, origin: 'working-tree-verified' });
}
function legacy(name, expected) {
    const relative = 'src/presentation/' + name;
    let contents;
    try { contents = execFileSync('git', ['show', 'web:' + relative], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] }); } catch (_) { /* Checked snapshot fallback below. */ }
    if (contents && hash(contents) === expected) {
        provenance.push({ path: relative, sha256: expected, origin: 'git:web' });
        return contents.toString();
    }
    for (const snapshot of ['WebHarness', 'WebStrategyHarness']) {
        const location = `unreal/Saved/Review/${snapshot}/${relative}`;
        if (!fs.existsSync(path.join(root, location))) continue;
        contents = fs.readFileSync(path.join(root, location));
        if (hash(contents) === expected) {
            provenance.push({ path: location, sha256: expected, origin: 'verified-snapshot-fallback' });
            return contents.toString();
        }
    }
    throw Error('Missing verified legacy source: ' + relative);
}
const orbital = legacy('orbitalCity.ts', '9859556f495f4cb1816b29f0548d9dda249b8f1f853e16aaf96b3d39bcb888a7');
const neoSource = legacy('neoCity.ts', 'beb1573eaf5845c0ec6bae6c279da7e593297fc9049572642cb7beb678b32405');
function section(text, start, end) {
    const a = text.indexOf(start), b = text.indexOf(end, a);
    if (a < 0 || b < 0) throw Error('Legacy extraction boundary missing: ' + start);
    return text.slice(a, b);
}
const tower = section(orbital, '    const tower =', '    const bridges =');
const transitSource = fs.readFileSync(path.join(root, 'src/presentation/cityTransit.ts'), 'utf8');
// Only add endpoint identity to the unchanged bridge algorithm's output.
const bridgePlanner = section(transitSource, 'export function planSkybridges', '/** Arc/axial position')
    .replace('bridges.push({', 'bridges.push({ hostSeeds: [a.seed, b.seed],');
const neoPlanner = section(neoSource, 'export const NEO_CITY_DETAIL_DISTANCE', '/** Shared geometry/material');
const code = `import * as THREE from 'three';
import { createCityLayout, createCitySectors, CITY_LOCAL_BOUNDS, cityBuildingBounds } from './src/presentation/cityLayout';
import { buildingMasses } from './src/presentation/cityMassing';
import { CITY_LAND_ZONES, CITY_RAIL_LINES, reservedLand } from './src/presentation/cityLandUse';
import { mulberry32 } from './src/simulation/rng';
const HABITAT_GROUND_Y=-240,FLOOR_HEIGHT=4.2,WINDOW_BAY=2.7,ADVERT_VERTICAL_COUNT=16,ADVERT_HORIZONTAL_COUNT=16;
const habitatPoint=(arc,height,axial,target=new THREE.Vector3())=>target.set((15000-height)*Math.sin(arc/15000),15000-(15000-height)*Math.cos(arc/15000),axial);
const habitatOrientation=(arc,target=new THREE.Quaternion())=>target.setFromAxisAngle(new THREE.Vector3(0,0,1),arc/15000);
const palettes=[[.94,.97,1],[.62,.8,1.05],[.69,.84,.9],[.55,.92,.95],[1,.83,.64],[.8,.78,1],[.93,.89,.81]];
const add=(parts,kind,position,scale,yaw=0,shade=1,tint)=>{const part={kind,position,scale,yaw,shade,tint};parts.push(part);return part;};
${tower}
${bridgePlanner}
${neoPlanner}
export {createCityLayout,createCitySectors,CITY_LOCAL_BOUNDS,cityBuildingBounds,buildingMasses,tower,CITY_LAND_ZONES,CITY_RAIL_LINES,habitatPoint,habitatOrientation};`;
const compiled = esbuild.buildSync({ stdin: { contents: code, resolveDir: root, loader: 'ts' }, bundle: true,
    platform: 'node', format: 'cjs', write: false, external: ['three'], logLevel: 'silent' }).outputFiles[0].text;
const moduleResult = { exports: {} };
new Function('module', 'exports', 'require', compiled)(moduleResult, moduleResult.exports, require);
const lib = moduleResult.exports;
const readJson = relative => JSON.parse(fs.readFileSync(path.join(root, relative)));
const sceneFile = 'unreal/Content/SceneData/residence.json';
const scene = readJson(sceneFile);
const kitFile = 'public/models/neo-city/manifest.json';
const kit = readJson(kitFile);
const sourceHashes = Object.fromEntries([sceneFile, 'unreal/Content/SceneData/residence.bin', kitFile]
    .map(name => [name, hash(fs.readFileSync(path.join(root, name)))]));
const local = lib.createCityLayout(lib.CITY_LOCAL_BOUNDS, { density: 'local' }).map(b => ({ ...b, region: 'local' }));
const sectorGroups = lib.createCitySectors(32, 10);
const sectors = sectorGroups.flatMap((group, sector_index) => group.map(b => ({ ...b, region: 'sector', sector_index })));
const models = kit.buildings.map(m => ({ id: m.id, size: new THREE.Vector3(m.size.width, m.size.height, m.size.depth) }));
const neoPlan = lib.planNeoCity(local, models);
const neoSeeds = new Set(neoPlan.map(p => p.building.seed));
const footprint = b => {
    const c = Math.cos(b.yaw), s = Math.sin(b.yaw);
    return { ...b, footprint: lib.cityBuildingBounds(b),
        corners: [[-1,-1],[-1,1],[1,1],[1,-1]].map(([x,z]) =>
            [b.arc+c*x*b.width/2+s*z*b.depth/2,b.axial-s*x*b.width/2+c*z*b.depth/2]) };
};
const all = [...local, ...sectors].map(footprint);
const scope = { arcMin: -2400, arcMax: 2400, axialMin: 70, axialMax: 6800 };
const overlaps = b => b.footprint.arcMax >= scope.arcMin && b.footprint.arcMin <= scope.arcMax
    && b.footprint.axialMax >= scope.axialMin && b.footprint.axialMin <= scope.axialMax;
// Keep all local records as well: the four protected frame hosts lie in the cap row.
// Fabric planning needs identities beyond the original street-authoring footprint.
// It has its own output and never changes the historical local plan's contract.
const fabric = process.argv.includes('--fabric');
const selected = all.filter(b => fabric || b.region === 'local' || overlaps(b));
const selectedSeeds = new Set(selected.map(b => b.seed));
const allowed = new Set(['structure','dark','neon','skybridge','advert','facade','parapet','greenhouse','garden','foliage']);
const bins = new Map(), ordinalCounts = new Map(), meshCounts = new Map();
const sourceRecords = scene.instances.map((a, global) => {
    const ordinal = ordinalCounts.get(a.mesh) || 0;
    if (!a.motion) ordinalCounts.set(a.mesh, ordinal + 1);
    const count = meshCounts.get(a.mesh) || { static: 0, moving: 0 };
    count[a.motion ? 'moving' : 'static']++; meshCounts.set(a.mesh, count);
    const record = { global, ordinal: a.motion ? null : ordinal, ...a, kind: scene.meshes[a.mesh].name };
    if (!a.motion && allowed.has(record.kind)) {
        const key = record.kind + ':' + a.position.map(Math.floor).join(':');
        if (!bins.has(key)) bins.set(key, []);
        bins.get(key).push(record);
    }
    return record;
});
const nativeTransform = a => ({ position_cm: [-a.position[2]*100,a.position[0]*100,a.position[1]*100],
    rotation_xyzw: [a.rotation[2],-a.rotation[0],-a.rotation[1],a.rotation[3]],
    scale: [a.scale[2],a.scale[0],a.scale[1]] });
// Rail-guideways shares one mesh with decks, pylons and terminal supports. Select
// only static, tall columns whose radial base is on the imported ground plane.
// Preserve source transform/index evidence for a native consumer's own preflight.
const rail_pylons = sourceRecords.flatMap(a => {
    if (a.motion || a.kind !== 'rail-guideways' || a.scale[1] <= 30) return [];
    const arc = 15000 * Math.atan2(a.position[0], 15000-a.position[1]);
    const axial = a.position[2], radialHeight = 15000-Math.hypot(a.position[0],15000-a.position[1]);
    const bottomHeight = radialHeight-a.scale[1]/2;
    if (Math.abs(bottomHeight+240)>2 || arc<scope.arcMin || arc>scope.arcMax
        || axial<scope.axialMin || axial>scope.axialMax) return [];
    return [{global:a.global,ordinal:a.ordinal,mesh:a.mesh,kind:a.kind,arc,axial,
        width:a.scale[0],depth:a.scale[2],height:a.scale[1],
        radial_height_m:radialHeight,bottom_height_m:bottomHeight,
        footprint:{arcMin:arc-a.scale[0]/2,arcMax:arc+a.scale[0]/2,
            axialMin:axial-a.scale[2]/2,axialMax:axial+a.scale[2]/2},
        source_instance:a,expected_native_anchor:nativeTransform(a)}];
});
const qdot = (a,b) => Math.abs(a.reduce((s,v,i) => s+v*b[i],0));
const distance = (a,b) => Math.hypot(...a.map((v,i) => v-b[i]));
function expected(p) {
    const [arc,height,axial] = p.position;
    const q = lib.habitatOrientation(arc).multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0,1,0),p.yaw));
    return { kind: p.kind, position: lib.habitatPoint(arc,height,axial).toArray(), rotation: q.toArray(),
        scale: p.scale, color: (p.tint || [1,1,1]).map(v => v*p.shade) };
}
function find(e) {
    const hits = [], p = e.position.map(Math.floor);
    for (let dx=-1;dx<=1;dx++) for (let dy=-1;dy<=1;dy++) for (let dz=-1;dz<=1;dz++) {
        const key = e.kind+':'+[p[0]+dx,p[1]+dy,p[2]+dz].join(':');
        for (const a of bins.get(key) || []) {
            const pe=Math.max(...a.position.map((v,k)=>Math.abs(v-e.position[k])));
            const se=Math.max(...a.scale.map((v,k)=>Math.abs(v-e.scale[k])/Math.max(1,Math.abs(e.scale[k]))));
            const ce=Math.max(...a.color.map((v,k)=>Math.abs(v-e.color[k])));
            const qd=qdot(a.rotation,e.rotation);
            if (pe<.01 && se<2e-6 && ce<2e-6 && qd>.99999999)
                hits.push({ ...a, error: { position_m: pe, scale_relative: se, color: ce, quat_abs_dot: qd } });
        }
    }
    return hits;
}
const owners = new Map();
const buildings = selected.map(b => {
    const matched = new Map(), duplicate_transform_matches = [];
    for (const level of [0,1,2]) {
        const parts = []; lib.tower(parts,b,level);
        for (const p of parts) {
            const e=expected(p), hits=find(e);
            if (hits.length>1) duplicate_transform_matches.push({ kind:p.kind, source_globals:hits.map(a=>a.global) });
            for (const h of hits) matched.set(h.global,h);
        }
    }
    for (const id of matched.keys()) {
        if (owners.has(id) && owners.get(id)!==b.seed) throw Error('Cross-building source ownership collision: '+id);
        owners.set(id,b.seed);
    }
    return { ...b, masses: lib.buildingMasses(b), source_instances: [...matched.values()], duplicate_transform_matches };
});
const bySeed = new Map(buildings.map(b=>[b.seed,b]));
const skylineAnchors = [['CivicTerraces',232699],['OffsetShoulders',232575],['LongGallery',233266],
    ['WestServiceHall',232780],['InnerServiceHall',233225],['LeftCoolingHall',233089],['RightCoolingHall',232354]];
const skyline = skylineAnchors.map(([name,global]) => {
    const b=bySeed.get(owners.get(global));
    if (!b || scene.instances[global].mesh!==137) throw Error('Skyline support could not be uniquely reconstructed: '+name);
    return { ...b, name, anchor_global:global, anchor_source:sourceRecords[global], expected_native_anchor:nativeTransform(scene.instances[global]) };
});
// P3 authoring selected the four facade instances nearest the source origin.
const nearFacades = sourceRecords.filter(a=>a.kind==='facade' && !a.motion)
    .sort((a,b)=>distance(a.position,[0,0,0])-distance(b.position,[0,0,0])).slice(0,4);
const auditFile='unreal/Saved/Review/cinematic-round2-engineering-20261015/final-scene-audit.json';
const audit=fs.existsSync(path.join(root,auditFile))?readJson(auditFile):null;
if (audit) provenance.push({path:auditFile,sha256:hash(fs.readFileSync(path.join(root,auditFile))),origin:'optional-native-baseline-audit'});
const p3=nearFacades.map((a,index)=>{
    const b=bySeed.get(owners.get(a.global));
    if(!b)throw Error('P3 host building not identified: '+a.global);
    const label='Near facade window frames '+(index+1), actor=audit?.original.find(x=>x.label===label&&x.tags.includes('DistantStars.FacadeDetail'));
    const native=nativeTransform(a);
    if(audit&&(!actor||distance(native.position_cm,actor.transform.position)>.02||qdot(native.rotation_xyzw,actor.transform.rotation)<.99999999))
        throw Error('P3 native audit mismatch: '+label);
    return {...b,label,anchor_global:a.global,anchor_source:a,expected_native_anchor:native,native_frame_actor_audit:actor||null};
});
const neoGroups=new Map();
for(const a of sourceRecords){const match=a.kind.match(/^neo-(.+)-([01])-/);if(!match)continue;
    const key=JSON.stringify([match[1],a.position,a.rotation,a.scale]);
    if(!neoGroups.has(key))neoGroups.set(key,{model:match[1],lod:Number(match[2]),parts:[]});
    neoGroups.get(key).parts.push(a);
}
const neo=[...neoGroups.values()].map(g=>{
    const a=g.parts[0],arc=15000*Math.atan2(a.position[0],15000-a.position[1]);
    const candidates=local.map(b=>({b,error:Math.hypot(b.arc-arc,b.axial-a.position[2])})).sort((a,b)=>a.error-b.error);
    const {b,error}=candidates[0],plan=neoPlan.find(p=>p.building.seed===b.seed);
    if(error>.002||!plan||plan.model!==g.model)throw Error('Neo placement identity mismatch: '+g.model);
    const q=lib.habitatOrientation(b.arc).multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0,1,0),b.yaw)).toArray();
    if(qdot(q,a.rotation)<.99999999||Math.max(...a.scale.map(v=>Math.abs(v-plan.scale)))>.001)
        throw Error('Neo placement transform mismatch: '+g.model);
    return {...footprint(b),model:g.model,lod_in_source:g.lod,source_instances:g.parts,planned_uniform_scale:plan.scale,
        expected_native_anchor:nativeTransform(a),evidence:{center_error_m:error,rotation_abs_dot:qdot(q,a.rotation),
            planned_scale_max_error:Math.max(...a.scale.map(v=>Math.abs(v-plan.scale)))}};
});
if(neo.length!==40||new Set(neo.map(b=>b.seed)).size!==40||new Set(p3.map(b=>b.seed)).size!==4)throw Error('Protected building counts changed');
const protectedSeeds=[...new Set([...skyline,...p3,...neo].map(b=>b.seed))].sort((a,b)=>a-b);
// Reconstruct bridges and their paired light strips, retaining BOTH host identities.
const plannedBridges=[...lib.planSkybridges(local,neoSeeds),...sectorGroups.flatMap(g=>lib.planSkybridges(g))];
const bridgeOwners=new Map(),bridges=[];
for(const b of plannedBridges){
    const inScope = b.arc>=scope.arcMin-150&&b.arc<=scope.arcMax+150&&b.axial>=scope.axialMin-150&&b.axial<=scope.axialMax+150;
    if(!inScope && !(fabric && b.hostSeeds.some(seed => selectedSeeds.has(seed))))continue;
    const matched=new Map();
    for(const p of [{kind:'skybridge',position:[b.arc,-240+b.height,b.axial],scale:[b.length,4.5,7],yaw:b.yaw,shade:1},
        {kind:'neon',position:[b.arc,-240+b.height-2.35,b.axial],scale:[b.length,.18,7.1],yaw:b.yaw,shade:1,tint:[.42,.34,.24]}])
        for(const a of find(expected(p)))matched.set(a.global,a);
    if(!matched.size)continue;
    const key=[...b.hostSeeds].sort((a,b)=>a-b).join(':')+':'+b.height;
    for(const id of matched.keys()){
        if(owners.has(id)||bridgeOwners.has(id)&&bridgeOwners.get(id)!==key)throw Error('Bridge source ownership collision: '+id);
        bridgeOwners.set(id,key);
    }
    bridges.push({...b,key,source_instances:[...matched.values()]});
}
const unmapped=[];
for(const a of sourceRecords){
    if(a.motion||!allowed.has(a.kind))continue;
    const arc=15000*Math.atan2(a.position[0],15000-a.position[1]),z=a.position[2];
    if(arc>=scope.arcMin&&arc<=scope.arcMax&&z>=scope.axialMin&&z<=scope.axialMax&&!owners.has(a.global)&&!bridgeOwners.has(a.global))unmapped.push(a);
}
if(unmapped.length)throw Error('Unmapped procedural city parts in scope: '+unmapped.slice(0,10).map(a=>a.global).join(','));
const meshKinds=scene.meshes.filter(m=>allowed.has(m.name)).map(m=>({mesh_id:m.id,semantic:m.name,material_ids:m.materials,
    native_mesh:`/Game/Residence/Meshes/SM_${String(m.id).padStart(3,'0')}`,counts:meshCounts.get(m.id)}));
if(meshKinds.some(m=>m.counts.moving))throw Error('A procedural building mesh now contains moving traffic');
const report={schema:2,units:'Source metres, Y up; unwrapped arc/axial metres; yaw radians. Expected native positions are centimetres.',
    source_commit_label:scene.sourceCommit,source_commit_used:false,source_hashes:sourceHashes,provenance,scope,
    matching:{position_tolerance_m:.01,scale_relative_tolerance:2e-6,color_tolerance:2e-6,quat_abs_dot_min:.99999999,
        cross_building_conflicts:0,unmapped_procedural_parts_in_scope:0},
    land_zones:lib.CITY_LAND_ZONES,rail_lines:lib.CITY_RAIL_LINES,rail_pylons,all_buildings:all,
    meshKinds,buildings,bridges,protected:{skyline,p3,neo,seeds:protectedSeeds},protected_building_seeds:protectedSeeds,
    limitations:['No live native instance read: editor consumer must uniquely verify current transforms/custom data before editing.',
        'Duplicate source transforms retain every global index and static ordinal; each belongs to exactly one building or bridge.',
        'Skybridges depend on both host seeds; handle their paired light strip whenever either host is replaced.',
        'Seven skyline supports and four P3 frame hosts are protected as complete buildings, not individual masses.',
        'The historical sourceCommit label is unavailable; verified source hashes define this reconstruction.']};
if (fabric) report.fabric_whole_building_bindings = true;
const output=path.resolve(process.env.DS_URBANISM_SOURCE_OUTPUT||path.join(root,'unreal/Saved/Urbanism',fabric?'fabric-source.json':'source.json'));
fs.mkdirSync(path.dirname(output),{recursive:true});
fs.writeFileSync(output+'.tmp',JSON.stringify(report));fs.renameSync(output+'.tmp',output);
console.log(JSON.stringify({output,all_buildings:all.length,selected_buildings:buildings.length,mapped_building_parts:owners.size,
    mapped_bridge_parts:bridgeOwners.size,bridges:bridges.length,rail_pylons:rail_pylons.length,protected_seeds:protectedSeeds.length,
    skyline:skyline.map(b=>({name:b.name,seed:b.seed,parts:b.source_instances.length})),p3:p3.map(b=>({label:b.label,seed:b.seed,parts:b.source_instances.length})),
    neo:neo.length,unmapped:unmapped.length,source_hashes:sourceHashes}));
