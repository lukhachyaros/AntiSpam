<#
.SYNOPSIS
    In-memory preflight verification for VNSpamShield-Unsigned.ipa before sideloading on Windows.

.DESCRIPTION
    Kiểm tra file VNSpamShield-Unsigned.ipa trực tiếp trong bộ nhớ (không giải nén rác) bằng
    System.IO.Compression.ZipFile, xác nhận Info.plist, default_rules.json, đủ 6 CallKit
    extension (VNSpamShieldExt1.appex .. VNSpamShieldExt6.appex) với VNShardIndex 0..5,
    kiểm tra vị trí cài đặt Sideloadly và nhắc các lưu ý quan trọng cho Free Apple ID.

.PARAMETER IpaPath
    Optional path to the .ipa file. When omitted, searches current directory, project root,
    and Windows Downloads folder for *VNSpamShield*.ipa.

.EXAMPLE
    .\scripts\sideload_preflight.ps1

.EXAMPLE
    .\scripts\sideload_preflight.ps1 -IpaPath "$env:USERPROFILE\Downloads\VNSpamShield-Unsigned.ipa"
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$IpaPath = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

try {
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [Console]::OutputEncoding = $utf8NoBom
    $OutputEncoding = $utf8NoBom
}
catch {
    # Ignore in hosts where Console encoding cannot be modified
}

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Write-Section {
    param([string]$Title)
    Write-Host ""
    Write-Host ("=== {0} ===" -f $Title) -ForegroundColor Cyan
}

function Write-Pass {
    param([string]$Message)
    Write-Host ("[PASS] {0}" -f $Message) -ForegroundColor Green
}

function Write-Info {
    param([string]$Message)
    Write-Host ("[INFO] {0}" -f $Message) -ForegroundColor Gray
}

function Write-WarnMsg {
    param([string]$Message)
    Write-Host ("[WARN] {0}" -f $Message) -ForegroundColor Yellow
}

function Write-Fail {
    param([string]$Message)
    Write-Host ("[FAIL] {0}" -f $Message) -ForegroundColor Red
}

function Read-ZipEntryBytes {
    param(
        [Parameter(Mandatory = $true)]
        [System.IO.Compression.ZipArchiveEntry]$Entry
    )

    $entryStream = $Entry.Open()
    $memoryStream = New-Object System.IO.MemoryStream
    try {
        $entryStream.CopyTo($memoryStream)
        return ,$memoryStream.ToArray()
    }
    finally {
        $memoryStream.Dispose()
        $entryStream.Dispose()
    }
}

function Read-ZipEntryUtf8Text {
    param(
        [Parameter(Mandatory = $true)]
        [System.IO.Compression.ZipArchiveEntry]$Entry
    )

    $stream = $Entry.Open()
    $reader = New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::UTF8, $true)
    try {
        return $reader.ReadToEnd()
    }
    finally {
        $reader.Dispose()
        $stream.Dispose()
    }
}

function Read-BigEndianInt64 {
    param(
        [byte[]]$Bytes,
        [int]$Offset,
        [int]$Length,
        [bool]$Signed = $false
    )

    if ($Offset -lt 0 -or $Length -le 0 -or ($Offset + $Length) -gt $Bytes.Length) {
        throw "Out-of-bounds integer read in binary plist."
    }

    if ($Signed -and $Length -eq 8 -and ($Bytes[$Offset] -band 0x80) -ne 0) {
        [uint64]$u = 0
        for ($i = 0; $i -lt 8; $i++) {
            $u = ($u -shl 8) -bor [uint64]$Bytes[$Offset + $i]
        }
        return [System.BitConverter]::ToInt64([System.BitConverter]::GetBytes($u), 0)
    }

    [int64]$value = 0
    for ($i = 0; $i -lt $Length; $i++) {
        $value = ($value -shl 8) -bor [int64]$Bytes[$Offset + $i]
    }
    return $value
}

