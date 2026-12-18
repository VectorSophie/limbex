# Third-party software in this package

limbex's own source code is MIT-licensed (see `LICENSE`). That licence covers limbex only: not the components
below, which keep their own licences, not separately licensed external tools such as the Spine converter, and not
any game content.

limbex ships no game data. Everything it shows or exports is read from your own Limbus Company install on your
computer. Limbus Company and its art, fonts, audio and text belong to Project Moon.

| Component | Licence | Where | Source |
|---|---|---|---|
| raylib 5.5 | zlib | `limbex(.exe)` | https://github.com/raysan5/raylib — `licenses/raylib-LICENSE.txt` |
| cJSON 1.7.18 | MIT | `limbex(.exe)` | https://github.com/DaveGamble/cJSON — `licenses/cJSON-LICENSE.txt` |
| Pretendard 1.3.9 (fallback font until your game's fonts are read) | SIL OFL 1.1 | `assets/fallback/` | https://github.com/orioncactus/pretendard — `assets/fallback/Pretendard-LICENSE.txt` |
| Microsoft Visual C++ runtime (msvcp140, vcruntime140*, Windows only) | Microsoft Visual C++ Redistributable licence (app-local redistribution of the listed DLLs) | `runtime\` | Copied from Visual Studio's redistributable folder at build time; signature checked |
| CPython 3.12 | PSF License | `runtime/` | https://www.python.org — `runtime/LICENSE.txt` (Windows) / `runtime/lib/python3.12/LICENSE.txt` (Linux) |
| python-build-standalone (Linux runtime build) | MIT / component licences | `runtime/` | https://github.com/astral-sh/python-build-standalone |
| UnityPy | MIT | `runtime/…/site-packages/UnityPy` | https://github.com/K0lb3/UnityPy — licence in its `.dist-info` |
| Pillow | MIT-CMU (HPND) | `…/site-packages/PIL` | https://github.com/python-pillow/Pillow — licence in its `.dist-info` |
| lz4 (python-lz4) | BSD-3-Clause | `…/site-packages/lz4` | https://github.com/python-lz4/python-lz4 |
| Brotli | MIT | `…/site-packages/brotli*` | https://github.com/google/brotli |
| texture2ddecoder, etcpak, astc-encoder-py, tpk_ar | MIT / Apache-2.0 / BSD (see each `.dist-info`) | `…/site-packages/` | https://github.com/K0lb3 |
| fsspec | BSD-3-Clause | `…/site-packages/fsspec` | https://github.com/fsspec/filesystem_spec |
| attrs | MIT | `…/site-packages/attrs` | https://github.com/python-attrs/attrs |
| archspec | Apache-2.0 OR MIT | `…/site-packages/archspec` | https://github.com/archspec/archspec — licence in its `.dist-info` |
| vgmstream r2168 | ISC (+ bundled codec licences) | `tools/vgmstream/` | https://github.com/vgmstream/vgmstream — licence files in `tools/vgmstream/` |

Not included: the Spine converter (SpineSkeletonDataConverter by wang606, PolyForm Noncommercial 1.0.0). limbex
downloads the author's own pinned release to your computer only after you agree to its licence in the app, or uses
one you pick. FMOD is not included.
