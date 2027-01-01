"""Verify the winter repair using two private dumps. Never modify either ROM."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import xov

original,donor=[Path(p).resolve(strict=True) for p in sys.argv[1:]]
def rejected(src,ref,out):
    try:
        xov.winter_repair(src,ref,out)
    except (ValueError,FileExistsError):
        return
    raise AssertionError('invalid input accepted')

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    out=root/'game.XOV'
    rejected(original,original,out)
    rejected(donor,original,out)
    assert not out.exists()
    assert xov.winter_repair(original,donor,out)==1
    assert xov.verify(original,out)==1
    result=out.read_bytes()
    assert len(result)==2*xov.CHUNK
    rejected(original,donor,out)
    assert out.read_bytes()==result
    offset=0xd95cc00
    start=offset//xov.CHUNK*xov.CHUNK
    with original.open('rb') as f, donor.open('rb') as g:
        f.seek(start)
        expected=bytearray(f.read(xov.CHUNK))
        g.seek(offset)
        expected[offset-start:offset-start+1024]=g.read(1024)
    assert expected==result[xov.CHUNK:]
    with (root/'truncated').open('wb') as f,donor.open('rb') as g:
        f.write(g.read(512))
    rejected(original,root/'truncated',root/'bad.XOV')
    assert not (root/'bad.XOV').exists()
    print('PASS one winter sector only, same donor, wrong source, short donor, overwrite refusal')
