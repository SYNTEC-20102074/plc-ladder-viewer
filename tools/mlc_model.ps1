param(
    [Parameter(Mandatory=$true)][string]$MlcDoc,
    [Parameter(Mandatory=$true)][string]$LadFile,
    [Parameter(Mandatory=$true)][string]$OutJson,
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
