"""Check the finite-cylinder reference independently of Unreal rendering.

This exercises geometric edge cases and endpoint-reversal symmetry. It does not execute
GPU HLSL, establish material compilation, or replace same-camera image inspection.
"""
import argparse
import json
import math
from pathlib import Path
import random

RADIUS, CENTER_Y, NEAR_Z, FAR_Z = 15280., 15000., -3.5, 23996.5


def path_metres(origin, endpoint):
    delta = tuple(b - a for a, b in zip(origin, endpoint))
    length = math.sqrt(sum(value * value for value in delta))
    if length < .0001:
        return 0.
    direction = tuple(value / length for value in delta)
    enter, leave = 0., length
    if abs(direction[2]) < 1.e-12:
        if not NEAR_Z <= origin[2] <= FAR_Z:
            return 0.
    else:
        interval = sorted(((NEAR_Z - origin[2]) / direction[2],
                           (FAR_Z - origin[2]) / direction[2]))
        enter, leave = max(enter, interval[0]), min(leave, interval[1])
    radial = origin[0], origin[1] - CENTER_Y
    a = direction[0] ** 2 + direction[1] ** 2
    b = radial[0] * direction[0] + radial[1] * direction[1]
    c = radial[0] ** 2 + radial[1] ** 2 - RADIUS ** 2
    if a < 1.e-20:
        if c > 0.:
            return 0.
    else:
        cross = radial[0] * direction[1] - radial[1] * direction[0]
        discriminant = a * RADIUS ** 2 - cross ** 2
        if discriminant < 0.:
            return 0.
        root = math.sqrt(max(0., discriminant))
        enter = max(enter, (-b - root) / a)
        leave = min(leave, (-b + root) / a)
    return max(0., leave - enter)


def verify():
    cases = [
        ('axial through caps', (0, CENTER_Y, -10000), (0, CENTER_Y, 40000), 24000),
        ('radial diameter', (-20000, CENTER_Y, 1000), (20000, CENTER_Y, 1000), 30560),
        ('outward Earth sight', (0, 1.8, -4.55), (150000, 30000, -1000000), 0),
        ('room foreground', (0, 1.8, -4.55), (-2, .62, -7.2), 0),
        ('outside parallel', (20000, CENTER_Y, 0), (20000, CENTER_Y, 10000), 0),
        ('inside axial', (0, CENTER_Y, 1000), (0, CENTER_Y, 11000), 10000),
        ('tangent', (-20000, CENTER_Y + RADIUS, 1000), (20000, CENTER_Y + RADIUS, 1000), 0),
        ('coincident', (0, CENTER_Y, 1000), (0, CENTER_Y, 1000), 0),
    ]
    results = []
    for name, origin, endpoint, expected in cases:
        actual, reverse = path_metres(origin, endpoint), path_metres(endpoint, origin)
        assert abs(actual - expected) < 1.e-6, (name, actual, expected)
        assert abs(reverse - expected) < 1.e-6, (name, reverse, expected)
        results.append(dict(name=name, expected_metres=expected, actual_metres=actual,
                            reverse_metres=reverse))
    rng, maximum = random.Random(71039), 0.
    for _ in range(10000):
        origin = tuple(rng.uniform(-40000, 40000) for _ in range(3))
        endpoint = tuple(rng.uniform(-40000, 40000) for _ in range(3))
        error = abs(path_metres(origin, endpoint) - path_metres(endpoint, origin))
        maximum = max(maximum, error)
        assert error < 1.e-6, (origin, endpoint, error)
    return dict(note='Independent Python reference of the HLSL scalar intersection; '
                     'actual material compile and screenshots are separate checks',
                cases=results, random_reverse_checks=10000,
                max_reverse_error_metres=maximum,
                transmittance={str(km): math.exp(-km * .055) for km in (3, 10, 24)})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path,
                        default=Path('unreal/Saved/Review/cinematic-atmosphere-geometry.json'))
    args = parser.parse_args()
    report = verify()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(f"Atmosphere geometry: {len(report['cases'])} bidirectional edge cases and "
          f"{report['random_reverse_checks']} random reversal checks passed; {args.output}")