function ConvertFrom-BinaryPlist {
    param(
        [Parameter(Mandatory = $true)]
        [byte[]]$Bytes
    )

    if ($Bytes.Length -lt 40) {
        throw "Binary plist is too small ($($Bytes.Length) bytes)."
    }

    $magic = [System.Text.Encoding]::ASCII.GetString($Bytes, 0, 8)
    if ($magic -ne "bplist00") {
        throw "Unsupported binary plist header '$magic'."
    }

    $trailerOffset = $Bytes.Length - 32
    $offsetIntSize = [int]$Bytes[$trailerOffset + 6]
    $objectRefSize = [int]$Bytes[$trailerOffset + 7]
    $numObjects = Read-BigEndianInt64 -Bytes $Bytes -Offset ($trailerOffset + 8) -Length 8
    $topObject = Read-BigEndianInt64 -Bytes $Bytes -Offset ($trailerOffset + 16) -Length 8
    $offsetTableOffset = Read-BigEndianInt64 -Bytes $Bytes -Offset ($trailerOffset + 24) -Length 8

    if ($offsetIntSize -notin @(1, 2, 4, 8) -or $objectRefSize -notin @(1, 2, 4, 8)) {
        throw "Invalid bplist00 trailer sizes (offsetIntSize=$offsetIntSize, objectRefSize=$objectRefSize)."
    }
    if ($numObjects -le 0 -or $topObject -lt 0 -or $topObject -ge $numObjects) {
        throw "Invalid bplist00 object count ($numObjects) or topObject ($topObject)."
    }
    if ($offsetTableOffset -lt 8 -or ($offsetTableOffset + ($numObjects * $offsetIntSize)) -gt $trailerOffset) {
        throw "Invalid bplist00 offset table bounds."
    }

    $offsets = New-Object 'int64[]' $numObjects
    for ($i = 0; $i -lt $numObjects; $i++) {
        $pos = [int]($offsetTableOffset + ($i * $offsetIntSize))
        $offsets[$i] = Read-BigEndianInt64 -Bytes $Bytes -Offset $pos -Length $offsetIntSize
    }

    $activeStack = New-Object 'System.Collections.Generic.HashSet[int]'

    function Read-BplistLengthInfo {
        param(
            [int]$MarkerOffset,
            [int]$LowNibble
        )

        if ($LowNibble -ne 0x0F) {
            return [pscustomobject]@{
                Length      = [int64]$LowNibble
                DataOffset  = $MarkerOffset + 1
            }
        }

        $intMarkerPos = $MarkerOffset + 1
        if ($intMarkerPos -ge $Bytes.Length) {
            throw "Truncated bplist00 extended length marker."
        }
        $intMarker = [int]$Bytes[$intMarkerPos]
        if ((($intMarker -band 0xF0) -shr 4) -ne 0x01) {
            throw "Expected integer marker for extended length in bplist00."
        }
        $intByteCount = 1 -shl ($intMarker -band 0x0F)
        $lenVal = Read-BigEndianInt64 -Bytes $Bytes -Offset ($intMarkerPos + 1) -Length $intByteCount
        return [pscustomobject]@{
            Length      = $lenVal
            DataOffset  = $intMarkerPos + 1 + $intByteCount
        }
    }

    function Read-BplistObject {
        param([int]$ObjectIndex)

        if ($ObjectIndex -lt 0 -or $ObjectIndex -ge $numObjects) {
            throw "bplist00 object reference $ObjectIndex out of range."
        }
        if (-not $activeStack.Add($ObjectIndex)) {
            throw "Cyclic object reference detected in bplist00 at index $ObjectIndex."
        }

        try {
            $objOffset = [int]$offsets[$ObjectIndex]
            if ($objOffset -lt 8 -or $objOffset -ge $offsetTableOffset) {
                throw "Object offset $objOffset out of valid range."
            }

            $marker = [int]$Bytes[$objOffset]
            $objType = ($marker -band 0xF0) -shr 4
            $objInfo = $marker -band 0x0F

            switch ($objType) {
                0x00 {
                    switch ($objInfo) {
                        0x00 { return $null }
                        0x08 { return $false }
                        0x09 { return $true }
                        0x0F { return $null }
                        default { return $null }
                    }
                }
                0x01 {
                    $byteCount = 1 -shl $objInfo
                    $isSigned = ($byteCount -ge 8)
                    return (Read-BigEndianInt64 -Bytes $Bytes -Offset ($objOffset + 1) -Length $byteCount -Signed:$isSigned)
                }
                0x02 {
                    $byteCount = 1 -shl $objInfo
                    $slice = New-Object 'byte[]' $byteCount
                    [Array]::Copy($Bytes, $objOffset + 1, $slice, 0, $byteCount)
                    [Array]::Reverse($slice)
                    if ($byteCount -eq 4) {
                        return [double][System.BitConverter]::ToSingle($slice, 0)
                    }
                    if ($byteCount -eq 8) {
                        return [System.BitConverter]::ToDouble($slice, 0)
                    }
                    throw "Unsupported real size $byteCount in bplist00."
                }
                0x03 {
                    $slice = New-Object 'byte[]' 8
                    [Array]::Copy($Bytes, $objOffset + 1, $slice, 0, 8)
                    [Array]::Reverse($slice)
                    $secSince2001 = [System.BitConverter]::ToDouble($slice, 0)
                    return ([datetime]::SpecifyKind([datetime]"2001-01-01T00:00:00", [System.DateTimeKind]::Utc)).AddSeconds($secSince2001)
                }
                0x04 {
                    $lenInfo = Read-BplistLengthInfo -MarkerOffset $objOffset -LowNibble $objInfo
                    $dataLen = [int]$lenInfo.Length
                    $outBytes = New-Object 'byte[]' $dataLen
                    if ($dataLen -gt 0) {
                        [Array]::Copy($Bytes, $lenInfo.DataOffset, $outBytes, 0, $dataLen)
                    }
                    return ,$outBytes
                }
                0x05 {
                    $lenInfo = Read-BplistLengthInfo -MarkerOffset $objOffset -LowNibble $objInfo
                    return [System.Text.Encoding]::ASCII.GetString($Bytes, $lenInfo.DataOffset, [int]$lenInfo.Length)
                }
                0x06 {
                    $lenInfo = Read-BplistLengthInfo -MarkerOffset $objOffset -LowNibble $objInfo
                    return [System.Text.Encoding]::BigEndianUnicode.GetString($Bytes, $lenInfo.DataOffset, ([int]$lenInfo.Length * 2))
                }
                0x08 {
                    $byteCount = $objInfo + 1
                    return (Read-BigEndianInt64 -Bytes $Bytes -Offset ($objOffset + 1) -Length $byteCount)
                }
                0x0A {
                    $lenInfo = Read-BplistLengthInfo -MarkerOffset $objOffset -LowNibble $objInfo
                    $count = [int]$lenInfo.Length
                    $arr = New-Object 'object[]' $count
                    for ($idx = 0; $idx -lt $count; $idx++) {
                        $refPos = $lenInfo.DataOffset + ($idx * $objectRefSize)
                        $refIdx = [int](Read-BigEndianInt64 -Bytes $Bytes -Offset $refPos -Length $objectRefSize)
                        $arr[$idx] = Read-BplistObject -ObjectIndex $refIdx
                    }
                    return ,$arr
                }
                0x0C {
                    $lenInfo = Read-BplistLengthInfo -MarkerOffset $objOffset -LowNibble $objInfo
                    $count = [int]$lenInfo.Length
                    $arr = New-Object 'object[]' $count
                    for ($idx = 0; $idx -lt $count; $idx++) {
                        $refPos = $lenInfo.DataOffset + ($idx * $objectRefSize)
                        $refIdx = [int](Read-BigEndianInt64 -Bytes $Bytes -Offset $refPos -Length $objectRefSize)
                        $arr[$idx] = Read-BplistObject -ObjectIndex $refIdx
                    }
                    return ,$arr
                }
                0x0D {
                    $lenInfo = Read-BplistLengthInfo -MarkerOffset $objOffset -LowNibble $objInfo
                    $count = [int]$lenInfo.Length
                    $dict = @{}
                    $keysStart = $lenInfo.DataOffset
                    $valsStart = $keysStart + ($count * $objectRefSize)
                    for ($idx = 0; $idx -lt $count; $idx++) {
                        $keyRefPos = $keysStart + ($idx * $objectRefSize)
                        $valRefPos = $valsStart + ($idx * $objectRefSize)
                        $keyRef = [int](Read-BigEndianInt64 -Bytes $Bytes -Offset $keyRefPos -Length $objectRefSize)
                        $valRef = [int](Read-BigEndianInt64 -Bytes $Bytes -Offset $valRefPos -Length $objectRefSize)
                        $keyObj = Read-BplistObject -ObjectIndex $keyRef
                        $valObj = Read-BplistObject -ObjectIndex $valRef
                        $dict[[string]$keyObj] = $valObj
                    }
                    return $dict
                }
                default {
                    throw ("Unsupported bplist00 object type 0x{0:X2}." -f $objType)
                }
            }
        }
        finally {
            $null = $activeStack.Remove($ObjectIndex)
        }
    }

    return (Read-BplistObject -ObjectIndex ([int]$topObject))
}

