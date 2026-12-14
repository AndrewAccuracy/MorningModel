"""Install one login agent per interface so an offline VPN cannot block LAN startup."""
import os
import json
from ipaddress import IPv4Address
import plistlib
import subprocess
from pathlib import Path

web = Path(__file__).resolve().parent
domain = f'gui/{os.getuid()}'
settings = web/'interfaces.local.json'
addresses = json.loads(settings.read_text()) if settings.exists() else {}
if set(addresses) - {'lan', 'tail'}:
    raise ValueError("Expected only lan and tail in interfaces.local.json")
for interface, address in {'local':'127.0.0.1', **addresses}.items():
    ip = IPv4Address(address)
    if ip.is_unspecified or ip.is_global or ip.is_multicast:
        raise ValueError("Use a specific local or private interface")
    label = 'com.hy.morningmodel.reader.' + interface
    target = Path.home()/'Library/LaunchAgents'/f'{label}.plist'
    config = dict(Label=label,WorkingDirectory=str(web),KeepAlive=True,ThrottleInterval=30,
                  StandardErrorPath=str(Path.home()/'Library/Logs'/f'{label}.log'),
                  ProgramArguments=[str(web/'.venv/bin/python'),'-m','uvicorn','server:app',
                                    '--host',address,'--port','8080','--no-access-log','--no-proxy-headers'])
    if target.exists() and target.read_bytes()==plistlib.dumps(config):
        if subprocess.run(['launchctl','kickstart','-k',domain+'/'+label],capture_output=True).returncode==0:
            continue
    if target.exists():
        subprocess.run(['launchctl','bootout',domain+'/'+label],capture_output=True)
        import time
        time.sleep(1)
    target.write_bytes(plistlib.dumps(config))
    subprocess.run(['launchctl','bootstrap',domain,str(target)],check=True)
