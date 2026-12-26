"""Author editable, metre-scale endcap architecture without changing the v3 scene.

UE: explicit unreal:architecture command. DS_CINEMATIC_REBUILD=1 rebuilds only
this script's tagged actors and owned assets under /Game/Cinematic/Structures.
Plain Python: --validate-geometry verifies the generated solids without Unreal.
The source coordinate system is metres, Y up, cylinder axis Z. Asset vertices
are baked in centimetres; actor scale remains one, including on the far endcap.
"""
import argparse
from collections import Counter, defaultdict
import json
import math
import os
from pathlib import Path


TAG = 'DistantStars.CinematicStructures'
VERSION = '1'
ROOT = '/Game/Cinematic/Structures'
CENTER_Y = 15000.0
CAPS = (('Near', -3.5, False), ('Far', 23996.5, True))
MATERIAL_NAMES = ('Cladding', 'Deck', 'Frame', 'Facade')


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def mul(a, s):
    return tuple(x * s for x in a)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def unit(a):
    return mul(a, 1.0 / math.sqrt(dot(a, a)))


def native(p, scale=100.0):
    return (-p[2]*scale, p[0]*scale, p[1]*scale)


def polar(radius, angle, depth):
    return (radius * math.cos(angle), radius * math.sin(angle), depth)


def triangulate_polygon(points):
    """Ear-clip a CCW radial/depth profile, including its concave step corners."""
    area = sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(points, points[1:]+points[:1]))
    if area <= 0:
        raise ValueError('Revolve profile must be counter-clockwise')
    remaining = list(range(len(points)))
    result = []

    def orient(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])

    while len(remaining) > 3:
        for i, b in enumerate(remaining):
            a, c = remaining[i-1], remaining[(i+1) % len(remaining)]
            if orient(points[a], points[b], points[c]) <= 1.e-8:
                continue
            if any(all(orient(points[j], points[k], points[p]) >= -1.e-8
                       for j, k in ((a, b), (b, c), (c, a)))
                   for p in remaining if p not in (a, b, c)):
                continue
            result.append((a, b, c))
            remaining.pop(i)
            break
        else:
            raise ValueError('Cannot triangulate endcap profile')
    result.append(tuple(remaining))
    return result


