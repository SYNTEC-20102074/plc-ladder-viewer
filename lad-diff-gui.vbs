Option Explicit

Dim shell, fso, here, dotnet, pythonw, launcher, usePythonw, cmd, i, arg
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

here = fso.GetParentFolderName(WScript.ScriptFullName)
dotnet = shell.ExpandEnvironmentStrings("%ProgramFiles%") & "\dotnet\dotnet.exe"
If Not fso.FileExists(dotnet) Then
    dotnet = "dotnet.exe"
End If

pythonw = FindOnPath("pythonw.exe")
If pythonw = "" Then
    pythonw = FindLocalPythonw()
End If
If pythonw = "" Then
    pythonw = shell.ExpandEnvironmentStrings("%WINDIR%") & "\pyw.exe"
    If Not fso.FileExists(pythonw) Then
        pythonw = ""
    End If
End If
launcher = here & "\lad-diff-gui.pyw"
usePythonw = (pythonw <> "" And fso.FileExists(launcher))

If usePythonw Then
    ' pythonw is a GUI-subsystem process, so there is no console flash.  The
    ' .pyw launcher starts dotnet with CREATE_NO_WINDOW and waits for the app.
    cmd = """" & pythonw & """ """ & launcher & """"
Else
    cmd = """" & dotnet & """ """ & here & "\bin\LadDiffGui\SyntecLadDiffGui.dll"""
End If
For i = 0 To WScript.Arguments.Count - 1
    arg = fso.GetAbsolutePathName(WScript.Arguments(i))
    cmd = cmd & " """ & Replace(arg, """", """""") & """"
Next

' True keeps this launcher alive while the diff window is open, which also
' keeps TortoiseGit's temporary %base file alive during conversion.
shell.Run cmd, 1, True

Function FindOnPath(exeName)
    Dim parts, part, candidate
    parts = Split(shell.ExpandEnvironmentStrings("%PATH%"), ";")
    For Each part In parts
        part = Trim(Replace(part, """", ""))
        If Len(part) > 0 Then
            candidate = fso.BuildPath(part, exeName)
            If fso.FileExists(candidate) Then
                FindOnPath = candidate
                Exit Function
            End If
        End If
    Next
    FindOnPath = ""
End Function

Function FindLocalPythonw()
    Dim base, folder, subfolder, candidate
    base = shell.ExpandEnvironmentStrings("%LOCALAPPDATA%") & "\Programs\Python"
    If fso.FolderExists(base) Then
        Set folder = fso.GetFolder(base)
        For Each subfolder In folder.SubFolders
            candidate = subfolder.Path & "\pythonw.exe"
            If fso.FileExists(candidate) Then
                FindLocalPythonw = candidate
                Exit Function
            End If
        Next
    End If
    FindLocalPythonw = ""
End Function
