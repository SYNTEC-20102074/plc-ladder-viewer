param(
    [Parameter(Mandatory=$true)][string]$MlcDoc,
    [Parameter(Mandatory=$true)][string]$LadFile,
    [Parameter(Mandatory=$true)][string]$OutJson,
    [string]$ApplyJson = '',
    [int]$ProbeLine = 0
)
$ErrorActionPreference = 'Stop'
$dir = (Resolve-Path -LiteralPath $MlcDoc).Path
Set-Location -LiteralPath $dir
[System.AppDomain]::CurrentDomain.add_AssemblyResolve({
    param($sender, $eventArgs)
    $name = $eventArgs.Name.Split(',')[0]
    foreach ($candidate in @((Join-Path $dir ($name + '.dll')), (Join-Path $dir ($name + '.exe')))) {
        if (Test-Path -LiteralPath $candidate) { return [System.Reflection.Assembly]::LoadFrom($candidate) }
    }
    return $null
})
$asm = [System.Reflection.Assembly]::LoadFrom((Join-Path $dir 'MLCEdit.exe'))
$mainType = $asm.GetType('MLCEdit.mainForm')
$form = [System.Activator]::CreateInstance($mainType, @((Resolve-Path -LiteralPath $LadFile).Path))
Start-Sleep -Milliseconds 300

$ladderType = $asm.GetType('MLCEdit.Tools.Ladder')
$data = $ladderType.GetProperty('Data', [System.Reflection.BindingFlags]'Public,Static').GetValue($null)
$plcType = $asm.GetType('MLCEdit.Tools.plc')
$commentType = $asm.GetType('MLCEdit.Tools.CellComment')
$convertOp = $plcType.GetMethod('ConvertPlcOp', [System.Reflection.BindingFlags]'Public,Static')
$getOperand = $plcType.GetMethod('GetOperand', [System.Reflection.BindingFlags]'Public,Static')
$getPrint = $plcType.GetMethod('GetPrintString', [System.Reflection.BindingFlags]'Public,Static')
$getFunction = $plcType.GetMethod('GetFunction', [System.Reflection.BindingFlags]'Public,Static')
$getShort = $commentType.GetMethod('GetCellShortComment', [System.Reflection.BindingFlags]'Public,Static')

function Invoke-Plc($method, [object[]]$arguments) {
    return $method.Invoke($null, $arguments)
}

function Convert-HexToBytes([string]$hex) {
    if ($null -eq $hex) { return ,([byte[]]@()) }
    $hex = $hex -replace '[^0-9A-Fa-f]', ''
    $bytes = New-Object byte[] ([int]($hex.Length / 2))
    for ($i = 0; $i -lt $bytes.Length; $i++) { $bytes[$i] = [Convert]::ToByte($hex.Substring($i * 2, 2), 16) }
    return ,$bytes
}

$typeOptionMap = @{}
for ($code = 0; $code -lt 256; $code++) {
    $p = Invoke-Plc $convertOp @([byte]$code)
    $g = $p.group.ToString()
    if ($g -eq 'Contact' -or $g -eq 'Coil') {
        $nf = [int]$p.nFunc
        $key = "$g|$nf"
        if (-not $typeOptionMap.ContainsKey($key)) {
            if ($g -eq 'Contact') {
                $imgs = if (($nf % 2) -eq 0) { @(1021) } else { @(1022) }
                $label = if (($nf % 2) -eq 0) { '常开触点' } else { '常闭触点' }
            } else {
                $imgs = @(1027 + $nf)
                $coilLabels = @('普通线圈','置位线圈','复位线圈','上升沿线圈','下降沿线圈','线圈类型5')
                $label = if ($nf -ge 0 -and $nf -lt $coilLabels.Count) { $coilLabels[$nf] } else { "线圈类型$nf" }
            }
            $typeOptionMap[$key] = [ordered]@{ kind=$g; nFunc=$nf; opcode=$code; images=$imgs; label=$label; op1Mode=$p.op1addrmode.ToString(); op2Mode=$p.op2addrmode.ToString() }
        }
    }
}

