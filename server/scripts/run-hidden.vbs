' Launch a batch file with no console window and wait for it to exit.
' Used by the PersonalWorkspace-* scheduled tasks.
Dim sh, cmd
Set sh = CreateObject("WScript.Shell")
cmd = """" & WScript.Arguments(0) & """"
sh.Run cmd, 0, True
