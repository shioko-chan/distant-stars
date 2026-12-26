"""Deterministic, metre-based urban right-of-way authoring. No Unreal dependency.

The local graph, its pavement, building setbacks and the unique whole-ring road
map share arc/axial coordinates. This is an authoring plan, not simulation data.
"""
import argparse
import hashlib
import heapq
import json
import math
import struct
import zlib
from collections import defaultdict, deque
from pathlib import Path

RADIUS = 15000.0
GROUND = -240.0
CIRCUMFERENCE = 2 * math.pi * RADIUS
AXIAL_MIN, AXIAL_MAX = -3.5, 23996.5
SCOPE = (-2400., 2400., 70., 6800.)
VERSION = 'urbanism-1'

# Native fabric profiles. The historical street plan and source-building identity
# reconstruction stay unchanged; only the owned street blocks use these masses.
LANDMARK_CLADDING = (.68,.68,.61)
FABRIC_TYPES = (
    dict(name='StreetWall', height=(18., 36.), window=2.4, floor=3.6, occupancy=.60, kelvin=3000.),
    dict(name='Slab', height=(42., 120.), window=3.6, floor=4.2, occupancy=.52, kelvin=3600.),
    dict(name='SetbackTower', height=(60., 180.), window=2.1, floor=4.2, occupancy=.42, kelvin=4200.),
    dict(name='Courtyard', height=(24., 72.), window=1.8, floor=3.6, occupancy=.68, kelvin=2700.),
    dict(name='Terrace', height=(24., 90.), window=4.2, floor=4.8, occupancy=.62, kelvin=3200.),
    dict(name='LandmarkArch', height=(54., 180.), window=3.0, floor=4.8, occupancy=.36, kelvin=3900.),
)


def fabric_masses(block):
    """Six metre-scale profiles inside the approved footprint; no new land take.

    Zipf rank 1 is the common, low height; high ranks are rarer. Individual
    above-podium volumes are limited to 5.5 times their narrower dimension.
    Returns rectangular solids (rect, bottom, top, material slot) and metadata.
    """
    seed = int.from_bytes(hashlib.sha256(block['id'].encode()).digest()[:4], 'little')
    random = rng(seed)
    kind = min(5, int(next(random) * 6))
    profile = FABRIC_TYPES[kind]
    weights = [k ** -1.6 for k in range(1, 15)]
    pick, rank = next(random) * sum(weights), 1
    for rank, weight in enumerate(weights, 1):
        pick -= weight
        if pick <= 0: break
    lo, hi = profile['height']
    height = lo + (hi-lo) * (rank-1) / 13
    x, z, w, d = (block[k] for k in ('arc', 'axial', 'width', 'depth'))
    x0, x1, z0, z1 = footprint(block)
    solids = []
    slot = 6 + kind
    def add(rect, bottom, top, material=slot):
        narrow = min(rect[1]-rect[0], rect[3]-rect[2])
        top = min(top, 180., bottom + narrow * 5.5)
        assert top > bottom and x0-1e-6 <= rect[0] < rect[1] <= x1+1e-6
        assert z0-1e-6 <= rect[2] < rect[3] <= z1+1e-6
        solids.append((rect, bottom, top, material))
    podium = min(16., height * .35)
    add((x0,x1,z0,z1), .8, podium)
    if kind == 0:  # Street walls and a lower service wing.
        t = min(w,d) * .32
        add((x0,x1,z0,z0+t), podium-.1, height)
        add((x0,x0+t,z0+t,z1), podium-.1, height*.78)
    elif kind == 1:
        add((x0+w*.12,x1-w*.12,z0+d*.14,z0+d*.52), podium-.1, height)
        add((x0+w*.12,x1-w*.12,z0+d*.67,z1-d*.08), podium-.1, height*.66)
    elif kind == 2:
        height = min(height, min(w,d)*.44*5.5)
        for i, inset in enumerate((.08,.18,.28)):
            add((x0+w*inset,x1-w*inset,z0+d*inset,z1-d*inset),
                podium-.1+(height-podium)*i/3, podium+(height-podium)*(i+1)/3)
    elif kind == 3:
        t=min(w,d)*.24
        for rect in ((x0,x1,z0,z0+t),(x0,x1,z1-t,z1),
                     (x0,x0+t,z0+t,z1-t),(x1-t,x1,z0+t,z1-t)):
            add(rect,podium-.1,height)
    elif kind == 4:
        for i in range(3):
            add((x0+w*i/3,x0+w*(i+1)/3,z0,z1),podium-.1,
                podium+(height-podium)*(i+1)/3)
    else:
        pier = w*.28
        height = min(height, min(pier,d*.66)*5.5)
        for rect in ((x0,x0+pier,z0+d*.17,z1-d*.17),(x1-pier,x1,z0+d*.17,z1-d*.17)):
            add(rect,podium-.1,height)
        add((x0+pier,x1-pier,z0+d*.17,z1-d*.17),height-12.,height)
    # Roof plant rooms are broad, low and attached to the highest occupied roof.
    roof = max(solids, key=lambda item: item[2])
    r,b,t,m = roof
    rw,rd = r[1]-r[0],r[3]-r[2]
    add((r[0]+rw*.25,r[1]-rw*.25,r[2]+rd*.25,r[3]-rd*.25),t-.1,min(180.,t+2.4),3)
    return solids, dict(type=profile['name'], type_index=kind, zipf_rank=rank,
                        height=max(s[2] for s in solids), footprint=list(footprint(block)),
                        window_width_m=profile['window'], floor_height_m=profile['floor'])


