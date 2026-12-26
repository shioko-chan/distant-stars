"""Editable native park relief, woodland, shorelines and agricultural surfaces.

Only /Game/Cinematic/Landscape assets are authored. Imported ground/water meshes
and materials remain intact; selected level components receive explicit overrides.
DS_CINEMATIC_REBUILD=1 rebuilds this package. Plain Python --validate-plan is read-only.
"""
from collections import defaultdict
from bisect import bisect_right
import json
import math
import os
from pathlib import Path
import random
import struct


ROOT = '/Game/Cinematic/Landscape'
TAG = 'DistantStars.CinematicLandscape'
VERSION = '4'
PROJECT = Path(__file__).resolve().parents[2]
RADIUS, GROUND = 15000., -240.
CIRCUMFERENCE = math.tau * RADIUS


def clamp(v, a=0., b=1.):
    return max(a, min(b, v))


def smooth(a, b, v):
    t = clamp((v-a)/(b-a))
    return t*t*(3-2*t)


def add(a, b):
    return tuple(x+y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def mul(a, v):
    return tuple(x*v for x in a)


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def unit(a):
    return mul(a, 1./max(1.e-12, math.sqrt(dot(a, a))))


def native(p, scale=100.):
    return (-p[2]*scale, p[0]*scale, p[1]*scale)


def habitat(arc, height, axial):
    angle, r = arc/RADIUS, RADIUS-height
    return (r*math.sin(angle), RADIUS-r*math.cos(angle), axial)


def wrap(arc):
    return (arc+CIRCUMFERENCE/2) % CIRCUMFERENCE-CIRCUMFERENCE/2


def split_metric_uv(uv):
    """Three half-float-safe terms reconstruct metric UVs to better than 2 mm.

    Terrain spans 94 km. Storing absolute metres as half floats loses whole paths.
    Integer 1024 m blocks and 8 m sub-blocks are exact; only the <8 m residual is
    quantized. All three attributes interpolate linearly, so their sum does too.
    This works in editor commandlets without the unavailable mesh editor subsystem.
    """
    high=tuple(math.floor(v/1024) for v in uv)
    middle=tuple(math.floor((uv[i]-high[i]*1024)/8) for i in range(2))
    low=tuple(uv[i]-high[i]*1024-middle[i]*8 for i in range(2))
    return high,middle,low


def forest(uv):
    x, y = uv
    distant = clamp((math.sin(x/300)+.7*math.sin(y/430)+.6*math.sin((x+y)/190)
                     +.2*math.sin((x-y)/80)-.15)*.65+.35)
    # The entrance park needs wooded margins on both sides of its lake. The
    # cylinder-wide field otherwise leaves almost its entire western half bare.
    near = 1-smooth(.8,1.1,math.hypot((x-40)/1000,(y-2500)/1800))
    local = clamp(.62+.24*math.sin((x+y*.3)/105)+.20*math.sin(y/130)
                  +.10*math.cos((x-y)/57))
    return distant*(1-near)+local*near


def segment_distance(p, a, b):
    v, w = sub(b, a), sub(p, a)
    return math.sqrt(sum((w[i]-v[i]*clamp(dot(w, v)/max(1.e-9, dot(v, v))))**2 for i in range(2)))


class Mesh:
    def __init__(self, name):
        self.name = name
        self.origin = (0.,0.,0.)
        self.parts = defaultdict(lambda: dict(vertices=[], normals=[], uv=[], uv1=[], triangles=[]))

    def rebase(self):
        vertices=[v for part in self.parts.values() for v in part['vertices']]
        self.origin=tuple((min(v[i] for v in vertices)+max(v[i] for v in vertices))*.5 for i in range(3))
        for part in self.parts.values():
            part['vertices']=[sub(v,self.origin) for v in part['vertices']]

    def face(self, points, material=0, normals=None, uv=None, edge=None):
        n = cross(sub(points[1], points[0]), sub(points[2], points[0]))
        if dot(n, n) < 1.e-14:
            return
        p = self.parts[material]
        first = len(p['vertices'])
        p['vertices'].extend(points)
        p['normals'].extend(normals or [unit(n)]*len(points))
        p['uv'].extend(uv or [(v[0], v[2]) for v in points])
        p['uv1'].extend([(value, 0) for value in (edge or [0]*len(points))])
        p['triangles'].extend((first, first+i, first+i+1) for i in range(1, len(points)-1))

    def cylinder(self, a, b, ra, rb, material=0, sides=7):
        axis = unit(sub(b, a))
        u = unit(cross(axis, (0,0,1) if abs(axis[2]) < .9 else (0,1,0)))
        v = cross(axis, u)
        for i in range(sides):
            angles = (math.tau*i/sides, math.tau*(i+1)/sides)
            normals = [add(mul(u, math.cos(t)), mul(v, math.sin(t))) for t in angles]
            points = [add(a, mul(normals[0], ra)), add(a, mul(normals[1], ra)),
                      add(b, mul(normals[1], rb)), add(b, mul(normals[0], rb))]
            # Orient outward in the source right-handed coordinate system.
            if dot(cross(sub(points[1], points[0]), sub(points[2], points[0])), normals[0]) < 0:
                points.reverse()
                nn = [normals[0], normals[1], normals[1], normals[0]][::-1]
            else:
                nn = [normals[0], normals[1], normals[1], normals[0]]
            self.face(points, material, nn)

    def crown(self, center, radii, seed, material=1):
        """An open branch spray of 1280 individual 15--35 cm folded leaves.

        Its 4--6 m envelope is not a filled surface: silhouettes, holes and
        internal shadowing come from thin leaf geometry and twenty branchlets.
        """
        rng = random.Random(seed)
        for twig in range(20):
            # Stratified directions give a branched volume without a closed hull.
            theta = twig*2.399963 + rng.uniform(-.22,.22)
            elevation = -.75+1.7*(twig+.5)/20
            horizontal = math.sqrt(max(0.,1-elevation*elevation))
            direction = (math.cos(theta)*horizontal,elevation,math.sin(theta)*horizontal)
            end = add(center,tuple(direction[k]*radii[k]*rng.uniform(.72,1.0) for k in range(3)))
            self.cylinder(center,end,.014,.0035,material=0,sides=4)
            stem = unit(sub(end,center))
            for pair in range(32):
                along = .22+.75*(pair+rng.uniform(.15,.85))/32
                attachment = add(center,mul(sub(end,center),along))
                for side in (-1,1):
                    normal = unit((rng.uniform(-.85,.85),rng.uniform(.3,1.),rng.uniform(-.85,.85)))
                    lateral = unit(cross(normal,stem))
                    axis = unit(add(mul(lateral,side),mul(stem,rng.uniform(.15,.8))))
                    across = unit(cross(normal,axis))
                    base = add(attachment,mul(axis,.025))
                    length = rng.uniform(.15,.35)
                    width = length*rng.uniform(.42,.68)
                    outline=[add(base,add(mul(axis,x*length),mul(across,y*width)))
                             for x,y in ((0,0),(.24,.5),(.64,.46),(1,0),(.64,-.46),(.24,-.5))]
                    middle=add(base,add(mul(axis,length*.49),mul(normal,length*.075)))
                    if dot(cross(sub(outline[0],middle),sub(outline[1],middle)),normal)<0:
                        outline.reverse()
                    points=[middle]+outline+[outline[0]]
                    self.face(points,material,[normal]*len(points))

    def triangles(self):
        return sum(len(p['triangles']) for p in self.parts.values())


def make_grove(variant):
    mesh = Mesh(f'SM_Landscape_Grove_{variant}')
    rng = random.Random(9017+variant*731)
    for tree in range(3):
        x, z = ((-7., -5.), (7., -3.), (0., 8.))[tree]
        x += rng.uniform(-2, 2); z += rng.uniform(-2, 2)
        height = rng.uniform(22, 31)
        # Embedded trunk feet tolerate the local relief under each reusable grove.
        base, trunk = (x, -3., z), (x+rng.uniform(-.7,.7), height*.68, z+rng.uniform(-.7,.7))
        mesh.cylinder(base, trunk, rng.uniform(.34,.52), .12)
        for branch in range(8):
            angle = branch*2.39996+variant*.47+tree*.9
            spread = rng.uniform(4.0, 7.2)*(1-.045*branch)
            tip = (trunk[0]+math.cos(angle)*spread, height*(.52+.045*branch), trunk[2]+math.sin(angle)*spread)
            fork = (trunk[0], height*(.31+.034*branch), trunk[2])
            mesh.cylinder(fork, tip, .12, .025, sides=6)
            # Four offset leaf sprays on the secondary twigs reveal gaps and branches.
            for leaf in range(4):
                t = angle+leaf*1.75
                c = (tip[0]+math.cos(t)*rng.uniform(.6,1.8), tip[1]+rng.uniform(-.25,1.4),
                     tip[2]+math.sin(t)*rng.uniform(.6,1.8))
                mesh.cylinder(tip, c, .032, .01, sides=5)
                mesh.crown(c, (rng.uniform(2.0,3.0), rng.uniform(1.2,1.9), rng.uniform(1.8,2.8)),
                           variant*10000+tree*1000+branch*10+leaf, 1+(branch+leaf+variant)%3)
        mesh.crown((trunk[0], height*.9, trunk[2]), (2.8,2.2,2.7), 602+variant*7+tree, 2)
    return mesh


class Site:
    def __init__(self, record, source, binary):
        self.id, self.name = record['id'], record['name']
        self.kind = self.name.split('-')[0]
        self.shape = self.name.split('-')[-1]
        self.source = next(m for m in source['meshes'] if m['id'] == self.id)
        placements = [i for i in source['instances'] if i['mesh'] == self.id]
        if len(placements) != 1:
            raise RuntimeError('Landscape surface must have one authored instance')
        self.origin = tuple(placements[0]['position'])
        data = self.source['uv']
        values = struct.unpack_from('<'+'f'*data['count'], binary, data['offset'])
        self.uv = list(zip(values[::2], values[1::2]))
        self.bounds = (min(p[0] for p in self.uv), max(p[0] for p in self.uv),
                       min(p[1] for p in self.uv), max(p[1] for p in self.uv))
        self.center = self.uv[0] if self.shape == 'blob' else ((self.bounds[0]+self.bounds[1])/2,
                                                                         (self.bounds[2]+self.bounds[3])/2)
        self.outline = self.uv[-97:-1] if self.shape == 'blob' else []
        self.rays = [sub(p,self.center) for p in self.outline]
        self.angles = [math.atan2(p[1],p[0]) % math.tau for p in self.rays]
        self.near = self.shape == 'blob' and math.hypot(*self.center) < 8000

    def edge(self, uv):
        x, z = uv
        if self.shape != 'blob':
            lo, hi, bottom, top = self.bounds
            if self.shape == 'band':
                return abs((z-(bottom+top)/2)/((top-bottom)/2))
            return max(abs((x-(lo+hi)/2)/((hi-lo)/2)), abs((z-(bottom+top)/2)/((top-bottom)/2)))
        dx, dz = wrap(x-self.center[0]), z-self.center[1]
        # The 96 source points form a star-shaped polygon about its own centre.
        angle = math.atan2(dz, dx) % math.tau
        # Their sampling angle used an ellipse before wobble; search its actual rays.
        i=max(0,bisect_right(self.angles,angle)-1)
        ax,az=self.rays[i]; bx,bz=self.rays[(i+1)%len(self.rays)]
        direction=(math.cos(angle),math.sin(angle)); side=(bx-ax,bz-az)
        denominator=direction[0]*side[1]-direction[1]*side[0]
        radius=(ax*side[1]-az*side[0])/denominator
        return math.hypot(dx,dz)/radius

    def boundary_distance(self, uv):
        e = self.edge(uv)
        return (e-1)*min((self.bounds[1]-self.bounds[0])/2, (self.bounds[3]-self.bounds[2])/2)


def load_sites():
    directory = PROJECT/'unreal/Content/SceneData'
    source = json.loads((directory/'residence.json').read_text())
    surfaces = json.loads((directory/'surfaces.json').read_text())
    binary = (directory/'residence.bin').read_bytes()
    sites = [Site(r, source, binary) for r in surfaces['meshes']
             if r['name'].split('-')[0] in ('park','farm','lake')]
    return source, sites


def rail_clear(uv, margin=28.):
    x, z = uv
    if any(abs(wrap(x-(280+i*CIRCUMFERENCE/18))) < 17+margin for i in range(18)):
        return False
    return all(abs(z-line) > 17+margin for line in (640,3900,7400,11000,14600,17200,21000,23300))


def ground_height(site, uv, lakes):
    edge = site.edge(uv)
    if site.kind == 'farm':
        return .6 + .9*(1-smooth(.88,1,edge))*(.5+.5*math.sin(uv[0]/140)*math.sin(uv[1]/180))
    x, z = uv
    hill = (3.+5.*(.5+.5*math.sin(x/180+math.sin(z/330)))+4.*(.5+.5*math.sin(z/240+x/600)))
    if site.near:
        # 15--35 m planted knolls establish real occlusion at the entrance camera.
        # Preserve the exact park outline and a low, gently shelving water margin.
        hill = 5.+14.*(.5+.5*math.sin(x/125+math.sin(z/210)))+15.*(.5+.5*math.sin(z/155+x/370))
    height = 1.+hill*(1-smooth(.78,1,edge))
    for lake in lakes:
        distance = lake.boundary_distance(uv)
        if distance < 120:
            height = min(height, 1.+(height-1.)*smooth(18,120,distance))
    return height


def ground_normal(site, uv, lakes):
    x,z = uv
    a = habitat(x-.8, GROUND+ground_height(site,(x-.8,z),lakes), z)
    b = habitat(x+.8, GROUND+ground_height(site,(x+.8,z),lakes), z)
    c = habitat(x, GROUND+ground_height(site,(x,z-.8),lakes), z-.8)
    d = habitat(x, GROUND+ground_height(site,(x,z+.8),lakes), z+.8)
    return unit(cross(sub(d,c), sub(b,a)))


def terrain_mesh(site, lakes):
    mesh = Mesh(f'SM_Landscape_Surface_{site.id:03}')
    mesh.origin = site.origin
    # Match the original outline exactly; only interior elevation/tessellation changes.
    columns = 96 if site.shape == 'blob' else 640 if site.shape == 'band' else 64
    rows = 40 if site.near else 24 if site.shape == 'blob' else 12
    grid = []
    for j in range(rows+1):
        row = []
        for i in range(columns+1):
            u, v = i/columns, j/rows
            if site.shape == 'blob':
                boundary = site.outline[i % 96]
                uv = (site.center[0]+(boundary[0]-site.center[0])*v,
                      site.center[1]+(boundary[1]-site.center[1])*v)
                edge = v
            else:
                a,b,c,d = site.bounds
                uv = (a+(b-a)*u, c+(d-c)*v)
                edge = max(abs(u*2-1) if site.shape != 'band' else 0, abs(v*2-1))
            p = sub(habitat(uv[0], GROUND+ground_height(site,uv,lakes), uv[1]), site.origin)
            row.append((p, ground_normal(site,uv,lakes), uv, edge))
        grid.append(row)
    for j in range(rows):
        for i in range(columns):
            corners = [grid[j][i], grid[j+1][i], grid[j+1][i+1], grid[j][i+1]]
            if site.shape == 'blob' and j == 0: corners = corners[:3]
            points = [c[0] for c in corners]
            if dot(cross(sub(points[1],points[0]),sub(points[2],points[0])),corners[0][1]) < 0:
                corners.reverse()
            mesh.face([c[0] for c in corners], 0, [c[1] for c in corners], [c[2] for c in corners], [c[3] for c in corners])
    return mesh


def lake_shore_and_path(lake, park, lakes):
    shore = Mesh(f'SM_Landscape_Shore_{lake.id:03}')
    path = Mesh(f'SM_Landscape_Walk_{lake.id:03}')
    if lake.shape != 'blob': return shore, path, []
    path_centerline = []
    # Subdivide the exact polygon edges so the 5 m promenade follows relief
    # instead of disappearing into hills between long chord endpoints.
    outline=[]
    for i in range(96):
        a,b=lake.outline[i],lake.outline[(i+1)%96]
        outline.extend(add(a,mul(sub(b,a),t/4)) for t in range(4))
    for i in range(len(outline)):
        a,b = outline[i], outline[(i+1)%len(outline)]
        for m, distances in ((shore,(0.,6.,18.)), (path,(48.,53.))):
            for inside,outside in zip(distances,distances[1:]):
                corners=[]
                for uv,offset in ((a,inside),(b,inside),(b,outside),(a,outside)):
                    direction=unit((uv[0]-lake.center[0],uv[1]-lake.center[1]))
                    p=add(uv,mul(direction,offset))
                    height=1.35+(offset/18)*1.0 if m is shore else ground_height(park,p,lakes)+.55
                    corners.append((habitat(p[0],GROUND+height,p[1]),p))
                if any(park.edge(uv)>.99 for _,uv in corners): continue
                points=[p for p,uv in corners]
                inward=(-math.sin(a[0]/RADIUS),math.cos(a[0]/RADIUS),0)
                if dot(cross(sub(points[1],points[0]),sub(points[2],points[0])),inward)<0: corners.reverse()
                m.face([p for p,uv in corners],0,[inward]*len(corners),[uv for p,uv in corners])
        direction=unit(sub(a,lake.center))
        path_centerline.append(add(a,mul(direction,50.5)))
    shore.rebase(); path.rebase()
    return shore,path,path_centerline


def plan():
    source,sites=load_sites()
    parks=[s for s in sites if s.kind=='park']
    lakes=[s for s in sites if s.kind=='lake']
    related={s.id:[l for l in lakes if s.edge(l.center)<1.05] for s in parks}
    meshes={}
    paths=[]
    for site in sites:
        if site.kind != 'lake':
            m=terrain_mesh(site,related.get(site.id,[])); meshes[m.name]=m
    for lake in lakes:
        park=next((p for p in parks if p.edge(lake.center)<.99),None)
        if park and lake.shape=='blob':
            shore,path,line=lake_shore_and_path(lake,park,related[park.id])
            meshes[shore.name]=shore; meshes[path.name]=path
            paths.append(dict(site=park.id,points=line,width=5.))
    for variant in range(4):
        m=make_grove(variant); meshes[m.name]=m
    road_file=PROJECT/'unreal/Content/SceneData/cinematic-urbanism-plan.json'
    roads=json.loads(road_file.read_text()).get('roads',[]) if road_file.exists() else []
    placements=[]
    for park in parks:
        step=30. if park.near else 95. if park.shape=='band' else 72.
        rng=random.Random(19381+park.id*713)
        lo,hi,bottom,top=park.bounds
        for ix in range(math.ceil((hi-lo)/step)):
            for iz in range(math.ceil((top-bottom)/step)):
                uv=(lo+(ix+.2+rng.random()*.6)*step,bottom+(iz+.2+rng.random()*.6)*step)
                if park.boundary_distance(uv)>-35 or forest(uv)<(.48 if park.near else .55) or not rail_clear(uv,35): continue
                if any(l.boundary_distance(uv)<40 for l in related[park.id]): continue
                if any(any(segment_distance(uv,a,b)<35 for a,b in zip(p['points'],p['points'][1:]+p['points'][:1]))
                       for p in paths if p['site']==park.id): continue
                if any(any(segment_distance(uv,a,b)<r.get('reserve_half_width_m',r.get('half_width_m',12))+35
                           for a,b in zip(r['points'],r['points'][1:])) for r in roads): continue
                scale=.90+rng.random()*.30 if park.near else .78+rng.random()*.38
                placements.append(dict(site=park.id,uv=uv,height=ground_height(park,uv,related[park.id]),
                                       variant=rng.randrange(4),scale=scale,yaw=rng.random()*math.tau))
    report=dict(version=VERSION,ground_surfaces=25,water_overrides=len(lakes),
                grove_instances=len(placements),tree_count=len(placements)*3,
                source_tree_instances=sum(i['mesh']==226 for i in source['instances']),
                meshes={n:dict(triangles=m.triangles()) for n,m in meshes.items()},
                road_exclusion_file=str(road_file) if road_file.exists() else None,
                vegetation_footprint='Source park polygons, 35m internal margin; water/rail/walk exclusions',
                original_assets_modified=False)
    validate_plan(meshes,placements,parks,related,roads,report)
    return source,sites,meshes,placements,report


def validate_plan(meshes,placements,parks,lakes_by_park,roads,report):
    checked=0
    max_uv_error=0.
    max_local_center=0.
    for mesh in meshes.values():
        assert mesh.triangles()>0, ('empty mesh',mesh.name)
        vertices=[v for part in mesh.parts.values() for v in part['vertices']]
        local_center=tuple((min(v[i] for v in vertices)+max(v[i] for v in vertices))*.5 for i in range(3))
        max_local_center=max(max_local_center,max(abs(v) for v in local_center))
        # UE MDF MakeToRelativeWorldMatrix permits 2,097,151 cm per axis from a
        # mesh origin to its bounds centre. World placement itself is unrestricted.
        assert max(abs(v) for v in local_center)*120 < 2097151, ('MDF local origin',mesh.name)
        for part in mesh.parts.values():
            assert all(all(math.isfinite(v) for v in p) for p in part['vertices']), mesh.name
            assert all(abs(dot(n,n)-1)<.001 for n in part['normals']), ('non-unit normal',mesh.name)
            for uv in part['uv']:
                packed=split_metric_uv(uv)
                half=lambda value: struct.unpack('e',struct.pack('e',value))[0]
                error=max(abs(half(packed[0][i])*1024+half(packed[1][i])*8+half(packed[2][i])-uv[i]) for i in range(2))
                max_uv_error=max(max_uv_error,error)
            for tri in part['triangles']:
                a,b,c=[part['vertices'][i] for i in tri]
                n=cross(sub(b,a),sub(c,a))
                assert dot(n,n)>1.e-14, ('degenerate triangle',mesh.name)
                assert dot(n,part['normals'][tri[0]])>=-1.e-4, ('reversed surface',mesh.name)
                checked+=1
    by_id={p.id:p for p in parks}
    minimum_water_clearance=float('inf')
    for p in placements:
        site=by_id[p['site']]
        assert site.boundary_distance(p['uv'])<=-35
        assert rail_clear(p['uv'],35)
        for lake in lakes_by_park[site.id]:
            distance=lake.boundary_distance(p['uv'])
            assert distance>=40
            minimum_water_clearance=min(minimum_water_clearance,distance)
        for road in roads:
            assert all(segment_distance(p['uv'],a,b)>=road.get('reserve_half_width_m',road.get('half_width_m',12))+35
                       for a,b in zip(road['points'],road['points'][1:]))
    near_groves=[p for p in placements if by_id[p['site']].near]
    camera=(-420.,-105.,1600.)
    forward=unit(sub((180.,-218.,2600.),camera))
    right=unit(cross(forward,(0.,1.,0.))); up=cross(right,forward)
    visible=[]
    for p in near_groves:
        world=habitat(p['uv'][0],GROUND+p['height']+18*p['scale'],p['uv'][1])
        delta=sub(world,camera); depth=dot(delta,forward)
        if depth>0 and abs(dot(delta,right))<depth*math.tan(math.radians(55/2)) and abs(dot(delta,up))<depth*math.tan(math.radians(55/2))*816/1920:
            visible.append((p,depth,dot(delta,right)))
    report['entrance_park']=dict(groves=len(near_groves),trees=len(near_groves)*3,
        west_groves=sum(p['uv'][0]<40 for p in near_groves),
        east_groves=sum(p['uv'][0]>=40 for p in near_groves),
        park_near_camera_projected_groves=len(visible),
        projected_within_1km=sum(depth<1000 for p,depth,side in visible),
        projected_left=sum(side<0 for p,depth,side in visible),
        projected_right=sum(side>=0 for p,depth,side in visible),
        projection_note='Grove centres, 1920x816 FOV55 baseline; occlusion excluded, actual GPU review required')
    report['validation']=dict(valid_triangles=checked,finite_geometry=True,outward_normals=True,
                              source_park_boundaries_preserved=True,water_rail_and_road_exclusions=True,
                              minimum_tree_center_water_clearance_m=minimum_water_clearance,
                              maximum_local_mesh_bounds_center_m=max_local_center,
                              packed_metric_uv_max_half_float_error_m=max_uv_error)
    assert max_uv_error<=.0021


def author(source,sites,meshes,placements,report):
    import unreal
    library,edit=unreal.EditorAssetLibrary,unreal.MaterialEditingLibrary
    assets=unreal.AssetToolsHelpers.get_asset_tools()
    actors=unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    level=unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    rebuild=os.environ.get('DS_CINEMATIC_REBUILD')=='1'
    changed=[]

    # A default rerun is a read-only presence check. In particular, never reset
    # edited material instances, sculpted meshes, Actor transforms or visibility.
    # A partially authored package continues below; a complete one is untouched.
    if not rebuild:
        material_names=['M_LandscapeGround','M_LandscapeWater','M_LandscapeCoating',
                        'M_LandscapeFoliage','M_LandscapeGreenhouse',
                        'MI_LandscapePark','MI_LandscapeFarPark','MI_LandscapeFarm','MI_LandscapeShore',
                        'MI_LandscapeWalk','MI_LandscapeBark']+['MI_LandscapeLeaf'+str(i) for i in range(3)]
        paths=[ROOT+'/Meshes/'+name for name in meshes]+[ROOT+'/Materials/'+name for name in material_names]
        complete_assets=all(library.does_asset_exist(path) and
                            bool(library.get_metadata_tag(unreal.load_asset(path),TAG)) and
                            library.get_metadata_tag(unreal.load_asset(path),TAG)!='building' for path in paths)
        if complete_assets:
            if not level.load_level('/Game/Maps/Residence'): raise RuntimeError('Missing Residence level')
            existing_actors=actors.get_all_level_actors()
            owned_actors=[a for a in existing_actors if a.actor_has_tag(TAG)]
            expected_keys=[name for name in meshes if 'Shore' in name or 'Walk' in name]+['Woodland_'+str(i) for i in range(4)]
            complete_actors=(len(owned_actors)==len(expected_keys) and
                             all(sum(a.actor_has_tag(TAG+'.'+key) for a in owned_actors)==1 for key in expected_keys))
            component_tags={str(t) for a in existing_actors for c in a.get_components_by_class(unreal.InstancedStaticMeshComponent)
                            for t in c.get_editor_property('component_tags')}
            complete_bindings=all(TAG+'.Surface.'+str(s.id) in component_tags for s in sites)
            complete_components=all(a.get_components_by_class(unreal.StaticMeshComponent) for a in owned_actors)
            if complete_actors and complete_components and complete_bindings and TAG+'.ReplacedTrees' in component_tags and TAG+'.FarmBuilding' in component_tags:
                unreal.log_warning('CINEMATIC_LANDSCAPE: complete existing package preserved; '
                                   '0 assets changed, 0 Actors changed, map not saved. '
                                   'Use DS_CINEMATIC_REBUILD=1 to explicitly rebuild.')
                return

    def owned(path,kind):
        asset=unreal.load_asset(path) if library.does_asset_exist(path) else None
        if asset and (not isinstance(asset,kind) or not library.get_metadata_tag(asset,TAG)):
            raise RuntimeError('Refusing unowned landscape asset: '+path)
        return asset

    def save(asset):
        library.set_metadata_tag(asset,TAG,VERSION)
        if not library.save_loaded_asset(asset): raise RuntimeError('Cannot save '+asset.get_path_name())
        changed.append(asset.get_path_name())

    class Graph:
        def __init__(self,material): self.material,self.cursor=material,0
        def node(self,kind,**props):
            n=edit.create_material_expression(self.material,kind,self.cursor%6*230,self.cursor//6*210)
            self.cursor+=1
            for key,value in props.items(): n.set_editor_property(key,value)
            return n
        def connect(self,a,b,pin,out=''):
            if not edit.connect_material_expressions(a,out,b,pin): raise RuntimeError('Landscape graph pin '+pin)
        def scalar(self,name,value):
            return self.node(unreal.MaterialExpressionScalarParameter,parameter_name=name,default_value=value)
        def vector(self,name,value):
            return self.node(unreal.MaterialExpressionVectorParameter,parameter_name=name,default_value=unreal.LinearColor(*value,1))
        def interpolate(self,n):
            v=self.node(unreal.MaterialExpressionVertexInterpolator); self.connect(n,v,'VS'); return v
        def custom(self,code,inputs,outputs=None,include=False):
            pins=[]
            for name in inputs:
                p=unreal.CustomInput(); p.set_editor_property('input_name',name); pins.append(p)
            n=self.node(unreal.MaterialExpressionCustom,code=code,inputs=pins,
                        output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3)
            if outputs:
                extra=[]
                for name,kind in outputs:
                    p=unreal.CustomOutput(); p.set_editor_property('output_name',name)
                    p.set_editor_property('output_type',getattr(unreal.CustomMaterialOutputType,kind)); extra.append(p)
                n.set_editor_property('additional_outputs',extra)
            if include: n.set_editor_property('include_file_paths',['/Project/HabitatLandscape.ush'])
            for name,p in inputs.items(): self.connect(p,n,name)
            return n
        def out(self,n,prop,out=''):
            if not edit.connect_material_property(n,out,getattr(unreal.MaterialProperty,'MP_'+prop)):
                raise RuntimeError('Landscape output '+prop)

    def material(name,build):
        path=ROOT+'/Materials/'+name
        m=owned(path,unreal.Material)
        if not m or rebuild:
            if m: edit.delete_all_material_expressions(m)
            else: m=assets.create_asset(name,ROOT+'/Materials',unreal.Material,unreal.MaterialFactoryNew())
            m.set_editor_property('used_with_nanite',True)
            m.set_editor_property('used_with_instanced_static_meshes',True)
            build(Graph(m)); edit.recompile_material(m); save(m)
        return m

    extra=[('Glow','CMOT_FLOAT3'),('SurfaceRoughness','CMOT_FLOAT1'),('SurfaceNormal','CMOT_FLOAT3')]
    def ground_graph(g):
        uv=g.custom('return float3(High.xy*1024.+Middle.xy*8.+Low.xy,0.);',
                    dict(High=g.node(unreal.MaterialExpressionTextureCoordinate),
                         Middle=g.node(unreal.MaterialExpressionTextureCoordinate,coordinate_index=1),
                         Low=g.node(unreal.MaterialExpressionTextureCoordinate,coordinate_index=2)))
        n=g.custom('return DS_LandscapeSurface(UV.xy, Edge.x, Kind, SurfaceNits, Glow, SurfaceRoughness, SurfaceNormal);',
                   dict(UV=uv,
                        Edge=g.node(unreal.MaterialExpressionTextureCoordinate,coordinate_index=3),
                        Kind=g.scalar('LandUseKind',0.),SurfaceNits=g.scalar('SurfaceNits',18.)),extra,True)
        for prop,out in [('BASE_COLOR',''),('EMISSIVE_COLOR','Glow'),('ROUGHNESS','SurfaceRoughness'),('NORMAL','SurfaceNormal')]: g.out(n,prop,out)
        g.out(g.scalar('Metallic',0.),'METALLIC')
    ground=material('M_LandscapeGround',ground_graph)

    def lake_graph(g):
        n=g.custom('return DS_LandscapeLake(UV, Edge.x, Time, Glow, SurfaceRoughness, SurfaceNormal);',
                   dict(UV=g.node(unreal.MaterialExpressionTextureCoordinate),
                        Edge=g.node(unreal.MaterialExpressionTextureCoordinate,coordinate_index=1),
                        Time=g.node(unreal.MaterialExpressionTime)),extra,True)
        for prop,out in [('BASE_COLOR',''),('EMISSIVE_COLOR','Glow'),('ROUGHNESS','SurfaceRoughness'),('NORMAL','SurfaceNormal')]: g.out(n,prop,out)
        g.out(g.scalar('Specular',.255),'SPECULAR'); g.out(g.scalar('Metallic',0.),'METALLIC')
    water=material('M_LandscapeWater',lake_graph)

    def coated_graph(g):
        base=g.vector('BaseColor',(.12,.11,.08))
        g.out(base,'BASE_COLOR'); g.out(g.scalar('Roughness',.9),'ROUGHNESS')
        g.out(g.custom('return Color*AmbientNits;',dict(Color=base,AmbientNits=g.scalar('AmbientNits',2.))), 'EMISSIVE_COLOR')
    coated=material('M_LandscapeCoating',coated_graph)

    def foliage_graph(g):
        g.material.set_editor_property('two_sided',True)
        base=g.vector('LeafColor',(.075,.115,.035))
        normal=g.interpolate(g.node(unreal.MaterialExpressionPreSkinnedNormal))
        position=g.interpolate(g.node(unreal.MaterialExpressionPreSkinnedPosition))
        seed=g.interpolate(g.node(unreal.MaterialExpressionPerInstanceRandom))
        n=g.custom('''
float3 p=float3(Position.y,Position.z,-Position.x)*.01;
float grain=.5+.5*sin(p.x*7.1+sin(p.z*6.3))*sin(p.y*8.7);
return LeafColor*(.89+.18*Seed)*(.94+.12*grain);
''',dict(Position=position,LeafColor=base,Seed=seed))
        g.out(n,'BASE_COLOR'); g.out(g.scalar('Roughness',.97),'ROUGHNESS')
        g.out(g.scalar('Specular',.08),'SPECULAR')
        # A restrained canopy ambient term retains normal-defined depth inside
        # the shadowed cylinder. It does not add lights or affect the atmosphere.
        glow=g.custom('''
float upward=Normal.z;
float ambient=.34+.66*saturate(.4+.6*upward);
return Color*AmbientNits*ambient;
''',dict(Normal=normal,Color=n,AmbientNits=g.scalar('AmbientNits',4.2)))
        g.out(glow,'EMISSIVE_COLOR')
    foliage=material('M_LandscapeFoliage',foliage_graph)

    def farm_building_graph(g):
        base=g.vector('GlassTint',(.047,.064,.055))
        g.out(base,'BASE_COLOR'); g.out(g.scalar('Roughness',.28),'ROUGHNESS')
        g.out(g.scalar('Specular',.32),'SPECULAR')
        pos=g.node(unreal.MaterialExpressionMultiply)
        g.connect(g.node(unreal.MaterialExpressionPreSkinnedPosition),pos,'A')
        g.connect(g.node(unreal.MaterialExpressionPerInstanceCustomData3Vector,data_index=3,
                         const_default_value=unreal.LinearColor(1,1,1,1)),pos,'B')
        pos=g.interpolate(pos)
        normal=g.interpolate(g.node(unreal.MaterialExpressionPreSkinnedNormal))
        glow=g.custom('''
float3 p=float3(Position.y,Position.z,-Position.x)*.01;
float2 grid=p.xy/float2(4.2,6.);
float2 f=frac(grid); float footprint=max(fwidth(grid.x),fwidth(grid.y));
float pane=step(.12,f.x)*step(.18,f.y);
float wall=1.-step(.6,abs(Normal.z));
// Real glazed buildings retain muted warm cultivation light; the roof does not glow.
return GlassTint*1.3 + wall*float3(.85,.66,.40)*lerp(.03,pane*.045,1.-smoothstep(.08,.25,footprint));
''',dict(Position=pos,Normal=normal,GlassTint=base))
        g.out(glow,'EMISSIVE_COLOR')
    farm_building=material('M_LandscapeGreenhouse',farm_building_graph)

    def instance(name,parent,scalars=None,vectors=None):
        path=ROOT+'/Materials/'+name
        m=owned(path,unreal.MaterialInstanceConstant)
        if not m or rebuild:
            if not m: m=assets.create_asset(name,ROOT+'/Materials',unreal.MaterialInstanceConstant,unreal.MaterialInstanceConstantFactoryNew())
            edit.set_material_instance_parent(m,parent)
            for key,value in (scalars or {}).items(): edit.set_material_instance_scalar_parameter_value(m,key,value)
            for key,value in (vectors or {}).items(): edit.set_material_instance_vector_parameter_value(m,key,unreal.LinearColor(*value,1))
            edit.update_material_instance(m); save(m)
        return m
    park_mat=instance('MI_LandscapePark',ground,dict(LandUseKind=0.,SurfaceNits=18.))
    far_park_mat=instance('MI_LandscapeFarPark',ground,dict(LandUseKind=0.,SurfaceNits=70.))
    farm_mat=instance('MI_LandscapeFarm',ground,dict(LandUseKind=1.,SurfaceNits=100.))
    shore_mat=instance('MI_LandscapeShore',coated,dict(AmbientNits=1.8,Roughness=.93),dict(BaseColor=(.105,.09,.060)))
    walk_mat=instance('MI_LandscapeWalk',coated,dict(AmbientNits=2.2,Roughness=.86),dict(BaseColor=(.16,.145,.115)))
    bark_mat=instance('MI_LandscapeBark',coated,dict(AmbientNits=1.7,Roughness=.96),dict(BaseColor=(.055,.039,.024)))
    leaf_mats=[instance('MI_LandscapeLeaf'+str(i),foliage,dict(AmbientNits=4.2,Roughness=.97,Specular=.08),dict(LeafColor=color))
               for i,color in enumerate(((.045,.090,.032),(.065,.112,.041),(.037,.073,.025)))]
    mesh_assets={}
    for name,data in meshes.items():
        path=ROOT+'/Meshes/'+name
        mesh=owned(path,unreal.StaticMesh)
        # Default runs retain existing authored geometry and matching Actor pivots.
        # A version change is applied only by the explicit package rebuild.
        if not mesh or rebuild or library.get_metadata_tag(mesh,TAG)=='building':
            if not mesh: mesh=library.duplicate_asset('/Engine/BasicShapes/Cube',path)
            if not mesh: raise RuntimeError('Cannot create '+path)
            library.set_metadata_tag(mesh,TAG,'building'); library.save_loaded_asset(mesh)
            dynamic=unreal.DynamicMesh()
            for slot,p in sorted(data.parts.items()):
                packed=[split_metric_uv(uv) for uv in p['uv']]
                buffer=unreal.GeometryScriptSimpleMeshBuffers(
                    vertices=[unreal.Vector(*native(v)) for v in p['vertices']],
                    normals=[unreal.Vector(*native(v,1)) for v in p['normals']],
                    triangles=[unreal.IntVector(*v) for v in p['triangles']],
                    uv0=[unreal.Vector2D(*v[0]) for v in packed],uv1=[unreal.Vector2D(*v[1]) for v in packed],
                    uv2=[unreal.Vector2D(*v[2]) for v in packed],uv3=[unreal.Vector2D(*v) for v in p['uv1']])
                dynamic,indices=unreal.GeometryScript_MeshEdits.append_buffers_to_mesh(dynamic,buffer,material_id=slot)
                if any(i<0 for i in unreal.GeometryScript_List.convert_index_list_to_array(indices)):
                    raise RuntimeError('Invalid landscape mesh: '+name)
            site=next((s for s in sites if name==f'SM_Landscape_Surface_{s.id:03}'),None)
            mats=([bark_mat]+leaf_mats if 'Grove' in name else [shore_mat] if 'Shore' in name else
                  [walk_mat] if 'Walk' in name else [farm_mat] if site.kind=='farm' else [park_mat if site.near else far_park_mat])
            options=unreal.GeometryScriptCopyMeshToAssetOptions()
            for key,value in dict(enable_recompute_normals=False,enable_recompute_tangents=True,
                                  replace_materials=True,new_materials=mats,apply_nanite_settings=True).items(): options.set_editor_property(key,value)
            nanite=unreal.MeshNaniteSettings(); nanite.set_editor_property('enabled',True)
            if 'Grove' in name:
                # UE 5.8 replaces bPreserveArea with the ShapePreservation enum.
                nanite.set_editor_property('shape_preservation',unreal.NaniteShapePreservation.PRESERVE_AREA)
            options.set_editor_property('new_nanite_settings',nanite)
            mesh.set_editor_property('generate_mesh_distance_field',True)
            dynamic,outcome=unreal.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(dynamic,mesh,options,unreal.GeometryScriptMeshWriteLOD())
            if outcome!=unreal.GeometryScriptOutcomePins.SUCCESS: raise RuntimeError('Cannot write '+name)
            save(mesh)
        mesh_assets[name]=mesh

    if not level.load_level('/Game/Maps/Residence'): raise RuntimeError('Missing Residence level')
    all_actors=actors.get_all_level_actors()
    owned_actors=[a for a in all_actors if a.actor_has_tag(TAG)]
    for actor in owned_actors:
        components=actor.get_components_by_class(unreal.StaticMeshComponent)
        if not components or any(not c.get_editor_property('static_mesh') or
                not c.get_editor_property('static_mesh').get_path_name().startswith(ROOT+'/Meshes/') for c in components):
            raise RuntimeError('Landscape actor tag points outside owned namespace')
    prior_owned=set(owned_actors)
    if rebuild:
        for actor in owned_actors:
            if not actors.destroy_actor(actor): raise RuntimeError('Cannot replace landscape actor')
        owned_actors=[]
    component_by_source={}
    for actor in all_actors:
        if actor in prior_owned: continue
        if actor.actor_has_tag(TAG): continue
        for c in actor.get_components_by_class(unreal.InstancedStaticMeshComponent):
            mesh=c.get_editor_property('static_mesh')
            if not mesh: continue
            path=mesh.get_path_name()
            for site in sites:
                if path.startswith(f'/Game/Residence/Meshes/SM_{site.id:03}.') or path.startswith(f'{ROOT}/Meshes/SM_Landscape_Surface_{site.id:03}.'):
                    if site.id in component_by_source: raise RuntimeError('Duplicate landscape source component')
                    component_by_source[site.id]=c
            if path.startswith('/Game/Residence/Meshes/SM_226.'): component_by_source[226]=c
            if path.startswith('/Game/Residence/Meshes/SM_227.'): component_by_source[227]=c
    if set(component_by_source)!=set(s.id for s in sites)|{226,227}:
        raise RuntimeError('Landscape source mapping is incomplete')
    bindings=[]
    for site in sites:
        c=component_by_source[site.id]
        tags=list(c.get_editor_property('component_tags'))
        token=TAG+'.Surface.'+str(site.id)
        if token in [str(t) for t in tags] and not rebuild: continue
        transform=c.get_instance_transform(0,world_space=True)
        expected=native(site.origin)
        actual=transform.translation
        if max(abs(v-w) for v,w in zip((actual.x,actual.y,actual.z),expected))>.2:
            raise RuntimeError('Preserve moved source surface; inspect '+str(site.id))
        original_mesh=c.get_editor_property('static_mesh').get_path_name()
        original_material=c.get_material(0).get_path_name()
        if site.kind=='lake': c.set_material(0,water)
        else:
            c.set_static_mesh(mesh_assets[f'SM_Landscape_Surface_{site.id:03}'])
            c.set_material(0,farm_mat if site.kind=='farm' else park_mat if site.near else far_park_mat)
        if token not in [str(t) for t in tags]: c.set_editor_property('component_tags',tags+[token])
        bindings.append(dict(source=site.id,previous_mesh=original_mesh,previous_material=original_material))
    trees=component_by_source[226]
    trees.set_visibility(False,True); trees.set_hidden_in_game(True)
    tree_tags=list(trees.get_editor_property('component_tags'))
    if TAG+'.ReplacedTrees' not in [str(t) for t in tree_tags]: trees.set_editor_property('component_tags',tree_tags+[TAG+'.ReplacedTrees'])
    component_by_source[227].set_material(0,farm_building)
    farm_tags=list(component_by_source[227].get_editor_property('component_tags'))
    if TAG+'.FarmBuilding' not in [str(t) for t in farm_tags]:
        component_by_source[227].set_editor_property('component_tags',farm_tags+[TAG+'.FarmBuilding'])

    def existing(key):
        matches=[a for a in owned_actors if a.actor_has_tag(TAG+'.'+key)]
        if len(matches)>1: raise RuntimeError('Duplicate landscape actor '+key)
        return bool(matches)
    def label(actor,key):
        actor.set_actor_label('Cinematic landscape '+key)
        actor.set_folder_path('Geometry/CinematicLandscape')
        actor.set_editor_property('tags',[TAG,TAG+'.'+key])
    created=[]
    for name,mesh in mesh_assets.items():
        if 'Shore' not in name and 'Walk' not in name: continue
        if existing(name): continue
        actor=actors.spawn_actor_from_class(unreal.StaticMeshActor,unreal.Vector(*native(meshes[name].origin)),transient=False)
        label(actor,name)
        c=actor.get_editor_property('static_mesh_component'); c.set_static_mesh(mesh)
        c.set_mobility(unreal.ComponentMobility.STATIC); c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        created.append(name)
    subobjects=unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    sublib=unreal.SubobjectDataBlueprintFunctionLibrary
    for variant in range(4):
        key='Woodland_'+str(variant)
        if existing(key): continue
        actor=actors.spawn_actor_from_class(unreal.Actor,unreal.Vector(0,0,0),transient=False)
        label(actor,key)
        actor_root=actor.get_editor_property('root_component')
        if actor_root:
            actor_root.set_mobility(unreal.ComponentMobility.STATIC)
        handle,reason=subobjects.add_new_subobject(unreal.AddNewSubobjectParams(
            parent_handle=subobjects.k2_gather_subobject_data_for_instance(actor)[0],
            new_class=unreal.HierarchicalInstancedStaticMeshComponent))
        if not sublib.is_handle_valid(handle): raise RuntimeError('Cannot create woodland HISM: '+str(reason))
        c=sublib.get_associated_object(sublib.get_data(handle))
        # Gathering/creating subobjects may establish a root for a previously
        # rootless Actor. Recheck after creation before making the HISM static.
        actor_root=actor.get_editor_property('root_component')
        if not actor_root: raise RuntimeError('New woodland Actor has no root')
        actor_root.set_mobility(unreal.ComponentMobility.STATIC)
        c.set_static_mesh(mesh_assets[f'SM_Landscape_Grove_{variant}'])
        c.set_mobility(unreal.ComponentMobility.STATIC); c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        if c!=actor_root and c.get_attach_parent()!=actor_root:
            keep=unreal.AttachmentRule.KEEP_WORLD
            if not c.attach_to_component(actor_root,'',keep,keep,keep,False):
                raise RuntimeError('Cannot attach new woodland HISM to static root')
        if actor_root.get_editor_property('mobility')!=unreal.ComponentMobility.STATIC or (c!=actor_root and c.get_attach_parent()!=actor_root):
            raise RuntimeError('New woodland hierarchy is not static and attached')
        c.set_visibility(True,True); c.set_hidden_in_game(False)
        transforms=[]
        for p in placements:
            if p['variant']!=variant: continue
            theta=p['uv'][0]/RADIUS*.5; yaw=p['yaw']*.5
            q=unreal.Quat(math.sin(theta)*math.cos(yaw),math.sin(theta)*math.sin(yaw),
                          -math.cos(theta)*math.sin(yaw),math.cos(theta)*math.cos(yaw))
            transforms.append(unreal.Transform(location=unreal.Vector(*native(habitat(p['uv'][0],GROUND+p['height'],p['uv'][1]))),
                                                rotation=q.rotator(),scale=unreal.Vector(p['scale'],p['scale'],p['scale'])))
        c.add_instances(transforms,should_return_indices=False,world_space=True,update_navigation=False)
        if c.get_instance_count()!=len(transforms): raise RuntimeError('Missing woodland instances')
        created.append(key)
    if not level.save_current_level(): raise RuntimeError('Cannot save landscape overrides')
    report.update(rebuild=rebuild,changed_assets=changed,created_actors=created,component_overrides=bindings,
                  retained_original_tree_instances=trees.get_instance_count(),
                  materials=dict(park_surface_nits=18.,far_park_surface_nits=70.,farm_surface_nits=100.,
                                 leaf_ambient_nits=4.2,leaf_specular=.08,leaf_length_m=[.15,.35],lake_emission=0.))
    output=PROJECT/'unreal/Saved/Review/cinematic-landscape-authoring.json'
    output.parent.mkdir(parents=True,exist_ok=True); output.write_text(json.dumps(report,indent=2))
    unreal.log_warning(f'CINEMATIC_LANDSCAPE: {len(changed)} assets, {len(created)} actors, '
                       f'{len(bindings)} surface overrides, {len(placements)} tree clusters')


def main():
    import sys
    if os.environ.get('DS_LANDSCAPE_HIERARCHY_REPAIR')=='1':
        import runpy
        runpy.run_path(str(Path(__file__).with_name('repair-cinematic-landscape-hierarchy.py')),run_name='__main__')
        return
    source,sites,meshes,placements,report=plan()
    if '--validate-plan' in sys.argv:
        print(json.dumps(report,indent=2)); return
    author(source,sites,meshes,placements,report)


if __name__=='__main__':
    main()
