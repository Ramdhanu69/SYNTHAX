"""Make a Windows desktop shortcut that starts the SYNTHAX app without a console window.

python scripts/make_shortcut.py [--name SYNTHAX] [--desktop FOLDER] [--dry-run]
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ARGUMENTS = "-m synthax.app --port 8765"
BAD_NAME_CHARS = set('<>:"/\\|?*')

# The values travel in environment variables, so no path is ever pasted into PowerShell code.
SCRIPT = """
$ErrorActionPreference = 'Stop'
$folder = $env:SHORTCUT_FOLDER
if (-not $folder) { $folder = [Environment]::GetFolderPath('Desktop') }
$link = Join-Path $folder ($env:SHORTCUT_NAME + '.lnk')
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
$shortcut.TargetPath = $env:SHORTCUT_TARGET
$shortcut.Arguments = $env:SHORTCUT_ARGUMENTS
$shortcut.WorkingDirectory = $env:SHORTCUT_WORKDIR
$shortcut.Save()
Write-Output $link
"""


def pythonw() -> Path:
    """``pythonw.exe`` of the environment running this script."""
    return Path(sys.executable).with_name("pythonw.exe")


def main(argv: list[str] | None = None, platform: str | None = None) -> int:
    parser = argparse.ArgumentParser(description="Make a desktop shortcut that starts the SYNTHAX app.")
    parser.add_argument("--name", default="SYNTHAX", help="shortcut name (default: SYNTHAX)")
    parser.add_argument("--desktop", type=Path, help="folder for the shortcut (default: your Desktop)")
    parser.add_argument("--dry-run", action="store_true", help="print what would be created and create nothing")
    args = parser.parse_args(argv)

    if (platform or sys.platform) != "win32":
        print(f"Desktop shortcuts are only made on Windows. Start the app with: python {ARGUMENTS}")
        return 0
    if not args.name.strip() or BAD_NAME_CHARS & set(args.name):
        parser.error(f"--name {args.name!r} is not a usable file name")
    folder = args.desktop.resolve() if args.desktop else None
    if folder is not None and not folder.is_dir():
        parser.error(f"--desktop {folder} is not a folder")

    target = pythonw()
    if args.dry_run:
        print(f"Shortcut:  {(folder or Path('<your Desktop>')) / (args.name + '.lnk')}")
        print(f"Target:    {target}")
        print(f"Arguments: {ARGUMENTS}")
        print(f"Start in:  {REPO}")
        return 0
    if not target.is_file():
        print(f"{target} was not found; run this script with the Python that runs SYNTHAX.", file=sys.stderr)
        return 1

    env = dict(
        os.environ,
        SHORTCUT_FOLDER="" if folder is None else str(folder),
        SHORTCUT_NAME=args.name,
        SHORTCUT_TARGET=str(target),
        SHORTCUT_ARGUMENTS=ARGUMENTS,
        SHORTCUT_WORKDIR=str(REPO),
    )
    command = ["powershell", "-NoProfile", "-NonInteractive", "-Command", SCRIPT]
    try:
        done = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"PowerShell could not run: {e}", file=sys.stderr)
        return 1
    if done.returncode != 0:
        print(f"The shortcut was not made:\n{done.stderr.strip()}", file=sys.stderr)
        return 1
    print(f"Created {done.stdout.strip()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
