"""Summarise the same warmed frame window from Unreal CSV captures (milliseconds)."""
import argparse
import csv
import json
import math
import re
import statistics
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('captures', nargs='+', type=Path)
parser.add_argument('--start', type=int, default=300, help='zero-based first frame after warmup')
parser.add_argument('--frames', type=int, default=600)
parser.add_argument('--all-gpu', action='store_true', help='include every GPU counter recorded by this engine')
parser.add_argument('--gpu-log', type=Path, help='attach separate single-frame ProfileGPU graphics/compute scopes')
args = parser.parse_args()
if args.start < 0 or args.frames < 1:
    parser.error('start must be nonnegative and frames must be positive')
csv.field_size_limit(10_000_000)
profiles = {}
if args.gpu_log:
    camera, pipeline = None, None
    # UE writes log lines from several threads; a split UTF-8 glyph must not discard valid ASCII timings.
    for line in args.gpu_log.read_text(errors='replace').splitlines():
        if match := re.search(r'REVIEW_CAMERA: (\w+)', line):
            camera, pipeline = match[1], None
            profiles[camera] = {}
        elif camera and (match := re.search(r'(Graphics|Compute) pipeline \d+ - GPU \d+', line)):
            pipeline = match[1]
            profiles[camera].setdefault(pipeline, [])
        elif camera and pipeline and '┃' in line:
            fields = line.split('┃')
            if len(fields) != 5:
                continue
            exclusive = re.search(r'([\d.]+) ms', fields[1])
            inclusive = re.search(r'([\d.]+) ms', fields[2])
            event = fields[3].strip()
            if exclusive and inclusive and any(event.startswith(name) for name in (
                'LumenSceneLighting', 'LumenScreenProbeGather', 'LumenReflections', 'BasePass',
                'ShadowDepths', 'Translucency', 'PostProcessing', 'TemporalSuperResolution', 'Nanite::',
            )):
                profiles[camera][pipeline].append({'event': event, 'exclusive_ms': float(exclusive[1]),
                                                   'inclusive_ms': float(inclusive[1])})
results = []
for path in args.captures:
    with path.open(newline='') as source:
        rows = list(csv.reader(source))
    # Unreal appends a final header as categories appear during a streaming capture.
    headers = [row for row in rows if row and row[0] == 'EVENTS']
    if not headers:
        raise ValueError(f'{path}: no Unreal CSV header')
    header = max(headers, key=len)
    frame_index = header.index('FrameTime')
    frames = []
    for row in rows:
        try:
            value = float(row[frame_index])
        except (ValueError, IndexError):
            continue
        if math.isfinite(value) and value > 0:
            frames.append(row)
    end = args.start + args.frames
    if len(frames) < end:
        raise ValueError(f'{path}: {len(frames)} frames; need {end}')
    window = frames[args.start:end]
    metrics = {}
    names = ['FrameTime', 'GameThreadTime', 'RenderThreadTime', 'GPUTime']
    names += [name for name in header if name.startswith('GPU/')] if args.all_gpu else ['GPU/ShadowDepths']
    for name in names:
        index = header.index(name)
        values = [float(row[index]) for row in window]
        if not all(math.isfinite(v) for v in values):
            raise ValueError(f'{path}: invalid {name} sample')
        metrics[name] = {
            'mean_ms': round(statistics.mean(values), 3),
            'median_ms': round(statistics.median(values), 3),
            'p95_ms': round(sorted(values)[math.ceil(len(values) * .95) - 1], 3),
        }
    result = {'capture': str(path.resolve()), 'start_frame': args.start, 'frames': len(window),
              'fps_from_mean_frame_time': round(1000 / statistics.mean(float(row[frame_index]) for row in window), 2),
              'metrics': metrics}
    if args.gpu_log:
        if path.stem not in profiles or not profiles[path.stem].get('Graphics'):
            raise ValueError(f'{path}: no matching ProfileGPU graphics capture in {args.gpu_log}')
        result['profile_gpu_single_frame'] = profiles[path.stem]
    results.append(result)
print(json.dumps(results, ensure_ascii=False, indent=2))
