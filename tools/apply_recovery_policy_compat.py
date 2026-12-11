#!/usr/bin/env python3
"""Allow emerald's Axion-compatible recovery domain in user recovery builds."""
import argparse
from pathlib import Path
import re


def patch(source):
    for match in re.finditer(r'(?m)^se_policy_binary\s*\{', source):
        start = match.start()
        level = 1
        end = match.end()
        while level and end < len(source):
            level += (source[end] == '{') - (source[end] == '}')
            end += 1
        block = source[start:end]
        if not re.search(r'\bname:\s*"sepolicy\.recovery"', block):
            continue
        if not re.search(r'\bsrcs:\s*\[\s*":recovery_sepolicy\.cil"'
                         r'(?:\s*,\s*":recovery_sepolicy_genfs_srcs")?\s*,?\s*\]', block):
            raise ValueError('Unexpected recovery policy inputs; review the module')
        allowed = re.search(r'permissive_domains_on_user_builds:\s*\[(.*?)\]', block, re.S)
        if allowed:
            if 'recovery' in re.findall(r'"([^"]+)"', allowed.group(1)):
                return source
            values = allowed.group(1).strip().rstrip(',')
            value = values + ', "recovery"' if values else '"recovery"'
            new = block[:allowed.start(1)] + value + block[allowed.end(1):]
        else:
            opening = block.index('{') + 1
            new = (block[:opening] + '\n'
                   '    // Emerald: recovery policy only; normal user policy checks remain intact.\n'
                   '    permissive_domains_on_user_builds: ["recovery"],'
                   + block[opening:])
        return source[:start] + new + source[end:]
    raise ValueError('Cannot locate the sepolicy.recovery binary module')


def patch_contexts(source):
    """Expose the actual image variant to m4 without importing TE macros."""
    if 'FlagWithArg("-Dtarget_recovery="' in source:
        return source
    start = source.find('func (m *selinuxContextsModule) buildGeneralContexts(')
    if start < 0:
        raise ValueError('Cannot locate the context-file m4 builder')
    prefix, body = source[:start], source[start:]
    anchor = 'Text("--fatal-warnings -s").'
    if anchor not in body:
        raise ValueError('Unexpected context-file m4 command')
    body = body.replace(anchor, anchor + '\n\t\t'
        'FlagWithArg("-Dtarget_recovery=", strconv.FormatBool(m.InRecovery())).', 1)
    result = prefix + body
    if '"strconv"' not in result:
        if 'import (' not in result:
            raise ValueError('Unexpected Go import block')
        result = result.replace('import (', 'import (\n\t"strconv"', 1)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--aosp-root', type=Path, required=True)
    args = parser.parse_args()
    path = args.aosp_root / 'system/sepolicy/Android.bp'
    old = path.read_text()
    new = patch(old)
    if new != old:
        path.write_text(new, newline='\n')
    contexts = args.aosp_root / 'system/sepolicy/build/soong/selinux_contexts.go'
    old = contexts.read_text()
    new = patch_contexts(old)
    if new != old:
        contexts.write_text(new, newline='\n')
    print('Recovery-only permissive-domain build allowance ready (recovery)')
    print('Context-file m4 recovery variant ready')


if __name__ == '__main__':
    main()
