# SPDX-License-Identifier: Apache-2.0
DEVICE_PATH := device/xiaomi/emerald
KERNEL_PATH := device/xiaomi/emerald-kernel

# Consumed by the reviewed frameworks/native SF patch; other products leave it off.
SOONG_CONFIG_NAMESPACES += emerald
SOONG_CONFIG_emerald += mtk_sf_ext
SOONG_CONFIG_emerald_mtk_sf_ext := true

TARGET_ARCH := arm64
TARGET_ARCH_VARIANT := armv8-2a-dotprod
TARGET_CPU_ABI := arm64-v8a
TARGET_CPU_VARIANT := generic
TARGET_CPU_VARIANT_RUNTIME := cortex-a76
# OS3 still starts 32-bit IMS and MediaTek codec services. Keep native 32-bit
# runtime libraries while the app zygote remains 64-bit only.
TARGET_2ND_ARCH := arm
TARGET_2ND_ARCH_VARIANT := armv8-2a
TARGET_2ND_CPU_ABI := armeabi-v7a
TARGET_2ND_CPU_ABI2 := armeabi
TARGET_2ND_CPU_VARIANT := cortex-a55
TARGET_BOARD_PLATFORM := mt6789
TARGET_BOOTLOADER_BOARD_NAME := emerald
TARGET_NO_BOOTLOADER := true

# Logical UI density for the 1080x2400 emerald panel.
TARGET_SCREEN_DENSITY := 420

# Property files preserve multiword values without Make-list escaping.
TARGET_SYSTEM_PROP += $(DEVICE_PATH)/system.prop

# Preserve the working OS3 kernel; rebuild vendor_boot with ROM recovery.
TARGET_NO_KERNEL := true
BOARD_BOOT_HEADER_VERSION := 4
BOARD_KERNEL_PAGESIZE := 4096
BOARD_USES_GENERIC_KERNEL_IMAGE := true
BOARD_BOOTIMAGE_PARTITION_SIZE := 67108864
BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE := 67108864
BOARD_DTBOIMG_PARTITION_SIZE := 8388608
BOARD_PREBUILT_BOOTIMAGE := $(KERNEL_PATH)/boot.img
BOARD_PREBUILT_DTBOIMAGE := $(KERNEL_PATH)/dtbo.img
include $(DEVICE_PATH)/BoardConfigRecovery.mk

# Measured from the OS3 super image's LP metadata, not copied from OS2.
BOARD_SUPER_PARTITION_SIZE := 7516192768
BOARD_SUPER_PARTITION_GROUPS := mtk_dynamic_partitions
BOARD_MTK_DYNAMIC_PARTITIONS_SIZE := 7505707008
BOARD_MTK_DYNAMIC_PARTITIONS_PARTITION_LIST := \
    system system_ext product vendor vendor_dlkm system_dlkm odm_dlkm
BOARD_FLASH_BLOCK_SIZE := 262144
BOARD_USES_METADATA_PARTITION := true
TARGET_USERIMAGES_USE_F2FS := true

