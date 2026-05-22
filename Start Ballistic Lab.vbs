Set oShell = CreateObject("WScript.Shell")
strDir = Left(WScript.ScriptFullName, InStrRev(WScript.ScriptFullName, "\"))
oShell.CurrentDirectory = strDir
oShell.Run "pythonw.exe tray_launcher.py", 0, False