function ConvertFrom-XmlPlistNode {
    param([System.Xml.XmlElement]$Element)

    switch ($Element.LocalName) {
        "dict" {
            $dict = @{}
            $children = @($Element.ChildNodes | Where-Object { $_.NodeType -eq [System.Xml.XmlNodeType]::Element })
            for ($i = 0; $i -lt $children.Length; $i += 2) {
                $keyEl = $children[$i]
                if ($keyEl.LocalName -ne "key" -or ($i + 1) -ge $children.Length) {
                    continue
                }
                $valEl = $children[$i + 1]
                $dict[$keyEl.InnerText] = ConvertFrom-XmlPlistNode -Element $valEl
            }
            return $dict
        }
        "array" {
            $items = New-Object System.Collections.Generic.List[object]
            foreach ($child in $Element.ChildNodes) {
                if ($child.NodeType -eq [System.Xml.XmlNodeType]::Element) {
                    $items.Add((ConvertFrom-XmlPlistNode -Element $child))
                }
            }
            return ,$items.ToArray()
        }
        "string" { return $Element.InnerText }
        "integer" {
            [int64]$parsedInt = 0
            if ([int64]::TryParse($Element.InnerText.Trim(), [ref]$parsedInt)) {
                return $parsedInt
            }
            return $Element.InnerText
        }
        "real" {
            [double]$parsedDouble = 0
            if ([double]::TryParse($Element.InnerText.Trim(), [System.Globalization.NumberStyles]::Float, [System.Globalization.CultureInfo]::InvariantCulture, [ref]$parsedDouble)) {
                return $parsedDouble
            }
            return $Element.InnerText
        }
        "true" { return $true }
        "false" { return $false }
        "date" { return $Element.InnerText }
        "data" { return $Element.InnerText }
        default { return $Element.InnerText }
    }
}

function ConvertFrom-PlistBytes {
    param(
        [Parameter(Mandatory = $true)]
        [byte[]]$Bytes
    )

    if ($Bytes.Length -ge 8) {
        $header = [System.Text.Encoding]::ASCII.GetString($Bytes, 0, 8)
        if ($header -eq "bplist00") {
            return [pscustomobject]@{
                Format = "Binary (bplist00)"
                Data   = (ConvertFrom-BinaryPlist -Bytes $Bytes)
            }
        }
    }

    $settings = New-Object System.Xml.XmlReaderSettings
    $settings.DtdProcessing = [System.Xml.DtdProcessing]::Ignore
    $settings.XmlResolver = $null

    $ms = New-Object System.IO.MemoryStream(,$Bytes)
    $xr = [System.Xml.XmlReader]::Create($ms, $settings)
    try {
        $doc = New-Object System.Xml.XmlDocument
        $doc.XmlResolver = $null
        $doc.Load($xr)
        $rootPlist = $doc.DocumentElement
        if ($null -eq $rootPlist -or $rootPlist.LocalName -ne "plist") {
            throw "Root element is not <plist>."
        }
        $firstElement = $null
        foreach ($child in $rootPlist.ChildNodes) {
            if ($child.NodeType -eq [System.Xml.XmlNodeType]::Element) {
                $firstElement = $child
                break
            }
        }
        if ($null -eq $firstElement) {
            throw "Empty <plist> document."
        }
        return [pscustomobject]@{
            Format = "XML"
            Data   = (ConvertFrom-XmlPlistNode -Element $firstElement)
        }
    }
    finally {
        $xr.Dispose()
        $ms.Dispose()
    }
}