TARGET_COPY_OUT_SYSTEM_EXT := system_ext
TARGET_COPY_OUT_PRODUCT := product
TARGET_COPY_OUT_VENDOR := vendor
TARGET_COPY_OUT_VENDOR_DLKM := vendor_dlkm
TARGET_COPY_OUT_SYSTEM_DLKM := system_dlkm
TARGET_COPY_OUT_ODM_DLKM := odm_dlkm
BOARD_USES_VENDOR_DLKMIMAGE := true
BOARD_USES_SYSTEM_DLKMIMAGE := true
BOARD_USES_ODM_DLKMIMAGE := true
# Install the complete OS3 module sets; modules.load selects the boot subset.
BOARD_VENDOR_KERNEL_MODULES := $(sort $(wildcard $(KERNEL_PATH)/modules_vendor_dlkm/*.ko))
BOARD_VENDOR_KERNEL_MODULES_LOAD := $(strip $(shell cat $(KERNEL_PATH)/modules_vendor_dlkm/modules.load))
BOARD_DO_NOT_STRIP_VENDOR_MODULES := true
BOARD_SYSTEM_KERNEL_MODULES := $(sort $(wildcard $(KERNEL_PATH)/modules_system_dlkm/*.ko))
BOARD_SYSTEM_KERNEL_MODULES_LOAD := $(strip $(shell cat $(KERNEL_PATH)/modules_system_dlkm/modules.load))
# OS3 odm_dlkm contains partition metadata only.
BOARD_SYSTEMIMAGE_FILE_SYSTEM_TYPE := erofs
BOARD_SYSTEM_EXTIMAGE_FILE_SYSTEM_TYPE := erofs
BOARD_PRODUCTIMAGE_FILE_SYSTEM_TYPE := erofs
BOARD_VENDORIMAGE_FILE_SYSTEM_TYPE := erofs
BOARD_VENDOR_DLKMIMAGE_FILE_SYSTEM_TYPE := erofs
BOARD_SYSTEM_DLKMIMAGE_FILE_SYSTEM_TYPE := erofs
BOARD_ODM_DLKMIMAGE_FILE_SYSTEM_TYPE := erofs
BOARD_VENDOR_DLKMIMAGE_EROFS_COMPRESSOR := lz4hc
BOARD_SYSTEM_DLKMIMAGE_EROFS_COMPRESSOR := lz4hc
BOARD_ODM_DLKMIMAGE_EROFS_COMPRESSOR := lz4hc
BOARD_SYSTEMIMAGE_PARTITION_RESERVED_SIZE := 134217728
BOARD_SYSTEM_EXTIMAGE_PARTITION_RESERVED_SIZE := 67108864
BOARD_PRODUCTIMAGE_PARTITION_RESERVED_SIZE := 67108864

# Fail VINTF validation if this stock vendor stack cannot be satisfied.
DEVICE_MANIFEST_FILE := \
    vendor/xiaomi/emerald/proprietary/vendor/etc/vintf/manifest.xml \
    $(sort $(wildcard vendor/xiaomi/emerald/proprietary/vendor/etc/vintf/manifest/*.xml))
DEVICE_MATRIX_FILE := vendor/xiaomi/emerald/proprietary/vendor/etc/vintf/compatibility_matrix.xml
DEVICE_FRAMEWORK_COMPATIBILITY_MATRIX_FILE := $(DEVICE_PATH)/framework_compatibility_matrix.xml

# Source declarations and labels reconstructed from OS3 system_ext policy.
# AOSP regenerates the exported ABI mapping and retains neverallow checks.
SYSTEM_EXT_PUBLIC_SEPOLICY_DIRS += $(DEVICE_PATH)/sepolicy/public
SYSTEM_EXT_PRIVATE_SEPOLICY_DIRS += $(DEVICE_PATH)/sepolicy/private
BOARD_VENDOR_SEPOLICY_DIRS += $(DEVICE_PATH)/sepolicy/vendor
ifneq ($(wildcard device/lineage/sepolicy/common/private/file.te),)
# The accompanying Lineage policy patch preserves this stock public ABI type
# and adds Lineage's extra classification without declaring the type twice.
BOARD_SEPOLICY_M4DEFS += emerald_stock_policy_abi=true
endif
# Android 17 selects the platform policy and GenFS versions from BOARD_API_LEVEL.
# The OS3 prebuilt vendor policy loads through the 202504 compatibility mappings.
# Extract release/config from BOARD_PREBUILT_BOOTIMAGE. A manual version
# together with this prebuilt path creates duplicate Kati output commands.

BOARD_AVB_ENABLE := true
BOARD_AVB_ALGORITHM := SHA256_RSA4096
BOARD_AVB_KEY_PATH := external/avb/test/data/testkey_rsa4096.pem
BOARD_AVB_ROLLBACK_INDEX := 0
BOARD_AVB_VBMETA_SYSTEM := system system_ext product system_dlkm
BOARD_AVB_VBMETA_SYSTEM_ALGORITHM := SHA256_RSA2048
BOARD_AVB_VBMETA_SYSTEM_KEY_PATH := external/avb/test/data/testkey_rsa2048.pem
BOARD_AVB_VBMETA_SYSTEM_ROLLBACK_INDEX := 0
BOARD_AVB_VBMETA_SYSTEM_ROLLBACK_INDEX_LOCATION := 1
BOARD_AVB_VBMETA_VENDOR := vendor vendor_dlkm odm_dlkm
BOARD_AVB_VBMETA_VENDOR_ALGORITHM := SHA256_RSA2048
BOARD_AVB_VBMETA_VENDOR_KEY_PATH := external/avb/test/data/testkey_rsa2048.pem
BOARD_AVB_VBMETA_VENDOR_ROLLBACK_INDEX := 0
BOARD_AVB_VBMETA_VENDOR_ROLLBACK_INDEX_LOCATION := 2
BOARD_AVB_VENDOR_DLKM_ADD_HASHTREE_FOOTER_ARGS += --hash_algorithm sha256
BOARD_AVB_SYSTEM_DLKM_ADD_HASHTREE_FOOTER_ARGS += --hash_algorithm sha256
BOARD_AVB_ODM_DLKM_ADD_HASHTREE_FOOTER_ARGS += --hash_algorithm sha256

include vendor/xiaomi/emerald/BoardConfigVendor.mk
