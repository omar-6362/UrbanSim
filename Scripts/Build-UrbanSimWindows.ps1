param(
    [string] $Python = '',
    [string] $BuildTools = '',
    [switch] $IncludeLocalGis,
    [switch] $OneFile
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not $Python) { $Python = Join-Path $root '.venv\Scripts\python.exe' }
$Python = (Resolve-Path -LiteralPath $Python).Path

$m6 = 'data\processed\m6\default_scale_five_seed'
$demoFiles = @(
    "$m6\m6_manifest.json", "$m6\m6_descriptive_summary.csv",
    "$m6\m6_monthly_paired_differences.csv", "$m6\m6_per_seed_paired_differences.csv",
    "$m6\demand_increase_monthly.csv", "$m6\production_constraint_monthly.csv",
    "$m6\financial_availability_monthly.csv", "$m6\wage_tax_sensitivity_monthly.csv",
    'docs\M7.5_DESKTOP_GUIDE.md', 'docs\M4_GEOGRAPHY.md',
    'docs\M7.1_SETUP.md', 'docs\M7.4_SIMULATION_DASHBOARD.md',
    'docs\REPRODUCIBILITY.md', 'data\distribution-v1.json',
    'docs\V1_4_WINDOWS_RELEASE.md', 'docs\windows_licenses\GPL-3.0.txt',
    'docs\windows_licenses\LGPL-3.0.txt', 'docs\windows_licenses\LGPL-2.1.txt'
)
if ($IncludeLocalGis) {
    $demoFiles += @(
        'GIS_Source_Inputs\South_Study_Area\osm_roads.gpkg',
        'GIS_Source_Inputs\South_Study_Area\osm_landuse.gpkg',
        'GIS_Source_Inputs\South_Study_Area\google_open_buildings.gpkg',
        'M4_GIS_Audit\study_area_2026-12-10\operational_study_area.geojson',
        'M4_GIS_Audit\spatial_integration_2026-12-10\ward_spatial_indicators.csv',
        'M4_GIS_Audit\spatial_integration_2026-12-10\road_topology.graphml',
        'M4_GIS_Audit\spatial_integration_2026-12-10\road_routing.graphml'
    )
}
foreach ($file in $demoFiles) {
    if (-not (Test-Path -LiteralPath (Join-Path $root $file) -PathType Leaf)) {
        throw "Required demonstration file missing: $file. See docs/REPRODUCIBILITY.md."
    }
}

$output = Join-Path $root ('Temp\M7.5\windows-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
New-Item -ItemType Directory -Path $output | Out-Null
$originalPythonPath = $env:PYTHONPATH
$layout = if ($OneFile) { '--onefile' } else { '--onedir' }
try {
    if ($BuildTools) { $env:PYTHONPATH = (Resolve-Path -LiteralPath $BuildTools).Path }
    & $Python -m PyInstaller --noconfirm $layout --windowed --noupx --name UrbanSim `
        --paths (Join-Path $root 'src') --distpath (Join-Path $output 'dist') `
        --workpath (Join-Path $output 'work') --specpath $output `
        --additional-hooks-dir (Join-Path $PSScriptRoot 'pyinstaller') `
        --exclude-module pytest --exclude-module matplotlib --exclude-module scipy --exclude-module rasterio `
        --add-data ((Join-Path $root 'src\urbansim_app\web') + ':urbansim_app/web') `
        (Join-Path $root 'src\urbansim_app\__main__.py')
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller exited with code $LASTEXITCODE" }
} finally {
    $env:PYTHONPATH = $originalPythonPath
}

$bundle = if ($OneFile) { Join-Path $output 'dist' } else { Join-Path $output 'dist\UrbanSim' }
foreach ($file in $demoFiles) {
    $destination = Join-Path $bundle $file
    New-Item -ItemType Directory -Path (Split-Path $destination) -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $root $file) -Destination $destination
}
Write-Output "Portable Windows folder: $bundle"
