' noborog: threads kick watcher (every 5 min, hidden window)
CreateObject("WScript.Shell").Run "cmd /c cd /d C:\claudecode\venture-agent-sites\studio && py art_worker.py --kick >> data\art_worker_out.log 2>&1", 0, False
