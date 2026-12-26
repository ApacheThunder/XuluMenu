"""Exercise DS and DSi-hosted DS loads with a synthetic SDK header and no game assets."""
import ctypes,runpy,struct,subprocess,tempfile
from pathlib import Path
boot=runpy.run_path(str(Path(__file__).with_name("native-retail-boot.py")))
symbols={w[2]:int(w[0],16) for line in subprocess.check_output(
    ["arm-none-eabi-nm","bootloader/arload.elf"],text=True).splitlines() if len(w:=line.split())==3}
rom=bytearray(0xc000)
struct.pack_into("<8I",rom,32,0x4000,0x02000000,0x02000000,0x4000,
                 0x8000,0x02380000,0x02380000,0x4000)
struct.pack_into("<II",rom,0x80f0,0x0380fffc,0x037f8100)
packet=Path("data/arengine.bin").read_bytes().ljust(2048,b'\0')+struct.pack("<IIIII",0x037f8100,244,1,0x02002000,1)
with tempfile.TemporaryDirectory() as tmp:
    lib=Path(tmp)/"ecc.so"
    subprocess.run(["cc","-shared","-fPIC","-O2",str(Path(__file__).with_name("native-retail-ecc-fixture.c")),"-o",lib],check=True)
    for twl in (False,True):
        boot["run"](Path("data/arload.bin").read_bytes(),symbols,bytes(rom),
                    ctypes.CDLL(str(lib)).fixture_sector_ecc,from_dsi=twl,ar=packet)
print("PASS AR runtime staged and exactly one IRQ literal changed")
