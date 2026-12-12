"""Keep Pyogrio's Windows wheel libraries and offline GDAL/PROJ data."""

from PyInstaller.utils.hooks import collect_data_files, collect_delvewheel_libs_directory

datas = collect_data_files("pyogrio", includes=["gdal_data/**", "proj_data/**"])
datas, binaries = collect_delvewheel_libs_directory("pyogrio", datas=datas)
# Pyogrio's Cython extensions import this module from native code.
hiddenimports = ["pyogrio._geometry"]
