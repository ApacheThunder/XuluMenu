#!/usr/bin/env python3
"""Build the historical XuluDisk release in isolation and verify its identity."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
BASE = '17f7e9378b6d0d9ba2061d47cf65cb99ff424ad6'
APPROVED = 'cc2e50b2d88c00cb86310b288a1c3cca95215d9a631c9fcda33a2e40c1560b30'


def publish(output, image):
    digest = hashlib.sha256(image).hexdigest()
    if digest != APPROVED:
        raise ValueError(f'Unrecognized firmware {digest}. Check the SDK and compiler versions.')
    if output.is_symlink():
        raise ValueError('Refusing an output symlink')
    if output.exists():
        if output.read_bytes() != image:
            raise ValueError(f'Preserving different file at {output}')
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        temp = Path(folder) / output.name
        temp.write_bytes(image)
        if temp.read_bytes() != image:
            raise OSError('Firmware readback failed')
        if os.name == 'nt':
            os.rename(temp, output)
        else:
            os.link(temp, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--make', default='make')
    parser.add_argument('--libnds')
    parser.add_argument('--portlibs')
    args = parser.parse_args()
    if subprocess.run(['git','-C',ROOT,'cat-file','-e',BASE+'^{commit}']).returncode:
        parser.error('Build from a full XuluMenu Git checkout containing '+BASE)
    with tempfile.TemporaryDirectory(prefix='xuludisk-') as work:
        # Export only committed files. No stale objects, user settings or cart files.
        with tempfile.TemporaryFile() as snapshot:
            subprocess.run(['git','-C',ROOT,'archive',BASE],stdout=snapshot,check=True)
            snapshot.seek(0)
            subprocess.run(['tar','-xf','-'],cwd=work,stdin=snapshot,check=True)
        subprocess.run(['git','apply','--unidiff-zero',Path(__file__).with_name('xuludisk-063.patch').resolve()],
                       cwd=work,check=True)
        cmd = [args.make, 'XuluDisk.nds']
        if args.libnds:
            cmd.append('LIBNDS='+args.libnds)
        if args.portlibs:
            cmd.append('PORTLIBS='+args.portlibs)
        env = {k:v for k,v in os.environ.items() if k not in ('MAKEFLAGS','MAKELEVEL','MFLAGS','MAKEOVERRIDES')}
        subprocess.run(cmd,cwd=work,env=env,check=True)
        publish(args.output,(Path(work)/'XuluDisk.nds').read_bytes())
    print(f'Verified {args.output}  {APPROVED}')


if __name__ == '__main__':
    main()
