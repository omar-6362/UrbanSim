# UrbanSim v1.4 Windows distribution

Run `UrbanSim.exe` from the checkout root on 64-bit Windows. Keep the tracked `GIS_Source_Inputs`, `M4_GIS_Audit` and `data` directories next to it. They contain the original offline map inputs and saved M6 experiment results. The executable locates data relative to itself. It does not require a system Python, a virtual environment or VS Code. Map preparation writes its derived cache under `data/processed/m7.2_map`. Export destinations are selected in the desktop application.

The single-file executable is stored in Git LFS because it exceeds GitHub's ordinary 100 MiB file limit. Clone the repository with Git LFS installed, or run `git lfs pull --include=UrbanSim.exe` from an existing clone. The checkout should contain the binary before launching it. [GitHub file size limits](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)

The verified v1.4 executable is 281,436,328 bytes (268.40 MiB). Its SHA-256 is `d8372f79dfcd8f9816bd0afc1ae068a001fd49c284e706220966d4b9b4d6ad10`.

## Build and verify

Use Python 3.13 x64 and the Windows constraints in this checkout.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -c constraints-windows-py313.txt -e '.[desktop,map]'
.\.venv\Scripts\python.exe -m pip install -c constraints-windows-py313.txt PyInstaller
.\.venv\Scripts\python.exe scripts\verify_project_data.py
.\Scripts\Build-UrbanSimWindows.ps1 -IncludeLocalGis -OneFile
```

The script prints the output folder. It builds from `urbansim_app.__main__`, packages Qt and its WebEngine subprocess, MapLibre and the Pyogrio GDAL and PROJ runtime, then copies the GIS and demo files next to the executable. Omitting `-OneFile` gives an equivalent one-folder layout. Its `_internal` folder must remain with `UrbanSim.exe` and exposes the shared libraries for replacement with compatible builds.

Run the executable with `--verify-offline` and a new JSON path to exercise the native map, all four base layers, ward search and inspection, a two-month compact simulation, and all four saved experiments. The process exits with code 0 on success. To check file independence, copy the build output to a separate writable directory and run the same check there with a system-only PATH.

## Windows acceptance

The final binary passed from the repository root and from a clean copy in the Windows temporary directory. Both processes used `System32` as the working directory, a system-only PATH, fresh app and temporary directories, and no virtual environment. Both exited normally with code 0 and wrote their diagnostic JSON outside the data directory. They rendered the four base layers (8 wards, 1,906 roads, 349 land-use polygons and 26,615 building footprints), selected Ward 1 and completed the 12-person, two-month simulation with Ledger and inventory reconciliation. All four saved M6 scenarios loaded and all 20 pairs reconciled. The app interceptor recorded zero blocked content requests. This was a same-host relocation check with DNS resolution disabled for the app's browser. No packet capture or fresh Windows installation was used.

The root and relocated initial map render times were 0.923 s and 0.953 s, respectively. Enabling the buildings layer reported 2.098 s and 2.330 s. A preliminary single-file build failed to report a completed WebEngine map render within the diagnostic timeout even though GIS files, M6 results and the compact simulation loaded. The final binary passed both acceptance launches. The one-folder layout also passed the native map diagnostic and remains available if single-file extraction or WebEngine startup is unreliable on another host.

## Third-party components

UrbanSim uses Qt and Qt for Python. The pinned binaries are Qt 6.12.1, PySide6 and Shiboken6 6.12.1, and PySide6-WebEngine 6.12.1.140 with Qt WebEngine 6.140.0. Upstream provides [Qt source packages](https://download.qt.io/official_releases/qt/6.12/6.12.1/), [Qt for Python source](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.1-src/) and the [Qt WebEngine source archive, including Chromium](https://download.qt.io/official_releases/qtwebengine/6.140/6.140.0/). See the [Qt open-source licensing terms](https://www.qt.io/development/open-source-lgpl-obligations). To use a compatible modified Qt runtime, rebuild the application in one-folder mode with that runtime or replace the corresponding shared libraries in that layout.

The [LGPL 3.0](windows_licenses/LGPL-3.0.txt), [GPL 3.0](windows_licenses/GPL-3.0.txt) and [LGPL 2.1](windows_licenses/LGPL-2.1.txt) texts accompany the build. The source and build instructions in this checkout are available for recombining the application with compatible modified Qt libraries.

The bundled GIS sources retain their existing attribution and terms in [Reproducibility](REPRODUCIBILITY.md) and [M4 Geography](M4_GEOGRAPHY.md). The ward boundary and indicator redistribution terms remain unresolved. The [bundled web asset notices](../src/urbansim_app/web/vendor/NOTICE.md) cover MapLibre and the Inter font.
