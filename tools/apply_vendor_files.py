#!/usr/bin/env python3
"""Use emerald's per-file vendor inputs for vendorimage and OTA reconstruction."""
import argparse
from pathlib import Path


def transform(source, changes):
    for old, new in changes:
        if new in source:
            continue
        if source.count(old) != 1:
            raise ValueError(f'Unrecognized Android build rule: {old}')
        source = source.replace(old, new)
    return source


def apply(root):
    makefile = root / 'build/make/core/Makefile'
    image = root / 'build/make/tools/releasetools/build_image.py'
    stamp = '$(EMERALD_VENDOR_STAMP)'
    selected = '$(if $(EMERALD_VENDOR_FILESYSTEM),$(EMERALD_VENDOR_STAGE),$(TARGET_OUT_VENDOR))'
    odm = '$(if $(EMERALD_VENDOR_FILESYSTEM),$(EMERALD_VENDOR_STAGE)/odm,$(TARGET_OUT_ODM))'
    props = '$(call generate-image-prop-dictionary, $(vendorimage_intermediates)/vendor_image_info.txt,vendor,skip_fsck=true)'
    info = '\t$(hide) cp $(INSTALLED_MISC_INFO_TARGET) $(zip_root)/META/misc_info.txt'
    config = '\t$(hide) $(call fs_config,$(zip_root)/VENDOR,vendor/) > $(zip_root)/META/vendor_filesystem_config.txt'
    changes = [
        ('ifdef BUILDING_VENDOR_IMAGE\nINTERNAL_VENDORIMAGE_FILES :=',
         'ifdef BUILDING_VENDOR_IMAGE\nifdef EMERALD_VENDOR_FILESYSTEM\n'
         'include vendor/xiaomi/emerald/vendor-image.mk\nendif\nINTERNAL_VENDORIMAGE_FILES :='),
        ('$(FILESLIST) $(TARGET_OUT_VENDOR) >', '$(FILESLIST) ' + selected + ' >'),
        ('  ' + props, '  ' + props + '\n  $(if $(EMERALD_VENDOR_FILESYSTEM),'
         'echo "vendor_fs_config=$(EMERALD_VENDOR_CONFIG)" >> $(vendorimage_intermediates)/vendor_image_info.txt)'),
        ('$(if $(BUILD_BROKEN_INCORRECT_PARTITION_IMAGES),,--input-directory-filter-file $(vendorimage_intermediates)',
         '$(if $(or $(EMERALD_VENDOR_FILESYSTEM),$(BUILD_BROKEN_INCORRECT_PARTITION_IMAGES)),,--input-directory-filter-file $(vendorimage_intermediates)'),
        ('$(TARGET_OUT_VENDOR) $(vendorimage_intermediates)/vendor_image_info.txt',
         selected + ' $(vendorimage_intermediates)/vendor_image_info.txt'),
        ('$(BUILT_TARGET_FILES_DIR): $(INTERNAL_VENDORIMAGE_FILES)',
         '$(BUILT_TARGET_FILES_DIR): $(INTERNAL_VENDORIMAGE_FILES) ' + stamp),
        ('$(TARGET_OUT_VENDOR),$(zip_root)/VENDOR)', selected + ',$(zip_root)/VENDOR)'),
        ('    $(apex_files)\n\t@echo "Extracting apexes..."',
         '    $(apex_files) ' + stamp + '\n\t@echo "Extracting apexes..."'),
        ('--vendor_path $(TARGET_OUT_VENDOR)', '--vendor_path ' + selected),
        ('--odm_path $(TARGET_OUT_ODM)', '--odm_path ' + odm),
        ('--check-one --dirmap /vendor:$(TARGET_OUT_VENDOR)', '--check-one --dirmap /vendor:' + selected),
        ('  --dirmap /vendor:$(TARGET_OUT_VENDOR)', '  --dirmap /vendor:' + selected),
        ('  --dirmap /odm:$(TARGET_OUT_ODM)', '  --dirmap /odm:' + odm),
        (config, 'ifdef EMERALD_VENDOR_FILESYSTEM\n\t$(hide) cp $(EMERALD_VENDOR_CONFIG) '
         '$(zip_root)/META/vendor_filesystem_config.txt\nelse\n' + config + '\nendif'),
        (info, info + '\nifdef EMERALD_VENDOR_FILESYSTEM\n\t$(hide) cp $(EMERALD_VENDOR_FC) '
         '$(zip_root)/META/\nendif'),
        ('$(1)_selinux_fc=$(SELINUX_FC)', '$(1)_selinux_fc=$(if $(and $(filter vendor,$(1)),'
         '$(EMERALD_VENDOR_FILESYSTEM)),$(EMERALD_VENDOR_FILESYSTEM)/emerald_vendor_file_contexts,$(SELINUX_FC))'),
    ]
    # Direct vendorimage uses the same canned permissions as add_img_to_target_files.
    prop = '(False, "{}_selinux_fc", "selinux_fc"),'
    updates = [(makefile, transform(makefile.read_text(), changes)),
               (image, transform(image.read_text(), [(prop, prop + '\n      (False, "{}_fs_config", "fs_config"),')]))]
    for path, source in updates:
        if path.read_text() != source:
            path.write_text(source, newline='\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('android_root', type=Path)
    apply(parser.parse_args().android_root)