class Mesh:
    def __init__(self, name):
        self.name = name
        self.component = 0
        self.parts = defaultdict(lambda: dict(vertices=[], normals=[], uv=[], triangles=[], components=[]))

    def face(self, points, material, triangles=None):
        normal = unit(cross(sub(points[1], points[0]), sub(points[2], points[0])))
        part = self.parts[material]
        first = len(part['vertices'])
        # UV metres are also usable for ordinary artist-authored surface textures.
        dominant = max(range(3), key=lambda k: abs(normal[k]))
        uv_axes = ((1, 2), (0, 2), (0, 1))[dominant]
        part['vertices'].extend(points)
        part['normals'].extend([normal] * len(points))
        part['uv'].extend([(p[uv_axes[0]], p[uv_axes[1]]) for p in points])
        triangles = triangles or [(0, i, i+1) for i in range(1, len(points)-1)]
        part['triangles'].extend(tuple(first+j for j in t) for t in triangles)
        part['components'].extend([self.component] * len(triangles))

    def revolve(self, profile, span_degrees, edge_materials, center_degrees=0.0):
        self.component += 1
        segments = max(2, math.ceil(span_degrees/1.5))
        closed = abs(span_degrees-360) < 1.e-6
        angles = [math.radians(center_degrees-span_degrees/2 + span_degrees*i/segments)
                  for i in range(segments+1)]
        if closed:
            angles[-1] = angles[0]  # Identical seam positions, including floating point.
        for i, p in enumerate(profile):
            q = profile[(i+1) % len(profile)]
            for a, b in zip(angles, angles[1:]):
                self.face([polar(p[0], a, p[1]), polar(p[0], b, p[1]),
                           polar(q[0], b, q[1]), polar(q[0], a, q[1])], edge_materials[i])
        if not closed:
            triangles = triangulate_polygon(profile)
            self.face([polar(r, angles[0], d) for r, d in profile], 2, triangles)
            self.face([polar(r, angles[-1], d) for r, d in reversed(profile)], 2,
                      [tuple(len(profile)-1-j for j in reversed(t)) for t in triangles])

    def box(self, center, axes, dimensions, materials=(0, 0, 0, 0, 0, 0)):
        self.component += 1
        points = []
        for signs in ((-1,-1,-1), (1,-1,-1), (1,1,-1), (-1,1,-1),
                      (-1,-1,1), (1,-1,1), (1,1,1), (-1,1,1)):
            p = center
            for axis, dimension, sign in zip(axes, dimensions, signs):
                p = add(p, mul(axis, dimension*.5*sign))
            points.append(p)
        for ids, material in zip(((0,3,2,1), (4,5,6,7), (0,1,5,4),
                                 (1,2,6,5), (2,3,7,6), (3,0,4,7)), materials):
            face = [points[i] for i in ids]
            face_center = mul(tuple(sum(p[i] for p in face) for i in range(3)), .25)
            if dot(cross(sub(face[1], face[0]), sub(face[2], face[0])), sub(face_center, center)) < 0:
                face.reverse()
            self.face(face, material)

    def beam(self, start, end, width, thickness, material=2):
        axis = unit(sub(end, start))
        side = unit(cross((0, 0, 1) if abs(axis[2]) < .9 else (0, 1, 0), axis))
        self.box(mul(add(start, end), .5), (axis, side, cross(axis, side)),
                 (math.sqrt(dot(sub(end, start), sub(end, start))), width, thickness),
                 (material,) * 6)

    def validate(self):
        edges = Counter()
        triangles = 0
        signed_volume = 0.0
        component_volumes = defaultdict(float)
        points = []
        for part in self.parts.values():
            for triangle, component in zip(part['triangles'], part['components']):
                a, b, c = [part['vertices'][i] for i in triangle]
                n = cross(sub(b, a), sub(c, a))
                assert dot(n, n) > 1.e-10, (self.name, 'degenerate triangle')
                assert dot(n, part['normals'][triangle[0]]) > 0, (self.name, 'reversed normal')
                signed_volume += dot(a, cross(b, c))/6.0
                component_volumes[component] += dot(a, cross(b, c))/6.0
                corners = [tuple(round(v, 5) for v in p) for p in (a, b, c)]
                for p, q in zip(corners, corners[1:]+corners[:1]):
                    edges[(component, tuple(sorted((p, q))))] += 1
                triangles += 1
            points.extend(part['vertices'])
        # Each component is closed. Components deliberately overlap at structural joints.
        bad_edges = sum(1 for count in edges.values() if count != 2)
        assert bad_edges == 0, (self.name, 'non-manifold edges', bad_edges)
        assert signed_volume > 0, (self.name, 'inward winding')
        assert all(volume > 0 for volume in component_volumes.values()), (self.name, 'inward component')
        return dict(mesh=self.name, triangles=triangles,
                    bounds_metres=[[min(p[i] for p in points) for i in range(3)],
                                   [max(p[i] for p in points) for i in range(3)]],
                    positive_signed_volume_m3=signed_volume, closed_component_edges=True,
                    closed_components=len(component_volumes))


