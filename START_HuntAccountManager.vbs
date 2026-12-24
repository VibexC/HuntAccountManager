' Start Hunt Account Manager without showing a CMD window.
Option Explicit
Dim shell, fso, folder, pythonw, script
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
folder = fso.GetParentFolderName(WScript.ScriptFullName)
script = fso.BuildPath(folder, "HuntAccountManager.py")
pythonw = "pythonw.exe"
shell.CurrentDirectory = folder
shell.Run """" & pythonw & """ """ & script & """", 0, False
