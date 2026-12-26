"""Export old/new street solids for the read-only D5 depth-buffer comparison.

The original author comes from the explicit pre-task recovery point; the frozen
source scene supplies all other geometry. This does not modify Unreal assets.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent


def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def load_author(path,name):
    module=load(path,name)
    # Each historical author must use its matching layout, not Python's shared
    # module cache from whichever revision was imported first.
    module.layout=load(path.parent/'cinematic_urbanism_layout.py',name+'_layout')
    return module


def export(author,plan):
    result=[]
    for block in plan['blocks']:
        solids=[]
        original=author.UrbanMesh.block
        def capture(mesh,rect,bottom,top,side_material,top_material=None):
            solids.append((rect,bottom,top))
            return original(mesh,rect,bottom,top,side_material,top_material)
        author.UrbanMesh.block=capture
        try:
            meshes,origins,_=author.geometry(dict(plan,blocks=[block],edges=[],nodes=[]))
        finally:
            author.UrbanMesh.block=original
        parts=[]
        for name,mesh in meshes.items():
            for part in mesh.parts.values():
                parts.append(dict(positions=[p[k]+origins[name][k] for p in part['vertices'] for k in range(3)],
                                  indices=[i for tri in part['triangles'] for i in tri]))
        width=max(s[0][1] for s in solids)-min(s[0][0] for s in solids)
        depth=max(s[0][3] for s in solids)-min(s[0][2] for s in solids)
        height=max(s[2] for s in solids)
        ratio=height/min(width,depth)
        solid_ratio=max((top-bottom)/min(rect[1]-rect[0],rect[3]-rect[2]) for rect,bottom,top in solids)
        result.append(dict(id=block['id'],ratio=ratio,max_solid_ratio=solid_ratio,parts=parts))
    # Roads are occluders, not buildings in the denominator.
    meshes,origins,_=author.geometry(dict(plan,blocks=[]))
    roads=[]
    for name,mesh in meshes.items():
        for part in mesh.parts.values():
            roads.append(dict(positions=[p[k]+origins[name][k] for p in part['vertices'] for k in range(3)],
                              indices=[i for tri in part['triangles'] for i in tri]))
    return dict(buildings=result,occluders=roads)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recovery',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    old=args.recovery/'source/scripts/unreal/prepare-cinematic-urbanism.py'
    new=HERE/'prepare-cinematic-urbanism.py'
    plan=json.loads((ROOT/'unreal/Content/SceneData/cinematic-urbanism-plan.json').read_text())
    result=dict(schema=2,source_sha256={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in (old,new)},
                before=export(load_author(old,'urban_visibility_before'),plan),after=export(load_author(new,'urban_visibility_after'),plan))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,separators=(',',':'))+'\n')
    print(json.dumps(dict(output=str(args.output),blocks=len(result['after']['buildings']))))


if __name__=='__main__':main()