function Get-IpaSearchDirectories {
    $candidates = New-Object System.Collections.Generic.List[string]
    $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)

    $addDir = {
        param([string]$PathValue)
        if (-not [string]::IsNullOrWhiteSpace($PathValue) -and (Test-Path -LiteralPath $PathValue -PathType Container)) {
            $resolved = (Resolve-Path -LiteralPath $PathValue).Path
            if ($seen.Add($resolved)) {
                $candidates.Add($resolved)
            }
        }
    }

    & $addDir (Get-Location).Path
    $projectRoot = Join-Path $PSScriptRoot ".."
    & $addDir (Join-Path $projectRoot "releases")
    & $addDir $projectRoot

    if (-not [string]::IsNullOrWhiteSpace($env:USERPROFILE)) {
        & $addDir (Join-Path $env:USERPROFILE "Downloads")
    }

    try {
        $shell = New-Object -ComObject Shell.Application
        $downloadsNs = $shell.NameSpace("shell:Downloads")
        if ($null -ne $downloadsNs -and $null -ne $downloadsNs.Self) {
            & $addDir $downloadsNs.Self.Path
        }
    }
    catch {
        # Fallback silently if Shell COM object is unavailable
    }

    return ,$candidates.ToArray()
}

function Resolve-TargetIpaPath {
    param([string]$ExplicitPath)

    if (-not [string]::IsNullOrWhiteSpace($ExplicitPath)) {
        if (-not (Test-Path -LiteralPath $ExplicitPath -PathType Leaf)) {
            throw ("IPA file not found / Khong tim thay file IPA: {0}" -f $ExplicitPath)
        }
        return (Resolve-Path -LiteralPath $ExplicitPath).Path
    }

    $dirs = Get-IpaSearchDirectories
    Write-Info ("Searching for *VNSpamShield*.ipa in: {0}" -f ($dirs -join "; "))

    $matches = New-Object System.Collections.Generic.List[System.IO.FileInfo]
    $seenFiles = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)

    foreach ($dir in $dirs) {
        $found = Get-ChildItem -LiteralPath $dir -Filter "*VNSpamShield*.ipa" -File -Depth 1 -ErrorAction SilentlyContinue
        foreach ($f in $found) {
            if ($seenFiles.Add($f.FullName)) {
                $matches.Add($f)
            }
        }
    }

    if ($matches.Count -eq 0) {
        $zipHints = @()
        foreach ($dir in $dirs) {
            $zips = Get-ChildItem -LiteralPath $dir -Filter "*VNSpamShield*.zip" -File -Depth 0 -ErrorAction SilentlyContinue
            foreach ($z in $zips) {
                $zipHints += $z.FullName
            }
        }
        if ($zipHints.Length -gt 0) {
            Write-WarnMsg "Found downloaded artifact ZIP(s) that have not been extracted yet:"
            foreach ($zh in $zipHints) {
                Write-Host ("  - {0}" -f $zh) -ForegroundColor Yellow
            }
            Write-Host "Extract the .zip archive first to get VNSpamShield-Unsigned.ipa, then re-run." -ForegroundColor Yellow
        }
        throw "No *VNSpamShield*.ipa file found in current directory, project root, or Downloads. Pass -IpaPath <file.ipa>."
    }

    $sorted = @($matches | Sort-Object -Property LastWriteTime -Descending)
    if ($sorted.Length -gt 1) {
        Write-Info ("Found {0} matching .ipa files; selecting newest:" -f $sorted.Length)
        foreach ($item in $sorted) {
            Write-Host ("  - {0} ({1:yyyy-MM-dd HH:mm:ss})" -f $item.FullName, $item.LastWriteTime) -ForegroundColor Gray
        }
    }

    return $sorted[0].FullName
}

function Get-JsonProp {
    param(
        $Object,
        [string]$Name,
        $Default = $null
    )

    if ($null -eq $Object) {
        return ,$Default
    }
    $prop = $Object.PSObject.Properties[$Name]
    if ($null -ne $prop) {
        return ,$prop.Value
    }
    return ,$Default
}

function Get-RulesSummary {
    param([string]$JsonText)

    $parsed = $JsonText | ConvertFrom-Json
    $rawRules = Get-JsonProp -Object $parsed -Name "rules" -Default @()
    $rules = @(if ($null -ne $rawRules) { $rawRules })

    $rawWhitelist = Get-JsonProp -Object $parsed -Name "whitelist" -Default @()
    $whitelist = @(if ($null -ne $rawWhitelist) { $rawWhitelist })

    $enabledRules = @($rules | Where-Object { (Get-JsonProp -Object $_ -Name "isEnabled" -Default $false) -eq $true })
    $disabledCount = $rules.Length - $enabledRules.Length
    $enabledPrefixes = @(
        $enabledRules |
            ForEach-Object { [string](Get-JsonProp -Object $_ -Name "rawInput" -Default "") } |
            Where-Object { -not [string]::IsNullOrWhiteSpace($_) }
    )

    return [pscustomobject]@{
        SchemaVersion   = Get-JsonProp -Object $parsed -Name "schemaVersion" -Default "?"
        Revision        = Get-JsonProp -Object $parsed -Name "revision" -Default "?"
        UpdatedAt       = Get-JsonProp -Object $parsed -Name "updatedAt" -Default "?"
        MaxPerShard     = Get-JsonProp -Object $parsed -Name "maxEntriesPerShard" -Default "?"
        TotalRules      = $rules.Length
        EnabledCount    = $enabledRules.Length
        DisabledCount   = $disabledCount
        WhitelistCount  = $whitelist.Length
        EnabledRules    = $enabledRules
        EnabledPrefixes = $enabledPrefixes
    }
}

