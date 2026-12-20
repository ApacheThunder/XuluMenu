# M PLUS Rounded 1c Medium

The offline master is [MPLUSRounded1c-Medium.ttf](https://github.com/google/fonts/blob/main/ofl/mplusrounded1c/MPLUSRounded1c-Medium.ttf)
from [Google Fonts](https://fonts.google.com/specimen/M+PLUS+Rounded+1c).
Version 1.060 has OS/2 weight 500. The SHA-256 digest is
`8c4bf1b2b3ec7eb1956b0603197a95dafa5981e4b17053f7948d149ecc37972d`.

Copyright 2016 The Rounded M+ Project Authors. The typeface and its
embedded bitmap subset are distributed under the [SIL OFL 1.1](OFL.txt).
The copyright and license identification come from the master font's name
table. The license body comes from the [Google Fonts M PLUS OFL text](https://github.com/google/fonts/blob/main/ofl/mplus1p/OFL.txt).

The file menu uses the original 196-glyph atlas and 8,005 additional
glyphs in ui-extra.h with three-bit opacity. XuluDisk keeps the compact
atlas. Both run offline without a font file lookup. Run `python3 tools/build-ui-font.py` from the
project root to regenerate it with Pillow 13.0.0 and fontTools 4.69.1.
Redistribute OFL.txt with the builds.

Run `python3 tests/font-coverage.py` with the generator dependencies and
a host C++ compiler to compare the menu renderer against the master.
The check uses the font's full raster bounds, including marks with
overhang, and compares coverage after the menu's opacity quantization.
It also checks precomposed and decomposed spellings for identical pixels.
It does not evaluate translations or provide shaping for all scripts.