# Optional edits are applied by the Python edit command before the model is read back.
if ($ApplyJson -ne '') {
    $apply = Get-Content -LiteralPath $ApplyJson -Raw -Encoding UTF8 | ConvertFrom-Json
    $patches = @($apply.patches)
    foreach ($patch in $patches) {
        $ri = [int]$patch.row
        if ($ri -lt 0 -or $ri -ge $data.Count) { continue }
        $row = $data[$ri]
        if ($patch.PSObject.Properties.Name -contains 'rowHex') {
            $bytes = Convert-HexToBytes ([string]$patch.rowHex)
            if ($bytes.Length -eq 40 -and $null -ne $row.PlcBuf) {
                [Array]::Copy($bytes, 0, $row.PlcBuf, 0, 40)
            }
        }
        if ($patch.PSObject.Properties.Name -contains 'bytesHex' -and $patch.PSObject.Properties.Name -contains 'cell') {
            $bytes = Convert-HexToBytes ([string]$patch.bytesHex)
            $off = [int]$patch.cell * 4
            if ($null -ne $row.PlcBuf -and $off -ge 0 -and ($off + $bytes.Length) -le 40) {
                [Array]::Copy($bytes, 0, $row.PlcBuf, $off, $bytes.Length)
            }
        }
        if ($patch.PSObject.Properties.Name -contains 'comment') {
            $row.Comment = [string]$patch.comment
            $data[$ri] = $row
        }
    }
    $savePath = (Resolve-Path -LiteralPath $LadFile).Path
    $saveMethod = $mainType.GetMethod('SaveFile', [System.Reflection.BindingFlags]'Instance,NonPublic', $null, [Type[]]@([string]), $null)
    if ($null -eq $saveMethod) { throw 'MLCEdit SaveFile(string) method not found' }
    $saveMethod.Invoke($form, @($savePath)) | Out-Null
}

