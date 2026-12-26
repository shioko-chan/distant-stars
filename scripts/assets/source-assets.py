#!/usr/bin/env python3
"""Fetch and verify external source assets recorded under asset-sources/.

The unreal branch keeps artwork out of Git, so every downloaded source asset
needs a manifest entry with a publisher checksum where one exists and a local
SHA-256 in all cases. This script does both halves of that job:

  fetch    download one asset from a provider with a public API, verify the
           publisher checksum, record size + SHA-256 in manifest.json
  verify   re-check any set of manifests; reports missing files, size drift and
           hash drift, which is what a fresh checkout or an interrupted copy
           looks like

Providers:
  polyhaven   models (glTF with texture includes), HDRIs and surface textures; CC0
  ambientcg   material archives (single ZIP); CC0

Assets that need an account (KitBash3D, Fab, Quixel) cannot be fetched here.
Download those by hand, then run `verify` after adding manifest entries as
described in docs/assets_acquisition.md.

Examples:
  python scripts/assets/source-assets.py fetch polyhaven \
      --id pine_tree_01 --kind models --res 2k --out asset-sources/landscape/models/pine_tree_01
  python scripts/assets/source-assets.py fetch ambientcg \
      --id Facade001 --res 2K --out asset-sources/city/facades --extract
  python scripts/assets/source-assets.py verify asset-sources/surfaces/manifest.json
  python scripts/assets/source-assets.py verify --skip-hash asset-sources/city/high-quality/manifest.json

Only the Python standard library is used. Network access is required for fetch.
"""
import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
USER_AGENT = 'distant-stars-asset-fetch/1'
POLYHAVEN_API = 'https://api.polyhaven.com/files/{}'
AMBIENTCG_DOWNLOAD = 'https://ambientcg.com/get?file={id}_{res}-{fmt}.zip'
AMBIENTCG_PAGE = 'https://ambientcg.com/view?id={id}'


def digest(path, algorithm='sha256'):
    hasher = hashlib.new(algorithm)
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            hasher.update(block)
    return hasher.hexdigest()


