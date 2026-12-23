Option Explicit
Dim shell, fso, root, py, script
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
root = fso.GetParentFolderName(WScript.ScriptFullName)
py = root & "\.venv\Scripts\python.exe"
script = root & "\backend\background_launcher.py"
If Not fso.FileExists(py) Then
    MsgBox "Najpierw uruchom install.bat.", vbExclamation, "TranyVid"
    WScript.Quit 1
End If
shell.CurrentDirectory = root
shell.Run Chr(34) & py & Chr(34) & " -u " & Chr(34) & script & Chr(34), 0, False
