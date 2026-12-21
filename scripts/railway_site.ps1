param([switch]$Publish, [switch]$Refresh)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    if ($Refresh) {
        if (-not (Test-Path -LiteralPath './geo.db')) { throw 'Refresh requires the local collection database.' }
        & .\.venv\Scripts\python.exe -m scripts.dashboard_snapshot
        if ($LASTEXITCODE) { throw 'Dashboard refresh failed.' }
    }
    & .\.venv\Scripts\python.exe -m scripts.package_assessment
    if ($LASTEXITCODE) { throw 'Assessment checks failed.' }
    $site = Get-Item -LiteralPath './dist/railway-site'
    $files = @(Get-ChildItem -LiteralPath $site.FullName -Force)
    if ($site.LinkType -or $files.Count -ne 2) { throw 'Unexpected site directory.' }
    foreach ($file in $files) {
        if ($file.PSIsContainer -or $file.LinkType -or $file.Name -notin @('index.html','Pilgrim-GEO-Assessment.pdf')) {
            throw 'Unexpected file in the upload folder.'
        }
    }
    if (-not $Publish) { Write-Host 'Checked the Railway site locally. No files uploaded.'; return }
    Push-Location $site.FullName
    try {
        & npm.cmd exec --yes --package=@railway/cli -- railway whoami
        if ($LASTEXITCODE) {
            & npm.cmd exec --yes --package=@railway/cli -- railway login
            if ($LASTEXITCODE) { throw 'Railway sign-in required.' }
        }
        & npm.cmd exec --yes --package=@railway/cli -- railway up . --path-as-root --website --no-gitignore
        if ($LASTEXITCODE) { throw 'Website deployment failed. Check Railway account and project selection.' }
    } finally { Pop-Location }
} finally { Pop-Location }
