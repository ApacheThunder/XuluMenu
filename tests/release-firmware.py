"""Test firmware publication without deploying an image to a card."""
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import hashlib

root = Path(__file__).resolve().parents[1]
publish = runpy.run_path(str(root/'tools/firmware/rebuild.py'))['publish']
approved = (root/'data/release/XuluDisk.nds').read_bytes()
assert hashlib.sha256(approved).hexdigest() == publish.__globals__['APPROVED']


def reject(path, image):
    try:
        publish(path, image)
    except ValueError:
        return
    raise AssertionError('Unsafe firmware publication')


with TemporaryDirectory() as tmp:
    d = Path(tmp)
    output = d/'XuluDisk.nds'
    reject(output, approved[:-1])
    assert not output.exists()
    publish(output, approved)
    publish(output, approved)
    assert output.read_bytes() == approved
    output.write_bytes(b'previous')
    reject(output, approved)
    assert output.read_bytes() == b'previous'
    link = d/'link'
    link.symlink_to(output)
    reject(link, approved)
    assert output.read_bytes() == b'previous'
print('PASS pinned firmware, truncated input, repeat build, conflicting output and symlink')
