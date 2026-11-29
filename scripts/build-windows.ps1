param(
    [string]$Python = "",
    [switch]$SkipInstall
)
$ErrorActionPreference = 'Stop'
$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if (-not $Python) {
    $localPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
    $Python = if (Test-Path -LiteralPath $localPython) { $localPython } else { 'python' }
}
$sourceDir = Join-Path $projectRoot 'source'
$distDir = Join-Path $projectRoot 'dist'
$workDir = Join-Path $projectRoot 'build'
foreach ($outputDir in @($distDir, $workDir)) {
    $absolute = [System.IO.Path]::GetFullPath($outputDir)
    if (-not $absolute.StartsWith($projectRoot + [System.IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Build output is outside the repository: $absolute"
    }
}
if (-not $SkipInstall) {
    & $Python -m pip install --disable-pip-version-check -r (Join-Path $sourceDir 'requirements-build.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Could not install build dependencies.' }
}
$version = & $Python -c "import sys; sys.path.insert(0, sys.argv[1]); from patcher.constants import VERSION; print(VERSION)" $sourceDir
if ($LASTEXITCODE -ne 0) { throw 'Could not read version.' }
$arguments = @(
    '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--windowed', '--noupx',
    '--name', 'Open_AG_Patcher_Windows',
    '--icon', (Join-Path $sourceDir 'icon.ico'),
    '--version-file', (Join-Path $sourceDir 'version.txt'),
    '--add-data', ((Join-Path $sourceDir 'icon.ico') + ';.'),
    '--paths', $sourceDir, '--distpath', $distDir, '--workpath', $workDir, '--specpath', $workDir,
    (Join-Path $sourceDir 'gui_main.py')
)
& $Python @arguments
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed.' }
$packageDir = Join-Path $distDir "Open_AG_Patcher_Windows-$version"
New-Item -ItemType Directory -Path $packageDir -Force | Out-Null
$exe = Join-Path $distDir 'Open_AG_Patcher_Windows.exe'
Copy-Item -LiteralPath $exe -Destination $packageDir -Force
Copy-Item -LiteralPath (Join-Path $projectRoot 'patch-ide.cmd') -Destination $packageDir -Force
Copy-Item -LiteralPath (Join-Path $projectRoot 'LICENSE') -Destination $packageDir -Force
Copy-Item -LiteralPath (Join-Path $projectRoot 'docs\WINDOWS-START.txt') -Destination (Join-Path $packageDir 'README.txt') -Force
$zip = Join-Path $distDir "Open_AG_Patcher_Windows-$version-x64.zip"
$packageFiles = @('Open_AG_Patcher_Windows.exe', 'patch-ide.cmd', 'LICENSE', 'README.txt') | ForEach-Object { Join-Path $packageDir $_ }
Compress-Archive -LiteralPath $packageFiles -DestinationPath $zip -Force
$checksums = @($exe, $zip) | ForEach-Object {
    $digest = (Get-FileHash -LiteralPath $_ -Algorithm SHA256).Hash.ToLowerInvariant()
    "$digest  $([System.IO.Path]::GetFileName($_))"
}
[System.IO.File]::WriteAllLines((Join-Path $distDir 'SHA256SUMS.txt'), $checksums, [System.Text.UTF8Encoding]::new($false))
Get-Item -LiteralPath $exe, $zip, (Join-Path $distDir 'SHA256SUMS.txt') | Select-Object Name,Length
