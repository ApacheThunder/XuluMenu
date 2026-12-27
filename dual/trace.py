"""Summarize an optional-bus-log.patch run. No game data is logged here."""
import collections
import re
import sys

bus = re.compile(r'BUS cpu=(\d) pc=(\w+) op=(\w+) addr=(\w+) n=(\d+)')
for name in sys.argv[1:]:
    sites = collections.Counter()
    selected = []
    attempted = None
    slot = None
    with open(name, errors="replace") as log:
        for line in log:
            event = bus.search(line)
            if not event:
                continue
            cpu, pc, op, addr, size = event.groups()
            address = int(addr, 16)
            if op == "c1":
                if address == 0x07000000:
                    attempted = None
                elif address >> 24 == 8:
                    attempted = address & 0xffffff
                elif address == 0x09000000 and attempted is not None:
                    slot = attempted
                    selected.append(slot)
                    attempted = None
            if op == "b7" and cpu == "0":
                kind = "outside image" if address >= 1 << 29 else (
                    "outside window" if address >= 1 << 28 else (
                        "low reserved" if address < 32768 else "within window"))
                sites[pc, slot, size, kind] += 1
    print(name, "selections", len(selected), "transitions",
          sum(a != b for a, b in zip(selected, selected[1:])))
    for (pc, slot, size, kind), count in sites.most_common():
        print(pc, hex(slot or 0), size, kind, count)
    if len(set(selected)) < 2 or not sites:
        raise SystemExit("No dual-map activity captured")
