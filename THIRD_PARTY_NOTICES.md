# Third-party notices

The source code of DistrictHeatingSim is licensed under the MIT License (see [LICENSE](LICENSE)).
The components and data below are **not** covered by it and keep their own licenses.

Releases up to and including 2.1.0 were published under the GPL-3.0 and stay under that license.

## Qt and PySide6

DistrictHeatingSim uses [Qt](https://www.qt.io/) and [Qt for Python (PySide6, Shiboken6)](https://doc.qt.io/qtforpython-6/)
under the **GNU Lesser General Public License, version 3** (LGPL-3.0). Copyright (C) The Qt Company Ltd.
and other contributors.

- License texts: [licenses/LGPL-3.0.txt](licenses/LGPL-3.0.txt) and
  [licenses/GPL-3.0.txt](licenses/GPL-3.0.txt), which the LGPL refers to.
- The libraries are used unmodified and linked dynamically. In the Windows program they are separate
  files in `_internal/PySide6` and `_internal/shiboken6` and may be replaced by compatible, also
  modified, versions. Reverse engineering for debugging such modifications is permitted.
- Source code: <https://download.qt.io/official_releases/qt/> (Qt) and
  <https://download.qt.io/official_releases/QtForPython/> (PySide6). The version in the Windows program
  is listed in `licenses/PACKAGES.txt` next to the exe.
- Qt itself contains further third-party components, in particular Chromium in Qt WebEngine:
  <https://doc.qt.io/qt-6/licenses-used-in-qt.html> and
  <https://doc.qt.io/qt-6/qtwebengine-licensing.html>.

## Files in this repository

| Component | Location | License |
|---|---|---|
| `qwebchannel.js`, Copyright (C) 2016 The Qt Company Ltd. and Klarälvdalens Datakonsult AB (KDAB) | `src/districtheatingsim/leaflet/` | LGPL-3.0 (chosen from the options in the file header) |
| Leaflet 1.9.4 | `src/districtheatingsim/leaflet/vendor/leaflet-1.9.4/` | BSD-2-Clause, text in the folder |
| Leaflet-Geoman free 2.20.2 | `src/districtheatingsim/leaflet/vendor/leaflet-geoman-free-2.20.2/` | MIT, text in the folder |
| proj4js 2.12.1 | `src/districtheatingsim/leaflet/vendor/proj4-2.12.1/` | MIT, text in the folder |

**Data** (building models, OpenStreetMap, test reference years, river temperatures): sources and
licenses are listed in the [README](README.md#data-sources-and-licenses).

**Logos** (funding notices, university, project) are not licensed under the MIT License.

## Python packages

The dependencies in `pyproject.toml` are installed separately and keep their own licenses. Besides Qt,
they are under permissive licenses (MIT, BSD, Apache-2.0, PSF) or the MPL-2.0 (certifi, parts of tqdm).

The Windows program contains these packages. Their license texts are in the folder `licenses` next to
the exe, `licenses/PACKAGES.txt` lists names, versions and licenses. Some packages bring compiled
libraries under weak copyleft licenses, as separate, replaceable DLLs:

- GEOS (in shapely, pyogrio and rasterio): LGPL-2.1, <https://libgeos.org/>
- GNU libiconv (in pyogrio and rasterio): LGPL-2.1, <https://www.gnu.org/software/libiconv/>
- SpatiaLite and FreeXL (in pyogrio and rasterio): MPL-1.1 (or GPL-2.0 or LGPL-2.1),
  <https://www.gaia-gis.it/fossil/libspatialite/>

The text of the LGPL-2.1 is in the license folder of shapely (`LICENSE_GEOS`).
