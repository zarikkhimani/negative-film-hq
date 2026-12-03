"""Offline regression tests for checkpoint downloads and model loading."""
import hashlib
import io
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image
import torch

import download_model
import main_test_swinir
import upscale_x2


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.cache = Path(scratch.name) / 'model.pth'
        self.data = b'synthetic checkpoint fixture'
        self.digest = hashlib.sha256(self.data).hexdigest()
        self.urlopen = self.enterContext(patch.object(download_model.urllib.request, 'urlopen'))

    def response(self, data, length=None):
        stream = io.BytesIO(data)
        stream.headers = {'Content-Length': str(len(data) if length is None else length)}
        self.urlopen.return_value = stream
        return stream

    def run_benchmark(self, digest):
        args = ['main_test_swinir.py', '--task', 'classical_sr', '--scale', '2',
                '--model_path', str(self.cache), '--model-sha256', digest]
        with patch.object(sys, 'argv', args):
            main_test_swinir.main()

    def test_verified_download_is_cached_and_reused(self):
        self.response(self.data)
        self.assertEqual(download_model.ensure_checkpoint(self.cache, self.digest.upper()), self.digest)
        self.assertEqual(self.cache.read_bytes(), self.data)
        self.assertEqual(list(self.cache.parent.iterdir()), [self.cache])
        self.urlopen.reset_mock()
        self.assertEqual(download_model.ensure_checkpoint(self.cache, self.digest), self.digest)
        self.urlopen.assert_not_called()

    def test_altered_cache_stops_both_readers(self):
        self.cache.write_bytes(self.data)
        download_model.ensure_checkpoint(self.cache, self.digest)
        self.cache.write_bytes(b'changed fixture')
        with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
            download_model.ensure_checkpoint(self.cache, self.digest)
        with patch.object(main_test_swinir, 'net'), patch.object(torch, 'load') as loader:
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                self.run_benchmark(self.digest)
            loader.assert_not_called()
        self.urlopen.assert_not_called()
        self.assertEqual(self.cache.read_bytes(), b'changed fixture')

    def test_standalone_x2_rejects_an_altered_pinned_model_before_load(self):
        model = self.cache.with_name(download_model.NAME)
        model.write_bytes(self.data)
        source = self.cache.with_name('pixel.png')
        Image.new('RGB', (1, 1)).save(source)
        output = self.cache.with_name('output')
        args = ['upscale_x2.py', str(source), '--device', 'cpu', '--output', str(output)]
        with patch.object(sys, 'argv', args), patch.object(upscale_x2, 'MODEL', model):
            with patch.object(main_test_swinir, 'net'), patch.object(torch, 'load') as loader:
                with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                    upscale_x2.main()
                loader.assert_not_called()
        self.urlopen.assert_not_called()
        self.assertFalse(any(output.glob('*')))

    def test_download_with_wrong_digest_is_discarded_before_load(self):
        self.response(self.data)
        with patch.object(torch, 'load') as loader:
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                self.run_benchmark('0' * 64)
            loader.assert_not_called()
        self.assertEqual(list(self.cache.parent.iterdir()), [])

    def test_interrupted_download_leaves_cache_ready_for_retry(self):
        stream = self.response(self.data)
        with patch.object(stream, 'read', side_effect=[b'first chunk', OSError('transfer interrupted')]):
            with patch.object(torch, 'load') as loader:
                with self.assertRaisesRegex(OSError, 'transfer interrupted'):
                    self.run_benchmark(self.digest)
                loader.assert_not_called()
        self.assertEqual(list(self.cache.parent.iterdir()), [])
        self.response(self.data)
        download_model.ensure_checkpoint(self.cache, self.digest)
        self.assertEqual(self.cache.read_bytes(), self.data)

    def test_incomplete_response_is_discarded_before_load(self):
        self.response(self.data, length=len(self.data) + 1)
        with patch.object(torch, 'load') as loader:
            with self.assertRaisesRegex(ValueError, 'Incomplete checkpoint'):
                self.run_benchmark(self.digest)
            loader.assert_not_called()
        self.assertEqual(list(self.cache.parent.iterdir()), [])

    def test_unlisted_models_require_a_digest_and_builtin_pins_cannot_be_overridden(self):
        for name, digest, message in [(self.cache.name, None, 'No SHA-256 pin'),
                                      (self.cache.name, 'invalid', '64 hexadecimal'),
                                      (download_model.NAME, self.digest, 'conflicts')]:
            with self.subTest(name=name, digest=digest), self.assertRaisesRegex(ValueError, message):
                download_model.ensure_checkpoint(self.cache.with_name(name), digest)
        self.urlopen.assert_not_called()

    def test_model_loads_the_verified_snapshot(self):
        weights = {'weight': torch.tensor([[0.5]]), 'bias': torch.tensor([0.25])}
        torch.save({'params': weights}, self.cache)
        digest = hashlib.sha256(self.cache.read_bytes()).hexdigest()
        args = SimpleNamespace(task='classical_sr', scale=2, training_patch_size=64,
                               model_path=self.cache, model_sha256=digest)
        original_load = torch.load

        def load_after_source_changes(snapshot, *, map_location, weights_only):
            self.cache.write_bytes(b'replacement fixture')
            self.assertEqual(map_location, 'cpu')
            self.assertIs(weights_only, True)
            return original_load(snapshot, map_location=map_location, weights_only=weights_only)

        with patch.object(main_test_swinir, 'net', return_value=torch.nn.Linear(1, 1)):
            with patch.object(torch, 'load', side_effect=load_after_source_changes) as loader:
                result = main_test_swinir.define_model(args)
        loader.assert_called_once()
        for name, value in result.state_dict().items():
            self.assertTrue(torch.equal(value, weights[name]))
        self.urlopen.assert_not_called()


if __name__ == '__main__':
    unittest.main()