def terrace(name, radius, width, depth, span, variant):
    mesh = Mesh(name)
    r0, r1 = radius-width/2, radius+width/2
    profile = [(r0, 20), (r1, 20), (r1, depth*.38),
               (r0+width*.72, depth*.38), (r0+width*.72, depth*.68),
               (r0+width*.38, depth*.68), (r0+width*.38, depth), (r0, depth)]
    mesh.revolve(profile, span, (2, 0, 0, 1, 0, 1, 0, 1))
    # Permanent occupiable masses rise inward from the innermost radial deck.
    # These form a cliff district; their modest number and distinct silhouettes
    # are intentional, rather than repeating hundreds of isolated tower boxes.
    compositions = (
        ((-.30, 210, 380, .61), (.02, 440, 300, .58), (.30, 270, 490, .57)),
        ((-.30, 370, 290, .58), (-.07, 180, 510, .68), (.29, 500, 240, .52)),
        ((-.28, 260, 510, .65), (.12, 330, 430, .58), (.34, 150, 260, .72)),
    )
    for offset, height, breadth, axial in compositions[variant]:
        angle = math.radians(span*offset)
        er, et = (math.cos(angle), math.sin(angle), 0), (-math.sin(angle), math.cos(angle), 0)
        axial_size = depth * .36
        mesh.box(polar(r0-height/2+8, angle, depth*axial), (er, et, (0, 0, 1)),
                 (height, breadth, axial_size), (3, 3, 0, 3, 3, 1))
        # A narrower setback gives each main mass a readable second level.
        if height > 300:
            mesh.box(polar(r0-height-55, angle, depth*axial), (er, et, (0, 0, 1)),
                     (120, breadth*.58, axial_size*.65), (3, 3, 0, 3, 3, 1))
    return mesh


def open_keel():
    mesh = Mesh('SM_Structures_OpenKeel')
    stations = [1600, 2800, 4100, 5400, 6800, 8200, 9600, 11000, 12300, 13600]
    front = lambda r: 1450-1150*(r-1600)/12000
    for side in (-155, 155):
        for a, b in zip(stations, stations[1:]):
            mesh.beam((a, side, 100), (b, side, 100), 100, 115)
            mesh.beam((a, side, front(a)), (b, side, front(b)), 95, 105, 0)
        for i, (a, b) in enumerate(zip(stations, stations[1:])):
            mesh.beam((a, side, 100 if i % 2 == 0 else front(a)),
                      (b, side, front(b) if i % 2 == 0 else 100), 75, 85)
        for r in stations:
            mesh.beam((r, side, 100), (r, side, front(r)), 85, 90)
    for r in stations:
        mesh.beam((r, -155, front(r)), (r, 155, front(r)), 75, 90)
    return mesh


def geometry():
    meshes = {}
    for ring, radius, width, depth, span in (
            ('Inner', 3600, 820, 940, 36), ('Middle', 7000, 1100, 660, 20),
            ('Outer', 10500, 1180, 410, 14)):
        for variant in range(3):
            name = f'SM_Structures_{ring}_{variant}'
            meshes[name] = terrace(name, radius, width, depth, span, variant)
    keel = open_keel()
    meshes[keel.name] = keel
    hub = Mesh('SM_Structures_AxialPort')
    hub.revolve([(800, 20), (1750, 20), (1750, 520), (1460, 520),
                 (1460, 1080), (1120, 1080), (1120, 1500), (800, 1500)],
                360, (2, 0, 0, 1, 0, 1, 0, 2))
    meshes[hub.name] = hub
    gallery = Mesh('SM_Structures_PortGallery')
    gallery.revolve([(1950, 240), (2150, 240), (2150, 440), (1950, 440)],
                    360, (2, 0, 1, 0))
    meshes[gallery.name] = gallery
    clamp = Mesh('SM_Structures_PortClamp')
    clamp.box((1830, 0, 530), ((1,0,0), (0,1,0), (0,0,1)), (700, 240, 430),
              (2, 0, 2, 0, 2, 0))
    clamp.box((2110, 0, 790), ((1,0,0), (0,1,0), (0,0,1)), (180, 330, 210),
              (2, 0, 2, 0, 2, 0))
    meshes[clamp.name] = clamp
    placements = []
    for end, z, far in CAPS:
        # Spokes leave the bottom doorway and the long axial city vista open.
        for i in range(6):
            placements.append(dict(key=f'{end}_Keel_{i:02}', mesh=keel.name,
                                   angle=i*60 + (4 if far else 0), z=z, far=far))
        for ring, count, phase in (('Inner', 6, 30), ('Middle', 12, 15), ('Outer', 12, 15)):
            for i in range(count):
                placements.append(dict(key=f'{end}_{ring}_{i:02}',
                                       mesh=f'SM_Structures_{ring}_{(i+(1 if far else 0))%3}',
                                       angle=phase+i*360/count + (4 if far else 0), z=z, far=far))
        placements.extend(dict(key=f'{end}_{part}', mesh=mesh.name, angle=0, z=z, far=far)
                          for part, mesh in (('AxialPort', hub), ('PortGallery', gallery)))
        for i in range(6):
            placements.append(dict(key=f'{end}_PortClamp_{i:02}', mesh=clamp.name,
                                   angle=i*60+(4 if far else 0), z=z, far=far))
    return meshes, placements


