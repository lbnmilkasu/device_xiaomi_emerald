#!/usr/bin/env python3
"""Apply the SF patch only when every hunk applies, preserving other changes."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

DEVICE = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--aosp-root', type=Path, required=True)
    parser.add_argument('--check', action='store_true', help='Check applicability without writing files')
    args = parser.parse_args()
    native = args.aosp_root.resolve()/'frameworks/native'
    patch = DEVICE/'framework-patches/0001-emerald-mtk-sf-ext.patch'
    metadata = json.loads(patch.with_suffix('.json').read_text())
    if hashlib.sha256(patch.read_bytes()).hexdigest() != metadata['patch_sha256']:
        print('Framework patch checksum mismatch. No files changed; regenerate/review the patch.')
        return 1
    # Do not let a Windows/global autocrlf setting change source payload bytes.
    # These are per-command settings; no Git configuration is modified.
    command = ['git', '-c', 'core.autocrlf=false', '-c', 'core.eol=lf', '-C', str(native), 'apply']
    reverse = subprocess.run([*command, '--reverse', '--check', str(patch)], capture_output=True, text=True)
    if reverse.returncode == 0:
        print('Framework SF patch is already applied')
        return 0
    check = subprocess.run([*command, '--check', str(patch)], capture_output=True, text=True)
    if check.returncode:
        print(check.stderr)
        print('Patch does not match this checkout. No files were changed; port/review the patch for this branch.')
        return 1
    if args.check:
        print('Framework SF patch applies cleanly; no files changed')
        return 0
    subprocess.run([*command, str(patch)], check=True)
    print('Applied framework SF patch. Review with: git -C frameworks/native diff')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
