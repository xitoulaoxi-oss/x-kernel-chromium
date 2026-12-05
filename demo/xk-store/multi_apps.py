"""Register and run the Niri full-demo applications from a read-only disk."""

import argparse
import json
import os
from pathlib import Path
import re
import sys


MEDIA = Path(__file__).resolve().parent
STORE_RUNTIME = Path("/opt/xk-store/runtime")
WEB_PROFILE = ".local/state/xk-web-apps"


def catalog():
    return json.loads((MEDIA / "apps.json").read_bytes())


def application_path(app_id, relative):
    root = MEDIA / "apps" / app_id
    path = (root / relative).resolve(strict=True)
    path.relative_to(root)
    return path


def register():
    directory = Path.home() / ".local/share/applications"
    directory.mkdir(parents=True, exist_ok=True)
    for app_id, app in catalog().items():
        if not app.get("enabled", True):
            continue
        if not re.fullmatch(r"[a-z0-9-]+", app_id):
            raise ValueError(f"Invalid application ID {app_id!r}")
        title = " ".join(app["title"].split()).replace("\\", "\\\\")
        icon = app.get("icon")
        if icon:
            icon = application_path(app_id, icon)
        else:
            icon = "web-browser" if "url" in app else "application-x-executable"
        desktop = directory / f"xk-full-{app_id}.desktop"
        desktop.write_text(
            "[Desktop Entry]\nType=Application\n"
            f"Name={title}\n"
            f"Icon={icon}\n"
            f"Exec=/usr/bin/python3 -B {MEDIA}/multi_apps.py launch {app_id}\n"
            "Terminal=false\n",
            encoding="utf-8",
        )
        print(f"XK_FULL_APP {app_id} {app['version']}")


def launch(app_id):
    app = catalog()[app_id]
    if not app.get("enabled", True):
        raise ValueError(f"Application unavailable: {app_id}")
    if "url" in app:
        profile = Path.home() / WEB_PROFILE
        program = "/usr/bin/chromium"
        os.execv(program, [
            program, "--ozone-platform=wayland", f"--user-data-dir={profile}",
            "--no-first-run", "--no-default-browser-check", "--disable-dev-shm-usage",
            "--disable-gpu", "--disable-gpu-compositing", "--disable-accelerated-video-decode",
            "--disable-accelerated-video-encode",
            "--disable-background-networking", "--disable-sync",
            "--disable-component-update", f"--app={app['url']}",
        ])
    entry = application_path(app_id, app["entry"])
    environment = dict(os.environ)
    if app.get("x11"):
        from multi_apps_x11 import session

        environment = session(MEDIA / "compat", environment)
    library_paths = [
        MEDIA / "apps" / app_id / relative for relative in app.get("lib", ())
    ]
    library_paths += [STORE_RUNTIME / app_id, STORE_RUNTIME / "lib"]
    libraries = [str(directory) for directory in library_paths if directory.is_dir()]
    if libraries:
        previous = environment.get("LD_LIBRARY_PATH")
        environment["LD_LIBRARY_PATH"] = ":".join(libraries + ([previous] if previous else []))
    for key, value in app.get("env", {}).items():
        environment[key] = value.replace("{app}", str(MEDIA / "apps" / app_id))
    os.chdir(entry.parent)
    os.execve(entry, [str(entry), *app.get("args", ())], environment)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("register")
    commands.add_parser("launch").add_argument("app_id")
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("Use the desktop user to register or launch applications")
    if args.action == "register":
        register()
    else:
        launch(args.app_id)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
