"""One-click staging verification: fresh session, cleaned env, QMP timed runner."""
import datetime
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
env = dict(os.environ)
for key in list(env):
    if key.lower() in {"http_proxy", "https_proxy", "all_proxy", "no_proxy"}:
        env.pop(key, None)
name = "staging-run-" + datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
args = [sys.executable, str(ROOT / "run_staging_vm.py"), str(ROOT),
        name, "before", "file", "probe"]
print("STAGING_RUN", name, flush=True)
result = subprocess.run(args, cwd=ROOT, env=env)
print("STAGING_RC", result.returncode, flush=True)
sys.exit(result.returncode)