function Test-SideloadlyInstallation {
    Write-Section "4. Kiem tra Sideloadly tren Windows / Windows Sideloadly Check"

    $probeSpecs = @(
        @{ Label = '%LOCALAPPDATA%\Sideloadly'; Base = $env:LOCALAPPDATA },
        @{ Label = '%ProgramFiles%\Sideloadly'; Base = ${env:ProgramFiles} },
        @{ Label = '%ProgramFiles(x86)%\Sideloadly'; Base = ${env:ProgramFiles(x86)} }
    )

    $foundInstalls = @()
    foreach ($spec in $probeSpecs) {
        if ([string]::IsNullOrWhiteSpace($spec.Base)) {
            continue
        }
        $candidateDir = Join-Path $spec.Base "Sideloadly"
        $exePath = Join-Path $candidateDir "Sideloadly.exe"
        if (Test-Path -LiteralPath $exePath -PathType Leaf) {
            Write-Pass ("Found Sideloadly executable: {0}" -f $exePath)
            $foundInstalls += $exePath
        }
        elseif (Test-Path -LiteralPath $candidateDir -PathType Container) {
            Write-WarnMsg ("Found Sideloadly folder at {0}, but Sideloadly.exe was not found inside." -f $candidateDir)
        }
        else {
            Write-Info ("Not installed at {0} ({1})" -f $candidateDir, $spec.Label)
        }
    }

    if ($foundInstalls.Length -eq 0) {
        Write-WarnMsg "Sideloadly was not detected in standard Windows install paths."
        Write-Host "  Download Sideloadly for Windows from https://sideloadly.io (plus Apple iTunes & iCloud)." -ForegroundColor Yellow
    }

    Write-Section "5. CANH BAO QUAN TRONG KHI SIDELOAD / CRITICAL SIDELOAD WARNINGS"
    Write-Host "+----------------------------------------------------------------------------------+" -ForegroundColor Yellow
    Write-Host "| [!] TUYET DOI KHONG bat 'Remove App Extensions' / 'Remove PlugIns' trong         |" -ForegroundColor Yellow
    Write-Host "|     Sideloadly -> Advanced options!                                              |" -ForegroundColor Yellow
    Write-Host "|     NEVER enable 'Remove App Extensions (PlugIns)' in Sideloadly Advanced        |" -ForegroundColor Red
    Write-Host "|     Options! Neu bat, ca 6 kenh chan VNSpamShieldExt1..6.appex se bi xoa sach    |" -ForegroundColor Yellow
    Write-Host "|     va iPhone se khong hien bat ky kenh chan cuoc goi nao.                       |" -ForegroundColor Yellow
    Write-Host "+----------------------------------------------------------------------------------+" -ForegroundColor Yellow
    Write-Host "| [!] GIOI HAN FREE APPLE ID (7 / 10 App IDs trong 7 ngay):                        |" -ForegroundColor Cyan
    Write-Host "|     - VNSpamShield su dung 7 App IDs (1 App chinh + 6 CallKit Extensions).       |" -ForegroundColor White
    Write-Host "|     - Free Apple ID chi co toi da 10 App IDs moi / 7 ngay & toi da 3 app         |" -ForegroundColor White
    Write-Host "|       sideload hoat dong cung luc (chung chi het han sau 7 ngay).               |" -ForegroundColor White
    Write-Host "|     - Khong cai them app nhieu extension khac trong cung tuan, va hay dung       |" -ForegroundColor White
    Write-Host "|       CUNG MOT Apple ID khi cap nhat IPA moi de tai su dung 7 App IDs cu.        |" -ForegroundColor White
    Write-Host "+----------------------------------------------------------------------------------+" -ForegroundColor Cyan
}

# --- Main Execution ---
Write-Section "VNSpamShield - Sideload IPA Preflight Inspector"

$failures = New-Object System.Collections.Generic.List[string]
$warnings = New-Object System.Collections.Generic.List[string]

try {
    $resolvedIpaPath = Resolve-TargetIpaPath -ExplicitPath $IpaPath
}
catch {
    Write-Fail $_.Exception.Message
    Test-SideloadlyInstallation
    exit 1
}

$ipaFileInfo = Get-Item -LiteralPath $resolvedIpaPath
Write-Info ("Inspecting IPA (in-memory): {0}" -f $ipaFileInfo.FullName)
Write-Info ("Size: {0:N2} MB | Modified: {1:yyyy-MM-dd HH:mm:ss}" -f ($ipaFileInfo.Length / 1MB), $ipaFileInfo.LastWriteTime)

