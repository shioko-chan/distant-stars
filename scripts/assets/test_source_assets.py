"""Offline regression checks for source-asset integrity and repeatable manifests."""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('source_assets', Path(__file__).with_name('source-assets.py'))
assets = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assets)


class SourceAssetsTests(unittest.TestCase):
    def test_same_size_corruption_is_not_kept(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'texture.png'
            path.write_bytes(b'bad!')
            self.assertFalse(assets.valid_file(path, 4, md5=hashlib.md5(b'good').hexdigest()))

    def test_extracted_files_are_verified_and_repeat_is_identical(self):
        with tempfile.TemporaryDirectory() as directory:
            args = argparse.Namespace(out=directory, id='Facade', res='4K', format='PNG', extract=True)
            def download(url, destination):
                with zipfile.ZipFile(destination, 'w') as archive:
                    archive.writestr('color.png', b'original')
            with patch.object(assets, 'download', side_effect=download) as fetch, contextlib.redirect_stdout(io.StringIO()):
                assets.fetch_ambientcg(args)
                manifest = Path(directory, 'manifest.json').read_bytes()
                assets.fetch_ambientcg(args)
                self.assertEqual(fetch.call_count, 1)
                self.assertEqual(manifest, Path(directory, 'manifest.json').read_bytes())
                Path(directory, 'Facade/color.png').write_bytes(b'corrupt!')
                check = argparse.Namespace(manifests=[str(Path(directory, 'manifest.json'))], skip_hash=False)
                self.assertEqual(assets.verify(check), 1)
                assets.fetch_ambientcg(args)
                self.assertEqual(assets.verify(check), 0)
                self.assertEqual(manifest, Path(directory, 'manifest.json').read_bytes())

    def test_zero_byte_and_empty_manifests_fail(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            path = Path(directory, 'empty'); path.touch()
            manifest = Path(directory, 'manifest.json')
            for files in ([], [dict(path='empty', bytes=0, sha256=assets.digest(path))]):
                manifest.write_text(json.dumps(dict(files=files)))
                self.assertEqual(assets.verify(argparse.Namespace(manifests=[str(manifest)], skip_hash=False)), 1)

    def test_archive_cannot_escape_source_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            args = argparse.Namespace(out=directory, id='Facade', res='4K', format='PNG', extract=True)
            def download(url, destination):
                with zipfile.ZipFile(destination, 'w') as archive:
                    archive.writestr('../escaped.png', b'bad')
            with patch.object(assets, 'download', side_effect=download), contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit):
                    assets.fetch_ambientcg(args)
            self.assertFalse(Path(directory, 'escaped.png').exists())


if __name__ == '__main__':
    unittest.main()
