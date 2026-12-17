[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$P12Path,

    [Parameter(Mandatory = $true)]
    [string]$MobileProvisionPath
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $P12Path -PathType Leaf)) {
    throw "Không tìm thấy file chứng chỉ .p12 tại: $P12Path"
}

if (-not (Test-Path -LiteralPath $MobileProvisionPath -PathType Leaf)) {
    throw "Không tìm thấy file .mobileprovision tại: $MobileProvisionPath"
}

$p12Bytes = [System.IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $P12Path).Path)
$provBytes = [System.IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $MobileProvisionPath).Path)

$p12Base64 = [System.Convert]::ToBase64String($p12Bytes)
$provBase64 = [System.Convert]::ToBase64String($provBytes)

Write-Host ""
Write-Host "=== Ma Base64 cho GitHub Actions Secrets ===" -ForegroundColor Cyan
Write-Host "Khong luu truc tiep file .p12 hay .mobileprovision vao thu muc du an." -ForegroundColor Yellow
Write-Host ""
Write-Host "1) Secret ten: IOS_P12_BASE64" -ForegroundColor Green
Write-Output $p12Base64
Write-Host ""
Write-Host "2) Secret ten: IOS_MOBILEPROVISION_BASE64" -ForegroundColor Green
Write-Output $provBase64
Write-Host ""
Write-Host "3) Secret ten: IOS_P12_PASSWORD -> nhap mat khau luc xuat file .p12 tren GitHub Settings." -ForegroundColor Green
Write-Host ""
Write-Host "Duong dan cai dat GitHub Secrets:"
Write-Host "https://github.com/lukhachyaros/AntiSpam/settings/secrets/actions"
