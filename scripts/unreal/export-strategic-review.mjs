/** Capture actual presentation output at seed 71039 without changing runtime source. */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { createElement } from 'react';
import { renderToString } from 'react-dom/server';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const out=path.join(root,'unreal/Saved/Review/StrategicFixtures');
fs.mkdirSync(out,{recursive:true});
let captured, updates=[];
globalThis.__captureViewport=(mode,key,camera,objects)=>{captured={mode,key,camera,objects};};
globalThis.__captureGeometry=(objects,remove=[])=>updates.push({objects,remove});
globalThis.innerWidth=1920;globalThis.innerHeight=1080;
const server=await createServer({root,configFile:false,server:{middlewareMode:true},esbuild:{jsx:'automatic'},
    optimizeDeps:{noDiscovery:true,include:[]},plugins:[{name:'capture-presentation',enforce:'pre',transform(code,id){
        if(id.endsWith('/native/useViewport.ts')) return code.replace('    const host =','    globalThis.__captureViewport(mode,key,initial,objects);\n    const host =');
        if(id.endsWith('/native/bridge.ts')) return code.replace("export function updateObjects(objects: NativeObject[], remove: string[] = []) { geometry('objects', objects, remove); }",'export function updateObjects(objects: NativeObject[], remove: string[] = []) { globalThis.__captureGeometry(objects,remove); }')+'\nexport {geometryPacket};';
    }}]});
try {
    const {createGame}=await server.ssrLoadModule('/src/simulation/world.ts');
    const {getPlayerView}=await server.ssrLoadModule('/src/simulation/queries.ts');
    const {geometryPacket}=await server.ssrLoadModule('/src/presentation/native/bridge.ts');
    const {NativeTerrain}=await server.ssrLoadModule('/src/presentation/native/geometry.ts');
    const {geographicPoint}=await server.ssrLoadModule('/src/simulation/terrain.ts');
    const {surfacePosition,scale,length}=await server.ssrLoadModule('/src/presentation/native/math.ts');
    const state=createGame(71039),view=getPlayerView(state);
    function packet(name,type,objects,remove=[]){
        fs.writeFileSync(path.join(out,name+'.dsg'),Buffer.from(geometryPacket(type,1,objects,remove)));
        return 'StrategicFixtures/'+name+'.dsg';
    }
    function manifest(scene,units,cameras){
        fs.writeFileSync(path.join(out,scene+'.json'),JSON.stringify({width:1920,height:1080,screenPercentage:67,seconds:0,warmupFrames:300,captureFrames:900,sampleStart:300,sampleFrames:600,
            map:'/Game/Maps/'+scene[0].toUpperCase()+scene.slice(1),units,seed:71039,cameras},null,2));
    }
    for(const [scene,component,props] of [
        ['galaxy','GalaxyMap',{state:view,selectedId:'sol',onSelect(){},onSelectShip(){}}],
        ['system','SystemView',{system:view.systems.find(s=>s.id==='sol'),worlds:state.worlds,intel:view.intel,onSelect(){},onSurface(){},onExplore(){}}]]){
        const module=await server.ssrLoadModule('/src/presentation/'+component+'.tsx');
        renderToString(createElement(module[component],props));
        const file=packet(scene,'replace-objects',captured.objects);
        manifest(scene,1000,[{name:'Review_'+component,...captured.camera,packets:[file]}]);
    }
    const terrain=new NativeTerrain('sol-planet-2');
    const near=geographicPoint(40,-100), ground=length(surfacePosition(near,0,'sol-planet-2'));
    const cameras=[{name:'Review_PlanetGlobe',position:[5,3,5],target:[0,0,0],fov:42},
        {name:'Review_PlanetGround',position:scale(near,ground+.0008),target:scale(geographicPoint(40.015,-99.97),ground),fov:55}];
    for(const camera of cameras){
        updates=[];terrain.update(camera.position);
        camera.packets=updates.map((update,i)=>packet(camera.name+'-'+i,'objects',update.objects,update.remove));
    }
    manifest('planet',100000,cameras);
    fs.writeFileSync(path.join(out,'source.json'),JSON.stringify({seed:71039,method:'React SSR capture of original useViewport arguments; NativeTerrain original update(); original geometryPacket DSG1 encoder'},null,2));
    console.log(out);
} finally {await server.close();}
