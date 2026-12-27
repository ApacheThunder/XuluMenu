"""Check the exported FAT from the fresh-save replay after a cold restart."""
from pathlib import Path
import subprocess
import sys

def extract(volume, path):
    return subprocess.check_output(["mtype", "-i", volume, "::Games/" + path])

def verify(volume):
    now=extract(volume, "IREO.SAV")
    old=extract(volume, "IREO.SAV.xulu-4m-bak")
    if len(now)!=524288 or len(old)!=len(now) or len(set(now))<2 or now==old:
        raise SystemExit("Expected a changed, nonblank 512 KiB save and previous backup")
    for i in range(2):
        part=slice(i*262144,(i+1)*262144)
        n=sum(a!=b for a,b in zip(now[part],old[part]))
        print("Bank", i+1, "changed bytes", n)
    print("PASS exported save and rollback file")

if __name__=="__main__":
    verify(Path(sys.argv[1]))
