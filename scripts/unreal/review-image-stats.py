#!/usr/bin/env python3
"""Measure Unreal review screenshots for tonal range and high-frequency noise.

The visual review rounds judge pictures, not material node counts, so the
acceptance numbers in docs/architecture/habitat_daylight_city_fabric.md need a
reproducible instrument. This script decodes a PNG to 8-bit greyscale with
ffmpeg and reports the same metrics the task book quotes:

  mean              average grey level, 0-255
  bright_fraction   pixels above 0.8 (blown highlights)
  mid_fraction      pixels between 0.18 and 0.55 (the "flat soup" band)
  dark_fraction     pixels below 0.09 (crushed blacks)
  lapvar            variance of a 4-neighbour Laplacian, sampled on a stride-2
                    grid; high values mean the frame is mostly window noise
  p1/p50/p99        grey level percentiles

Usage:
  python scripts/unreal/review-image-stats.py out.json shot1.png [shot2.png ...]
  python scripts/unreal/review-image-stats.py out.json --crop 0,0,960,408 far-wall.png

Only the Python standard library is used; ffmpeg must be on PATH.
"""
import json
import struct
import subprocess
import sys


def png_size(path):
    with open(path, 'rb') as handle:
        header = handle.read(33)
    if header[:8] != b'\x89PNG\r\n\x1a\n' or header[12:16] != b'IHDR':
        raise SystemExit('%s is not a PNG file' % path)
    return struct.unpack('>II', header[16:24])


def decode_gray(path, width, height):
    result = subprocess.run(
        ['ffmpeg', '-v', 'error', '-i', path, '-f', 'rawvideo', '-pix_fmt', 'gray', '-'],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0:
        raise SystemExit('ffmpeg failed on %s: %s' % (path, result.stderr.decode('utf-8', 'replace')))
    data = result.stdout
    if len(data) != width * height:
        raise SystemExit('%s decoded %d bytes, expected %d' % (path, len(data), width * height))
    return data


def parse_crop(text, width, height):
    if text is None:
        return 0, 0, width, height
    parts = [int(value) for value in text.split(',')]
    if len(parts) != 4:
        raise SystemExit('--crop expects x0,y0,x1,y1')
    x0, y0, x1, y1 = parts
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        raise SystemExit('crop %r is outside %dx%d' % (text, width, height))
    return x0, y0, x1, y1


def laplacian_variance(data, width, x0, y0, x1, y1):
    values = []
    for y in range(max(y0, 1), y1 - 1, 2):
        row = y * width
        for x in range(max(x0, 1), x1 - 1, 2):
            centre = data[row + x]
            values.append(4 * centre - data[row + x - 1] - data[row + x + 1]
                          - data[row - width + x] - data[row + width + x])
    if not values:
        return 0.0
    average = sum(values) / len(values)
    return sum((value - average) ** 2 for value in values) / len(values)


def block_mean_std(data, width, x0, y0, x1, y1, block=32):
    """Contrast after 32-pixel area averaging, reported alongside window noise.

    Uses complete blocks only and does not redefine the historical Laplacian.
    This is a low-frequency diagnostic, not proof that land-use shapes survived.
    """
    means = []
    for y in range(y0, y1 - block + 1, block):
        for x in range(x0, x1 - block + 1, block):
            means.append(sum(sum(data[row*width+x:row*width+x+block])
                             for row in range(y, y+block)) / (block*block))
    if not means:
        return 0.
    average = sum(means) / len(means)
    return (sum((v-average)**2 for v in means) / len(means))**.5


def measure(path, crop):
    width, height = png_size(path)
    data = decode_gray(path, width, height)
    x0, y0, x1, y1 = parse_crop(crop, width, height)
    # Copy only the cropped rows so the histogram loops stay simple.
    rows = [data[y * width + x0:y * width + x1] for y in range(y0, y1)]
    pixels = b''.join(rows)
    total = len(pixels)
    if total == 0:
        raise SystemExit('%s crop is empty' % path)
    histogram = [0] * 256
    for value in pixels:
        histogram[value] += 1
    running = 0
    percentiles = {}
    for target, name in ((0.01, 'p1'), (0.5, 'p50'), (0.99, 'p99')):
        running = 0
        for value, count in enumerate(histogram):
            running += count
            if running >= target * total:
                percentiles[name] = value
                break
    return {
        'file': path,
        'width': width,
        'height': height,
        'crop': [x0, y0, x1, y1],
        'mean': round(sum(value * count for value, count in enumerate(histogram)) / total, 2),
        'bright_fraction': round(sum(histogram[205:]) / total, 4),
        'clipped_fraction': round(sum(histogram[243:]) / total, 6),  # strictly > .95 of 255; D3
        'mid_fraction': round(sum(histogram[46:141]) / total, 4),
        'dark_fraction': round(sum(histogram[:24]) / total, 4),
        'lapvar': round(laplacian_variance(data, width, x0, y0, x1, y1), 1),
        'block32_mean_std': round(block_mean_std(data, width, x0, y0, x1, y1), 3),
        'percentiles': percentiles,
    }


def main(argv):
    if len(argv) < 3:
        raise SystemExit(__doc__)
    output, paths = argv[1], argv[2:]
    crop = None
    if '--crop' in paths:
        index = paths.index('--crop')
        if index + 1 >= len(paths):
            raise SystemExit('--crop expects x0,y0,x1,y1')
        crop = paths[index + 1]
        paths = paths[:index] + paths[index + 2:]
    report = [measure(path, crop) for path in paths]
    with open(output, 'w') as handle:
        json.dump({'schema': 1, 'measures': report}, handle, indent=2)
    for entry in report:
        print('%(file)s mean=%(mean)s bright=%(bright_fraction)s mid=%(mid_fraction)s '
              'dark=%(dark_fraction)s lapvar=%(lapvar)s' % entry)


if __name__ == '__main__':
    main(sys.argv)