def download(url, destination, expected_md5=None, expected_size=None, attempts=3):
    """Download atomically, retrying transient failures. Never leaves a .part file."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + '.part')
    for attempt in range(1, attempts + 1):
        try:
            request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
            with urllib.request.urlopen(request, timeout=120) as response, open(temporary, 'wb') as handle:
                while True:
                    block = response.read(1 << 20)
                    if not block:
                        break
                    handle.write(block)
            break
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            temporary.unlink(missing_ok=True)
            if attempt == attempts:
                raise SystemExit('download failed after %d attempts: %s (%s)' % (attempts, url, error))
            time.sleep(2 * attempt)
    size = temporary.stat().st_size
    if not size:
        temporary.unlink(missing_ok=True)
        raise SystemExit('empty download: ' + url)
    if expected_size is not None and size != expected_size:
        temporary.unlink(missing_ok=True)
        raise SystemExit('%s is %d bytes, publisher says %d' % (destination, size, expected_size))
    if expected_md5 is not None:
        actual = digest(temporary, 'md5')
        if actual != expected_md5:
            temporary.unlink(missing_ok=True)
            raise SystemExit('%s md5 %s does not match publisher %s' % (destination, actual, expected_md5))
    os.replace(temporary, destination)
    return size


def read_json(url):
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode('utf-8'))


def load_manifest(path, provider, license_name, license_url):
    if path.exists():
        manifest = json.loads(path.read_text())
    else:
        manifest = {'schema': 1, 'provider': provider, 'license': license_name,
                    'license_url': license_url, 'assets': []}
    return manifest


def save_manifest(path, manifest):
    manifest['assets'] = sorted(manifest['assets'], key=lambda entry: entry['id'])
    temporary = path.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(manifest, indent=2) + '\n')
    os.replace(temporary, path)


def valid_file(path, size, sha256=None, md5=None):
    return (path.is_file() and size is not None and size > 0 and path.stat().st_size == size
            and bool(sha256 or md5) and (not sha256 or digest(path) == sha256)
            and (not md5 or digest(path, 'md5') == md5))


def write_readme(output, manifest):
    path = output / 'README.md'
    if not path.exists():
        path.write_text('# Source assets\n\nProvider: %s. License: [%s](%s).\n\n'
                        'Downloaded: %s (UTC). Intended use: habitat city surfaces, landscape and props.\n\n'
                        'Source pages, exact files, sizes and SHA-256 checksums are recorded in '
                        '[manifest.json](manifest.json). Verify before importing.\n' % (
                            manifest['provider'], manifest['license'], manifest['license_url'],
                            datetime.now(timezone.utc).date().isoformat()))


def polyhaven_entries(asset_id, kind, resolution, file_format):
    data = read_json(POLYHAVEN_API.format(asset_id))
    if kind == 'textures':
        entries = []
        for name in ('Diffuse', 'nor_gl', 'Rough', 'AO', 'Displacement'):
            table = data.get(name, {}).get(resolution, {}).get(file_format)
            if not table:
                raise SystemExit('%s lacks %s at %s/%s' % (asset_id, name, resolution, file_format))
            entries.append((Path(table['url']).name, table['url'], table.get('md5'), table.get('size')))
        return entries
    group = 'gltf' if kind == 'models' else 'hdri'
    if group not in data:
        raise SystemExit('%s has no %s files' % (asset_id, kind))
    if resolution not in data[group]:
        raise SystemExit('%s offers %s at %s, not %s' % (
            asset_id, kind, ', '.join(sorted(data[group])), resolution))
    if kind == 'models':
        table = data[group][resolution]['gltf']
    else:
        if file_format not in data[group][resolution]:
            raise SystemExit('%s HDRIs at %s are available as %s, not %s' % (
                asset_id, resolution, ', '.join(sorted(data[group][resolution])), file_format))
        table = data[group][resolution][file_format]
    entries = [(Path(table['url']).name, table['url'], table.get('md5'), table.get('size'))]
    for relative, item in table.get('include', {}).items():
        entries.append((Path(relative), item['url'], item.get('md5'), item.get('size')))
    return entries


def fetch_polyhaven(args):
    output = Path(args.out)
    entries = polyhaven_entries(args.id, args.kind, args.res, args.format)
    files = []
    for relative, url, md5, size in entries:
        destination = output / relative
        if valid_file(destination, size, md5=md5):
            print('kept   %s' % destination)
        else:
            download(url, destination, md5, size)
            print('saved  %s' % destination)
        files.append({'path': str(destination.relative_to(output)),
                      'url': url, 'bytes': destination.stat().st_size,
                      'sha256': digest(destination),
                      'publisher_md5': md5})
    manifest_path = output / 'manifest.json'
    manifest = load_manifest(manifest_path, 'Poly Haven', 'CC0-1.0', 'https://polyhaven.com/license')
    manifest['assets'] = [entry for entry in manifest['assets'] if entry['id'] != args.id]
    manifest['assets'].append({
        'id': args.id,
        'source': 'https://polyhaven.com/a/%s' % args.id,
        'kind': args.kind,
        'resolution': args.res,
        'format': 'glTF' if args.kind == 'models' else args.format,
        'files': files,
    })
    save_manifest(manifest_path, manifest)
    write_readme(output, manifest)
    total = sum(item['bytes'] for item in files)
    print('%s: %d files, %.1f MB, manifest %s' % (args.id, len(files), total / 1e6, manifest_path))


def fetch_ambientcg(args):
    output = Path(args.out)
    url = AMBIENTCG_DOWNLOAD.format(id=args.id, res=args.res, fmt=args.format)
    archive = output / ('%s_%s-%s.zip' % (args.id, args.res, args.format))
    manifest_path = output / 'manifest.json'
    manifest = load_manifest(manifest_path, 'ambientCG', 'CC0-1.0', 'https://docs.ambientcg.com/license/')
    previous = next((f for a in manifest['assets'] for f in a['files'] if f['path'] == archive.name), {})
    if valid_file(archive, previous.get('bytes'), previous.get('sha256')):
        print('kept   %s' % archive)
    else:
        download(url, archive)
        print('saved  %s' % archive)
    files = [{'path': archive.name, 'url': url, 'bytes': archive.stat().st_size, 'sha256': digest(archive)}]
    if args.extract:
        target = output / args.id
        target.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.infolist():
                destination = target / member.filename
                if not destination.resolve().is_relative_to(target.resolve()):
                    raise SystemExit('Unsafe archive member: ' + member.filename)
                if member.is_dir():
                    continue
                data = bundle.read(member)  # also validates the archive CRC
                if not data:
                    raise SystemExit('Empty archive member: ' + member.filename)
                sha = hashlib.sha256(data).hexdigest()
                if not valid_file(destination, len(data), sha):
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_bytes(data)
                files.append({'path': str(destination.relative_to(output)), 'bytes': len(data), 'sha256': sha})
        print('unpacked into %s' % target)
    manifest['assets'] = [entry for entry in manifest['assets'] if entry['id'] != args.id]
    manifest['assets'].append({
        'id': args.id,
        'source': AMBIENTCG_PAGE.format(id=args.id),
        'resolution': args.res,
        'format': args.format,
        'files': files,
    })
    save_manifest(manifest_path, manifest)
    write_readme(output, manifest)
    print('%s: %.1f MB, manifest %s' % (args.id, archive.stat().st_size / 1e6, manifest_path))


def collect_files(node, base):
    """Yield (path, bytes, sha256) for every file entry in any manifest shape."""
    if isinstance(node, dict):
        path = node.get('path') or node.get('filename')
        if path and ('sha256' in node or 'bytes' in node):
            yield Path(path), node.get('bytes'), node.get('sha256')
        for value in node.values():
            if isinstance(value, (dict, list)):
                yield from collect_files(value, base)
    elif isinstance(node, list):
        for value in node:
            yield from collect_files(value, base)


def verify(args):
    failures = 0
    for name in args.manifests:
        manifest_path = Path(name)
        if not manifest_path.exists():
            print('missing manifest %s' % manifest_path)
            failures += 1
            continue
        manifest = json.loads(manifest_path.read_text())
        if manifest.get('path_base'):
            base = ROOT / manifest['path_base']
        else:
            base = manifest_path.parent
        entries = list(collect_files(manifest, base))
        pending = manifest.get('pending')
        checked = missing = drifted = 0
        if not entries:
            print('EMPTY    %s has no delivered files' % manifest_path)
            drifted += 1
        for relative, expected_bytes, expected_sha in entries:
            target = relative if relative.is_absolute() else base / relative
            checked += 1
            if not target.exists():
                print('MISSING  %s' % target)
                missing += 1
                continue
            size = target.stat().st_size
            if not size or not expected_bytes or not expected_sha or len(expected_sha) != 64:
                print('INVALID  %s (nonzero size and SHA-256 required)' % target)
                drifted += 1
                continue
            if expected_bytes is not None and size != expected_bytes:
                print('SIZE     %s (%d != %d)' % (target, size, expected_bytes))
                drifted += 1
                continue
            if expected_sha and not args.skip_hash:
                actual = digest(target)
                if actual != expected_sha:
                    print('HASH     %s' % target)
                    drifted += 1
        status = 'ok' if not (missing or drifted) else 'FAILED'
        print('%-8s %s: %d entries, %d missing, %d drifted%s' % (
            status, manifest_path, checked, missing, drifted,
            '' if pending is None else ', %d pending' % len(pending)))
        failures += missing + drifted
    return 1 if failures else 0


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)

    fetch = commands.add_parser('fetch', help='download one provider asset')
    providers = fetch.add_subparsers(dest='provider', required=True)

    poly = providers.add_parser('polyhaven', help='models, HDRIs or surface textures from Poly Haven (CC0)')
    poly.add_argument('--id', required=True)
    poly.add_argument('--kind', choices=('models', 'hdris', 'textures'), default='models')
    poly.add_argument('--res', default='2k', choices=('1k', '2k', '4k', '8k', '16k'))
    poly.add_argument('--format', default='exr', choices=('exr', 'hdr', 'jpg', 'png'))
    poly.add_argument('--out', required=True)
    poly.set_defaults(handler=fetch_polyhaven)

    cg = providers.add_parser('ambientcg', help='material archive from ambientCG (CC0)')
    cg.add_argument('--id', required=True)
    cg.add_argument('--res', default='2K', choices=('1K', '2K', '4K', '8K', '16K'))
    cg.add_argument('--format', default='PNG', choices=('PNG', 'JPG', 'EXR'))
    cg.add_argument('--out', required=True)
    cg.add_argument('--extract', action='store_true')
    cg.set_defaults(handler=fetch_ambientcg)

    check = commands.add_parser('verify', help='re-check manifests against the files on disk')
    check.add_argument('manifests', nargs='+')
    check.add_argument('--skip-hash', action='store_true', help='check sizes only (fast, for multi-GB libraries)')
    check.set_defaults(handler=verify)

    args = parser.parse_args(argv)
    return args.handler(args)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
