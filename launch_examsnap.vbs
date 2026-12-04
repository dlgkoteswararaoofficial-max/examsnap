Option Explicit

Dim fso, shell, appDir, logDir, pcIp, appUrl, docsUrl, backendCmd, webCmd

Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

appDir = "C:\Users\ganes\exam_resizer"
logDir = appDir & "\logs"

If Not fso.FolderExists(appDir) Then
    MsgBox "Folder not found: " & appDir, vbCritical, "ExamSnap Launcher"
    WScript.Quit 1
End If

If Not fso.FolderExists(logDir) Then
    fso.CreateFolder(logDir)
End If

shell.CurrentDirectory = appDir

' Detect local IPv4 address for mobile access on same Wi-Fi/hotspot
pcIp = GetLocalIPv4()
appUrl = "http://localhost:3000/frontend_web/index.html"
docsUrl = "http://127.0.0.1:8000/docs"

' Start FastAPI Backend (port 8000) hidden with log output
backendCmd = "cmd /c cd /d """ & appDir & """ && python -m uvicorn backend:app --host 0.0.0.0 --port 8000 --reload >> """ & logDir & "\backend.log"" 2>&1"
shell.Run backendCmd, 0, False

WScript.Sleep 2000

' Start Frontend HTTP Server (port 3000) hidden with log output
webCmd = "cmd /c cd /d """ & appDir & """ && python -m http.server 3000 --bind 0.0.0.0 >> """ & logDir & "\frontend.log"" 2>&1"
shell.Run webCmd, 0, False

WScript.Sleep 2000

' Open ExamSnap UI in default browser
shell.Run appUrl, 1, False

MsgBox "ExamSnap started in background!" & vbCrLf & vbCrLf & _
       "PC URL   : " & appUrl & vbCrLf & _
       "Phone URL: http://" & pcIp & ":3000/frontend_web/index.html" & vbCrLf & _
       "API Docs : " & docsUrl & vbCrLf & vbCrLf & _
       "Logs saved in: " & logDir, vbInformation, "ExamSnap"

Function GetLocalIPv4()
    Dim execObj, output, line, colonPos, ipCandidate
    GetLocalIPv4 = "127.0.0.1"
    On Error Resume Next
    Set execObj = shell.Exec("cmd /c ipconfig | findstr /i ""IPv4""")
    output = execObj.StdOut.ReadAll()
    On Error GoTo 0

    For Each line In Split(output, vbCrLf)
        line = Trim(line)
        If InStr(1, line, ":", vbTextCompare) > 0 Then
            colonPos = InStrRev(line, ":")
            ipCandidate = Trim(Mid(line, colonPos + 1))
            If ipCandidate <> "" And ipCandidate <> "127.0.0.1" Then
                GetLocalIPv4 = ipCandidate
                Exit Function
            End If
        End If
    Next
End Function