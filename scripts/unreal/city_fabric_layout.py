"""CPU preparation for the native city fabric patch; source identities stay frozen."""
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import zlib

import cinematic_urbanism_layout as layout

ROOT = Path(__file__).resolve().parents[2]
DISTANCE = 8000.
COLLAPSED = 1.e-6


def distance(building):
    return math.hypot(2*(layout.RADIUS-layout.GROUND)*math.sin(building['arc']/(2*layout.RADIUS)), building['axial'])


def plan(source, streets):
    removed = set(streets['remove_source_instances'])
    protected = set(source['protected']['seeds'])
    changes, far, shortened, before, after = {}, set(), {}, [], []
    def change(instance, mode, factor=1.):
        index = instance['global']
        if index in removed: return
        if index in changes: raise ValueError('Conflicting fabric instance ownership: '+str(index))
        p, q, scale = (list(instance[k]) for k in ('position','rotation','scale'))
        if mode == 'collapse': scale = [COLLAPSED]*3
        else:
            theta = math.atan2(p[0],layout.RADIUS-p[1])
            height = layout.RADIUS-math.hypot(p[0],layout.RADIUS-p[1])
            p = layout.point(theta*layout.RADIUS,layout.GROUND+(height-layout.GROUND)*factor,p[2])
            scale[1] *= factor
        changes[index] = dict(global_index=index,mesh=instance['mesh'],index=instance['ordinal'],
                              mode=mode,source={k:instance[k] for k in ('position','rotation','scale')},
                              target=dict(position=p,rotation=q,scale=scale))
    for b in source['buildings']:
        is_far = distance(b) > DISTANCE and b['seed'] not in protected
        if is_far:
            far.add(b['seed'])
            for instance in b['source_instances']: change(instance,'collapse')
            continue
        if not b['source_instances'] or all(a['global'] in removed for a in b['source_instances']): continue
        factor = 1. if b['seed'] in protected else min(1.,180./b['height'],5.5*min(b['width'],b['depth'])/b['height'])
        before.append(dict(seed=b['seed'],height=b['height'],width=b['width'],depth=b['depth'],arc=b['arc'],axial=b['axial']))
        after.append(dict(before[-1],height=b['height']*factor))
        if factor < 1.:
            shortened[b['seed']] = factor
            for instance in b['source_instances']: change(instance,'shorten',factor)
    bridges = []
    for bridge in source['bridges']:
        if any(seed in far or seed in shortened for seed in bridge['hostSeeds']):
            for instance in bridge['source_instances']: change(instance,'collapse')
            bridges.append(bridge['key'])
    return dict(schema=1,version='city-fabric-1',distance_m=DISTANCE,collapse_scale=COLLAPSED,
                source_hashes=source['source_hashes'],protected_seeds=sorted(protected),
                street_plan_sha256=hashlib.sha256(json.dumps(streets,sort_keys=True).encode()).hexdigest(),
                instances=[changes[k] for k in sorted(changes)],far_building_seeds=sorted(far),
                shortened_building_factors=shortened,removed_bridge_keys=bridges,
                near_buildings_before=before,near_buildings_after=after)


def land_mask(source, path, width=2048, height=1024):
    """Unique ring-wide land-use mask. R park, G water, B farm; no repeating tile.

    Conservative pixel coverage keeps proxy city surfaces off protected greenery.
    The original land meshes, waterways and rail geometry remain present.
    """
    pixels = bytearray(width*height*4)
    dx,dz = layout.CIRCUMFERENCE/width,(layout.AXIAL_MAX-layout.AXIAL_MIN)/height
    kinds = sorted(set(z['kind'] for z in source['land_zones']))
    for zone in source['land_zones']:
        channel = 1 if zone['kind'] in ('lake','river','water') else 2 if 'farm' in zone['kind'] else 0
        if zone['shape']=='band':
            xmin,xmax,zmin,zmax=-layout.CIRCUMFERENCE/2,layout.CIRCUMFERENCE/2,zone['axialMin'],zone['axialMax']
        elif zone['shape']=='rect':
            xmin,xmax,zmin,zmax=layout.footprint(zone)
        else:
            xmin,xmax=zone['arc']-zone['radiusArc']*1.2,zone['arc']+zone['radiusArc']*1.2
            zmin,zmax=zone['axial']-zone['radiusAxial']*1.2,zone['axial']+zone['radiusAxial']*1.2
        for y in range(max(0,math.floor((zmin-layout.AXIAL_MIN)/dz)-1),min(height,math.ceil((zmax-layout.AXIAL_MIN)/dz)+1)):
            z=layout.AXIAL_MIN+(y+.5)*dz
            for rawx in range(math.floor((xmin+layout.CIRCUMFERENCE/2)/dx)-1,math.ceil((xmax+layout.CIRCUMFERENCE/2)/dx)+1):
                x=rawx%width; arc=-layout.CIRCUMFERENCE/2+(x+.5)*dx
                if any(layout.in_land(zone,arc+a*dx,z+b*dz) for a,b in ((0,0),(-.5,-.5),(-.5,.5),(.5,-.5),(.5,.5))):
                    pixels[(y*width+x)*4+channel]=255
    # Area coverage from actual whole-ring building footprints, aggregated into
    # 128x64 neighbourhoods. Alpha describes real urban density, not window noise.
    nw,nh=128,64
    density=[0.]*(nw*nh)
    area=layout.CIRCUMFERENCE/nw*24000/nh
    for b in source['all_buildings']:
        x=int((b['arc']+layout.CIRCUMFERENCE/2)/layout.CIRCUMFERENCE*nw)%nw
        y=max(0,min(nh-1,int((b['axial']-layout.AXIAL_MIN)/24000*nh)))
        density[y*nw+x]+=b['width']*b['depth']/area
    for y in range(height):
        for x in range(width):
            value=density[min(nh-1,y*nh//height)*nw+x*nw//width]
            pixels[(y*width+x)*4+3]=round(min(1.,value/.65)*255)
    def chunk(kind,data):
        return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
    rows=b''.join(b'\0'+pixels[y*width*4:(y+1)*width*4] for y in range(height))
    png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(rows,6))+chunk(b'IEND',b'')
    path.parent.mkdir(parents=True,exist_ok=True)
    if not path.exists() or path.read_bytes()!=png: path.write_bytes(png)
    return dict(path=str(path),sha256=hashlib.sha256(png).hexdigest(),width=width,height=height,kinds=kinds)


def main():
    source=json.loads((ROOT/'unreal/Saved/Urbanism/fabric-source.json').read_text())
    if not source.get('fabric_whole_building_bindings'): raise ValueError('Rebuild the complete --fabric identity source first')
    streets=json.loads((ROOT/'unreal/Content/SceneData/cinematic-urbanism-plan.json').read_text())
    result=plan(source,streets)
    result['land_mask']=land_mask(source,ROOT/'unreal/Saved/Urbanism/fabric-land-mask.png')
    path=ROOT/'unreal/Saved/Urbanism/fabric-plan.json'
    text=json.dumps(result,indent=2)+'\n'
    if not path.exists() or path.read_text()!=text:
        temporary=path.with_suffix('.json.tmp');temporary.write_text(text);os.replace(temporary,path)
    print(json.dumps(dict(instances=len(result['instances']),far_buildings=len(result['far_building_seeds']),
        shortened_buildings=len(result['shortened_building_factors']),bridges=len(result['removed_bridge_keys']),
        output=str(path))))


if __name__=='__main__': main()
