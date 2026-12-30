# XuluMenu

Both menu builds include the pinned nds-bootstrap database. See [data overlays](docs/data-overlays.md) for automatic caching, manual overrides and per-game opt-out.

XuluMenu launches DS games and homebrew from the filesystem of an N-Card
or compatible clone. The cart menu (`xmenu.dat`) and standalone DSi launcher
(`xulumenu.dsi`) share the browser and retail launcher. The optional
[4 Mbit save path](docs/banked-ecc.md) reads verified resources from
the original stock menu in `DSYSTEM/XMENU.BAK`.

The [save-type audit](docs/savetype-audit.md) documents 288 additional
built-in fallbacks. They apply automatically when the cart has no matching
save-type entry. Existing per-file overrides still apply.

## N-Card launch indicator

The XMenu-style dots in the lower-right corner advance with loader progress.
A blocked operation leaves it still even while display interrupts continue.
The animation can pause during a long individual operation. It stops at CPU
handoff, when the game takes control. A pause alone cannot confirm a hang.
If a launch stalls, record the last step and any displayed counts.

## Install

Use `xmenu.dat` in the N-Card root for normal play. On a cart with an older
XuluMenu uDisk replacement, Pokémon Diamond lost progress through the
[`boot.nds` override](docs/split-menu.md#diamond-save-writeback).

1. Back up the cart files and finish any pending game save. XuluMenu and XuluDisk need the uDisk 1.45 layout. Follow the [older cart instructions](README.md#install) first if yours predates it.
2. On DSi, use a build of nrioTool with **Utility Menu → XuluMenu → Install XuluMenu
   (file)**. It preserves stock XMenu and installs the file menu. For manual
   installation see [file-based setup](docs/split-menu.md).
3. Check for higher-priority launchers on the cart. Back up and move aside
   any leftover test override before booting the cart normally.
4. For standalone use, launch `xulumenu.dsi` from
   the console SD with the N-Card inserted.

Keep working uDisk 1.45 firmware installed. Both menu files open the browser
directly. A mount failure displays an error. Recovery and USB startup
shortcuts belong to the optional XuluDisk firmware.

### Startup order on the optional XuluDisk firmware

1. `boot.nds`
2. `udisk.nds`
3. `autorun1.nds`, `autorun2.nds`, then `autorun3.nds`
4. The file-based XuluMenu, or stock `xmenu.dat` when **Auto XMenu** is on.

Hold **B** at boot to open XuluDisk’s built-in file browser directly.
This skips settings, USB autoboot, overrides and `xmenu.dat`. A missing or malformed
XuluMenu file opens the fallback DS homebrew browser when FAT is available. Stock uDisk handles numbered
slots and stock XMenu. See [settings](docs/browser-plus.md) for controls.

## Action Replay codes

Highlight a retail game, then press **X → Y** to choose codes.
Place one unpacked R4 database in `DSYSTEM/usercheat.dat` on the N-Card.
The standard `usrcheat.dat` spelling also works. Both modes use the same
database and remember choices separately for each game and mode.
[Setup, limits and controls](docs/cheats.md). Back up your
save before enabling any code. The runtime is experimental and off by default.

## Saves and compatibility

[Shared saves](docs/browser-plus.md#shared-saves) are on by default for compatible enhanced titles. Finish any pending writeback and back up both files before resolving a conflict.

Check the [hardware matrix and game results](docs/compatibility.md) for
the specific build and boot route. If progress is missing, use the
[read-only snapshot guide](docs/save-recovery.md) before rebooting the cart.

- Standard saves use the stock XMenu filenames and pending record.
  The browser checks for pending writeback on entry. Wait for it to
  finish before copying a save or removing the battery. Keep the
  original files and journal if the browser reports an error.
- The DS route launches DS and compatible DSi-enhanced games in DS mode.
  Native DSi mode supports [compatible SDK5 4 Mbit layouts](docs/browser-plus.md#native-dsi-banked-saves).
  Game Info offers **Select** for an optional per-game override. Black and
  White retain their trainer checks. DSi-only cartridge support is experimental
  and limited to compatible banked titles. A single table covers 256 MiB. See [experimental dual maps](docs/dual-map.md)
  for selected Black 2 and White 2 revisions up to 512 MiB. See [virtual NAND saves](docs/nand-saves.md) for Lab 20 support and hardware limits.
  [Experimental selector-4 support](BANKED-SAVES.md) requires existing stock
  bank metadata and a matching DS-mode ARM7 layout. GodMode9Nrio goes through
  the standard homebrew loader. Other TWL-only headers show a warning and offer
  the standard loader without touching retail saves. This does not enable
  DSi-exclusive features in DS mode.
- Use a uDisk-compatible FAT layout. If the launcher reports an unaligned
  chunk, a normal filesystem mount alone does not mean the cart can map the
  ROM in its required 16 KiB units.

## Homebrew

Press **A** on a GBA game or **SELECT → X** to launch an external GBA app. Add your own runner to the N-Card first. See [GBA shortcuts and file associations](docs/browser-plus.md#gba-launcher-and-file-associations).

Start `xulumenu.dsi` in DSi mode to run enhanced homebrew such as ftpd.
The browser loads ARM9, ARM7, ARM9i and ARM7i for compatible unit-02 files.
DS-only programs, enhanced files without a usable extended pair and
programs forced to DS mode use the original DS launch path. Both routes
pass the file path in argv and patch the N-Card storage driver when present.

Starting XuluMenu in DS mode keeps homebrew in DS mode, including on a
DSi. Use the DS-compatible GodMode9i build on that route. DSi-only homebrew
still requires a separate DSi launcher.

Press **A** in the browser to launch homebrew. On compatible DS-mode
N-Card files, XuluMenu also prepares a B7 map so programs can read data
bundled in their own ROM. The standard loader still passes arguments and
applies DLDI where appropriate. XuluMenu writes back a pending retail
save before switching to a B7-mapped program. Ordinary homebrew keeps its
own file handling and receives no save journal by default.

For a homebrew program that uses the serial 2 Mbit Flash interface, put
a plain text file beside it on the N-Card. For example, the companion to
`tool.nds` is `tool.nds.savtype`. Choose one value and confirm with a
fresh **A** press at launch. **B** cancels. Back up saves first.

* `3` loads and tracks `tool.SAV` using the normal save journal. An existing
  save must be 256 KiB. Keep the filename distinct from your games.
* `raw3` selects the same chip with no save restore or new journal. The
  program has direct access to SRAM and can overwrite its contents.
  The original nrioSaveTester 1.1 and MK5 2 Mbit V5 releases select this
  mode by file size and CRC32, even with a companion file. Patched builds
  may need the explicit setting. Loading a saved pattern before a battery
  test can mask data loss.

These profiles apply in the regular browser on DSi and on DS for local
N-Card images. On DS, images from 512 bytes through 0x81FF can use a
save profile while skipping B7 mapping. The loader still requires a
valid executable. These profiles do not add bank switching.

If a compatible image cannot be mapped, the browser offers a standard
launch without B7. Programs that depend on raw B7 reads need the mapped
route. Small homebrew with no complete B7-readable sector and programs
on other devices keep the standard loader. Startup overrides and stock
numbered autoruns keep their existing paths.

## Recovery and USB on the optional XuluDisk firmware

The [XuluDisk recovery menu](docs/bridge.md) runs independently of
the file-based launcher. Hold **L + R** at boot for recovery or **B**
for the browser. Hold **X** for a live boot trace. The main menu and
nrioTool file installer leave hidden firmware alone.

- Use **D-pad Up/Down** and **A** to choose an action. **B** cancels.
  **X** scans the card and **L/R** shoulder buttons page through reports.
- Use **Enter USB mode** for manual Slot-2 handoff. Hold **SELECT** at
  startup to skip automatic handoff. Both routes check the save journal.
- **Boot stock uDisk** opens guarded options for a one-session stock boot,
  no-mount rescue and the stock format menu. Both formats erase files. The legacy
  **L + R + A + B + D-pad Up** shortcut remains for direct-boot carts.
- Build **XuluDiskTest.dsi** for a read-only preview on DSi SD.
- On a native retail boot failure after leaving the browser, solid red means
  the ARM7 map load or cart setup failed, yellow means header or image
  validation failed, and magenta means a game binary read failed. Power off
  to return to XuluMenu.

## Build and test

Run `make` from the repository root with devkitARM, the project's legacy
non-Calico libnds and libfat, devkitPro's `nds-zlib` portlib, Python 3,
`grit`, `ndstool`, and `dlditool` available. The default outputs are `xmenu.dat`, `xulumenu.dsi` and the development firmware `XuluDisk.nds`.
The default build regenerates `data/apfix.pck` from the pinned mirror and embeds the compressed pack in both launchers. It requires no network access. Use `make apfix` for just the database.
Use `make xmenu.dat xulumenu.dsi` for the launchers alone. `make split` remains an alias for `make all`.
The reference build used libnds `04ff07c` and libfat `fef8efe`. Override
`LIBNDS` and `PORTLIBS` on the make command line if those libraries are in
a separate SDK tree. For repeated builds a local, ignored `.xulu-local.mk` can set recursive make options, for example `MAKE := $(MAKE) LIBNDS=/path/to/legacy-libnds PORTLIBS=$(DEVKITPRO)/portlibs/nds`. The NRIO mapping code is included in the checkout.

Run `sh tests/run-host-tests.sh` for the FAT, map publisher and save
regressions. Emulator replay commands and hardware checks are in
[the retail launch notes](docs/native-retail.md).

## Developer note

This project was developed with assistance from AI language models. Some source
code was generated or refined using AI, then reviewed, modified and integrated
by the project author where appropriate.

Thanks to Apache Thunder for XuluMenu, hardware verification and the original
stock launch and cartridge timing findings.

### License

Major portions of this code are licensed under GPL-2.0-or-later (particularly, nds-bootloader and nds_loader_arm9.)
```
	Copyright (C) 2005 - 2010
		Michael "Chishm" Chisholm
		Dave "WinterMute" Murphy

	This program is free software; you can redistribute it and/or
	modify it under the terms of the GNU General Public License
	as published by the Free Software Foundation; either version 2
	of the License, or (at your option) any later version.

	This program is distributed in the hope that it will be useful,
	but WITHOUT ANY WARRANTY; without even the implied warranty of
	MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
	GNU General Public License for more details.

	You should have received a copy of the GNU General Public License
	along with this program; if not, write to the Free Software
	Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.
```

All other source code files are licensed under the 0BSD license.

## XMenu-style browser

[Controls, settings, library, diagnostics and hardware tests](docs/browser-plus.md)

Press START for settings, SELECT for the library and Y to star a file.
The browser remembers the last launch request by default. Its optional
theme selector reads subdirectories of `fat:/DSYSTEM/THEMES` without
overwriting XMenu's own theme files. With no saved theme, the browser tries
`DSYSTEM/THEMES/Default/` and falls back to built-in artwork. Choose
**DSYSTEM** in Settings to use the stock root skin.

Up and Down select files. Left and Right move by four entries. A opens the
selection and B moves up one directory. The upper screen doubles the
selected 32×32 icon to 64×64. The lower screen shows up to four banners.
Palette index zero reveals the skin or the highlighted row. Other palette
entries keep their colors, including white and black. Animated icons advance once per VBlank
without rereading the ROM. Titles prefer the English entry and fall back
to the first entry. The browser, splash screen, launch steps, error messages and
recovery prompts share [M PLUS Rounded 1c Medium](assets/fonts/README.md).
The built-in 13 px font uses proportional advances, antialiasing and 16 px
line spacing. The offline subset includes printable ASCII, Latin-1 and a
few punctuation marks. Unsupported characters use a question mark.
The full source font stays in the repository. No font installation is needed.

The scrollbar track stays visible even in an empty folder. The thumb
appears above four entries and shows the proportion visible, with a
five-pixel minimum. Its position follows the selected file. The outline and
thumb ease into place over three display frames. D-pad movement waits for
the current slide to finish, retaining only the latest direction. Touch and
action buttons also finish the landing frame before acting. Turning off
motion removes the wait. The built-in title panel fits the filename and
nonempty banner lines, with six pixels of padding above and below.

File rows identify NDS, DSi-E (DSi-enhanced) and DSI (DSi-only) titles from the
header unit code. Save details are opt-in under START → Save details.
This display setting has no effect on game save handling.

The header shows battery status, the date and either 12- or 24-hour time.
A yellow bolt indicates that the console reports charging. A full battery
may show no bolt once charging ends. A brief signal drop is filtered,
and three consecutive invalid samples hide the indicator until the next
valid reading. The footer shows the
selected file's actual length on disk and space available on the N-Card.
Sizes use bytes below 1 KiB and binary units above that. Directories are
labeled separately. Free space refreshes on entering the browser, including
after pending save handling. A missing reading displays as `--`.

### XMenu skins

See the [GLOBAL.INI color guide](docs/xmenu-colors.md) for worked examples.

The browser reads these optional files from the N-Card in `fat:/DSYSTEM/`
on entry. A missing or damaged image falls back independently. Keep the
other files in that directory, including the save databases. The theme
loader opens its files read-only.

| File | Use |
| --- | --- |
| `C_FILE.BMP` | Upper background |
| `DESKTOP.BMP` | Lower touchscreen background |
| `DESKTOP2.BMP` | Optional alternate lower background for XuluMenu |
| `FOLDER.BIN` | Raw banner for directories |
| `PLACEHOLDER.BIN` | Raw banner for missing or damaged icons |
| `INVALID.BIN` | Optional separate raw banner for damaged icons |
| `GLOBAL.INI` | Visual settings, including the loading dots |

Each folder starts with the primary background. Crossing a page boundary
switches the lower image, including reverse moves and wraparound. With
motion disabled the switch is immediate. The optional bitmap is cached
in 96 KiB of RAM only when present. If it is missing, invalid or cannot
be allocated, the primary image remains in use. No INI flag is required.

Use 256×192 uncompressed 8-bit indexed or 24-bit BMPs for stock compatibility.
XuluMenu also accepts uncompressed RGB555 and BGRX files. The stock decoder
carries leftover RGB bits into the next pixel in screen order. Larger BMPs
are cropped to the upper left. The browser keeps its own four-row layout,
rounded font, animated icons and transparent banner pixels. Artwork designed
around the exact stock row positions can therefore line up differently.

The INI reader uses separate R, G and B lines from 0 through 31.
`MSGCOLOR` supplies the foreground. The header subtracts `HEADCOLOR2`
from the backdrop and adds `HEADCOLOR1`, clamping each step. The footer
uses the corresponding `BOTTCOLOR2` and `BOTTCOLOR1` pair. `BOXCOLOR`
brightens the selection outline. The starter XMenu writes `SCROCOLOR1`,
`SCROCOLOR2` and `SCROCOLOR3` into the same scrollbar color in that order.
The last specified value per channel wins. The other two colors remain at
their built-in values. `WAITICO` accepts R1–R9, G1–G9 and B1–B9. Color 9
is the fixed center. The menu ignores nonvisual INI options, custom font
files and `wait.bmp`. The original loading dots are drawn procedurally.

For a comparison with the starter ARM9 routines, run
`python3 tests/xmenu-skin.py /path/to/nrioTool/assets/starter.zip`
with Unicorn and a host C++17 compiler. This checks the three-file skin,
the embedded BMPs and INI, and a mixed custom fixture against the original
decoder and color operations. It also checks malformed and partial themes.

To test the renderer on a host, compile
`g++ -std=c++17 tests/browser-art.cpp -o /tmp/browser-art` and run
`/tmp/browser-art`. Optionally pass a ROM with a multi-frame banner to
compare both icon sizes over 600 ticks. The animation format follows
[GBATEK's DS Cartridge Icon/Title description](https://mgba-emu.github.io/gbatek/#ds-cartridge-icontitle).

## Build checks

The current XuluDisk v0.5 build uses six 128 KiB uDisk allocations. Run
`python3 tests/updater-size.py /path/to/nrioTool` after building to check the
header, round-trip through the generator, and replay the original updater
loops in Unicorn with simulated writes. See [updater notes](XulumenuUpdator/Readme.txt).

By default, an amber warning cartridge identifies a truncated, unsupported or CRC-invalid
DS banner. A missing banner keeps its document icon. If only the DSi animation
is damaged, the valid static icon remains. These checks only affect browsing.

The browser composes both screens in RAM before starting display transfers at
vertical blank. The offscreen buffers and banner cache are released before launching a file. The
clock and animated banners refresh only the affected strips. Idle frames do
not copy either display. Build `tests/browser-frame.cpp` with a C++17 host
compiler to check page changes and optional animated-banner input.

Both builds play the stock XMenu first-selection sound on browser startup.
The audio bank holds a losslessly compressed copy of the original 44.1 kHz
8-bit mono PCM. The ARM7 plays whole words, so the 0x5ebf-byte request
plays 24,252 bytes. No external audio file is needed on the cart.

Select, back, launch and error are the existing HBMenu Deluxe samples
(ntr-hb-menu deluxe, dcca7c9, arm9/audio). Both browser launchers use 24 kHz ADPCM. XuluDisk has no UI audio. To regenerate both banks run
`python3 tools/pack-menu-audio.py /path/to/HBMenuDeluxe/arm9/audio /path/to/xmenu.dat`
with FFmpeg and Python audioop available. Normal builds use the prebuilt
banks. To check the initial selection and linked audio playback routines,
run `python3 tests/menu-audio.py /path/to/xmenu.dat` with Unicorn installed.

## Upstream data mirror

[nds-bootstrap snapshot](third_party/nds-bootstrap/UPSTREAM.md) records the exact source revision, directory tree and license. Review changes before merging. Builds consume only .ips and .bin data from files and files/cht. They never execute the mirrored Makefile or Python packer. The files-bugged directory is excluded. Only supported data entries can be applied. The nrioTool checkout carries a separate pinned pack for independent builds. Release packaging requires that the two packs match.

The [sync workflow](.github/workflows/sync-nds-bootstrap.yml) runs daily at 09:23 UTC on the default branch of nextcode4u/XuluMenu. It also supports a manual run from Actions. It updates a single review PR when the directory or license changes. Merging that PR advances the pinned snapshot. Enable Actions and allow GitHub Actions to create pull requests in the repository settings.

To refresh locally, start with a clean working tree and run `python3 tools/sync-apfix.py`. The sync replaces the managed directory, including local edits. Keep custom files elsewhere. Run `python3 tests/sync-apfix.py` for an offline test.
