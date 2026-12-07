# SPDX-License-Identifier: Apache-2.0
# Header v4, using the exact physical addresses recorded from OS3 vendor_boot.
BOARD_KERNEL_BASE := 0x00000000
# The build appends the bootconfig token when BOARD_BOOTCONFIG is populated.
BOARD_KERNEL_CMDLINE := bootopt=64S3,32N2,64N2
BOARD_MKBOOTIMG_ARGS += --header_version $(BOARD_BOOT_HEADER_VERSION)
BOARD_MKBOOTIMG_ARGS += --kernel_offset 0x40000000
BOARD_MKBOOTIMG_ARGS += --ramdisk_offset 0x66f00000
BOARD_MKBOOTIMG_ARGS += --tags_offset 0x47c80000
BOARD_MKBOOTIMG_ARGS += --dtb_offset 0x47c80000
BOARD_BOOTCONFIG := kernel.rcu_nocbs=all
BOARD_BOOTCONFIG += kernel.rcutree.enable_rcu_lazy=1
BOARD_BOOTCONFIG += kernel.rcupdate.rcu_cpu_stall_cputime=1
BOARD_INCLUDE_DTB_IN_BOOTIMG := true
BOARD_RAMDISK_USE_LZ4 := true

# Use Android's kernel-module rules rather than PRODUCT_COPY_FILES ELF copies.
# Preserve the signed .ko bytes; depmod regenerates metadata for this ramdisk.
BOARD_DO_NOT_STRIP_VENDOR_RAMDISK_MODULES := true
BOARD_VENDOR_RAMDISK_KERNEL_MODULES := $(sort $(wildcard $(KERNEL_PATH)/modules_ramdisk/*.ko))
BOARD_VENDOR_RAMDISK_KERNEL_MODULES_LOAD := $(strip $(shell cat $(KERNEL_PATH)/modules_ramdisk/modules.load))
# metis triggers a scheduler use-after-free in the source recovery environment.
BOARD_VENDOR_RAMDISK_RECOVERY_KERNEL_MODULES_LOAD := $(strip $(shell cat $(DEVICE_PATH)/recovery/modules.load.recovery))

# boot.img has no generic ramdisk. Install the static first-stage init in
# PLATFORM and keep recovery resources exclusively in the RECOVERY fragment.
# AOSP detects recovery from /system/bin/recovery; sharing that file with
# PLATFORM incorrectly selects recovery during a normal boot on this LK.
BOARD_MOVE_RECOVERY_RESOURCES_TO_VENDOR_BOOT := true
BOARD_INCLUDE_RECOVERY_RAMDISK_IN_VENDOR_BOOT := true
# Carry the same complete PLATFORM ramdisk into target_files/OTA repacking.
EMERALD_VENDOR_RAMDISK_INCLUDE_GENERIC := true
TARGET_RECOVERY_FSTAB := $(DEVICE_PATH)/recovery/fstab.mt6789
TARGET_RECOVERY_PIXEL_FORMAT := BGRA_8888
