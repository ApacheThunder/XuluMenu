"""Test the sync against a disposable local Git remote, without network access."""
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

script = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'tools/sync-apfix.py'))
sync, git = script['sync'], script['git']


def snapshot(path):
    return {key: file.read_bytes() for key, file in script['inventory'](path).items()}


with TemporaryDirectory() as work:
    root = Path(work)
    repo = root / 'remote'
    out = root / 'mirror'
    repo.mkdir()
    git(repo, 'init', '-q', '-b', 'master')
    git(repo, 'config', 'uploadpack.allowFilter', 'true')
    data = repo / 'retail/apfix/files'
    data.mkdir(parents=True)

    def refresh():
        git(repo, 'add', '-A')
        git(repo, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
            'commit', '-qm', 'Fixture change')
        sync(repo.as_uri(), out)

    (repo / 'LICENSE').write_text('First')
    (data / 'first').write_bytes(b'\xff\x00\r\n')
    refresh()
    original = snapshot(out)
    assert (out / 'apfix/files/first').read_bytes() == b'\xff\x00\r\n'
    (repo / 'other').write_text('Unrelated change')
    refresh()
    assert snapshot(out) == original
    (data / 'first').unlink()
    (data / 'second').write_text('New')
    refresh()
    assert not (out / 'apfix/files/first').exists()
    assert (out / 'apfix/files/second').read_text() == 'New'
    (data / 'second').write_text('Updated')
    refresh()
    assert (out / 'apfix/files/second').read_text() == 'Updated'
    (repo / 'LICENSE').write_text('Second')
    refresh()
    assert (out / 'LICENSE').read_text() == 'Second'
    assert git(repo, 'rev-parse', 'HEAD') in (out / 'UPSTREAM.md').read_text()
    good = snapshot(out)
    for failure in ('link', 'empty', 'license'):
        if failure == 'link':
            (data / 'link').symlink_to('second')
        elif failure == 'empty':
            (data / 'link').unlink()
            (data / 'second').unlink()
        else:
            (data / 'second').write_text('Again')
            (repo / 'LICENSE').unlink()
        try:
            refresh()
        except ValueError:
            pass
        else:
            raise AssertionError(failure)
        assert snapshot(out) == good
print('PASS additions, changes, deletion, unrelated commits, license updates and failure preservation')
