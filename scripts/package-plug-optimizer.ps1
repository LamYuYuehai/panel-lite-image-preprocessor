# Rebuild only the standalone browser tool; no user data or development artifacts.
$ErrorActionPreference='Stop'
$repositoryRoot=Split-Path -Parent $PSScriptRoot
$toolRoot=Join-Path $repositoryRoot 'tools\plug-optimizer'
$bundleFiles=@('index.html','styles.css','messages.js','i18n.js','engine.js','app.js','view3d.js','exports.js','guide.html','guide.js','README.md','Open_in_Edge.cmd','example-project.json','templates') | ForEach-Object {Join-Path $toolRoot $_}
$destination=Join-Path $toolRoot 'PanelPlugLayoutOptimizer-v1.1.0.zip'
Compress-Archive -LiteralPath $bundleFiles -DestinationPath $destination -Force
Get-FileHash -LiteralPath $destination -Algorithm SHA256 | Select-Object Hash
