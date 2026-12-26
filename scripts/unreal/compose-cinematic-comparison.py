"""Lay out original GPU captures without retouching; emit portable SVG and HTML evidence."""
import argparse
import base64
import hashlib
import html
import json
import struct
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('before', type=Path)
parser.add_argument('after', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('--views', type=Path, help='JSON list of [camera name, title, output stem]')
parser.add_argument('--before-label', default='V3 基线')
parser.add_argument('--after-label', default='第二轮')
parser.add_argument('--title', default='Distant Stars · 第二轮实体结构对照')
args = parser.parse_args()

before = json.loads((args.before / 'cameras.json').read_text())
after = json.loads((args.after / 'cameras.json').read_text())
for key in ('width', 'height', 'seconds', 'verticalFov', 'screenPercentage'):
    if before[key] != after[key]:
        raise ValueError(f'Incomparable capture setting: {key}')
for folder in (args.before, args.after):
    if not (folder / 'complete.txt').exists():
        raise ValueError(f'Incomplete GPU review: {folder}')
    run = json.loads((folder / 'run.json').read_text())
    if run['qualityPreset'] != 'Cinematic' or run.get('consoleOverrides'):
        raise ValueError(f'Expected unmodified Cinematic capture: {folder}')

args.output.mkdir(parents=True, exist_ok=True)
width, height = before['width'], before['height']
evidence = []
panels = []
views = json.loads(args.views.read_text()) if args.views else (
    ('Cinema_City', '窗边城市 · 主次轮廓与尺度参照', '01-city-comparison'),
    ('Cinema_Habitat', '居住筒全景 · 端盖实体与空间层次', '02-habitat-comparison'),
)
for name, title, filename in views:
    if Path(filename).name != filename:
        raise ValueError('Output stem must be a filename')
    cameras = [next(c for c in manifest['cameras'] if c['name'] == name) for manifest in (before, after)]
    if cameras[0] != cameras[1]:
        raise ValueError(f'Camera changed: {name}')
    pictures = []
    hashes = []
    for folder in (args.before, args.after):
        data = (folder / (name + '.png')).read_bytes()
        if data[:8] != b'\x89PNG\r\n\x1a\n' or struct.unpack('>II', data[16:24]) != (width, height):
            raise ValueError(f'Unexpected PNG dimensions: {folder / name}')
        pictures.append('data:image/png;base64,' + base64.b64encode(data).decode())
        hashes.append(hashlib.sha256(data).hexdigest())
    record = dict(camera=cameras[0], before=str(args.before.resolve() / (name + '.png')),
                  after=str(args.after.resolve() / (name + '.png')), sha256_before=hashes[0], sha256_after=hashes[1])
    evidence.append(record)
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height * 2 + 172}" viewBox="0 0 {width} {height * 2 + 172}">
<metadata>{html.escape(json.dumps(record, ensure_ascii=False))}</metadata>
<rect width="100%" height="100%" fill="#0b1420"/>
<g fill="#e5edf1" font-family="Noto Sans CJK SC, sans-serif"><text x="32" y="42" font-size="24">DISTANT STARS / {html.escape(title)}</text>
<text x="32" y="72" font-size="15" fill="#a6b8c5">同机位 · 同时间 · Cinematic / 100% · 原始 GPU 截图，无画面修饰</text>
<text x="32" y="105" font-size="17" fill="#bdc8d0">{html.escape(args.before_label)}</text>
<text x="32" y="{height + 145}" font-size="17" fill="#e6c28b">{html.escape(args.after_label)}</text></g>
<image x="0" y="116" width="{width}" height="{height}" xlink:href="{pictures[0]}"/>
<image x="0" y="{height + 156}" width="{width}" height="{height}" xlink:href="{pictures[1]}"/>
</svg>'''
    (args.output / (filename + '.svg')).write_text(svg)
    panels.append(f'''<section><h2>{html.escape(title)}</h2><div class="compare" style="--split:50%">
<img class="after" src="{pictures[1]}" alt="{html.escape(args.after_label)}实际 GPU 画面">
<img class="before" src="{pictures[0]}" alt="{html.escape(args.before_label)}实际 GPU 画面">
<span class="label left">{html.escape(args.before_label)}</span><span class="label right">{html.escape(args.after_label)}</span><i class="divider"></i></div>
<label class="control">拖动对照 <input aria-label="{html.escape(title)} 前后分界" type="range" min="0" max="100" value="50" oninput="this.closest('section').querySelector('.compare').style.setProperty('--split',this.value+'%')"></label>
<p>相机 {html.escape(str(cameras[0]['position']))} → {html.escape(str(cameras[0]['target']))} m · 垂直 FOV {cameras[0]['fov']}°</p>
<a href="{filename}.png">打开上下对照 PNG</a> · <a href="{filename}.svg">打开原分辨率 SVG</a></section>''')

page = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Distant Stars · 第二轮实体结构对照</title><style>
*{box-sizing:border-box}body{margin:0;background:#09111a;color:#e5edf1;font-family:system-ui,sans-serif;line-height:1.55}main{max-width:1640px;margin:0 auto;padding:36px 24px}h1{font-size:30px;font-weight:500;margin:0}h2{font-size:20px;font-weight:500;margin:0 0 14px}header p,p{color:#a7bac9}header{margin-bottom:36px}section{margin:0 0 44px}.compare{position:relative;width:100%;aspect-ratio:1920/816;overflow:hidden;background:#000}.compare img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}.before{clip-path:inset(0 calc(100% - var(--split)) 0 0)}.divider{position:absolute;top:0;bottom:0;left:var(--split);width:2px;background:#efc98d;box-shadow:0 0 12px #000}.label{position:absolute;top:12px;background:#09111ad9;padding:5px 12px;font-size:13px;border-radius:3px}.left{left:12px}.right{right:12px}.control{display:flex;gap:16px;align-items:center;margin:14px 0;font-size:14px}.control input{flex:1;accent-color:#e6c28b}a{color:#e6c28b}section p{font-size:13px;margin:8px 0}footer{color:#90a5b5;font-size:13px}
</style><main><header><h1>Distant Stars · 第二轮实体结构对照</h1><p>以第一轮 v3 为基线。同机位、同场景时间、Cinematic / 100% 输入分辨率。此文件直接嵌入原始 GPU 截图，没有调色、生成填充或图像修饰。</p></header>'''
page += ''.join(panels)
page += '<footer>原图路径、相机参数和 SHA-256 见 evidence.json；截图保存在各自独立的评审目录。</footer></main></html>'
page = page.replace('Distant Stars · 第二轮实体结构对照', html.escape(args.title))
page = page.replace('以第一轮 v3 为基线。', html.escape(args.before_label) + ' → ' + html.escape(args.after_label) + '。')
(args.output / 'index.html').write_text(page)
(args.output / 'evidence.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2))
print(args.output.resolve())