def placed_source(point, placement):
    x, y, z = point
    if placement['far']:
        x, z = -x, -z  # Proper 180-degree rotation about source Y, not negative scale.
    angle = math.radians(placement['angle'])
    return (x*math.cos(angle)-y*math.sin(angle),
            CENTER_Y+x*math.sin(angle)+y*math.cos(angle), placement['z']+z)


def validate(meshes, placements):
    report = [mesh.validate() for mesh in meshes.values()]
    min_clearance = float('inf')
    min_y = float('inf')
    max_radius = 0.0
    for placement in placements:
        for part in meshes[placement['mesh']].parts.values():
            for point in part['vertices']:
                p = placed_source(point, placement)
                radius = math.hypot(p[0], p[1]-CENTER_Y)
                assert radius < 15280, (placement['key'], 'outside habitat hull')
                assert -3.5 <= p[2] <= 23996.5, (placement['key'], 'outside endcap')
                max_radius = max(max_radius, radius)
                min_y = min(min_y, p[1])
                if not placement['far']:
                    min_clearance = min(min_clearance, math.sqrt(dot(p, p)))
    # All vertices, and the convex components between them, stay above this
    # horizontal exclusion plane; doorway protection is stronger than vertex distance.
    assert min_y > 500, ('Residence 500 m exclusion plane', min_y)
    return dict(meshes=report, mesh_count=len(meshes), actor_count=len(placements),
                total_instance_triangles=sum(next(r['triangles'] for r in report if r['mesh']==p['mesh'])
                                             for p in placements),
                minimum_source_y_metres=min_y, near_door_vertex_clearance_metres=min_clearance,
                maximum_radial_extent_metres=max_radius,
                protections=['All structure vertices and convex components above source Y=500m',
                             'No hull, endcap, doorway, original material or atmosphere edits',
                             'Far end uses a proper rotation and unit scale'])


