#!/usr/bin/env python3
"""Reconstruct the OS3 system_ext SELinux ABI as source declarations.

This imports types, named attribute memberships and labels, not stock allow
rules or compiled policy. AOSP generates mapping files and enforces neverallows.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re


def parse_cil(text):
    tokens = re.findall(r';[^\n]*|"(?:[^"\\]|\\.)*"|[()]|[^\s();]+', text)
    roots, stack = [], []
    for token in tokens:
        if token.startswith(';'):
            continue
        if token == '(':
            node = []
            (stack[-1] if stack else roots).append(node)
            stack.append(node)
        elif token == ')':
            if not stack:
                raise ValueError('Unbalanced CIL close parenthesis')
            stack.pop()
        else:
            if not stack:
                raise ValueError('CIL atom outside a statement')
            stack[-1].append(token)
    if stack:
        raise ValueError('Unclosed CIL statement')
    return roots


def source_symbols(root):
    """Frozen source evidence; not a replacement for the policy compiler."""
    text = '\n'.join(p.read_text(errors='replace') for p in root.rglob('*')
                     if p.is_file() and p.suffix in ('', '.te'))
    result = set(re.findall(r'\b(?:type|attribute)\s+([\w.-]+)\s*[,;]', text))
    result.update(re.findall(r'\b(?:system|vendor|product)_\w*prop\(\s*(\w+)', text))
    for name in re.findall(r'\bhal_attribute\(\s*(\w+)', text):
        result.update((f'hal_{name}', f'hal_{name}_client', f'hal_{name}_server'))
    for name in re.findall(r'\bpdx_service_attributes\(\s*(\w+)', text):
        result.update(f'pdx_{name}_{suffix}' for suffix in
                      ('endpoint_dir', 'endpoint_socket', 'channel_socket', 'client_channel_socket',
                       'client_endpoint_socket', 'server_type'))
    return result


class Policy:
    def __init__(self, forms):
        self.types = {x[1] for x in forms if x[0] == 'type'}
        self.attrs = {x[1] for x in forms if x[0] == 'typeattribute'}
        self.sets = collections.defaultdict(list)
        self.aliases = {}
        for x in forms:
            if x[0] == 'typeattributeset':
                self.sets[x[1]].append(x[2])
            elif x[0] == 'typealiasactual':
                self.aliases[x[1]] = x[2]
        self.cache = {}

    def members(self, symbol, active=()):
        if symbol in self.types:
            return {symbol}
        if symbol in self.aliases:
            return self.members(self.aliases[symbol], active)
        if symbol in self.cache:
            return self.cache[symbol]
        if symbol not in self.attrs:
            raise ValueError(f'Unknown membership symbol: {symbol}')
        if symbol in active:
            raise ValueError(f'Cyclic attribute membership: {active} -> {symbol}')
        value = set()
        for expr in self.sets[symbol]:
            value |= self.evaluate(expr, (*active, symbol))
        self.cache[symbol] = value
        return value

    def evaluate(self, expr, active=()):
        if isinstance(expr, str):
            return self.members(expr, active)
        if not expr:
            return set()
        if expr[0] == 'all':
            return set(self.types)
        if expr[0] == 'not':
            return self.types - self.evaluate(expr[1], active)
        if expr[0] in ('and', 'or', 'xor'):
            values = [self.evaluate(x, active) for x in expr[1:]]
            result = values[0]
            for value in values[1:]:
                result = (result & value if expr[0] == 'and' else
                          result | value if expr[0] == 'or' else result ^ value)
            return result
        result = set()
        for value in expr:
            result |= self.evaluate(value, active)
        return result


def context_type(line):
    match = re.search(r'\bu:object_r:([\w.-]+):', line)
    return match[1] if match else None


# These are rebuilt AOSP resources, not OEM objects owned by the ABI bridge.
# OS3 gives framework-res.apk a private MTK label with stock-only grants.
# Keeping that label on an AOSP image prevents zygote reading its resources.
AOSP_CORE_FILE_CONTEXTS = ('/system/framework/framework-res.apk',)


def shadows_aosp_core_file(line):
    fields = line.split()
    # Source file_contexts can contain m4 wrappers (for example recovery_only).
    # Inspect the enclosed context entries, not the wrapper syntax as a regex.
    if not fields or fields[0].startswith('#') or context_type(line) is None:
        return False
    pattern = fields[0]
    return any(re.fullmatch(pattern, path) is not None for path in AOSP_CORE_FILE_CONTEXTS)


def atoms(value):
    if isinstance(value, str):
        yield value
    else:
        for child in value:
            yield from atoms(child)


def generate(inputs, aosp, output, report_path):
    if not (aosp/'public/attributes').is_file():
        raise ValueError('Expected the frozen AOSP policy root containing public/attributes')
    paths = {name: inputs/name for name in ('plat.cil', 'system_ext.cil', 'vendor.cil',
             'mapping.cil', 'plat-mapping.cil', 'vendor-public.cil')}
    forms = {name: parse_cil(path.read_text()) for name, path in paths.items()}
    combined = Policy([node for values in forms.values() for node in values])
    plat = Policy(forms['plat.cil'])
    ext = Policy(forms['system_ext.cil'])
    abi = forms['mapping.cil']
    assert not ext.types & plat.types, 'Stock partition type declarations overlap'
    aosp_public = source_symbols(aosp/'public')
    aosp_all = source_symbols(aosp)
    collisions = sorted(ext.types & aosp_all)
    if collisions:
        raise ValueError(f'Stock types collide with AOSP declarations: {collisions}')
    public_types = set()
    mapping_aliases = set()
    for node in abi:
        if node[0] == 'typeattributeset':
            mapping_aliases.add(node[1])
            for token in atoms(node[2]):
                if token in ext.types:
                    public_types.add(token)
    vendor_atoms = set(re.findall(r'[^\s()]+', paths['vendor.cil'].read_text()))
    # Unversioned system_ext types directly consumed by stock vendor must also
    # be public. Most vendor references instead use generated _202504 aliases.
    public_types |= ext.types & vendor_atoms
    named_attrs = {x for x in ext.attrs if not x.startswith('base_typeattr_')}
    attribute_collisions = sorted(named_attrs & aosp_all)
    if attribute_collisions:
        raise ValueError(f'Stock attributes collide with AOSP declarations: {attribute_collisions}')
    outputs = {}
    public_lines = ['# Generated from pinned OS3 system_ext ABI; see tools/policy_bridge.py.',
                    '# No stock allow rules are imported.']
    private_lines = ['# Private declarations and stock named attribute memberships.']
    for attr in sorted(named_attrs):
        public_lines.append(f'attribute {attr};')
    for typ in sorted(ext.types):
        (public_lines if typ in public_types else private_lines).append(f'type {typ};')
    memberships = 0
    unclassified = []
    omitted_exceptions = []
    attrs_to_keep = (plat.attrs | named_attrs) - {x for x in plat.attrs if x.startswith('base_typeattr_')}
    members_by_type = collections.defaultdict(set)
    for attr in sorted(attrs_to_keep):
        for typ in combined.members(attr) & ext.types:
            if attr.endswith('_violators'):
                omitted_exceptions.append({'type': typ, 'attribute': attr})
                continue
            members_by_type[typ].add(attr)
            target = public_lines if typ in public_types and attr in (aosp_public | named_attrs) else private_lines
            target.append(f'typeattribute {typ} {attr};')
            memberships += 1
    for typ in sorted(ext.types):
        if not members_by_type[typ]:
            unclassified.append(typ)
    for dirname, lines in [('public', public_lines), ('private', private_lines)]:
        outputs[f'{dirname}/stock_abi.te'] = '\n'.join(lines)+'\n'
    # Keep only contexts whose target is owned by this bridge; avoid relabelling
    # existing AOSP objects to platform labels merely because stock listed them.
    contexts = {}
    omitted_platform_contexts = []
    for name in ['file_contexts', 'property_contexts', 'service_contexts', 'hwservice_contexts']:
        src = inputs/f'system_ext_{name}'
        lines = []
        if src.exists():
            lines = [x for x in src.read_text().splitlines()
                     if x.strip() and not x.lstrip().startswith('#') and context_type(x) in ext.types]
        if name == 'file_contexts':
            omitted_platform_contexts = [x for x in lines if shadows_aosp_core_file(x)]
            lines = [x for x in lines if not shadows_aosp_core_file(x)]
        outputs[f'private/{name}'] = '\n'.join(lines)+('\n' if lines else '')
        contexts[name] = len(lines)
    genfs = []
    for node in forms['system_ext.cil']:
        if node[0] == 'genfscon':
            ctx = node[-1]
            if ctx[2] in ext.types:
                if ctx[0:2] != ['u', 'object_r'] or ctx[3] != [['s0'], ['s0']]:
                    raise ValueError(f'Unsupported genfs context: {node}')
                if len(node) != 4:
                    raise ValueError(f'Unsupported genfs statement: {node}')
                path = node[2].strip('"')
                genfs.append(f'genfscon {node[1]} {path} u:object_r:{ctx[2]}:s0')
    outputs['private/genfs_contexts'] = '\n'.join(genfs)+'\n'
    # The stock exported mappings are evidence only. AOSP must regenerate them
    # from these public definitions so current platform and mappings stay aligned.
    missing_alias_targets = []
    for node in abi:
        if node[0] == 'typeattributeset':
            for token in atoms(node[2]):
                if token not in (plat.types | plat.attrs | ext.types | named_attrs):
                    missing_alias_targets.append(token)
    # AOSP's userfaultfd_use macro deliberately declares an attribute-less
    # anon_inode type; do not invent file_type/domain memberships for it.
    expected_attribute_less = [x for x in unclassified if x.endswith('_userfaultfd')]
    unexpected_attribute_less = sorted(set(unclassified)-set(expected_attribute_less))
    used_attrs = set().union(*members_by_type.values())
    baseline_hash = hashlib.sha256()
    for path in sorted(aosp.rglob('*')):
        if path.is_file() and path.name != 'download.json':
            baseline_hash.update(path.relative_to(aosp).as_posix().encode()+b'\0'+path.read_bytes()+b'\0')
    report = {'source_sha256': {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in paths.items()},
        'aosp_frozen_api': '202504', 'aosp_frozen_source_tree_sha256': baseline_hash.hexdigest(),
        'public_types': len(public_types), 'private_types': len(ext.types-public_types),
        'named_attributes': len(named_attrs), 'named_attribute_memberships': memberships,
        'omitted_stock_exception_memberships': omitted_exceptions,
        'stock_mapping_aliases': len(mapping_aliases), 'missing_mapping_targets': sorted(set(missing_alias_targets)),
        'context_records': contexts, 'genfs_records': len(genfs),
        'omitted_platform_file_contexts': omitted_platform_contexts,
        'expected_attribute_less_anon_inode_types': expected_attribute_less,
        'unclassified_types': unexpected_attribute_less,
        'memberships_requiring_aosp_source_review': sorted(used_attrs-aosp_all-named_attrs),
        'aosp_source_type_collisions': collisions, 'imported_allow_rules': 0,
        'aosp_source_attribute_collisions': attribute_collisions,
        'policy_compile': 'NOT RUN', 'neverallow_validation': 'NOT RUN',
        'runtime_access_validation': 'NOT RUN'}
    report_path.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))
    if missing_alias_targets or unexpected_attribute_less:
        raise ValueError('Incomplete ABI reconstruction; inspect report')
    for name, text in outputs.items():
        path = output/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, newline='\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs', type=Path, required=True)
    parser.add_argument('--aosp-policy', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    generate(args.inputs, args.aosp_policy, args.output, args.report)
