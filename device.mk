# SPDX-License-Identifier: Apache-2.0
$(call inherit-product, $(SRC_TARGET_DIR)/product/emulated_storage.mk)
$(call inherit-product, frameworks/native/build/phone-xhdpi-6144-dalvik-heap.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/virtual_ab_ota/vabc_features.mk)
$(call inherit-product, vendor/xiaomi/emerald/emerald-vendor.mk)

# The root product declares this path once, ahead of inherited ROM overlays.
PRODUCT_ENFORCE_RRO_EXCLUDED_OVERLAYS += device/xiaomi/emerald/overlays

# Marker consumed by the matching libfstab patch; independent of ROM branding.
PRODUCT_COPY_FILES += \
    device/xiaomi/emerald/configs/disable-mi-ext-overlays:$(TARGET_COPY_OUT_SYSTEM)/etc/emerald/disable-mi-ext-overlays

PRODUCT_COPY_FILES += \
    device/xiaomi/emerald/configs/ueventd.emerald.rc:$(TARGET_COPY_OUT_SYSTEM)/etc/ueventd.emerald.rc

PRODUCT_COPY_FILES += \
    device/xiaomi/emerald/configs/enable-os3-fod-engine:$(TARGET_COPY_OUT_SYSTEM)/etc/emerald/enable-os3-fod-engine

# Allow the framework to reuse the OS3 vibrator HAL.
PRODUCT_COPY_FILES += \
    device/xiaomi/emerald/configs/use-os3-vibratorfeature:$(TARGET_COPY_OUT_SYSTEM)/etc/emerald/use-os3-vibratorfeature

ifneq ($(filter userdebug eng,$(TARGET_BUILD_VARIANT)),)
PRODUCT_COPY_FILES += \
    device/xiaomi/emerald/configs/emerald-adb-debug.rc:$(TARGET_COPY_OUT_SYSTEM)/etc/init/emerald-adb-debug.rc
PRODUCT_PRODUCT_PROPERTIES += ro.adb.secure=1
# An optional build-local public key is never part of the published device tree.
PRODUCT_ADB_KEYS += $(wildcard device/xiaomi/emerald/build-local/adbkey.pub)
endif
PRODUCT_PACKAGES += emerald-mbrain-service emerald-mbrain-framework-manifest
PRODUCT_PACKAGES += XiaomiParts emerald-parts-init
# The stock vendor RRO overrides the framework's compiled Doze component.
PRODUCT_PACKAGES += EmeraldAodFrameworkOverlay
PRODUCT_SYSTEM_SERVER_JARS += platform:emerald-mbrain-service
PRODUCT_PACKAGES_DEBUG += emerald-mtk-service-probe

PRODUCT_USE_DYNAMIC_PARTITIONS := true
PRODUCT_BUILD_VENDOR_DLKM_IMAGE := true
PRODUCT_BUILD_SYSTEM_DLKM_IMAGE := true
PRODUCT_BUILD_ODM_DLKM_IMAGE := true
PRODUCT_VIRTUAL_AB_COMPRESSION_METHOD := lz4
AB_OTA_UPDATER := true
# Keep OTA generation available across compatible Lineage-based ROMs.
PRODUCT_BUILD_GENERIC_OTA_PACKAGE := true
$(call inherit-product, device/xiaomi/emerald/recovery/recovery.mk)
# Enable ramdisk rules/compression for source-built vendor_boot and recovery.
# The prebuilt boot.img still contains only the unchanged OS3 kernel.
PRODUCT_BUILD_RAMDISK_IMAGE := true
PRODUCT_BUILD_DEBUG_BOOT_IMAGE := false
PRODUCT_BUILD_DEBUG_VENDOR_BOOT_IMAGE := false
# Build vendor from individual OS3 files and vendor_boot with the ROM recovery.
# Firmware images come from the matching stock OS3 release.
AB_OTA_PARTITIONS := \
    boot \
    vendor_boot \
    dtbo \
    system \
    system_ext \
    product \
    vendor \
    vendor_dlkm \
    odm_dlkm \
    system_dlkm \
    vbmeta \
    vbmeta_system \
    vbmeta_vendor

include device/xiaomi/emerald/firmware/partitions.mk
AB_OTA_PARTITIONS += $(EMERALD_FIRMWARE_PARTITIONS)

PRODUCT_PACKAGES += update_engine update_verifier
PRODUCT_PACKAGES += charger
# Stock ELF files also depend on platform libraries outside the vendor partition.
# Request their platform implementations explicitly for both native ABIs.
EMERALD_PLATFORM_SHARED_LIBRARIES := \
    libandroid_net libapexsupport libbinder_ndk libEGL libft2 \
    libGLESv1_CM libGLESv2 libGLESv3 liblog libmediandk \
    libnativewindow libselinux libsync libvndksupport
PRODUCT_PACKAGES += $(foreach lib,$(EMERALD_PLATFORM_SHARED_LIBRARIES),$(lib) $(lib):32)
PRODUCT_ENFORCE_VINTF_MANIFEST := true
PRODUCT_OTA_ENFORCE_VINTF_KERNEL_REQUIREMENTS := true
# Hardware launched on Android 13. Do not change this to the kernel API level.
PRODUCT_SHIPPING_API_LEVEL := 33
VENDOR_SECURITY_PATCH := 2026-02-01
BOOT_SECURITY_PATCH := 2026-02-01
PRODUCT_MAX_PAGE_SIZE_SUPPORTED := 4096
PRODUCT_NO_BIONIC_PAGE_SIZE_MACRO := true
PRODUCT_AAPT_CONFIG := normal
PRODUCT_AAPT_PREF_CONFIG := xxhdpi
# Product properties load after the pinned OS3 vendor (which exports 480).
PRODUCT_PRODUCT_PROPERTIES += ro.sf.lcd_density=420
# OS3 vendor/build.prop exports zygote64_32, but this product intentionally
# inherits core_64_bit_only.mk and installs init.zygote64.rc. Product properties
# load after vendor properties in init, so keep the selector aligned with the
# shipped init script. Native 32-bit vendor services remain supported.
PRODUCT_PRODUCT_PROPERTIES += ro.zygote=zygote64
# init otherwise derives app ABIs from ro.vendor.product.cpu.*, ahead of
# ro.system.product.cpu.*. Advertising both ABIs with only zygote64 makes
# forkSystemServer wait forever for the absent zygote_secondary socket.
PRODUCT_PRODUCT_PROPERTIES += \
    ro.product.cpu.abilist=arm64-v8a \
    ro.product.cpu.abilist32= \
    ro.product.cpu.abilist64=arm64-v8a

# No OS2 blobs, fingerprint spoofing, or old MTK HAL services are inherited.