def author(meshes, placements, geometry_report):
    import unreal
    library, edit = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary
    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    rebuild = os.environ.get('DS_CINEMATIC_REBUILD') == '1'
    changes = []

    def owned(path, kind):
        asset = unreal.load_asset(path) if library.does_asset_exist(path) else None
        if asset and (not isinstance(asset, kind) or not library.get_metadata_tag(asset, TAG)):
            raise RuntimeError('Refusing to replace an unowned asset: ' + path)
        return asset

    def save(asset):
        library.set_metadata_tag(asset, TAG, VERSION)
        if not library.save_loaded_asset(asset):
            raise RuntimeError('Cannot save ' + asset.get_path_name())
        changes.append(asset.get_path_name())

    class Graph:
        def __init__(self, material):
            self.material, self.cursor = material, 0

        def node(self, kind, **properties):
            n = edit.create_material_expression(self.material, kind, self.cursor % 6 * 230, self.cursor // 6 * 210)
            self.cursor += 1
            for key, value in properties.items():
                n.set_editor_property(key, value)
            return n

        def connect(self, source, target, pin):
            if not edit.connect_material_expressions(source, '', target, pin):
                raise RuntimeError('Material connection failed: ' + pin)

        def scalar(self, name, value):
            return self.node(unreal.MaterialExpressionScalarParameter, parameter_name=name, default_value=value)

        def vector(self, name, value):
            return self.node(unreal.MaterialExpressionVectorParameter, parameter_name=name,
                             default_value=unreal.LinearColor(*value, 1))

        def interpolated(self, source):
            n = self.node(unreal.MaterialExpressionVertexInterpolator)
            self.connect(source, n, 'VS')
            return n

        def custom(self, code, **inputs):
            pins = []
            for name in inputs:
                pin = unreal.CustomInput()
                pin.set_editor_property('input_name', name)
                pins.append(pin)
            n = self.node(unreal.MaterialExpressionCustom, code=code, inputs=pins,
                          output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3)
            for name, source in inputs.items():
                self.connect(source, n, name)
            return n

        def output(self, source, prop):
            if not edit.connect_material_property(source, '', getattr(unreal.MaterialProperty, 'MP_'+prop)):
                raise RuntimeError('Material output failed: ' + prop)

    material_path = ROOT+'/Materials/M_StructuresLit'
    material = owned(material_path, unreal.Material)
    if not material or rebuild:
        if material:
            edit.delete_all_material_expressions(material)
        else:
            material = asset_tools.create_asset('M_StructuresLit', ROOT+'/Materials',
                                                unreal.Material, unreal.MaterialFactoryNew())
        material.set_editor_property('used_with_nanite', True)
        g = Graph(material)
        position = g.interpolated(g.node(unreal.MaterialExpressionPreSkinnedPosition))
        normal = g.interpolated(g.node(unreal.MaterialExpressionPreSkinnedNormal))
        base = g.vector('BaseColor', (.18, .19, .18))
        surface = g.scalar('SurfaceNits', .8)
        window = g.scalar('WindowNits', 0.)
        tint = g.vector('WindowTint', (1., .68, .36))
        # Geometry has its real cm dimensions baked in. The source-projected
        # grid therefore stays metre-sized under every actor rotation.
        common = '''
float3 p = float3(Position.y, Position.z, -Position.x) * .01;
float3 n = abs(float3(Normal.y, Normal.z, -Normal.x));
float2 uv = n.z > max(n.x,n.y) ? p.xy : (n.x > n.y ? p.yz : p.xz);
float2 panel = uv / float2(64.,48.);
float2 cell = floor(panel);
float noise = frac(sin(dot(cell,float2(127.1,311.7))) * 43758.5453);
float panelDetail = 1.-smoothstep(.10,.40,max(fwidth(panel.x),fwidth(panel.y)));
float variation = lerp(1., .91+.18*noise, panelDetail);
'''
        g.output(g.custom(common+'return BaseColor*variation;', Position=position, Normal=normal, BaseColor=base), 'BASE_COLOR')
        g.output(g.custom(common+'''
float2 grid = uv / float2(6.,5.);
float footprint = max(fwidth(grid.x),fwidth(grid.y));
float2 f = abs(frac(grid)-.5);
float2 aa = max(fwidth(grid),.0001);
float pane = (1.-smoothstep(.23-aa.x,.23+aa.x,f.x)) * (1.-smoothstep(.24-aa.y,.24+aa.y,f.y));
float occupancy = step(.70, frac(sin(dot(floor(grid),float2(39.346,11.135))) * 47453.5453));
float windows = lerp(.06624, pane*occupancy, 1.-smoothstep(.08,.24,footprint));
return BaseColor*SurfaceNits*variation + WindowTint*WindowNits*windows;
''', Position=position, Normal=normal, BaseColor=base, SurfaceNits=surface,
                          WindowTint=tint, WindowNits=window), 'EMISSIVE_COLOR')
        g.output(g.scalar('Roughness', .74), 'ROUGHNESS')
        g.output(g.scalar('Metallic', .18), 'METALLIC')
        edit.recompile_material(material)
        save(material)

    specs = (
        # Large coated faces need a readable radiance difference after a 20 km
        # path through the unchanged v3 medium. Frame stays dark; no extra
        # outline lights or brighter windows are used to create that hierarchy.
        ('Cladding', (.22,.24,.23), 6.0, 0., .72, .18),
        ('Deck', (.17,.135,.085), 3.25, 0., .87, .08),
        ('Frame', (.075,.095,.115), 1.1, 0., .58, .42),
        ('Facade', (.11,.12,.125), 3.5, 12., .68, .22),
    )
    materials = []
    for name, color, radiance, window_nits, roughness, metallic in specs:
        asset_name = 'MI_Structures'+name
        instance = owned(ROOT+'/Materials/'+asset_name, unreal.MaterialInstanceConstant)
        if not instance or rebuild:
            if not instance:
                instance = asset_tools.create_asset(asset_name, ROOT+'/Materials',
                    unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
            edit.set_material_instance_parent(instance, material)
            edit.set_material_instance_vector_parameter_value(instance, 'BaseColor', unreal.LinearColor(*color, 1))
            for parameter, value in (('SurfaceNits', radiance), ('WindowNits', window_nits),
                                     ('Roughness', roughness), ('Metallic', metallic)):
                edit.set_material_instance_scalar_parameter_value(instance, parameter, value)
            edit.update_material_instance(instance)
            save(instance)
        materials.append(instance)

    assets = {}
    for name, source in meshes.items():
        path = ROOT+'/Meshes/'+name
        mesh = owned(path, unreal.StaticMesh)
        if not mesh or rebuild or library.get_metadata_tag(mesh, TAG) != VERSION:
            if not mesh:
                mesh = library.duplicate_asset('/Engine/BasicShapes/Cube', path)
            if not mesh:
                raise RuntimeError('Cannot create structure mesh: '+path)
            # duplicate_asset persists immediately. Claim the newly copied asset
            # before geometry work, so an interrupted build can safely resume.
            library.set_metadata_tag(mesh, TAG, 'building')
            library.save_loaded_asset(mesh)
            mesh.set_editor_property('generate_mesh_distance_field', True)
            dynamic = unreal.DynamicMesh()
            for material_id, part in sorted(source.parts.items()):
                buffers = unreal.GeometryScriptSimpleMeshBuffers(
                    vertices=[unreal.Vector(*native(p)) for p in part['vertices']],
                    triangles=[unreal.IntVector(*t) for t in part['triangles']],
                    normals=[unreal.Vector(*native(n, 1.0)) for n in part['normals']],
                    uv0=[unreal.Vector2D(*uv) for uv in part['uv']])
                dynamic, added = unreal.GeometryScript_MeshEdits.append_buffers_to_mesh(dynamic, buffers, material_id=material_id)
                if any(i < 0 for i in unreal.GeometryScript_List.convert_index_list_to_array(added)):
                    raise RuntimeError('Invalid dynamic mesh triangles: '+name)
            options = unreal.GeometryScriptCopyMeshToAssetOptions()
            for key, value in dict(enable_recompute_normals=False, enable_recompute_tangents=True,
                                   replace_materials=True, new_materials=materials,
                                   apply_nanite_settings=True).items():
                options.set_editor_property(key, value)
            nanite = unreal.MeshNaniteSettings()
            nanite.set_editor_property('enabled', True)
            options.set_editor_property('new_nanite_settings', nanite)
            dynamic, outcome = unreal.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(
                dynamic, mesh, options, unreal.GeometryScriptMeshWriteLOD())
            if outcome != unreal.GeometryScriptOutcomePins.SUCCESS:
                raise RuntimeError('Cannot save structure geometry: '+name)
            library.set_metadata_tag(mesh, 'DistantStars.SemanticName', 'Cinematic endcap architecture: '+name)
            save(mesh)
        assets[name] = mesh

    level = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    if not level.load_level('/Game/Maps/Residence'):
        raise RuntimeError('Missing Residence level')
    existing = [actor for actor in actors.get_all_level_actors() if actor.actor_has_tag(TAG)]
    for actor in existing:
        if not isinstance(actor, unreal.StaticMeshActor):
            raise RuntimeError('Structure tag belongs to a different actor class: '+actor.get_actor_label())
        mesh = actor.get_editor_property('static_mesh_component').get_editor_property('static_mesh')
        if not mesh or not mesh.get_path_name().startswith(ROOT+'/Meshes/'):
            raise RuntimeError('Structure tag references an asset outside its namespace: '+actor.get_actor_label())
    level_changed = False
    if rebuild:
        for actor in existing:
            if not actors.destroy_actor(actor):
                raise RuntimeError('Cannot remove owned structure actor: '+actor.get_actor_label())
        existing = []
        level_changed = True
    authored = []
    for placement in placements:
        key = TAG+'.'+placement['key']
        matches = [actor for actor in existing if actor.actor_has_tag(key)]
        if len(matches) > 1:
            raise RuntimeError('Duplicate structure module: '+key)
        if matches:
            continue  # Preserve the artist's transform and material overrides.
        half = math.radians(placement['angle'])*.5
        # Qx(angle)*Qz(pi) gives a true rotation for the far end, preserving winding.
        quaternion = (unreal.Quat(0., -math.sin(half), math.cos(half), 0.) if placement['far']
                      else unreal.Quat(math.sin(half), 0., 0., math.cos(half)))
        actor = actors.spawn_actor_from_class(unreal.StaticMeshActor,
                    unreal.Vector(*native((0., CENTER_Y, placement['z']))), quaternion.rotator(), transient=False)
        if not actor:
            raise RuntimeError('Cannot spawn structure module: '+key)
        actor.set_actor_label('Cinematic Structures '+placement['key'])
        actor.set_folder_path('Geometry/CinematicStructures/'+('Far' if placement['far'] else 'Near'))
        actor.set_editor_property('tags', [TAG, key])
        component = actor.get_editor_property('static_mesh_component')
        component.set_static_mesh(assets[placement['mesh']])
        component.set_mobility(unreal.ComponentMobility.STATIC)
        component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        component.set_editor_property('cast_shadow', True)
        authored.append(placement['key'])
        level_changed = True
    if level_changed and not level.save_current_level():
        raise RuntimeError('Cannot save structures in Residence')
    report = dict(version=VERSION, rebuild=rebuild, namespace=ROOT, changed_assets=changes,
                  authored_actors=authored, preserved_actors=len(placements)-len(authored), geometry=geometry_report,
                  notes=['New opaque Nanite architecture; v3 atmosphere and original assets unchanged',
                         'No collision: non-traversable distant architectural set dressing',
                         'Port throat is a recessed opening onto the original structural endcap',
                         'Overlapping closed members model assembled structural joints'])
    destination = Path(unreal.Paths.project_saved_dir())/'Review/cinematic-structures-authoring.json'
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2))
    unreal.log_warning(f'CINEMATIC_STRUCTURES: {len(changes)} assets saved, {len(authored)} actors authored, '
                       f'{len(placements)-len(authored)} artist modules preserved')


def main():
    meshes, placements = geometry()
    report = validate(meshes, placements)
    # UE forwards its own process arguments; only our exact opt-in flag matters.
    import sys
    if '--validate-geometry' in sys.argv:
        parser = argparse.ArgumentParser()
        parser.add_argument('--validate-geometry', action='store_true')
        parser.add_argument('--report', type=Path)
        args = parser.parse_args()
        payload = json.dumps(report, indent=2)
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(payload)
        print(payload)
    else:
        author(meshes, placements, report)


if __name__ == '__main__':
    main()
