import tempfile
from pathlib import Path
import unittest

from policy_bridge import Policy, parse_cil, shadows_aosp_core_file
from check_built_tree import policy_command


class CilSemanticsTests(unittest.TestCase):
    def test_stock_label_cannot_override_aosp_framework_resources(self):
        self.assertTrue(shadows_aosp_core_file(
            '/system/framework/framework-res.apk u:object_r:system_mtk_pmb_file:s0'))
        self.assertTrue(shadows_aosp_core_file(
            r'/system/framework/framework-res\.apk u:object_r:system_mtk_pmb_file:s0'))
        self.assertTrue(shadows_aosp_core_file(
            '/system/framework(/.*)? u:object_r:system_mtk_pmb_file:s0'))
        self.assertFalse(shadows_aosp_core_file(
            '/system_ext/bin/shelld u:object_r:shelld_exec:s0'))
        self.assertFalse(shadows_aosp_core_file("recovery_only(`"))
        self.assertFalse(shadows_aosp_core_file("')"))
        source = Path(__file__).resolve().parents[1]/'sepolicy/private/file_contexts'
        self.assertFalse(any(shadows_aosp_core_file(line) for line in source.read_text().splitlines()))

    def test_quoted_context_path_and_comments(self):
        nodes = parse_cil('; ignored ( )\n(genfscon proc "/a;(b)" (u object_r file ((s0) (s0))))')
        self.assertEqual(nodes[0][2], '"/a;(b)"')

    def test_union_and_complement_membership(self):
        policy = Policy(parse_cil('''
            (type a) (type b) (type c)
            (typeattribute domains) (typeattribute excluded)
            (typeattribute result)
            (typeattributeset domains (a b))
            (typeattributeset domains (c))
            (typeattributeset excluded (b))
            (typeattributeset result (and (domains) (not (excluded))))
        '''))
        self.assertEqual(policy.members('result'), {'a', 'c'})

    def test_unknown_or_cyclic_membership_is_rejected(self):
        policy = Policy(parse_cil('(typeattribute x) (typeattributeset x (x))'))
        with self.assertRaises(ValueError):
            policy.members('x')
        with self.assertRaises(ValueError):
            policy.members('missing')

    def test_pinned_export_targets_are_declared_in_source(self):
        root = Path(__file__).resolve().parents[1]/'sepolicy'
        abi = parse_cil((root/'stock-inputs/mapping.cil').read_text())
        ext = Policy(parse_cil((root/'stock-inputs/system_ext.cil').read_text()))
        import re
        public = (root/'public/stock_abi.te').read_text()
        declarations = set(re.findall(r'^type ([\w.-]+);', public, re.M))
        expected = set()
        for node in abi:
            if node[0] == 'typeattributeset':
                def atoms(value):
                    if isinstance(value, str):
                        yield value
                    else:
                        for child in value:
                            yield from atoms(child)
                expected |= set(atoms(node[2])) & ext.types
        self.assertTrue(expected)
        self.assertFalse(expected-declarations)
        private = (root/'private/stock_abi.te').read_text()
        all_declarations = declarations | set(re.findall(r'^type ([\w.-]+);', private, re.M))
        self.assertEqual(all_declarations, ext.types)
        self.assertNotRegex(public+private, r'(?m)^\s*(?:allow|allowxperm|permissive|neverallow)\b')
        self.assertNotRegex(public+private, r'(?m)^typeattribute\s+\S+\s+\S+_violators;')

    def test_linux_policy_gate_enforces_neverallows(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for path in ['system/etc/selinux/plat_sepolicy.cil',
                         'system/etc/selinux/mapping/202504.cil',
                         'system_ext/etc/selinux/system_ext_sepolicy.cil',
                         'system_ext/etc/selinux/mapping/202504.cil']:
                p = root/path
                p.parent.mkdir(parents=True, exist_ok=True)
                p.touch()
            command = policy_command(root, root/'host', root/'report')
            self.assertNotIn('-N', command)
            for name in ('vendor_sepolicy.cil', 'plat_pub_versioned.cil'):
                self.assertTrue(any(p.replace('\\', '/').endswith('/proprietary/vendor/etc/selinux/' + name)
                                    and Path(p).is_file() for p in command))


if __name__ == '__main__':
    unittest.main()
