"""Download and verify SwinIR checkpoints before use."""
from contextlib import contextmanager
import hashlib
from pathlib import Path
import re
import tempfile
from urllib.parse import quote
import urllib.request

NAME = '001_classicalSR_DF2K_s64w8_SwinIR-M_x2.pth'
MODEL = Path(__file__).resolve().parent / 'model_zoo' / 'swinir' / NAME
RELEASE_URL = 'https://github.com/JingyunLiang/SwinIR/releases/download/v0.0/'
# The release assets and independent archive revision are recorded in LOCAL_SETUP.md.
PINNED_SHA256 = {
    NAME.lower(): '2032ebf8f401dd3ce2fae5f3852117cb72101ec6ed8358faa64c2a3fa09ed4ac',
    '001_classicalSR_DIV2K_s48w8_SwinIR-M_x2.pth'.lower():
        'ac6d4895f73aa1b3d563937e29dcedcfdff4d401280e248f23db3c6f68e8343b',
}


def _expected_digest(path, supplied):
    pinned = PINNED_SHA256.get(path.name.lower())
    if supplied is None:
        if pinned is None:
            raise ValueError(f'No SHA-256 pin for {path.name}. Supply a trusted --model-sha256.')
        return pinned
    if not re.fullmatch(r'[0-9a-fA-F]{64}', supplied):
        raise ValueError('--model-sha256 must contain exactly 64 hexadecimal characters.')
    supplied = supplied.lower()
    if pinned is not None and supplied != pinned:
        raise ValueError(f'--model-sha256 conflicts with the repository pin for {path.name}.')
    return supplied


def _verify_stream(source, name, expected, copy_to=None):
    digest = hashlib.sha256()
    while chunk := source.read(1024 * 1024):
        digest.update(chunk)
        if copy_to is not None:
            copy_to.write(chunk)
    actual = digest.hexdigest()
    if actual != expected:
        raise ValueError(f'SHA-256 mismatch for {name}: expected {expected}, got {actual}.')


def ensure_checkpoint(path, supplied_sha256=None):
    path = Path(path)
    expected = _expected_digest(path, supplied_sha256)
    if path.exists():
        with path.open('rb') as source:
            _verify_stream(source, path.name, expected)
        return expected

    path.parent.mkdir(parents=True, exist_ok=True)
    print(f'Downloading {path.name}', flush=True)
    url = RELEASE_URL + quote(path.name, safe='')
    with tempfile.TemporaryDirectory(dir=path.parent) as staging:
        partial = Path(staging) / 'checkpoint.part'
        with urllib.request.urlopen(url, timeout=120) as response, partial.open('wb') as output:
            _verify_stream(response, path.name, expected, copy_to=output)
            length = response.headers.get('Content-Length')
            if length is not None and output.tell() != int(length):
                raise ValueError(f'Incomplete checkpoint download for {path.name}.')
        partial.replace(path)
    return expected


@contextmanager
def verified_checkpoint(path, supplied_sha256=None):
    """Yield a seekable snapshot of the exact bytes verified for torch.load."""
    path = Path(path)
    expected = _expected_digest(path, supplied_sha256)
    with tempfile.TemporaryFile() as snapshot:
        with path.open('rb') as source:
            _verify_stream(source, path.name, expected, copy_to=snapshot)
        snapshot.seek(0)
        yield snapshot


def main():
    digest = ensure_checkpoint(MODEL)
    print(f'{MODEL}\nBytes: {MODEL.stat().st_size}\nSHA256: {digest}')


if __name__ == '__main__':
    main()
