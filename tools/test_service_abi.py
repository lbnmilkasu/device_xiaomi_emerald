"""Guard the port against transaction/hash data recovered from actual OS3 binaries."""
import json
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

DEVICE = Path(__file__).resolve().parents[1]
SERVICES = DEVICE/'framework-services'


class StockAbiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.abi = json.loads((SERVICES/'stock-wire-abi.json').read_text())

    def test_native_metadata_and_transaction_shapes_match_stock(self):
        text = (SERVICES/'native/MtkSfExt.cpp').read_text()
        self.assertIn(self.abi['native']['hash'], text)
        version = int(re.search(r'kVersion\s*=\s*(\d+)', text)[1])
        self.assertEqual(version, self.abi['native']['version'])
        api = {x['name']: x for x in self.abi['native']['transactions']}
        self.assertEqual(api['setDuration']['id'], 2)
        self.assertEqual(api['setDuration']['arguments'], ['int64', 'int64', 'int64'])
        self.assertEqual(api['getDisplayFrameCount']['returns'], 'int64')
        self.assertEqual(api['setCpuPolicyMask']['arguments'], ['int32', 'int32'])
        ids = {x['id'] for x in api.values() if x['id'] < 0x00fffffe}
        self.assertEqual(ids, {int(n) for n in re.findall(r'case (\d+):', text)})

    def test_java_metadata_and_sync_contract_match_stock_dex(self):
        text = (SERVICES/'java/com/xiaomi/emerald/mbrain/EmeraldMBrainService.java').read_text()
        self.assertIn(self.abi['java']['hash'], text)
        self.assertEqual(self.abi['java']['version'], int(re.search(r'VERSION\s*=\s*(\d+)', text)[1]))
        self.assertEqual(self.abi['java']['transactions'], {
            'getData': 2, 'getInterfaceHash': 16777214, 'getInterfaceVersion': 16777215, 'notify': 1})
        self.assertIn('IBinder.FLAG_ONEWAY', text)
        self.assertIn('Binder.restoreCallingIdentity(identity)', text)

    def test_framework_manifests_advertise_implemented_versions(self):
        for name, key in [('native/mtksf_ext.xml', 'native'), ('mbrainj.xml', 'java')]:
            root = ET.parse(SERVICES/name).getroot()
            hal = root.find('hal')
            self.assertEqual(int(hal.findtext('version')), self.abi[key]['version'])
            interface = self.abi[key]['descriptor'].rsplit('.', 1)
            self.assertEqual(hal.findtext('name'), interface[0])
            self.assertEqual(hal.findtext('fqname'), interface[1]+'/default')

    def test_reviewed_patch_payloads_are_current(self):
        metadata = json.loads((DEVICE/'framework-patches/0001-emerald-mtk-sf-ext.json').read_text())
        import hashlib
        patch = DEVICE/'framework-patches/0001-emerald-mtk-sf-ext.patch'
        self.assertEqual(metadata['patch_sha256'], hashlib.sha256(patch.read_bytes()).hexdigest())
        indexed = {x['path']: x for x in metadata['files']}
        for name in ['MtkSfExt.cpp', 'MtkSfExt.h', 'MtkSfExtTest.cpp', 'mtksf_ext.xml']:
            digest = hashlib.sha256((SERVICES/'native'/name).read_bytes()).hexdigest()
            self.assertEqual(indexed['services/surfaceflinger/Emerald/'+name]['patched_sha256'], digest)


if __name__ == '__main__':
    unittest.main()
