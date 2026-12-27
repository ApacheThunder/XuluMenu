"""Exercise offline previews against the real launcher lookup. Optional SDB and ROMList.cpp."""
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import savetype_audit as audit


def rejects(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(args)


def bank(i):
    return audit.ROW.pack((0xfeefab00 + i).to_bytes(4, 'little'), 0x3c0000 + i*0x40000)


def check(data, source):
    games = audit.parse_db(data)
    rows = list(audit.audit(games, source))
    selected = {r[0] for r in rows if r[-1] == 'candidate'}
    candidate = audit.preview(data, rows, selected)
    assert candidate.startswith(data) and len(candidate) == len(data) + len(selected)*8
    assert not any(r[-1] == 'candidate' for r in audit.audit(audit.parse_db(candidate), source))
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        folder = root / 'fat:/dsystem'
        folder.mkdir(parents=True)
        (root / 'lookup.c').write_text('''
#include <stdio.h>
#include "save-type.h"
int main(void) {
    uint8_t code[4];
    while (fread(code, 1, 4, stdin) == 4)
        putchar(xulu_launch_selector("test.nds", code));
    return ferror(stdin);
}
''')
        subprocess.run([os.environ.get('CC', 'cc'), '-O2', '-I', audit.NATIVE,
                        audit.NATIVE / 'save-type.c', 'lookup.c', '-o', 'lookup'], cwd=root, check=True)
        codes = b''.join(r[0].encode() for r in rows)
        defaults = audit.defaults()
        assert defaults["VLIP"] == defaults["VT3V"] == 1
        raw = b''.join(code.encode() for code in defaults)
        def lookup():
            return subprocess.check_output(['./lookup'], cwd=root, input=raw)
        assert lookup() == bytes(defaults.values())
        # Force a different valid selector for every built-in game.
        overrides = {k: 3 if v == 1 else 1 for k, v in defaults.items()}
        path = folder / 'savetype.sdb'
        path.write_bytes(b''.join(audit.ROW.pack(k.encode(), v) for k, v in overrides.items()))
        assert lookup() == bytes(overrides.values())
        marker = root / 'test.4MB'
        marker.touch()
        assert lookup() == bytes([4]) * len(defaults)
        marker.unlink()
        for db in (data, candidate):
            (folder / 'savetype.sdb').write_bytes(db)
            actual = subprocess.check_output(['./lookup'], cwd=root, input=codes)
            expected = bytes(r[2] if db == candidate and r[0] in selected else r[3] for r in rows)
            assert actual == expected
    print('PASS lookup before and after preview', len(rows), 'IDs,', len(selected), 'additions')


sample = bank(1) + audit.ROW.pack(b'ZZZZ', 1) + bank(2) + audit.ROW.pack(b'ZZZZ', 2)
for invalid in (b'', sample[:-1], bank(1), sample+bank(2), sample+audit.ROW.pack(b'AAAA', 5)):
    rejects(audit.parse_db, invalid)
line = '{0x45414441, 0x01000000, 0x00000006},'
assert audit.parse_list('ROMList[] = {\n'+line+'\n};') == {'ADAE': 6}
rejects(audit.parse_list, 'ROMList[] = {\n'+line+'\n'+line+'\n};')
source = {'ZZZZ': 5, 'Z991': 1, 'Z992': 2, 'Z993': 3, 'Z994': 4, 'Z995': 5,
          'Z996': 6, 'Z997': 7, 'Z998': 8, 'Z999': 0, 'IRAI': 1}
rows = list(audit.audit(audit.parse_db(sample), source))
assert {r[0] for r in rows if r[-1]=='candidate'} == {'Z991', 'Z995'}
for invalid in (set(), {'ZZZZ'}, {'Z991','Z996'}, {'IRAI'}, {'Z994'}):
    rejects(audit.preview, sample, rows, invalid)
check(sample, source)
if len(sys.argv) > 1:
    check(Path(sys.argv[1]).read_bytes(), audit.parse_list(Path(sys.argv[2]).read_text()))
