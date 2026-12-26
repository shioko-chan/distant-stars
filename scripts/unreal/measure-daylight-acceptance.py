"""Recompute D1-D4 using frozen review cameras, image metrics and fixed ROIs."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess

spec=importlib.util.spec_from_file_location('review_image_stats',Path(__file__).with_name('review-image-stats.py'))
stats=importlib.util.module_from_spec(spec);spec.loader.exec_module(stats)
D1={'sunlit':[894,495,930,548],'shadow':[942,496,953,548]}
D3=[200,250,1150,750]
D4=[40,40,520,260]

def crop_text(rect):return ','.join(map(str,rect))
def measure(path,rect=None):return stats.measure(str(path),crop_text(rect) if rect else None)
def linear(value):
    v=value/255.
    return v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path);parser.add_argument('baseline',type=Path)
    args=parser.parse_args();directory=args.directory
    validation=json.loads((directory/'validation.json').read_text())
    if not validation['valid'] or not (directory/'complete.txt').is_file():raise SystemExit('Require a complete valid review')
    config=json.loads((directory/'cameras.json').read_text())
    images={c['name']:directory/(c['name']+'.png') for c in config['cameras']}
    d2={name:measure(image) for name,image in images.items()}
    for row in d2.values():
        gray=stats.decode_gray(row['file'],row['width'],row['height'])
        # Keep the historical 0..23 field intact and report the task's strictly
        # <0.09*255 (0..22) interpretation separately. Require both to pass.
        row['strict_dark_fraction']=sum(v<.09*255 for v in gray)/len(gray)
        tonal=.30<=row['mid_fraction']<=.70 and .005<=row['bright_fraction']<=.06
        row['pass_historical']=tonal and .05<=row['dark_fraction']<=.30
        row['pass_strict_task']=tonal and .05<=row['strict_dark_fraction']<=.30
        row['pass']=row['pass_historical'] and row['pass_strict_task']
    city=images['Cinema_City'];width,height=stats.png_size(city)
    rgb=subprocess.run(['ffmpeg','-v','error','-i',str(city),'-f','rawvideo','-pix_fmt','rgb24','-'],check=True,stdout=subprocess.PIPE).stdout
    assert len(rgb)==width*height*3
    rois={}
    for name,rect in D1.items():
        x0,y0,x1,y1=rect
        values=[sum(linear(rgb[(y*width+x)*3+k])*weight for k,weight in enumerate((.2126,.7152,.0722))) for y in range(y0,y1) for x in range(x0,x1)]
        rois[name]=dict(crop=rect,linear_display_luminance_mean=sum(values)/len(values),gray=measure(city,rect)['mean'])
    ratio=rois['sunlit']['gray']/max(rois['shadow']['gray'],1.e-9)
    d1=dict(image=str(city),rois=rois,gray_ratio=ratio,
        linear_display_ratio=rois['sunlit']['linear_display_luminance_mean']/max(rois['shadow']['linear_display_luminance_mean'],1.e-9),
        limitation='Display-referred sRGB conversion, not physical irradiance; adjacent faces of the same protected facade. Shadow is near black.',
        brightness_ratio_pass=ratio>=2.)
    d3=measure(images['Cinema_Backlight'],D3);d3['clipping_pass']=d3['clipped_fraction']<.05
    d3['limitation']='Fixed broad endcap rectangle includes structural silhouettes; not an exact endcap segmentation. Focal hierarchy and sun visibility require visual inspection.'
    before=measure(args.baseline/'Cinema_Habitat.png',D4);after=measure(images['Cinema_Habitat'],D4)
    d4=dict(before=before,after=after,reduction=1-after['lapvar']/before['lapvar'],variance_pass=after['lapvar']<=before['lapvar']*.5,
            limitation='Historical stride-2 Laplacian is unchanged; block-mean contrast and native images separately assess retained low-frequency structure.')
    output=directory/'acceptance.json'
    previous=output.read_text() if output.exists() else None
    # Recomputing image metrics must preserve any separately recorded D6 decision.
    prior_metrics=json.loads(previous) if previous is not None else {}
    d6=prior_metrics.get('d6','not_evaluated_by_image_analysis')
    result=dict(schema=1,d1=d1,d2=d2,d3=d3,d4=d4,d6=d6)
    report=json.dumps(result,indent=2)+'\n'
    if previous!=report:
        output.write_text(report)
    print(json.dumps(dict(d1_ratio=ratio,d2={k:v['pass'] for k,v in d2.items()},d3_clipped=d3['clipped_fraction'],d4_reduction=d4['reduction'])))

if __name__=='__main__':main()
