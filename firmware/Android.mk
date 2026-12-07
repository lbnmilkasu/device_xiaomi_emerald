# SPDX-License-Identifier: Apache-2.0
LOCAL_PATH := $(call my-dir)

ifeq ($(TARGET_DEVICE),emerald)
include $(LOCAL_PATH)/partitions.mk
emerald_firmware_output := $(PRODUCT_OUT)/emerald-firmware-ota

define emerald_firmware_ota_image
$(emerald_firmware_output)/$(1).img: $(LOCAL_PATH)/$(strip $(2)) $(LOCAL_PATH)/manifest.json $(LOCAL_PATH)/../tools/prepare_ota_firmware.py
	@echo "Target emerald firmware image: $$@"
	$$(hide) python3 $(LOCAL_PATH)/../tools/prepare_ota_firmware.py $(LOCAL_PATH)/manifest.json $(1) $$@
INSTALLED_RADIOIMAGE_TARGET += $(emerald_firmware_output)/$(1).img
$(call declare-1p-target,$(emerald_firmware_output)/$(1).img,)
endef

$(foreach partition,$(EMERALD_FIRMWARE_PARTITIONS), \
    $(eval $(call emerald_firmware_ota_image,$(partition), \
        $(if $(filter preloader_raw,$(partition)),preloader_emerald.bin,$(partition).img))))
endif
