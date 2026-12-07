"""Regression checks for OS3 vendor selecting an uninstalled zygote script."""
from pathlib import Path
import tempfile
import unittest

from check_built_tree import property_context_collisions, zygote_configuration


class ZygoteConfigurationTest(unittest.TestCase):
    def test_duplicate_stock_vendor_camera_prefix(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            files = [root/'system/etc/selinux/plat_property_contexts',
                     root/'system_ext/etc/selinux/system_ext_property_contexts',
                     root/'product/etc/selinux/product_property_contexts', root/'vendor_contexts']
            for path in files:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('')
            entry = 'vendor.camera.aux.packagelist u:object_r:vendor_persist_camera_prop:s0\n'
            files[1].write_text(entry)
            files[3].write_text(entry)
            result = property_context_collisions(root, files[3])
            self.assertEqual(result['returncode'], 1)
            self.assertEqual(result['duplicates'][0]['property'], 'vendor.camera.aux.packagelist')
            files[1].write_text('')
            self.assertEqual(property_context_collisions(root, files[3])['returncode'], 0)

    def test_stock_vendor_selector_requires_product_override(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            vendor = root/'vendor-build.prop'
            vendor.write_text('ro.zygote=zygote64_32\n')
            init = root/'system/etc/init/hw/init.zygote64.rc'
            init.parent.mkdir(parents=True)
            init.write_text('service zygote /system/bin/app_process64 -Xzygote\n')
            binary = root/'system/bin/app_process64'
            binary.parent.mkdir(parents=True)
            binary.write_bytes(b'fixture')
            self.assertEqual(zygote_configuration(root, vendor)['returncode'], 1)
            product = root/'product/etc/build.prop'
            product.parent.mkdir(parents=True)
            product.write_text('ro.zygote=zygote64\nro.product.cpu.abilist=arm64-v8a\n'
                               'ro.product.cpu.abilist32=\nro.product.cpu.abilist64=arm64-v8a\n')
            self.assertEqual(zygote_configuration(root, vendor)['returncode'], 0)
            binary.unlink()
            result = zygote_configuration(root, vendor)
            self.assertEqual(result['missing_binaries'], ['/system/bin/app_process64'])
            self.assertEqual(result['returncode'], 1)

    def test_single_zygote_rejects_vendor_mixed_app_abis(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            vendor = root/'vendor-build.prop'
            vendor.write_text('ro.vendor.product.cpu.abilist32=armeabi-v7a,armeabi\n'
                              'ro.vendor.product.cpu.abilist64=arm64-v8a\n')
            system = root/'system/build.prop'
            system.parent.mkdir(parents=True)
            system.write_text('ro.system.product.cpu.abilist32=\nro.system.product.cpu.abilist64=arm64-v8a\n')
            init = root/'system/etc/init/hw/init.zygote64.rc'
            init.parent.mkdir(parents=True)
            init.write_text('service zygote /system/bin/app_process64 -Xzygote\n')
            binary = root/'system/bin/app_process64'
            binary.parent.mkdir(parents=True)
            binary.write_bytes(b'fixture')
            product = root/'product/etc/build.prop'
            product.parent.mkdir(parents=True)
            product.write_text('ro.zygote=zygote64\n')
            result = zygote_configuration(root, vendor)
            self.assertEqual(result['app_abis']['source'], 'vendor')
            self.assertEqual(result['returncode'], 1)
            product.write_text('ro.zygote=zygote64\nro.product.cpu.abilist=arm64-v8a\n'
                               'ro.product.cpu.abilist32=\nro.product.cpu.abilist64=arm64-v8a\n')
            result = zygote_configuration(root, vendor)
            self.assertEqual(result['app_abis']['source'], 'explicit')
            self.assertEqual(result['app_abis']['abi32'], '')
            self.assertEqual(result['returncode'], 0)


if __name__ == '__main__':
    unittest.main()
