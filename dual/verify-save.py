"""Check the exported FAT from the fresh-save replay after a cold restart."""
from pathlib import Path
import subprocess
import argparse
import re


def replay_activity(path):
    samples = {}
    with path.open(errors="replace") as trace:
        for line in trace:
            row = re.search(r"NCard: activity (\d+) .*? mapped=(\d+) writes=(\d+)", line)
            if not row:
                continue
            frame, mapped, writes = map(int, row.groups())
            if samples and (frame <= previous or writes < samples[previous][1]):
                raise SystemExit("Use a single uninterrupted trace per run")
            samples[frame] = mapped, writes
            previous = frame
    if not samples:
        raise SystemExit("Missing activity trace. Enable MELONDS_NCARD_ACTIVITY=1.")
    return samples


def verify_replay(story, restart):
    # Frame windows are specific to the native-replay.sh fresh-save route.
    first = replay_activity(story)
    second = replay_activity(restart)
    if 23400 not in first or max(first) < 27000 or 6300 not in second:
        raise SystemExit("Incomplete native replay evidence")
    start = first[23400]
    end = first[max(first)]
    if not start[0] or not start[1] or end[1] <= start[1]:
        raise SystemExit("No separate in-game write after initial save setup")
    if not second[6300][0] or second[6300][1]:
        raise SystemExit("Cold restart did not read the game cleanly or initialized a save again")
    print("PASS late save activity and cold restart without new writes")


def extract(volume, path):
    return subprocess.check_output(["mtype", "-i", volume, "::Games/" + path])

def verify(volume, code="IREO", native=False):
    name=code + (".dsi.SAV" if native else ".SAV")
    now=extract(volume, name)
    old=extract(volume, name+".xulu-4m-bak")
    if len(now)!=524288 or len(old)!=len(now) or len(set(now))<2 or now==old:
        raise SystemExit("Expected a changed, nonblank 512 KiB save and previous backup")
    for i in range(2):
        part=slice(i*262144,(i+1)*262144)
        n=sum(a!=b for a,b in zip(now[part],old[part]))
        print("Bank", i+1, "changed bytes", n)
    print("PASS exported save and rollback file")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("volume",type=Path)
    parser.add_argument("--code",default="IREO",help="ROM basename in Games without extension")
    parser.add_argument("--native",action="store_true",help="Check the separate native DSi save")
    parser.add_argument("--shared",action="store_true",help="Use the shared .SAV for a native replay")
    parser.add_argument("--story-log",type=Path)
    parser.add_argument("--restart-log",type=Path)
    args=parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",args.code):
        parser.error("Use a simple filename stem without path components")
    if args.native and not (args.story_log and args.restart_log):
        parser.error("Native mode needs --story-log and --restart-log from the two replays")
    if args.story_log or args.restart_log:
        if not args.native:
            parser.error("The replay checks use the native DSi timeline")
        verify_replay(args.story_log,args.restart_log)
    verify(args.volume,args.code,args.native and not args.shared)
