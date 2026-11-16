# Sign and timestamp the KnowLens Windows artifacts with Authenticode.
# Requires a code-signing certificate in the current user's certificate store.
#
#   $env:KNOWLENS_CERT_THUMBPRINT = "<sha1 thumbprint>"
#   powershell -ExecutionPolicy Bypass -File scripts/sign_windows.ps1
#
# Without a certificate this script exits non-zero; unsigned builds are not
# suitable for customer distribution.

param(
  [string]$File = "dist\KnowLens-Setup-0.3.0.exe",
  [string]$Thumbprint = $env:KNOWLENS_CERT_THUMBPRINT,
  [string]$Pfx = $env:KNOWLENS_CERT_PFX,
  [string]$PfxPassword = $env:KNOWLENS_CERT_PASSWORD,
  [string]$Timestamp = "http://timestamp.digicert.com"
)

$ErrorActionPreference = "Stop"

if (-not $Thumbprint -and -not $Pfx) {
  Write-Error "Set KNOWLENS_CERT_THUMBPRINT (certificate store) or KNOWLENS_CERT_PFX (CI) before signing."
  exit 1
}
if ($Pfx -and -not (Test-Path $Pfx)) {
  Write-Error "PFX file not found: $Pfx"
  exit 1
}

$candidates = @(
  "$env:ProgramFiles(x86)\Windows Kits\10\bin",
  "$env:ProgramFiles\Windows Kits\10\bin"
) | Where-Object { Test-Path $_ }

$signtool = Get-ChildItem -Path $candidates -Recurse -Filter signtool.exe -ErrorAction SilentlyContinue |
  Where-Object { $_.FullName -match "x64" } |
  Sort-Object FullName -Descending |
  Select-Object -First 1

if (-not $signtool) {
  Write-Error "signtool.exe not found. Install the Windows SDK."
  exit 1
}

if ($Pfx) {
  & $signtool.FullName sign /f $Pfx /p $PfxPassword /fd SHA256 /tr $Timestamp /td SHA256 $File
} else {
  & $signtool.FullName sign /sha1 $Thumbprint /fd SHA256 /tr $Timestamp /td SHA256 $File
}
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $signtool.FullName verify /pa $File
exit $LASTEXITCODE