def rng(seed):
    value = seed & 0xffffffff
    while True:
        value = (value + 0x6d2b79f5) & 0xffffffff
        t = ((value ^ (value >> 15)) * (value | 1)) & 0xffffffff
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xffffffff)) & 0xffffffff
        yield ((t ^ (t >> 14)) & 0xffffffff) / 4294967296.


def seed_mix(seed, salt):
    return (((seed ^ salt) * 0x45d9f3b) ^ (seed >> 16)) & 0xffffffff


def point(arc, height, axial):
    theta = arc / RADIUS
    radius = RADIUS - height
    return [radius * math.sin(theta), RADIUS - radius * math.cos(theta), axial]


def native(p):
    return [-p[2] * 100., p[0] * 100., p[1] * 100.]


def ground_height(arc):
    # The 16 preserved ground meshes have 48 arc divisions per 1/8 circumference.
    # Sample their actual chord surface, rather than floating over an ideal circle.
    step = 2 * math.pi / 384
    theta = arc / RADIUS
    middle = -math.pi + (math.floor((theta + math.pi) / step) + .5) * step
    return RADIUS - (RADIUS - GROUND) * math.cos(step / 2) / math.cos(theta - middle)


def footprint(item):
    f = item.get('footprint', item)
    return (f['arcMin'], f['arcMax'], f['axialMin'], f['axialMax'])


def rect_overlap(a, b, margin=0.):
    return a[0] < b[1] + margin and a[1] > b[0] - margin and a[2] < b[3] + margin and a[3] > b[2] - margin


def segment_rect(a, b, half_width):
    return (min(a[0], b[0]) - half_width, max(a[0], b[0]) + half_width,
            min(a[1], b[1]) - half_width, max(a[1], b[1]) + half_width)


def in_land(zone, x, z):
    if zone['shape'] == 'band':
        return zone['axialMin'] <= z <= zone['axialMax']
    center = (zone['arcMin'] + zone['arcMax']) / 2 if zone['shape'] == 'rect' else zone['arc']
    dx = (x - center + CIRCUMFERENCE / 2) % CIRCUMFERENCE - CIRCUMFERENCE / 2
    if zone['shape'] == 'rect':
        return abs(dx) <= (zone['arcMax'] - zone['arcMin']) / 2 and zone['axialMin'] <= z <= zone['axialMax']
    u, v = dx / zone['radiusArc'], (z - zone['axial']) / zone['radiusAxial']
    random = rng(zone['seed'])
    a, b = next(random) * 6.3, next(random) * 6.3
    angle = math.atan2(v, u)
    return math.hypot(u, v) <= 1 + .09 * math.sin(3 * angle + a) + .05 * math.sin(5 * angle + b)


