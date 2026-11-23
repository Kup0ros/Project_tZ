Option Explicit

Dim shell, folder, command
Set shell = CreateObject("WScript.Shell")
folder = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
command = "pythonw.exe """ & folder & "\pz_mass_translate.py"""
shell.Run command, 0, False
