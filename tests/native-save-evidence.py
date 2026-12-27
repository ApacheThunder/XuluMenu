"""A new initialized file alone must not count as player progress."""
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

verify = runpy.run_path(str(Path(__file__).resolve().parents[1]/'dual/verify-save.py'))['verify_replay']


def lines(*rows):
    return ''.join(f'NCard: activity {n} map=300000 commands=1 mapped=5 writes={w} unknown=0 early=0\n'
                   for n,w in rows)


with TemporaryDirectory() as tmp:
    story, restart = Path(tmp)/'story', Path(tmp)/'restart'
    good = lines((23400,6500),(28200,10832))
    cold = lines((6300,0))
    story.write_text(good)
    restart.write_text(cold)
    verify(story,restart)
    for first,second in [(good,''),('',cold),(good+good,cold),
                         (lines((23400,6500),(28200,6500)),cold),
                         (good,lines((6300,6500))), (lines((23400,6500)),cold)]:
        story.write_text(first)
        restart.write_text(second)
        try:
            verify(story,restart)
        except SystemExit:
            continue
        raise AssertionError('Incomplete replay accepted')
print('PASS missing, duplicate, truncated and initialization-only captures refused')
