# Rebuild the reviewed XuluDisk 0.6.3 firmware

Use a full Git checkout with devkitARM, the project's legacy non-Calico libnds, libfat, nds-zlib, Python 3, Git and tar. Run from the XuluMenu repository root.

    make release-firmware
    python3 tests/release-firmware.py

If your legacy libraries are outside the standard SDK tree, use the same LIBNDS and PORTLIBS overrides as the menu build. The output is data/release/XuluDisk.nds. The approved SHA-256 is `cc2e50b2d88c00cb86310b288a1c3cca95215d9a631c9fcda33a2e40c1560b30`.

The target exports commit `17f7e9378b6d0d9ba2061d47cf65cb99ff424ad6` into a fresh temporary directory. The adjacent source patch restores the archived 0.6.3 loader, its compiler options, the earlier homebrew handoff and the use of the SDK libfat allocation module. The build verifies the entire resulting image before creating the output. An existing different file is preserved. No download, device access or flashing occurs.

The default build (`make`, `make all` or `make split`) uses current sources and writes XuluDisk.nds at the repository root. Keep that development build separate. Its displayed version alone does not identify a reviewed image.

The Makefile stamps the development image after DLDI patching. The NTR header at 0x170 contains ASCII `XULUDISK`, a little-endian 32-bit format version (1), then a little-endian CRC32. The checksum covers all six 128 KiB allocations padded with 0xFF, skipping the checksum field at 0x17C through 0x17F. This identifies the format and detects corruption. Only install trusted builds.

For nrioTool use an absolute NRIO_XULUDISK_FILE pointing at the reviewed data/release/XuluDisk.nds or your newly built XuluDisk.nds. Clean nrioTool before switching firmware inputs. Verify the bundled copy using the release packager. See [recovery and rollback](https://github.com/ApacheThunder/XuluMenu/blob/main/docs/bridge.md) before hardware tests.
