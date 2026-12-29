# XuluMenu

*N-Card (and clones) Universal Loader*

Browse games and homebrew in the familiar XMenu interface. Run XuluMenu from the cart on a DS or DS Lite, or launch it from the DSi SD card with your N-Card inserted.

<p align="center">
  <img src="docs/screenshots/browser.png" width="32%" alt="XuluMenu file browser with nrioTool by Apache Thunder selected">
  <img src="docs/screenshots/favorites.png" width="32%" alt="Favorites tab listing XuluDisk, nrioTool and GodMode9i">
  <img src="docs/screenshots/settings.png" width="32%" alt="XuluMenu Settings with volume, animations, clock and touch controls">
</p>
<p align="center"><em>File browser · Favorites · Settings</em><br>Captured in the N-Card development build of melonDS.</p>

## Install

**XuluMenu and XuluDisk use the uDisk 1.45 filesystem layout.** If your cart already uses it, you can keep your working firmware. Finish pending saves and back up your files before updating.

**Older cart?** In nrioTool on DSi, open **Check Cart → A Next** for [Guided Setup](https://github.com/ApacheThunder/nrioTool/blob/main/docs/update-and-format.md#guided-setup). Verify your SD backups before upgrading to uDisk 1.45 or installing XuluDisk. If legacy FAT remains, format after the upgrade, install XuluMenu, then restore your files. **Formatting erases cart files and saves.**

- **Boot from the cart** — Use [nrioTool](https://github.com/ApacheThunder/nrioTool) on a DSi and choose **Install XuluMenu**. This installs `xmenu.dat` in the N-Card root and preserves the stock menu in `DSYSTEM/XMENU.BAK`.
- **Launch from DSi SD** — Copy `xulumenu.dsi` to the console SD and launch it in DSi mode. Games and saves stay on the N-Card.

If another launcher opens first, check the [boot order and manual setup](docs/split-menu.md). On **XuluDisk** firmware, hold **B** at boot for the file browser or **L + R** for [recovery](docs/bridge.md).

**DS and DSi now share saves** on compatible enhanced games. [Choose between existing saves](docs/browser-plus.md#shared-saves) or turn on **Separate saves** in Settings.

## XMenu-style browser

| Button | Action |
| --- | --- |
| ↑ / ↓ · ← / → | Select a file · Move one page |
| A / B | Open · Go back |
| X | Game Info, launch mode and diagnostics |
| Y / SELECT | Toggle a favorite · Open the library |
| R | Save backups for the selected game |
| START | Settings and skins |

Tap a file to select it and tap again to open it. Put custom skins in `DSYSTEM/THEMES/` or choose **DSYSTEM** in Settings to use the stock skin. See [browser controls](docs/browser-plus.md#browser-controls), [skin files](MANUAL.md#xmenu-skins) and [GLOBAL.INI colors](docs/xmenu-colors.md).

## Games and saves

DS and native DSi modes use separate saves. If a DSi-enhanced dump is missing its DSi programs, **Boot DS once** keeps the normal launch setting. If progress is missing, [take a save snapshot](docs/save-recovery.md) before booting the cart menu again.

- [Game compatibility](docs/compatibility.md) · [4 Mbit saves](BANKED-SAVES.md) · [Dual maps](docs/dual-map.md)
- [Automatic data overlays and opt-out](docs/data-overlays.md) · [Action Replay](docs/cheats.md) · [Homebrew](MANUAL.md#homebrew)

## Build

Run `make` with devkitARM, legacy libnds and libfat, nds-zlib and Python 3. It builds both launchers (`xmenu.dat` and `xulumenu.dsi`) and the development firmware (`XuluDisk.nds`). Use `make release-firmware` for the [verified XuluDisk 0.6.3 build](tools/firmware/README.md).

[Build and test](MANUAL.md#build-and-test) · [Release checks](docs/release-checks.md) · [Full manual](MANUAL.md) · [Hardware notes](docs/native-retail.md)

## Credits and license

Thanks to **Apache Thunder** for XuluMenu, hardware testing and the original cartridge timing and launch research. The browser uses [M PLUS Rounded 1c Medium](assets/fonts/README.md). The bundled database comes from [nds-bootstrap](third_party/nds-bootstrap/UPSTREAM.md).

[Developer note and licensing](MANUAL.md#developer-note) · [License](LICENSE) · [USB notices](USB-MOUNT-LICENSES.txt)
