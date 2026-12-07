# SPDX-License-Identifier: Apache-2.0
LOCAL_PATH := $(call my-dir)

ifeq ($(TARGET_DEVICE),emerald)
# The stock boot image contains no generic ramdisk. Merge the COMPLETE
# source-built generic ramdisk into PLATFORM, including its empty mount-point
# directories. Copying init alone makes first-stage proc/sysfs/tmpfs mounts fail.
# Android's vendor ramdisk rule already supports this additional mkbootfs input;
# BOARD_INCLUDE_RECOVERY_RAMDISK_IN_VENDOR_BOOT leaves it free for normal boot.
emerald_platform_ramdisk := $(call intermediates-dir-for,PACKAGING,vendor_boot)/vendor_ramdisk.cpio.lz4
$(emerald_platform_ramdisk): PRIVATE_ADDITIONAL_DIR := $(TARGET_RAMDISK_OUT)
# mkbootfs creates early /dev character nodes from this list; they do not exist
# in the staging directory. Match the generic ramdisk's native packaging rule.
$(emerald_platform_ramdisk): PRIVATE_MKBOOTFS_ARGS := -n $(RAMDISK_NODE_LIST)
$(emerald_platform_ramdisk): $(PRODUCT_OUT)/ramdisk.img
endif
