"""Mac login schedules. The Mac's local timezone must match the publication timezone."""
import os
import plistlib
import subprocess
import time
from pathlib import Path

root = Path(__file__).resolve().parents[1]
domain = f"gui/{os.getuid()}"
folder = Path.home() / "Library/LaunchAgents"
folder.mkdir(exist_ok=True)
if not str(Path("/etc/localtime").resolve()).endswith("Asia/Shanghai"):
    raise SystemExit("Set the Mac timezone to Asia/Shanghai before installing")
for suffix, schedule, args in [
    ("", dict(Hour=6, Minute=0), ["/bin/sh", str(root/"run.sh"), "--scheduled"]),
    (".weekly", dict(Weekday=0, Hour=20, Minute=0),
     [str(root/".venv/bin/python"), str(root/"scripts/publish_week.py"), "--web"]),
    (".monthly", dict(Hour=9, Minute=0),
     [str(root/".venv/bin/python"), str(root/"scripts/publish_month.py")]),
]:
    name = "com.hy.better-morning" + suffix
    path = folder / (name+".plist")
    old = path.read_bytes() if path.exists() else None
    if old:
        backup = root/"history"/(name+".before-calendar.plist")
        if not backup.exists():
            backup.write_bytes(old)
    job = dict(Label=name, WorkingDirectory=str(root), ProgramArguments=args,
               EnvironmentVariables={"MORNINGMODEL_WEB_ONLY":"1"}, StartCalendarInterval=schedule, StandardOutPath=str(root/"run.log"),
               StandardErrorPath=str(root/"run.err.log"))
    target = domain+"/"+name
    if subprocess.run(["launchctl","print",target],capture_output=True).returncode==0:
        subprocess.run(["launchctl","bootout",target],check=True)
        time.sleep(1)
    path.write_bytes(plistlib.dumps(job))
    try:
        subprocess.run(["launchctl","bootstrap",domain,str(path)],check=True)
    except subprocess.CalledProcessError:
        if old:
            path.write_bytes(old)
            subprocess.run(["launchctl","bootstrap",domain,str(path)],check=True)
        raise