def land_touches(rect, zones):
    # At most 12.5 m sampling; supports both narrow roads and entire street blocks.
    nx = max(2, math.ceil((rect[1] - rect[0]) / 12.5))
    nz = max(2, math.ceil((rect[3] - rect[2]) / 12.5))
    for i in range(nx + 1):
        for j in range(nz + 1):
            x, z = rect[0] + (rect[1] - rect[0]) * i / nx, rect[2] + (rect[3] - rect[2]) * j / nz
            if any(in_land(zone, x, z) for zone in zones):
                return True
    return False


def far_roads():
    """Recover actual world partition cuts, not an unrelated repeating city tile."""
    result = []
    def cut(area, connection, seed, level):
        x0, x1, z0, z1 = area
        w, d = x1 - x0, z1 - z0
        random = rng(seed)
        if max(w, d) < 1050 + next(random) * 750 or level > 17:
            return
        along_x = w / d > 1.25 or (w / d > .8 and next(random) > .5)
        width = 18 + next(random) * 37
        split = (x0 if along_x else z0) + (w if along_x else d) * (.36 + next(random) * .28)
        cx0, cx1, cz0, cz1 = connection
        a, b = ([split, cz0], [split, cz1]) if along_x else ([cx0, split], [cx1, split])
        result.append(dict(points=[a, b], half_width_m=width / 2, level=level))
        if along_x:
            cut((x0, split-width/2, z0, z1), (cx0, split, cz0, cz1), seed_mix(seed, 101), level+1)
            cut((split+width/2, x1, z0, z1), (split, cx1, cz0, cz1), seed_mix(seed, 307), level+1)
        else:
            cut((x0, x1, z0, split-width/2), (cx0, cx1, cz0, split), seed_mix(seed, 101), level+1)
            cut((x0, x1, split+width/2, z1), (cx0, cx1, split, cz1), seed_mix(seed, 307), level+1)
    world = (-CIRCUMFERENCE/2, CIRCUMFERENCE/2, AXIAL_MIN, AXIAL_MAX)
    cut(world, world, 731993, 0)
    return result


def simplify(points):
    out = []
    for p in points:
        if len(out) > 1 and (out[-2][0] == out[-1][0] == p[0] or out[-2][1] == out[-1][1] == p[1]):
            out[-1] = p
        else:
            out.append(p)
    return out


def road_segments(roads):
    return [(a, b, road['half_width_m']) for road in roads for a, b in zip(road['points'], road['points'][1:])]


def split_graph(roads):
    segments = road_segments(roads)
    stops = [set((tuple(a), tuple(b))) for a, b, _ in segments]
    for i, (a, b, _) in enumerate(segments):
        for j in range(i):
            c, d, _ = segments[j]
            if a[0] == b[0] and c[1] == d[1]:
                p = (a[0], c[1])
            elif a[1] == b[1] and c[0] == d[0]:
                p = (c[0], a[1])
            else:
                # Shared collinear paths must still share every junction.
                for p in (tuple(a), tuple(b), tuple(c), tuple(d)):
                    if all(min(u[k], v[k]) <= p[k] <= max(u[k], v[k]) for u, v in ((a,b),(c,d)) for k in (0,1)):
                        stops[i].add(p); stops[j].add(p)
                continue
            if all(min(u[k], v[k]) <= p[k] <= max(u[k], v[k]) for u, v in ((a,b),(c,d)) for k in (0,1)):
                stops[i].add(p); stops[j].add(p)
    edges = {}
    for marks, (_, _, width) in zip(stops, segments):
        ordered = sorted(marks)
        for a, b in zip(ordered, ordered[1:]):
            if a == b:
                continue
            key = (a, b)
            edges[key] = max(width, edges.get(key, 0))
    nodes = sorted(set(p for pair in edges for p in pair))
    index = {p: i for i, p in enumerate(nodes)}
    return [list(p) for p in nodes], [dict(a=index[a], b=index[b], half_width_m=w) for (a,b),w in sorted(edges.items())]


