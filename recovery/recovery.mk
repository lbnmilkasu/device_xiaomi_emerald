# SPDX-License-Identifier: Apache-2.0
PRODUCT_BUILD_VENDOR_BOOT_IMAGE := true
PRODUCT_PACKAGES += \
    emerald_create_pl_dev \
    android.hardware.boot-service.default_recovery \
    android.hardware.fastboot-service.example_recovery \
    android.hardware.health-service.example_recovery \
    fastbootd \
    snapuserd.recovery \
    snapuserd.vendor_ramdisk \
    update_engine_sideload

PRODUCT_COPY_FILES += \
    device/xiaomi/emerald-kernel/dtb.img:dtb.img \
    device/xiaomi/emerald/recovery/init.recovery.mt6789.rc:recovery/root/init.recovery.mt6789.rc \
    device/xiaomi/emerald/recovery/fstab.mt6789:$(TARGET_COPY_OUT_VENDOR_RAMDISK)/first_stage_ramdisk/fstab.mt6789

