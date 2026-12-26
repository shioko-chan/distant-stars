"""Validate the native before/after fabric audit against the actual patch journals."""
import argparse
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]

def read(path):return json.loads(Path(path).read_text())

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline',type=Path);parser.add_argument('current',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args();before=read(args.baseline);after=read(args.current)
    old={a['name']:a for a in before['actors']};new={a['name']:a for a in after['actors']}
    assert not old.keys()-new.keys(),'Original actor deleted'
    assert before['instance_count']==after['instance_count'],'Instance count changed'
    saved=ROOT/'unreal/Saved'
    plan=read(saved/'Urbanism/fabric-plan.json');meshes={r['mesh'] for r in plan['instances']}
    materials={(r['actor'],r['component'],r['slot']):r['material'] for r in read(saved/'Review/far-transit.json')['bindings']}
    urban={r['actor'].split(':PersistentLevel.')[1]:r for r in read(saved/'Review/cinematic-urbanism.json')['actors']}
    changed=[];hism_components=0;custom_floats=0
    for name,actor in old.items():
        current=new[name]
        for key in actor.keys()-{'components','transform'}:assert actor[key]==current[key],(name,key)
        if actor['transform']!=current['transform']:
            assert name in urban,(name,'unexpected actor transform')
            p=urban[name]['origin_source_m'];expected=[-p[2]*100,p[0]*100,p[1]*100]
            assert all(abs(a-b)<.001 for a,b in zip(current['transform'][:3],expected)),name
            assert actor['transform'][3:]==current['transform'][3:],name
        prior={c['name']:c for c in actor['components']};now={c['name']:c for c in current['components']}
        assert prior.keys()==now.keys(),(name,'component set changed')
        for component,c in prior.items():
            n=now[component]
            differences=[k for k in c if c[k]!=n[k]]
            if 'instances' in c:
                hism_components+=1;custom_floats+=c['custom_data_count']
                for key in ('instances','custom_data_count','custom_data_stride','custom_data_sha256'):
                    assert c[key]==n[key],(name,component,key)
            for key in differences:
                if key=='instance_transforms_sha256':
                    mesh_id=int(c['mesh'].split('.')[0].rsplit('_',1)[1]);assert mesh_id in meshes,(name,'unplanned instance transform')
                elif key=='materials':
                    if name in urban:
                        assert n[key][:len(c[key])]==c[key] and len(n[key])==12,(name,'urban material slots')
                    else:
                        assert len(c[key])==len(n[key]),(name,'transit slot count')
                        for slot,value in enumerate(n[key]):assert value==materials.get((name,component,slot),c[key][slot]),(name,slot)
                elif key=='transform':
                    assert name in urban and n[key]==current['transform'],(name,'unexpected component transform')
                else:raise AssertionError((name,component,key))
            if differences:changed.append(dict(actor=name,component=component,fields=differences))
    added=[new[n] for n in new.keys()-old.keys()]
    assert all(set(a['tags'])&{'DistantStars.CityFabric','DistantStars.Minerva'} for a in added),'Unowned added actor'
    source=after['source_slot_verification']
    assert source['checked']+source['preserved_landscape_slots']==source['expected'] and source['discrepancy_count']==0
    result=dict(status='passed',original_actors=len(old),remaining_original_actors=len(old.keys()&new.keys()),
        deleted_original_actors=0,added_actors=len(added),current_actor_count=len(new),
        instance_count=after['instance_count'],original_instance_components=hism_components,
        original_custom_float_count=custom_floats,all_original_custom_data_hashes_identical=True,
        source_slot_verification=source,permitted_component_changes=changed,
        baseline=str(args.baseline),current=str(args.current))
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('source_slot_verification','permitted_component_changes')}))

if __name__=='__main__':main()