$rows = New-Object System.Collections.ArrayList
for ($rowIndex = 0; $rowIndex -lt $data.Count; $rowIndex++) {
    $row = $data[$rowIndex]
    $cells = New-Object System.Collections.ArrayList
    if (-not $row.isComment) {
        $i = 0
        while ($i -lt 10) {
            $offset = $i * 4
            $cell4 = [byte[]]@($row.PlcBuf[$offset], $row.PlcBuf[$offset+1], $row.PlcBuf[$offset+2], $row.PlcBuf[$offset+3])
            $op = $cell4[1]
            $plcop = Invoke-Plc $convertOp @([byte]$op)
            $isBi = [bool]$plcop.isBiCell
            if ($isBi) {
                $cellBuf = [byte[]]@($row.PlcBuf[$offset], $row.PlcBuf[$offset+1], $row.PlcBuf[$offset+2], $row.PlcBuf[$offset+3],
                                      $row.PlcBuf[$offset+4], $row.PlcBuf[$offset+5], $row.PlcBuf[$offset+6], $row.PlcBuf[$offset+7])
            } else {
                $cellBuf = $cell4
            }
            $group = $plcop.group
            $groupName = $group.ToString()
            $nFunc = [int]$plcop.nFunc
            $title = ''
            $operand = ''
            $operand2 = ''
            $short1 = ''
            $short2 = ''
            $images = @()
            switch ($groupName) {
                'Contact' {
                    $operand = [string](Invoke-Plc $getOperand @($group, $plcop.op1addrmode, 2, $cellBuf))
                    $operand = [string](Invoke-Plc $getPrint @($operand))
                    $short1 = [string](Invoke-Plc $getShort @($operand))
                    $images = if (($nFunc % 2) -eq 0) { @(1021) } else { @(1022) }
                }
                'Coil' {
                    $operand = [string](Invoke-Plc $getOperand @($group, $plcop.op1addrmode, 2, $cellBuf))
                    $operand = [string](Invoke-Plc $getPrint @($operand))
                    $short1 = [string](Invoke-Plc $getShort @($operand))
                    $images = @(1027 + $nFunc)
                }
                'Timer' {
                    $title = [string](Invoke-Plc $getFunction @($group, $nFunc))
                    $o1 = [string](Invoke-Plc $getOperand @($group, $plcop.op1addrmode, 2, $cellBuf))
                    $o2 = [string](Invoke-Plc $getOperand @($group, $plcop.op2addrmode, 4, $cellBuf))
                    $operand = [string](Invoke-Plc $getPrint @($o1))
                    $operand2 = [string](Invoke-Plc $getPrint @($o2))
                    $short1 = [string](Invoke-Plc $getShort @($operand))
                    $short2 = [string](Invoke-Plc $getShort @($operand2))
                    $images = @(1023, 1024)
                }
                'Counter' {
                    $title = [string](Invoke-Plc $getFunction @($group, $nFunc))
                    $o1 = [string](Invoke-Plc $getOperand @($group, $plcop.op1addrmode, 2, $cellBuf))
                    $o2 = [string](Invoke-Plc $getOperand @($group, $plcop.op2addrmode, 4, $cellBuf))
                    $operand = [string](Invoke-Plc $getPrint @($o1))
                    $operand2 = [string](Invoke-Plc $getPrint @($o2))
                    $short1 = [string](Invoke-Plc $getShort @($operand))
                    $short2 = [string](Invoke-Plc $getShort @($operand2))
                    $images = @(1023, 1024)
                }
                'Flow' {
                    $title = [string](Invoke-Plc $getFunction @($group, $nFunc))
                    $images = @(1025, 1026)
                }
                'HorizontalLink' {
                    $images = @(1033)
                }
                'Null' {
                    $images = @(1000)
                }
                default {
                    $title = [string](Invoke-Plc $getFunction @($group, $nFunc))
                    $o1 = [string](Invoke-Plc $getOperand @($group, $plcop.op1addrmode, 2, $cellBuf))
                    $o2 = [string](Invoke-Plc $getOperand @($group, $plcop.op2addrmode, 4, $cellBuf))
                    $operand = [string](Invoke-Plc $getPrint @($o1))
                    $operand2 = [string](Invoke-Plc $getPrint @($o2))
                    $short1 = [string](Invoke-Plc $getShort @($operand))
                    $short2 = [string](Invoke-Plc $getShort @($operand2))
                    $images = @(1023, 1024)
                }
            }
            $null = $cells.Add([ordered]@{
                index = $i
                biCell = $isBi
                connect = [int]$cell4[0]
                opcode = [int]$op
                group = $groupName
                nFunc = $nFunc
                images = $images
                title = $title
                operand = $operand
                operand2 = $operand2
                shortComment = $short1
                shortComment2 = $short2
                bytesHex = ([BitConverter]::ToString($cellBuf) -replace '-', '')
                op1Mode = $plcop.op1addrmode.ToString()
                op2Mode = $plcop.op2addrmode.ToString()
                typeOptions = @($typeOptionMap.Values | Where-Object { $_.kind -eq $groupName -and $_.op1Mode -eq $plcop.op1addrmode.ToString() -and $_.op2Mode -eq $plcop.op2addrmode.ToString() })
            })
            if ($isBi) { $i += 2 } else { $i++ }
        }
    }
    $null = $rows.Add([ordered]@{
        line = $rowIndex + 1
        isComment = [bool]$row.isComment
        commentType = [int]$row.CommentType
        comment = [string]$row.Comment
        labelName = [string]$row.LabelName
        bytesHex = ([BitConverter]::ToString($row.PlcBuf) -replace '-', '')
        cells = $cells
    })
    if ($ProbeLine -gt 0 -and ($rowIndex + 1) -ge $ProbeLine -and ($rowIndex + 1) -le ($ProbeLine + 2)) {
        Write-Host ("LINE {0}: comment={1} commentText={2}" -f ($rowIndex+1), $row.isComment, $row.Comment)
        foreach ($cell in $cells) {
            Write-Host ("  cell {0}: {1} {2} {3} img={4} title={5} op={6}/{7} short={8}/{9}" -f $cell.index,$cell.group,$cell.opcode,$cell.connect,($cell.images -join ','),$cell.title,$cell.operand,$cell.operand2,$cell.shortComment,$cell.shortComment2)
        }
    }
}

[ordered]@{
    source = (Resolve-Path -LiteralPath $LadFile).Path
    lineCount = $rows.Count
    rows = $rows
} | ConvertTo-Json -Depth 7 -Compress | Set-Content -LiteralPath $OutJson -Encoding UTF8
Write-Host ("Wrote {0} rows to {1}" -f $rows.Count, $OutJson)