$zip = $null
try {
    $zip = [System.IO.Compression.ZipFile]::OpenRead($resolvedIpaPath)
    $entryMap = @{}
    $entryMapCI = @{}

    foreach ($entry in $zip.Entries) {
        $norm = $entry.FullName -replace '\\', '/'
        if ($norm.EndsWith('/')) {
            continue
        }
        $entryMap[$norm] = $entry
        $entryMapCI[$norm.ToLowerInvariant()] = $norm
    }

    Write-Info ("ZIP entries (files): {0}" -f $entryMap.Count)

    # 1. Verify Payload/VNSpamShield.app/Info.plist
    Write-Section "1. Kiem tra Main App Bundle / Main App Verification"
    $appPrefix = "Payload/VNSpamShield.app"
    $mainPlistPath = "$appPrefix/Info.plist"
    $mainPlistData = $null
    [int]$expectedTotalShards = 6

    if (-not $entryMap.ContainsKey($mainPlistPath)) {
        $msg = "Missing required file: $mainPlistPath"
        if ($entryMapCI.ContainsKey($mainPlistPath.ToLowerInvariant())) {
            $msg += " (found case mismatch: $($entryMapCI[$mainPlistPath.ToLowerInvariant()]))"
        }
        Write-Fail $msg
        $failures.Add($msg)
    }
    else {
        $mainPlistEntry = $entryMap[$mainPlistPath]
        if ($mainPlistEntry.Length -le 0) {
            $msg = "$mainPlistPath is empty (0 bytes)."
            Write-Fail $msg
            $failures.Add($msg)
        }
        else {
            try {
                $plistBytes = Read-ZipEntryBytes -Entry $mainPlistEntry
                $parsedPlist = ConvertFrom-PlistBytes -Bytes $plistBytes
                $mainPlistData = $parsedPlist.Data
                $bundleId = if ($mainPlistData -is [hashtable]) { $mainPlistData["CFBundleIdentifier"] } else { $null }
                $shortVer = if ($mainPlistData -is [hashtable]) { $mainPlistData["CFBundleShortVersionString"] } else { $null }
                $buildVer = if ($mainPlistData -is [hashtable]) { $mainPlistData["CFBundleVersion"] } else { $null }
                $totalShards = if ($mainPlistData -is [hashtable]) { $mainPlistData["VNTotalShards"] } else { $null }

                Write-Pass ("Found {0} [{1}] - BundleID={2}, Version={3} ({4}), VNTotalShards={5}" -f $mainPlistPath, $parsedPlist.Format, $bundleId, $shortVer, $buildVer, $totalShards)

                if ($null -ne $totalShards) {
                    [int]$parsedMainShards = 0
                    if (-not [int]::TryParse([string]$totalShards, [ref]$parsedMainShards) -or $parsedMainShards -lt 1 -or $parsedMainShards -gt 50) {
                        $msg = "Main Info.plist VNTotalShards expected integer between 1 and 50, got '$totalShards'."
                        Write-Fail $msg
                        $failures.Add($msg)
                    }
                    else {
                        $expectedTotalShards = $parsedMainShards
                        if ($expectedTotalShards -in @(6, 9)) {
                            Write-Pass ("Free Apple ID shard count verified (VNTotalShards={0})." -f $expectedTotalShards)
                        }
                        else {
                            Write-Info ("Custom/Paid-Dev shard count detected (VNTotalShards={0})." -f $expectedTotalShards)
                        }
                    }
                }

                if ($mainPlistData -is [hashtable] -and $mainPlistData.ContainsKey("CFBundleExecutable")) {
                    $mainExec = [string]$mainPlistData["CFBundleExecutable"]
                    if (-not [string]::IsNullOrWhiteSpace($mainExec) -and $mainExec -notmatch '\$\(') {
                        $mainExecPath = "$appPrefix/$mainExec"
                        if ($entryMap.ContainsKey($mainExecPath)) {
                            Write-Pass ("Found main app executable: {0} ({1:N0} bytes)" -f $mainExecPath, $entryMap[$mainExecPath].Length)
                        }
                        else {
                            $w = "Main app executable '$mainExecPath' referenced by CFBundleExecutable was not found."
                            Write-WarnMsg $w
                            $warnings.Add($w)
                        }
                    }
                }
            }
            catch {
                $msg = "Failed to parse ${mainPlistPath}: $($_.Exception.Message)"
                Write-Fail $msg
                $failures.Add($msg)
            }
        }
    }

    # 2. Verify Payload/VNSpamShield.app/default_rules.json and summarize enabled prefixes
    Write-Section "2. Kiem tra cau hinh dau so / default_rules.json Verification"
    $mainRulesPath = "$appPrefix/default_rules.json"
    $mainRulesSummary = $null

    if (-not $entryMap.ContainsKey($mainRulesPath)) {
        $msg = "Missing required file: $mainRulesPath"
        Write-Fail $msg
        $failures.Add($msg)
    }
    else {
        $mainRulesEntry = $entryMap[$mainRulesPath]
        if ($mainRulesEntry.Length -le 0) {
            $msg = "$mainRulesPath is empty (0 bytes)."
            Write-Fail $msg
            $failures.Add($msg)
        }
        else {
            try {
                $rulesJsonText = Read-ZipEntryUtf8Text -Entry $mainRulesEntry
                $mainRulesSummary = Get-RulesSummary -JsonText $rulesJsonText

                Write-Pass ("Found {0} (schema={1}, revision={2}, updatedAt={3})" -f $mainRulesPath, $mainRulesSummary.SchemaVersion, $mainRulesSummary.Revision, $mainRulesSummary.UpdatedAt)
                Write-Info ("Rules: {0} total | {1} enabled | {2} disabled | Whitelist: {3} | MaxPerShard: {4}" -f `
                        $mainRulesSummary.TotalRules, $mainRulesSummary.EnabledCount, $mainRulesSummary.DisabledCount, `
                        $mainRulesSummary.WhitelistCount, $mainRulesSummary.MaxPerShard)

                if ($mainRulesSummary.EnabledCount -eq 0) {
                    $w = "default_rules.json has 0 enabled rules."
                    Write-WarnMsg $w
                    $warnings.Add($w)
                }
                else {
                    $previewLimit = 25
                    $allPrefixes = @($mainRulesSummary.EnabledPrefixes)
                    $displayPrefixes = @($allPrefixes | Select-Object -First $previewLimit)
                    $suffix = if ($allPrefixes.Length -gt $previewLimit) { " ... (+$($allPrefixes.Length - $previewLimit) more)" } else { "" }
                    Write-Host ("  Enabled prefixes ({0}): {1}{2}" -f $mainRulesSummary.EnabledCount, ($displayPrefixes -join ", "), $suffix) -ForegroundColor White

                    $detailLimit = 10
                    $allEnabledRules = @($mainRulesSummary.EnabledRules)
                    $detailRules = @($allEnabledRules | Select-Object -First $detailLimit)
                    foreach ($r in $detailRules) {
                        $rInput = [string](Get-JsonProp -Object $r -Name "rawInput" -Default "")
                        $rNote = [string](Get-JsonProp -Object $r -Name "note" -Default "")
                        $noteText = if (-not [string]::IsNullOrWhiteSpace($rNote)) { " - $rNote" } else { "" }
                        Write-Host ("    * {0}{1}" -f $rInput, $noteText) -ForegroundColor Gray
                    }
                    if ($allEnabledRules.Length -gt $detailLimit) {
                        Write-Host ("    ... (+{0} more enabled rules)" -f ($allEnabledRules.Length - $detailLimit)) -ForegroundColor Gray
                    }
                }
            }
            catch {
                $msg = "Invalid JSON in ${mainRulesPath}: $($_.Exception.Message)"
                Write-Fail $msg
                $failures.Add($msg)
            }
        }
    }

    # 3. Verify expected CallKit extension bundles VNSpamShieldExt1.appex .. VNSpamShieldExt<N>.appex
    Write-Section ("3. Kiem tra {0} CallKit Extensions / PlugIns Verification" -f $expectedTotalShards)
    $discoveredBundles = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::Ordinal)
    foreach ($pathKey in $entryMap.Keys) {
        if ($pathKey -match '^Payload/VNSpamShield\.app/PlugIns/([^/]+\.appex)/') {
            $null = $discoveredBundles.Add($Matches[1])
        }
    }

    $expectedBundleNames = @(1..$expectedTotalShards | ForEach-Object { "VNSpamShieldExt{0}.appex" -f $_ })
    $unexpectedBundles = @($discoveredBundles | Where-Object { $expectedBundleNames -notcontains $_ } | Sort-Object)

    if ($discoveredBundles.Count -ne $expectedTotalShards) {
        $msg = "Expected exactly $expectedTotalShards .appex bundles under $appPrefix/PlugIns/, found $($discoveredBundles.Count) ($((@($discoveredBundles | Sort-Object)) -join ', '))."
        Write-Fail $msg
        $failures.Add($msg)
    }
    else {
        Write-Pass "Discovered exact count of $expectedTotalShards extension bundles under Payload/VNSpamShield.app/PlugIns/."
    }

    if ($unexpectedBundles.Length -gt 0) {
        $msg = "Unexpected .appex bundle(s) found: $($unexpectedBundles -join ', ')"
        Write-Fail $msg
        $failures.Add($msg)
    }

    for ($i = 1; $i -le $expectedTotalShards; $i++) {
        $expectedShard = $i - 1
        $extName = "VNSpamShieldExt$i"
        $extBundleName = "$extName.appex"
        $extPrefix = "$appPrefix/PlugIns/$extBundleName"

        if (-not $discoveredBundles.Contains($extBundleName)) {
            $msg = "Missing extension bundle: $extPrefix"
            Write-Fail $msg
            $failures.Add($msg)
            continue
        }

        $extIssues = New-Object System.Collections.Generic.List[string]
        $extPlistPath = "$extPrefix/Info.plist"
        $extRulesPath = "$extPrefix/default_rules.json"
        $expectedExecName = $extName
        $shardInfoStr = "VNShardIndex=unverified"
        $plistFormatStr = "unknown"

        # 3a. Info.plist + VNShardIndex
        if (-not $entryMap.ContainsKey($extPlistPath)) {
            $extIssues.Add("Missing Info.plist ($extPlistPath)")
        }
        elseif ($entryMap[$extPlistPath].Length -le 0) {
            $extIssues.Add("Info.plist is empty (0 bytes)")
        }
        else {
            try {
                $extPlistBytes = Read-ZipEntryBytes -Entry $entryMap[$extPlistPath]
                $extPlistParsed = ConvertFrom-PlistBytes -Bytes $extPlistBytes
                $plistFormatStr = $extPlistParsed.Format
                $extDict = $extPlistParsed.Data

                if ($extDict -isnot [hashtable]) {
                    $extIssues.Add("Info.plist root is not a dictionary")
                }
                else {
                    if ($extDict.ContainsKey("CFBundleExecutable")) {
                        $cfExec = [string]$extDict["CFBundleExecutable"]
                        if (-not [string]::IsNullOrWhiteSpace($cfExec) -and $cfExec -notmatch '\$\(') {
                            $expectedExecName = $cfExec
                        }
                    }

                    if (-not $extDict.ContainsKey("VNShardIndex")) {
                        $extIssues.Add("Info.plist missing VNShardIndex (expected $expectedShard)")
                    }
                    else {
                        [int]$actualShard = -1
                        if (-not [int]::TryParse([string]$extDict["VNShardIndex"], [ref]$actualShard)) {
                            $extIssues.Add("VNShardIndex is not a valid integer ('$($extDict["VNShardIndex"])')")
                        }
                        elseif ($actualShard -ne $expectedShard) {
                            $extIssues.Add("VNShardIndex mismatch: expected $expectedShard, got $actualShard")
                        }
                        else {
                            $shardInfoStr = "VNShardIndex=$actualShard"
                        }
                    }

                    if ($extDict.ContainsKey("VNTotalShards")) {
                        [int]$extTotalShards = 0
                        if (-not [int]::TryParse([string]$extDict["VNTotalShards"], [ref]$extTotalShards) -or $extTotalShards -ne $expectedTotalShards) {
                            $extIssues.Add("VNTotalShards mismatch: expected $expectedTotalShards, got '$($extDict["VNTotalShards"])'")
                        }
                    }

                    if ($extDict.ContainsKey("NSExtension") -and $extDict["NSExtension"] -is [hashtable]) {
                        $extPoint = [string]$extDict["NSExtension"]["NSExtensionPointIdentifier"]
                        if (-not [string]::IsNullOrWhiteSpace($extPoint) -and $extPoint -ne "com.apple.callkit.call-directory") {
                            $extIssues.Add("Unexpected NSExtensionPointIdentifier: $extPoint")
                        }
                    }
                }
            }
            catch {
                $w = "$extBundleName Info.plist could not be decoded ($($_.Exception.Message))"
                Write-WarnMsg $w
                $warnings.Add($w)
                $shardInfoStr = "VNShardIndex=unreadable"
            }
        }

        # 3b. Executable binary inside extension bundle
        $extExecPath = "$extPrefix/$expectedExecName"
        $execSizeLabel = "missing"
        if (-not $entryMap.ContainsKey($extExecPath)) {
            $extIssues.Add("Missing executable binary ($extExecPath)")
        }
        else {
            $execLen = $entryMap[$extExecPath].Length
            $execSizeLabel = ("{0:N0} B" -f $execLen)
            if ($execLen -eq 0) {
                $w = "$extBundleName executable ($expectedExecName) is 0 bytes."
                Write-WarnMsg $w
                $warnings.Add($w)
            }
        }

        # 3c. default_rules.json inside extension bundle
        $extRulesInfo = "missing"
        if (-not $entryMap.ContainsKey($extRulesPath)) {
            $extIssues.Add("Missing default_rules.json ($extRulesPath)")
        }
        elseif ($entryMap[$extRulesPath].Length -le 0) {
            $extIssues.Add("default_rules.json is empty (0 bytes)")
        }
        else {
            try {
                $extRulesText = Read-ZipEntryUtf8Text -Entry $entryMap[$extRulesPath]
                $extRulesSummary = Get-RulesSummary -JsonText $extRulesText
                $extRulesInfo = ("rev={0}, enabled={1}" -f $extRulesSummary.Revision, $extRulesSummary.EnabledCount)

                if ($null -ne $mainRulesSummary -and (
                        $extRulesSummary.Revision -ne $mainRulesSummary.Revision -or
                        $extRulesSummary.EnabledCount -ne $mainRulesSummary.EnabledCount)) {
                    $w = "$extBundleName default_rules.json ($extRulesInfo) differs from main app (rev=$($mainRulesSummary.Revision), enabled=$($mainRulesSummary.EnabledCount))."
                    Write-WarnMsg $w
                    $warnings.Add($w)
                }
            }
            catch {
                $extIssues.Add("Invalid JSON in default_rules.json ($($_.Exception.Message))")
            }
        }

        if ($extIssues.Count -eq 0) {
            Write-Pass ("{0,-24} | {1} [{2}] | Exec={3} ({4}) | Rules: {5}" -f `
                    $extBundleName, $shardInfoStr, $plistFormatStr, $expectedExecName, $execSizeLabel, $extRulesInfo)
        }
        else {
            foreach ($issue in $extIssues) {
                $msg = "${extBundleName}: $issue"
                Write-Fail $msg
                $failures.Add($msg)
            }
        }
    }
}
catch [System.IO.InvalidDataException] {
    $msg = "File is not a valid ZIP/IPA archive: $($_.Exception.Message)"
    Write-Fail $msg
    $failures.Add($msg)
}
finally {
    if ($null -ne $zip) {
        $zip.Dispose()
    }
}

Test-SideloadlyInstallation

Write-Section "Ket qua kiem tra / Preflight Summary"
if ($failures.Count -eq 0) {
    Write-Pass ("ALL CHECKS PASSED ({0} warning(s)). IPA is ready to sideload with Sideloadly!" -f $warnings.Count)
    Write-Pass "TAT CA KIEM TRA DAT! File IPA san sang de cai qua Sideloadly (nho KHONG xoa App Extensions)."
    exit 0
}
else {
    Write-Fail ("PREFLIGHT FAILED with {0} error(s) and {1} warning(s):" -f $failures.Count, $warnings.Count)
    foreach ($f in $failures) {
        Write-Host ("  - {0}" -f $f) -ForegroundColor Red
    }
    Write-Host "Do NOT sideload this IPA until the errors above are resolved." -ForegroundColor Red
    exit 1
}
