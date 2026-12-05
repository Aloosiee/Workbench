param(
    [switch]$Dev,
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

foreach ($tool in @("python", "cargo")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Write-Error "$tool not found. Install Python 3.10+ from python.org and Rust from https://rustup.rs"
    }
}

if (-not (Test-Path ".venv")) {
    Write-Host "Creating virtual environment..."
    python -m venv .venv
}
$py = ".\.venv\Scripts\python.exe"

& $py -m pip install --upgrade pip --quiet
& $py -m pip install -e ".[dev]" --quiet

Write-Host "Building Rust core (release)..."
& .\.venv\Scripts\maturin.exe develop --release -m core\Cargo.toml
if ($LASTEXITCODE -ne 0) { Write-Error "Rust build failed. Make sure the Visual Studio C++ Build Tools are installed." }

if (-not $SkipTests) {
    Write-Host "Running tests..."
    & $py -m pytest -q
    if ($LASTEXITCODE -ne 0) { Write-Error "Tests failed" }
}

if ($Dev) {
    Write-Host "Starting Workbench..."
    & .\.venv\Scripts\pythonw.exe -m workbench
    exit 0
}

Write-Host "Packaging with PyInstaller..."
& $py -m PyInstaller workbench.spec --noconfirm --clean
if ($LASTEXITCODE -ne 0) { Write-Error "PyInstaller failed" }

$exe = Join-Path $PSScriptRoot "dist\Workbench\Workbench.exe"
Write-Host ""
Write-Host "Done: $exe"

$nsis = Get-Command makensis -ErrorAction SilentlyContinue
if (-not $nsis -and (Test-Path "${env:ProgramFiles(x86)}\NSIS\makensis.exe")) { $nsis = "${env:ProgramFiles(x86)}\NSIS\makensis.exe" }
if ($nsis) {
    $version = & $py -c "import workbench; print(workbench.__version__)"
    Write-Host "Building installer for $version..."
    & $nsis /V2 "/DVERSION=$version" installer.nsi
    Write-Host "Installer: $(Join-Path $PSScriptRoot "dist\WorkbenchSetup-$version.exe")"
} else {
    Write-Host "Install NSIS (nsis.sourceforge.io) to also build WorkbenchSetup.exe"
}
