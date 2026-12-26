/** Read-only D5 geometric visibility: perspective depth raster of frozen source
 * triangles and the old/new authored street solids, at native review resolution.
 * No render settings/assets are modified. Transparent surfaces do not occlude.
 * This is a geometry audit, not an Unreal material/alpha/Nanite visibility pass.
 */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';

const ROOT=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const read=p=>JSON.parse(fs.readFileSync(path.resolve(ROOT,p),'utf8'));
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const unit=a=>a.map(x=>x/Math.hypot(...a));
const hash=p=>crypto.createHash('sha256').update(fs.readFileSync(path.resolve(ROOT,p))).digest('hex');

export class DepthRaster {
    constructor(width,height,fov) {
        this.width=width;this.height=height;this.focal=height/(2*Math.tan(fov*Math.PI/360));
        this.depth=new Float32Array(width*height);this.owner=new Int32Array(width*height);
    }
    triangle(a,b,c,id) {
        // Clip in camera space; perspective reciprocal depth is linear on screen.
        const near=.1;let polygon=[a,b,c],clipped=[];
        for(let i=0;i<polygon.length;i++) {
            const p=polygon[i],q=polygon[(i+1)%polygon.length];
            if(p[2]>=near)clipped.push(p);
            if((p[2]>=near)!=(q[2]>=near)) {
                const t=(near-p[2])/(q[2]-p[2]);clipped.push(p.map((v,k)=>v+(q[k]-v)*t));
            }
        }
        for(let i=1;i+1<clipped.length;i++)this.screen(clipped[0],clipped[i],clipped[i+1],id);
    }
    screen(a,b,c,id) {
        const w=this.width,h=this.height,f=this.focal;
        const ax=w/2+a[0]/a[2]*f,ay=h/2-a[1]/a[2]*f;
        const bx=w/2+b[0]/b[2]*f,by=h/2-b[1]/b[2]*f;
        const cx=w/2+c[0]/c[2]*f,cy=h/2-c[1]/c[2]*f;
        const denominator=(by-cy)*(ax-cx)+(cx-bx)*(ay-cy);
        if(Math.abs(denominator)<1e-10)return;
        const xmin=Math.max(0,Math.ceil(Math.min(ax,bx,cx)-.5));
        const xmax=Math.min(w-1,Math.floor(Math.max(ax,bx,cx)-.5));
        const ymin=Math.max(0,Math.ceil(Math.min(ay,by,cy)-.5));
        const ymax=Math.min(h-1,Math.floor(Math.max(ay,by,cy)-.5));
        const da=(by-cy)/denominator,db=(cy-ay)/denominator;
        const ia=1/a[2],ib=1/b[2],ic=1/c[2];
        for(let y=ymin;y<=ymax;y++) {
            let u=((by-cy)*(xmin+.5-cx)+(cx-bx)*(y+.5-cy))/denominator;
            let v=((cy-ay)*(xmin+.5-cx)+(ax-cx)*(y+.5-cy))/denominator;
            for(let x=xmin;x<=xmax;x++,u+=da,v+=db) {
                if(u< -1e-7||v< -1e-7||u+v>1.0000001)continue;
                const z=u*ia+v*ib+(1-u-v)*ic,index=y*w+x;
                if(z>this.depth[index]) {this.depth[index]=z;this.owner[index]=id;}
            }
        }
    }
}

function selfTest() {
    const r=new DepthRaster(100,100,90);
    r.triangle([-10,-10,20],[10,-10,20],[0,10,20],1);
    r.triangle([-5,-5,10],[5,-5,10],[0,5,10],2);
    assert.equal(r.owner[50*100+50],2,'near triangle hides far triangle');
    r.triangle([-2,-2,15],[2,-2,15],[0,2,15],3);
    assert.equal(r.owner[50*100+50],2,'draw order must not replace closer surface');
    r.triangle([-2,-2,-5],[2,-2,-5],[0,2,-5],4);
    assert.equal(r.owner[50*100+50],2,'behind-camera surfaces are invisible');
    const clip=new DepthRaster(100,100,90);
    clip.triangle([-.2,-.2,-1],[2,-2,5],[0,2,5],7);
    assert(clip.owner.some(id=>id===7),'near-plane crossing remains visible');
    console.log('D5 raster self-test: perspective depth, draw order, behind-camera and near clipping passed');
}

