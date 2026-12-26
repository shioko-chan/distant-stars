"""Seed native strategic shaders; geometry and the DSG1 contract remain authoritative."""
from pathlib import Path
import runpy
import unreal
Graph = runpy.run_path(str(Path(__file__).with_name('material-graph.py')))['Graph']
library = unreal.EditorAssetLibrary
white = '/Engine/EngineResources/WhiteSquareTexture'
if not library.does_asset_exist('/Game/Geometry/SM_StarQuad'):
    quad=library.duplicate_asset('/Engine/BasicShapes/Plane','/Game/Geometry/SM_StarQuad')
    library.save_loaded_asset(quad)

for name in ['M_StarSprite','M_Nebula','M_OrbitLine','M_StrategicPlanet','M_StrategicTerrain']:
    revision = '2' if name == 'M_StrategicTerrain' else '1'
    existing = unreal.load_asset('/Game/Materials/' + name)
    if existing and library.get_metadata_tag(existing,'DistantStars.StrategicVisuals') == revision: continue
    g = Graph(name, reset=bool(existing))
    material = g.material
    material.set_editor_property('two_sided',name in ['M_StarSprite','M_Nebula','M_OrbitLine'])
    uv = g.node(unreal.MaterialExpressionTextureCoordinate)
    if name in ['M_StarSprite','M_Nebula']:
        material.set_editor_property('shading_model',unreal.MaterialShadingModel.MSM_UNLIT)
        material.set_editor_property('blend_mode',unreal.BlendMode.BLEND_ADDITIVE)
        material.set_editor_property('used_with_instanced_static_meshes',True)
        def data(index): return g.node(unreal.MaterialExpressionPerInstanceCustomData, data_index=index, const_default_value=1.)
        def interpolate(n):
            out=g.node(unreal.MaterialExpressionVertexInterpolator);g.connect(n,out,'VS');return out
        center=g.node(unreal.MaterialExpressionPerInstanceCustomData3Vector,data_index=0)
        colour=interpolate(g.node(unreal.MaterialExpressionPerInstanceCustomData3Vector,data_index=4))
        g.out(g.custom('''float3 f=normalize(Camera-Center), r=normalize(cross(abs(f.z)>.99?float3(0,1,0):float3(0,0,1),f));
            float3 u=cross(f,r); return Center+(r*Local.x+u*Local.y)*(Radius/50.)-World;''',
            dict(Camera=g.node(unreal.MaterialExpressionCameraPositionWS),Center=center,Radius=data(3),
                 Local=g.node(unreal.MaterialExpressionPreSkinnedPosition),World=g.node(unreal.MaterialExpressionWorldPosition))), 'WORLD_POSITION_OFFSET')
        if name=='M_StarSprite':
            radiance=g.custom('''float r=length(UV*2.-1.);float aa=max(fwidth(r),.001);
                float core=1.-smoothstep(.18-aa,.18+aa,r);
                float halo=exp(-r*r*13.)*.28*(1.-smoothstep(.8,1.,r));
                return Colour*(core+halo)*Nits;''',dict(UV=uv,Colour=colour,Nits=interpolate(data(7))))
        else:
            radiance=g.custom('''float2 p=UV*2.-1.;float r=length(p);
                float dust=.55+.2*sin(p.x*12.+sin(p.y*8.))+.15*sin(p.y*25.-p.x*16.);
                return Colour*Nits*pow(saturate(1.-r*r),3.)*saturate(dust);''',dict(UV=uv,Colour=colour,Nits=interpolate(data(7))))
        g.out(radiance,'EMISSIVE_COLOR');g.out(g.scalar('Opacity',1.),'OPACITY')
    elif name=='M_OrbitLine':
        material.set_editor_property('shading_model',unreal.MaterialShadingModel.MSM_UNLIT)
        material.set_editor_property('blend_mode',unreal.BlendMode.BLEND_TRANSLUCENT)
        g.out(g.custom('''float depth=max(1.,dot(P-Camera,Forward));
            float3 side=normalize(cross(Axis,normalize(Camera-P)));
            return side*(UV.y*2.-1.)*depth*PixelScale*Width*.5;''',
            dict(P=g.node(unreal.MaterialExpressionWorldPosition),Camera=g.vector('ViewPosition',(0,0,0)),
                 Forward=g.vector('ViewForward',(1,0,0)), Axis=g.node(unreal.MaterialExpressionVertexNormalWS),UV=uv,
                 PixelScale=g.scalar('PixelScale',.001),Width=g.scalar('WidthPixels',1.5))), 'WORLD_POSITION_OFFSET')
        g.out(g.vector('Color',(.12,.2,.3)),'EMISSIVE_COLOR')
        g.out(g.custom('return 1.-smoothstep(.55,1.,abs(UV.y*2.-1.));',dict(UV=uv),1),'OPACITY')
    elif name=='M_StrategicPlanet':
        base=g.texture('BaseTexture',white,uv)
        colour=g.vector('Color',(1,1,1))
        g.out(g.custom('return Image*Colour;',dict(Image=base,Colour=colour)),'BASE_COLOR')
        g.out(g.scalar('Roughness',.78),'ROUGHNESS')
        g.out(g.scalar('Specular',.3),'SPECULAR')
        g.out(g.custom('''float sun=saturate(dot(normalize(N),normalize(Sun-P))+.12);
            float rim=pow(1.-saturate(dot(normalize(N),normalize(V))),4.);
            return Tint*rim*sun*Strength;''', dict(N=g.node(unreal.MaterialExpressionPixelNormalWS),P=g.node(unreal.MaterialExpressionWorldPosition),
                V=g.node(unreal.MaterialExpressionCameraVectorWS),Sun=g.vector('SunPosition',(0,0,0)),
                Tint=g.vector('AtmosphereTint',(.14,.38,1)),Strength=g.scalar('AtmosphereStrength',.7))), 'EMISSIVE_COLOR')
    else:
        material.set_editor_property('tangent_space_normal',False)
        base=g.texture('BaseTexture',white,uv)
        p=g.node(unreal.MaterialExpressionWorldPosition)
        normal=g.node(unreal.MaterialExpressionVertexNormalWS)
        inputs=dict(P=p,N=normal,Base=base,Camera=g.node(unreal.MaterialExpressionCameraPositionWS),Colour=g.vector('Color',(1,1,1)),
                    Radius=g.scalar('PlanetRadius',180000.),Tile=g.scalar('DetailDisplayCm',120.),
                    Strength=g.scalar('DetailStrength',.4))
        for name,path in [('Ground','T_brown_mud_leaves_01_diff'),('Grass','T_aerial_grass_rock_diff'),('DetailNormal','T_brown_mud_leaves_01_nor_gl')]:
            texture=unreal.load_asset('/Game/Textures/Surfaces/'+path)
            if not texture: raise RuntimeError('Run unreal:surfaces before strategic material authoring')
            inputs[name]=g.node(unreal.MaterialExpressionTextureObjectParameter,parameter_name=name,texture=texture,
                sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL if name=='DetailNormal' else unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
        shared='''float3 weights=pow(abs(N),4.); weights/=max(dot(weights,1.),.001);
            float3 q=P/max(Tile,.001);float slope=1.-saturate(dot(normalize(N),normalize(P)));
            float height=(length(P)-Radius)/Radius;
            float nearFade=1.-smoothstep(1500.,6000.,length(P-Camera));
            float3 albedo=Base*Colour;
            float water=smoothstep(.0,.08,albedo.b-max(albedo.r,albedo.g));
            float land=1.-water;
            float3 soil=Texture2DSample(Ground,GroundSampler,q.yz).rgb*weights.x+
                        Texture2DSample(Ground,GroundSampler,q.xz).rgb*weights.y+
                        Texture2DSample(Ground,GroundSampler,q.xy).rgb*weights.z;
            float3 grass=Texture2DSample(Grass,GrassSampler,q.yz).rgb*weights.x+
                         Texture2DSample(Grass,GrassSampler,q.xz).rgb*weights.y+
                         Texture2DSample(Grass,GrassSampler,q.xy).rgb*weights.z;
            float vegetation=(1.-smoothstep(.015,.09,slope))*(1.-smoothstep(.0004,.0013,height));
            float3 detail=lerp(soil,grass,vegetation);
        '''
        g.out(g.custom(shared+'''return albedo*lerp(1.,clamp(detail*3.,.4,1.65),nearFade*Strength*land);''',inputs),'BASE_COLOR')
        g.out(g.custom('return lerp(.9,.2,smoothstep(0.,.08,Base.b-max(Base.r,Base.g)));',dict(Base=base),1),'ROUGHNESS')
        g.out(g.custom('return Tint*pow(1.-saturate(dot(normalize(N),normalize(V))),4.)*saturate(dot(normalize(N),L)+.15)*Strength;',
            dict(N=normal,V=g.node(unreal.MaterialExpressionCameraVectorWS),L=g.vector('SunDirection',(-.768,.358,.53)),
                 Tint=g.vector('AtmosphereTint',(.12,.35,1.)),Strength=g.scalar('AtmosphereStrength',0.))), 'EMISSIVE_COLOR')
        g.out(g.custom(shared+'''float3 a=UnpackNormalMap(Texture2DSample(DetailNormal,DetailNormalSampler,q.yz));
            float3 b=UnpackNormalMap(Texture2DSample(DetailNormal,DetailNormalSampler,q.xz));
            float3 c=UnpackNormalMap(Texture2DSample(DetailNormal,DetailNormalSampler,q.xy));
            float3 perturb=float3(0,a.x,a.y)*weights.x+float3(b.x,0,b.y)*weights.y+float3(c.x,c.y,0)*weights.z;
            perturb-=N*dot(perturb,N);
            return normalize(N+perturb*nearFade*Strength*land);''',inputs),'NORMAL')
    g.save('DistantStars.StrategicVisuals',revision)
unreal.log_warning('STRATEGIC_MATERIALS_READY')
