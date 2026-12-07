import unittest
from pathlib import Path
import subprocess
from apply_recovery_policy_compat import patch, patch_contexts


class RecoveryPolicyCompatTest(unittest.TestCase):
    normal = 'se_policy_binary {\n    name: "sepolicy",\n    srcs: [":normal.cil"],\n}\n'
    recovery = ('se_policy_binary {\n    name: "sepolicy.recovery",\n'
                '    srcs: [":recovery_sepolicy.cil"],\n    recovery: true,\n}\n')

    def test_normal_user_policy_stays_unchanged(self):
        result = patch(self.normal + self.recovery)
        self.assertTrue(result.startswith(self.normal))
        self.assertEqual(result.count('permissive_domains_on_user_builds:'), 1)
        self.assertIn('permissive_domains_on_user_builds: ["recovery"]', result)
        self.assertEqual(patch(result), result)

    def test_preserves_existing_allowances(self):
        source = self.recovery.replace('    recovery: true,',
            '    permissive_domains_on_user_builds: ["existing"],\n    recovery: true,')
        result = patch(source)
        self.assertIn('["existing", "recovery"]', result)
        self.assertEqual(patch(result), result)

    def test_rejects_unexpected_recovery_input(self):
        with self.assertRaises(ValueError):
            patch(self.normal + self.recovery.replace(':recovery_sepolicy.cil', ':unknown.cil'))

    def test_context_builder_defines_actual_recovery_variant(self):
        source = ('package test\nimport ("fmt")\n'
            'func (m *selinuxContextsModule) buildGeneralContexts(ctx any, inputs any) {\n'
            'rule.Command().Text("--fatal-warnings -s").Inputs(inputs)\n}\n')
        result = patch_contexts(source)
        self.assertIn('strconv.FormatBool(m.InRecovery())', result)
        self.assertIn('"strconv"', result)
        self.assertEqual(patch_contexts(result), result)

    def test_context_builder_rejects_unknown_pipeline(self):
        with self.assertRaises(ValueError):
            patch_contexts('package test\n')

    def test_real_recovery_policy_m4_expansion(self):
        root = Path(__file__).resolve().parents[4]
        m4 = root / 'prebuilts/build-tools/linux-x86/bin/m4'
        macros = root / 'system/sepolicy/public/te_macros'
        if not m4.is_file() or not macros.is_file():
            self.skipTest('Requires the Linux Android checkout m4 and TE macros')
        policy = Path(__file__).resolve().parents[1] / 'sepolicy/private/emerald_recovery.te'
        for recovery in ['false', 'true']:
            output = subprocess.check_output([
                str(m4), '-Dtarget_recovery=' + recovery,
                str(macros), str(policy)], text=True)
            self.assertFalse(any(line.strip() == "'" for line in output.splitlines()))
            self.assertEqual('permissive recovery;' in output, recovery == 'true')


if __name__ == '__main__':
    unittest.main()