function worldGeometry(mesh,instance) {
    const p=mesh.positions,q=instance.rotation,s=instance.scale,t=instance.position;
    const [x,y,z,w]=q,xx=x*x,yy=y*y,zz=z*z;
    const m=[1-2*(yy+zz),2*(x*y-z*w),2*(x*z+y*w),2*(x*y+z*w),1-2*(xx+zz),2*(y*z-x*w),2*(x*z-y*w),2*(y*z+x*w),1-2*(xx+yy)];
    const out=new Float32Array(p.length),lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];
    for(let i=0;i<p.length;i+=3) {
        const a=p[i]*s[0],b=p[i+1]*s[1],c=p[i+2]*s[2];
        for(let k=0;k<3;k++) {const v=m[k*3]*a+m[k*3+1]*b+m[k*3+2]*c+t[k];out[i+k]=v;lo[k]=Math.min(lo[k],v);hi[k]=Math.max(hi[k],v);}
    }
    const center=lo.map((v,k)=>(v+hi[k])/2),radius=Math.hypot(...hi.map((v,k)=>(v-lo[k])/2));
    return {positions:out,indices:mesh.indices,center,radius};
}
function partGeometry(part,owner) {
    return {...worldGeometry(part,{position:[0,0,0],rotation:[0,0,0,1],scale:[1,1,1]}),owner};
}

function render(objects,camera,width,height) {
    const forward=unit(camera.target.map((v,k)=>v-camera.position[k]));
    const right=unit(cross(forward,[0,1,0])),up=cross(right,forward);
    const r=new DepthRaster(width,height,camera.fov),halfY=Math.tan(camera.fov*Math.PI/360),halfX=halfY*width/height;
    let triangles=0,visibleObjects=0;
    for(const obj of objects) {
        const relative=obj.center.map((v,k)=>v-camera.position[k]);
        const x=dot(relative,right),y=dot(relative,up),z=dot(relative,forward),radius=obj.radius;
        if(z+radius<.1||Math.abs(x)>z*halfX+radius*Math.hypot(1,halfX)||Math.abs(y)>z*halfY+radius*Math.hypot(1,halfY))continue;
        visibleObjects++;
        const projected=new Float32Array(obj.positions.length),p=obj.positions;
        for(let i=0;i<p.length;i+=3) {
            const a=p[i]-camera.position[0],b=p[i+1]-camera.position[1],c=p[i+2]-camera.position[2];
            projected[i]=a*right[0]+b*right[1]+c*right[2];
            projected[i+1]=a*up[0]+b*up[1]+c*up[2];
            projected[i+2]=a*forward[0]+b*forward[1]+c*forward[2];
        }
        const vertex=i=>[projected[i*3],projected[i*3+1],projected[i*3+2]];
        for(let i=0;i<obj.indices.length;i+=3) {
            r.triangle(vertex(obj.indices[i]),vertex(obj.indices[i+1]),vertex(obj.indices[i+2]),obj.owner);triangles++;
        }
    }
    return {r,triangles,visibleObjects};
}