def plan(source):
    buildings = source['buildings']
    protected_seeds = set(source['protected']['seeds'])
    protected = [footprint(b) for b in buildings if b['seed'] in protected_seeds]
    for item in source.get('rail_pylons', []):
        protected.append(footprint(item))
    zones = source['land_zones']
    # Only zones which could intersect this authoring region are needed during A*.
    zones = [z for z in zones if z['shape'] == 'blob' and abs(z['arc']) < 5000 and z['axial'] < 9000
             or z['shape'] == 'rect' and rect_overlap(footprint(z), SCOPE)
             or z['shape'] == 'band' and z['axialMin'] < SCOPE[3]]
    step = 25.
    cached = {}
    def free(cell, half):
        key = (cell, half)
        if key in cached:
            return cached[key]
        x, z = cell[0]*step, cell[1]*step
        f = (x-half, x+half, z-half, z+half)
        good = SCOPE[0]+half < x < SCOPE[1]-half and SCOPE[2]+half < z < SCOPE[3]-half
        good = good and not any(rect_overlap(f, p, 8) for p in protected) and not land_touches(f, zones)
        cached[key] = good
        return good
    def nearest(p, half):
        c = (round(p[0]/step), round(p[1]/step))
        for radius in range(20):
            ring = [(c[0]+x,c[1]+z) for x in range(-radius,radius+1) for z in range(-radius,radius+1)
                    if max(abs(x),abs(z)) == radius]
            for q in sorted(ring, key=lambda q:(abs(q[0]-c[0])+abs(q[1]-c[1]),q)):
                if free(q, half): return q
        raise ValueError('No safe road node near '+str(p))
    def route(start, finish, half):
        open_set = [(0., 0., start)]
        score, previous = {start: 0.}, {}
        while open_set:
            _, cost, here = heapq.heappop(open_set)
            if cost != score.get(here): continue
            if here == finish:
                result = [here]
                while here != start:
                    here = previous[here]; result.append(here)
                return simplify([[x*step,z*step] for x,z in reversed(result)])
            for dx,dz in ((0,1),(1,0),(0,-1),(-1,0)):
                nxt = here[0]+dx, here[1]+dz
                if not free(nxt, half): continue
                # Mild turn penalty yields readable boulevards, not pixel staircases.
                turn = .08 if here in previous and (here[0]-previous[here][0],here[1]-previous[here][1]) != (dx,dz) else 0
                value = cost + 1 + turn
                if value < score.get(nxt, math.inf):
                    score[nxt] = value; previous[nxt] = here
                    h = abs(nxt[0]-finish[0])+abs(nxt[1]-finish[1])
                    heapq.heappush(open_set, (value+h,value,nxt))
        raise ValueError('Cannot route protected right-of-way '+str((start,finish)))
    levels = [350, 1350, 2600, 3900, 4800, 6400]
    anchors = {f'{side}{i}':nearest((x,z), 39) for side,x in [('W',-1125),('E',1125)] for i,z in enumerate(levels)}
    requests = [(f'{side}{i}',f'{side}{i+1}',24.) for side in ('W','E') for i in range(5)]
    requests += [(f'W{i}',f'E{i}',24.) for i in (0,4,5)]
    # Short outer links join a parallel service street, making real blocks and loops.
    for side, x in [('W',-2050),('E',2050)]:
        for i in (1,2,3,4): anchors[f'{side}O{i}'] = nearest((x,levels[i]),39)
        requests += [(f'{side}{i}',f'{side}O{i}',16.) for i in (1,2,3,4)]
        requests += [(f'{side}O{i}',f'{side}O{i+1}',16.) for i in (1,2,3)]
    roads = []
    for a,b,half in requests:
        roads.append(dict(id=a+'_'+b, points=route(anchors[a],anchors[b],half+15), half_width_m=half,
                          sidewalk_m=7., reserve_half_width_m=half+15))
    nodes, edges = split_graph(roads)
    segments = road_segments(roads)
    regional_roads = far_roads()
    reserves = [segment_rect(a,b,w+7) for a,b,w in segments]
    # The original world-partition streets remain real empty rights-of-way.
    # New street walls must not cover those same roads in the whole-ring map.
    reserves += [segment_rect(r['points'][0],r['points'][1],r['half_width_m']+8)
                 for r in regional_roads
                 if rect_overlap(segment_rect(r['points'][0],r['points'][1],r['half_width_m']+8),SCOPE)]
    selected = []
    for b in buildings:
        if b['seed'] in protected_seeds or not b.get('source_instances'): continue
        f = footprint(b)
        if any(rect_overlap(f,segment_rect(a,c,w+128)) for a,c,w in segments): selected.append(b)
    selected_seeds = {b['seed'] for b in selected}
    surviving = [footprint(b) for b in buildings if b['seed'] not in selected_seeds]
    blocks = []
    # Repeated frontage is deliberate urban order; courtyard/wing/height composition varies.
    for edge_no, (a,b,w) in enumerate(segments):
        length = math.dist(a,b)
        if length < 160: continue
        ux,uz = (b[0]-a[0])/length, (b[1]-a[1])/length
        for i in range(max(1,int(length//180))):
            t = (i+.5)/max(1,int(length//180)); cx,cz = a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t
            for side in (-1,1):
                random = rng(seed_mix(edge_no*103+i,side+20))
                frontage = min(148.,length/max(1,int(length//180))*.78)
                depth = 66.+next(random)*22
                offset = w+7+10+depth/2
                x,z = cx-uz*side*offset,cz+ux*side*offset
                width_x,depth_z = (frontage,depth) if ux else (depth,frontage)
                f = (x-width_x/2,x+width_x/2,z-depth_z/2,z+depth_z/2)
                if not (SCOPE[0] < f[0] and f[1] < SCOPE[1] and SCOPE[2] < f[2] and f[3] < SCOPE[3]): continue
                if land_touches(f,zones) or any(rect_overlap(f,p,8) for p in surviving+protected): continue
                if any(rect_overlap(f,r,8) for r in reserves) or any(rect_overlap(f,footprint(p),12) for p in blocks): continue
                # Keep elevated railway infrastructure clear, including station overhangs.
                if any((abs(x-l['at']) < width_x/2+42 if l['direction']=='axial' else abs(z-l['at']) < depth_z/2+42)
                       for l in source['rail_lines']): continue
                height = 38.+next(random)*44 + (28 if i%4==0 else 0)
                blocks.append(dict(id=f'Block_{len(blocks):03}',arc=x,axial=z,width=width_x,depth=depth_z,
                                   height=height,front_axis='x' if ux else 'z',side=side,front_normal=[-uz*side,ux*side],variant=len(blocks)%4,
                                   frontage_m=frontage,street_setback_m=10.,
                                   footprint=dict(zip(('arcMin','arcMax','axialMin','axialMax'),f))))
    # Split roads are the authoritative graph, not just coincident overlapping strips.
    adjacency=defaultdict(set)
    for edge in edges:
        adjacency[edge['a']].add(edge['b']); adjacency[edge['b']].add(edge['a'])
    visited=set(); pending=[0]
    while pending:
        current=pending.pop()
        if current in visited: continue
        visited.add(current); pending.extend(adjacency[current]-visited)
    assert len(visited)==len(nodes), 'Disconnected local road graph'
    assert len(blocks)>=35, 'Insufficient coherent street frontage'
    for a,b,w in segments:
        n=max(1,math.ceil(math.dist(a,b)/10))
        for i in range(n+1):
            x,z=a[0]+(b[0]-a[0])*i/n,a[1]+(b[1]-a[1])*i/n
            f=(x-w-7,x+w+7,z-w-7,z+w+7)
            assert not land_touches(f,zones), 'Road crosses preserved open land'
            assert not any(rect_overlap(f,p) for p in surviving+protected), 'Road intersects retained building/support'
    removal = sorted({part['global'] for b in selected for part in b['source_instances']})
    for bridge in source.get('bridges',[]):
        if any(seed in selected_seeds for seed in bridge.get('hostSeeds',[])):
            removal.extend(p['global'] for p in bridge.get('source_instances',[]))
    removal=sorted(set(removal))
    plan = dict(schema=1, version=VERSION, coordinate_system='arc-axial-metres',scope=SCOPE,
                source_fingerprint=source['source_hashes'],
                roads=roads,nodes=nodes,edges=edges,blocks=blocks,
                remove_seeds=sorted(selected_seeds),remove_source_instances=removal,
                protected_seeds=sorted(protected_seeds),far_roads=regional_roads,
                park_entry=None,
                validation=dict(connected_components=1,graph_nodes=len(nodes),graph_edges=len(edges),
                                cycle_rank=len(edges)-len(nodes)+1,street_blocks=len(blocks),
                                displaced_buildings=len(selected),collapsed_source_instances=len(removal),
                                road_length_m=round(sum(math.dist(nodes[e['a']],nodes[e['b']]) for e in edges)),
                                retained_building_road_conflicts=0,open_land_road_conflicts=0,
                                original_ground_chord_error_max_m=(RADIUS-GROUND)*(1-math.cos(math.pi/384))))
    return plan


def write_road_mask(plan, destination, width=8192, height=2048):
    """One non-repeating, whole-ring road map; R=road, G=shoulder, B=hierarchy."""
    pixels = bytearray(width*height*3)
    def pixel(x,z):
        return ((x+CIRCUMFERENCE/2)/CIRCUMFERENCE*width,(z-AXIAL_MIN)/(AXIAL_MAX-AXIAL_MIN)*height)
    def fill(rect, channel, value):
        x0,z0=pixel(rect[0],rect[2]); x1,z1=pixel(rect[1],rect[3])
        x0,x1=max(0,math.floor(x0)),min(width,math.ceil(x1)); z0,z1=max(0,math.floor(z0)),min(height,math.ceil(z1))
        for y in range(z0,z1):
            start=(y*width+x0)*3+channel
            for at in range(start,(y*width+x1)*3+channel,3): pixels[at]=max(pixels[at],value)
    for road in plan['far_roads']+plan['roads']:
        for a,b in zip(road['points'],road['points'][1:]):
            w=road['half_width_m']
            fill(segment_rect(a,b,w+8),1,255)
            fill(segment_rect(a,b,w),0,255)
            fill(segment_rect(a,b,w),2,220 if road.get('level',0)<5 else 120)
    def chunk(kind,body):
        return struct.pack('>I',len(body))+kind+body+struct.pack('>I',zlib.crc32(kind+body)&0xffffffff)
    # PNG row 0 corresponds to UV y=0 in Unreal texture coordinates.
    rows=b''.join(b'\0'+pixels[y*width*3:(y+1)*width*3] for y in range(height))
    png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(rows,6))+chunk(b'IEND',b'')
    destination.parent.mkdir(parents=True,exist_ok=True); destination.write_bytes(png)
    return dict(path=str(destination),width=width,height=height,sha256=hashlib.sha256(png).hexdigest())


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,default=Path('unreal/Saved/Urbanism/source.json'))
    parser.add_argument('--output',type=Path,default=Path('unreal/Content/SceneData/cinematic-urbanism-plan.json'))
    parser.add_argument('--mask',type=Path,default=Path('unreal/Saved/Urbanism/urban-road-mask.png'))
    args=parser.parse_args()
    result=plan(json.loads(args.source.read_text()))
    result['road_mask']=write_road_mask(result,args.mask.resolve())
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,indent=2))
    print('CINEMATIC_URBANISM_PLAN_READY '+json.dumps(result['validation']))
