#!/usr/bin/env python3
"""Allow Make to package emerald's recovery fragment in hybrid builds."""
import argparse
from pathlib import Path


def enable_ramdisk_node_list(root):
    path = root / 'build/make/core/Makefile'
    source = path.read_text()
    old = '$(MKBOOTFS) -d $(TARGET_OUT) $(TARGET_VENDOR_RAMDISK_OUT) $(PRIVATE_ADDITIONAL_DIR)'
    new = '$(MKBOOTFS) $(PRIVATE_MKBOOTFS_ARGS) -d $(TARGET_OUT) $(TARGET_VENDOR_RAMDISK_OUT) $(PRIVATE_ADDITIONAL_DIR)'
    if new in source:
        print('Vendor ramdisk mkbootfs arguments already supported')
        return
    if source.count(old) != 1:
        raise SystemExit('Unexpected vendor ramdisk rule: review mkbootfs node-list support')
    path.write_text(source.replace(old, new, 1))
    print('Enabled per-target vendor ramdisk mkbootfs arguments')


def enable_target_files_generic_ramdisk(root):
    path = root / 'build/make/core/Makefile'
    source = path.read_text()
    anchor = '$(TARGET_VENDOR_RAMDISK_OUT),$(zip_root)/VENDOR_BOOT/RAMDISK)'
    addition = '''ifeq ($(EMERALD_VENDOR_RAMDISK_INCLUDE_GENERIC),true)
\t$(call package_files-copy-root, $(TARGET_RAMDISK_OUT),$(zip_root)/VENDOR_BOOT/RAMDISK)
\tcp $(RAMDISK_NODE_LIST) $(zip_root)/VENDOR_BOOT/ramdisk_node_list
endif
'''
    if addition not in source:
        if source.count(anchor) != 1:
            raise SystemExit('Unexpected target_files vendor ramdisk rule')
        end = source.index('\n', source.index(anchor)) + 1
        path.write_text(source[:end] + addition + source[end:])
    source = path.read_text()
    anchor = '\t$(call fs_config,$(zip_root)/VENDOR_BOOT/RAMDISK,) > $(zip_root)/META/vendor_boot_filesystem_config.txt'
    addition = '''
ifeq ($(EMERALD_VENDOR_RAMDISK_INCLUDE_GENERIC),true)
\tprintf '%s\\n' 'dev/null 0 0 644 capabilities=0x0' 'dev/console 0 0 644 capabilities=0x0' 'dev/urandom 0 0 644 capabilities=0x0' 'dev/kmsg 0 0 644 capabilities=0x0' >> $(zip_root)/META/vendor_boot_filesystem_config.txt
endif'''
    if addition not in source:
        if source.count(anchor) != 1:
            raise SystemExit('Unexpected target_files vendor ramdisk fs_config rule')
        path.write_text(source.replace(anchor, anchor + addition, 1))
    path = root / 'build/make/tools/releasetools/common.py'
    source = path.read_text()
    anchor = '  ramdisk_img = _MakeRamdisk(sourcedir, fs_config_file=fs_config_file, ramdisk_format=ramdisk_format)'
    replacement = '''  # Optional per-vendor-ramdisk node list for devices without a boot ramdisk.
  vendor_node_list = os.path.join(sourcedir, "ramdisk_node_list")
  ramdisk_img = _MakeRamdisk(sourcedir, fs_config_file=fs_config_file,
                             dev_node_file=vendor_node_list,
                             ramdisk_format=ramdisk_format)'''
    if replacement not in source:
        if source.count(anchor) != 1:
            raise SystemExit('Unexpected releasetools vendor ramdisk rule')
        path.write_text(source.replace(anchor, replacement, 1))
    print('Enabled complete generic ramdisk in target_files and OTA repacking')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('android_root', type=Path)
    args = parser.parse_args()
    enable_ramdisk_node_list(args.android_root)
    enable_target_files_generic_ramdisk(args.android_root)
    path = args.android_root / 'build/soong/fsgen/boot_imgs.go'
    source = path.read_text()
    error = '\t\tctx.ModuleErrorf("Multiple vendor ramdisk fragments is currently not supported in soong only builds")\n'
    replacement = '''\t\t// In a hybrid build, Make packages custom vendor ramdisk fragments.
\t\tif !ctx.Config().KatiEnabled() {
'''+ '\t'+error + '''\t\t}
\t\treturn false
'''
    if replacement in source:
        print('Vendor ramdisk Make support already applied')
        return
    if error not in source:
        print('Soong does not have the affected vendor ramdisk restriction')
        return
    if source.count(error) != 1:
        raise SystemExit('Unexpected fsgen source: review the vendor ramdisk build rules')
    path.write_text(source.replace(error, replacement, 1))
    print('Allowed Make to package custom vendor ramdisk fragments')


if __name__ == '__main__':
    main()