async function main() {
    if(process.argv.includes('--self-test')){selfTest();return;}
    const output=path.resolve(process.argv[2]??path.join(ROOT,'unreal/Saved/Review/fabric-visibility'));
    if(fs.existsSync(output))throw Error('Protect earlier visibility evidence; use a fresh output directory');
    fs.mkdirSync(output,{recursive:true});
    const scenePath='unreal/Content/SceneData/residence.json',binaryPath='unreal/Content/SceneData/residence.bin';
    const sourcePath='unreal/Saved/Urbanism/fabric-source.json',planPath='unreal/Saved/Urbanism/fabric-plan.json';
    const streetPath=process.argv[3]??'unreal/Saved/Urbanism/fabric-visibility.json',cameraPath='scripts/unreal/review-daylight-cameras.json';
    const scene=read(scenePath),source=read(sourcePath),plan=read(planPath),street=read(streetPath),config=read(cameraPath);
    const bytes=fs.readFileSync(path.join(ROOT,binaryPath));
    const meshes=scene.meshes.map(m=>({...m,positions:new Float32Array(bytes.buffer,bytes.byteOffset+m.positions.offset,m.positions.count),indices:new Uint32Array(bytes.buffer,bytes.byteOffset+m.indices.offset,m.indices.count)}));
    const owners=[{id:'occluder',ratio:0}],bySeed=new Map(),instanceOwners=new Int32Array(scene.instances.length);
    for(const building of source.buildings) {
        const id=owners.length;bySeed.set(building.seed,id);
        owners.push({id:String(building.seed),ratio:building.height/Math.min(building.width,building.depth),height:building.height,width:building.width,depth:building.depth});
        for(const instance of building.source_instances)instanceOwners[instance.global]=id;
    }
    // Neo templates are placement reservations, not actual geometry dimensions.
    // Use the union of authored local bounds with their verified uniform scales.
    for(const building of source.protected.neo) {
        const id=bySeed.get(building.seed),lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];
        for(const instance of building.source_instances) {
            instanceOwners[instance.global]=id;
            if(Math.max(...instance.scale)-Math.min(...instance.scale)>1e-5)throw Error('Neo scale is not uniform');
            const p=meshes[instance.mesh].positions;
            for(let i=0;i<p.length;i+=3)for(let k=0;k<3;k++) {const v=p[i+k]*instance.scale[k];lo[k]=Math.min(lo[k],v);hi[k]=Math.max(hi[k],v);}
        }
        const size=hi.map((v,k)=>v-lo[k]);Object.assign(owners[id],{ratio:size[1]/Math.min(size[0],size[2]),height:size[1],width:size[0],depth:size[2],actual_neo_bounds:true});
    }
    const baseRatios=owners.map(b=>b.ratio),afterRatios=[...baseRatios];
    for(const [seed,factor] of Object.entries(plan.shortened_building_factors))afterRatios[bySeed.get(Number(seed))]*=factor;
    const changes=new Map(plan.instances.map(i=>[i.global_index,i]));
    const removed=new Set(read('unreal/Content/SceneData/cinematic-urbanism-plan.json').remove_source_instances);
    const before=[],after=[];
    for(let i=0;i<scene.instances.length;i++) {
        if(removed.has(i))continue;
        const instance=scene.instances[i],mesh=meshes[instance.mesh];
        if(mesh.materials.some(id=>scene.materials[id].opacity<1))continue;
        const obj={...worldGeometry(mesh,instance),owner:instanceOwners[i]};before.push(obj);
        const change=changes.get(i);
        if(!change)after.push(obj);
        else if(change.mode!=='collapse')after.push({...worldGeometry(mesh,change.target),owner:instanceOwners[i]});
    }
    for(const phase of ['before','after']) {
        const objects=phase==='before'?before:after,ratios=phase==='before'?baseRatios:afterRatios;
        for(const building of street[phase].buildings) {
            let id=owners.findIndex(b=>b.id===building.id);
            if(id<0){id=owners.length;owners.push({id:building.id});}
            ratios[id]=building.ratio;
            for(const part of building.parts)objects.push(partGeometry(part,id));
        }
        for(const part of street[phase].occluders)objects.push(partGeometry(part,0));
    }
        const thresholds=[1,8,32,128],report={schema:2,width:config.width,height:config.height,
        canonical_minimum_visible_pixels:8,ratio_definition:'height / min(width,depth) > 6; same complete building identity before/after',
        method:'CPU perspective triangle depth buffer, source opaque geometry plus authored street solids, both triangle sides; transparency excluded',
        limitations:['Geometric visibility estimate, not Unreal pixel segmentation. Material alpha, foliage, extra cinematic skyline/endcap/Minerva geometry and distance culling are not simulated.','Both old/new street blocks use their complete authored footprint and height; maximum individual solid ratios are recorded separately in the geometry export. Protected Neo uses actual authored bounds, not placement templates.','Display lighting does not influence this count; ID masks must be compared with native screenshots.'],
        inputs:Object.fromEntries([scenePath,binaryPath,sourcePath,planPath,streetPath,cameraPath].map(p=>[p,hash(p)])),phases:{}};
    for(const [phase,objects,ratios] of [['before',before,baseRatios],['after',after,afterRatios]]) {
        const cameras={},union=new Set();
        for(const camera of config.cameras) {
            const {r,triangles,visibleObjects}=render(objects,camera,config.width,config.height),counts=new Map();
            for(const id of r.owner)if(id)counts.set(id,(counts.get(id)??0)+1);
            const summaries={};
            for(const threshold of thresholds) {
                const ids=[...counts.keys()].filter(id=>counts.get(id)>=threshold),needles=ids.filter(id=>ratios[id]>6);
                summaries[threshold]={visible:ids.length,needles:needles.length,fraction:ids.length?needles.length/ids.length:0};
                if(threshold===8)for(const id of ids)union.add(id);
            }
            const visible=[...counts].filter(([,pixels])=>pixels>=8).map(([id,pixels])=>({id:owners[id].id,pixels,ratio:ratios[id],needle:ratios[id]>6}));
            cameras[camera.name]={thresholds:summaries,visible,triangles,visible_objects:visibleObjects};
            const pixels=Buffer.alloc(config.width*config.height*3);
            for(let i=0;i<r.owner.length;i++) {
                const id=r.owner[i],color=!id?(r.depth[i]>0?[50,50,50]:[0,0,0]):ratios[id]>6?[255,60,40]:[70+(id*37)%90,120+(id*17)%100,100+(id*13)%100];
                for(let k=0;k<3;k++)pixels[i*3+k]=color[k];
            }
            fs.writeFileSync(path.join(output,`${phase}-${camera.name}.ppm`),Buffer.concat([Buffer.from(`P6\n${config.width} ${config.height}\n255\n`),pixels]));
            console.log(phase,camera.name,JSON.stringify(summaries[8]));
        }
        const needles=[...union].filter(id=>ratios[id]>6);
        report.phases[phase]={cameras,union:{visible:union.size,needles:needles.length,fraction:needles.length/union.size}};
    }
    fs.writeFileSync(path.join(output,'report.json'),JSON.stringify(report,null,2)+'\n');
    console.log(JSON.stringify(Object.fromEntries(Object.entries(report.phases).map(([phase,value])=>[phase,value.union]))));
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url))await main();
