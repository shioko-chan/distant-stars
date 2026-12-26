/** Original web strategic views; System was SVG, so it is a design reference, not a camera match. */
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {spawnSync} from 'node:child_process';
import {createServer} from 'vite';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const harness=path.join(root,'unreal/Saved/Review/WebStrategyHarness');
const out=path.join(root,'unreal/Saved/Review',process.argv[2]??'web-strategic');
if(fs.existsSync(out))throw new Error('Preserving existing capture: '+out);
function command(cmd,args,extra={}){const r=spawnSync(cmd,args,{cwd:root,encoding:'utf8',maxBuffer:64*1024*1024,...extra});if(r.status!==0)throw new Error(r.stderr);return r.stdout;}
const commit=command('git',['rev-parse','web']).trim();
fs.mkdirSync(harness,{recursive:true});
command('tar',['-xf','-','-C',harness],{input:command('git',['archive',commit,'src'],{encoding:null})});
const cache=path.join(root,'unreal/Saved/Review/WebHarness/node_modules');
if(!fs.existsSync(harness+'/node_modules'))fs.symlinkSync(cache,harness+'/node_modules');
for(const name of ['earth'])if(!fs.existsSync(harness+'/src/content/'+name))fs.symlinkSync(root+'/src/content/'+name,harness+'/src/content/'+name);
fs.writeFileSync(harness+'/index.html',`<!doctype html><html><head><link rel="icon" href="data:"><style>
html,body,#root,.galaxy-map,.system-view,.planet-canvas{margin:0;width:100%;height:100%;overflow:hidden;background:#040a12}canvas{display:block}svg{width:100%;height:100%}button,.surface-tools,.surface-draft-panel,.system-zoom{display:none!important}</style></head><body><div id="root"></div><script type="module">
import React from 'react';import{createRoot}from'react-dom/client';import{createGame}from'./src/simulation/world';import{getPlayerView}from'./src/simulation/queries';
import{GalaxyMap}from'./src/presentation/GalaxyMap';import{SystemView}from'./src/presentation/SystemView';import{PlanetView}from'./src/presentation/PlanetView';
const state=createGame(71039),view=getPlayerView(state),noop=()=>{},root=createRoot(document.getElementById('root'));
window.showReview=mode=>{const props=mode==='GalaxyMap'?{state:view,selectedId:'sol',onSelect:noop,onSelectShip:noop}:mode==='SystemView'?{system:view.systems.find(s=>s.id==='sol'),worlds:state.worlds,intel:view.intel,onSelect:noop,onSurface:noop,onExplore:noop}:{world:state.worlds['sol-planet-2'],time:state.time,distance:0,credits:state.credits,act:noop};root.render(React.createElement({GalaxyMap,SystemView,PlanetView}[mode],props));};window.ready=true;
</script></body></html>`);
const {chromium}=await import(pathToFileURL(cache+'/playwright/index.mjs').href);
const server=await createServer({root:harness,configFile:false,publicDir:root+'/public',esbuild:{jsx:'automatic'},server:{host:'127.0.0.1',port:5198,strictPort:true,fs:{allow:[root,harness,fs.realpathSync(cache+'/three')]}}});
let browser;
try{await server.listen();browser=await chromium.launch({executablePath:command('which',['chromium']).trim(),headless:true,args:['--no-sandbox','--enable-gpu','--ignore-gpu-blocklist','--use-gl=angle','--use-angle=gl','--disable-software-rasterizer']});
const page=await browser.newPage({viewport:{width:1920,height:1080},deviceScaleFactor:1}),errors=[];
page.on('pageerror',e=>errors.push(e.message));page.on('response',r=>{if(r.status()>=400)errors.push(r.status()+' '+r.url());});
await page.goto('http://127.0.0.1:5198');await page.waitForFunction(()=>window.ready);
fs.mkdirSync(out,{recursive:true});
for(const mode of ['GalaxyMap','SystemView','PlanetView']){
 await page.evaluate(mode=>window.showReview(mode),mode);
 await page.waitForTimeout(4000);
 await page.evaluate(()=>new Promise(resolve=>{let n=0;function frame(){if(++n>=120)resolve();else requestAnimationFrame(frame);}requestAnimationFrame(frame);}));
 await page.screenshot({path:out+'/'+mode+'.png'});console.log('WEB_STRATEGIC: '+mode);
}
fs.writeFileSync(out+'/run.json',JSON.stringify({commit,seed:71039,width:1920,height:1080,chromium:browser.version(),errors,note:'Original web components/materials, default cameras; UI labels hidden. System is original SVG, not a perspective-camera comparison.'},null,2));
if(errors.length)throw new Error(errors.join('\n'));
}finally{await browser?.close();await server.close();}
