# SPDX-License-Identifier: Apache-2.0
# LineageOS 23.2 device product using the pinned OS3 vendor/kernel stack.
$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/full_base_telephony.mk)
$(call inherit-product, vendor/lineage/config/common_full_phone.mk)
$(call inherit-product, device/xiaomi/emerald/device.mk)

# Root-product entries precede inherited Lineage defaults during product import.
# This preserves the device's physical status bar geometry across ROM bases.
PRODUCT_PACKAGE_OVERLAYS := device/xiaomi/emerald/overlays $(filter-out device/xiaomi/emerald/overlays,$(PRODUCT_PACKAGE_OVERLAYS))

PRODUCT_NAME := lineage_emerald
PRODUCT_DEVICE := emerald
PRODUCT_BRAND := Redmi
PRODUCT_MODEL := 23117RA68G
PRODUCT_MANUFACTURER := Xiaomi

# Match the retail OS3 Android 16 identity used by the pinned vendor stack.
PRODUCT_SYSTEM_DEVICE := emerald
PRODUCT_SYSTEM_NAME := emerald_global

PRODUCT_BRAND_FOR_ATTESTATION := $(PRODUCT_BRAND)
PRODUCT_DEVICE_FOR_ATTESTATION := $(PRODUCT_DEVICE)
PRODUCT_MODEL_FOR_ATTESTATION := $(PRODUCT_MODEL)
PRODUCT_NAME_FOR_ATTESTATION := emerald_global
PRODUCT_MANUFACTURER_FOR_ATTESTATION := $(PRODUCT_MANUFACTURER)

PRODUCT_GMS_CLIENTID_BASE := android-xiaomi

PRODUCT_BUILD_PROP_OVERRIDES += \
    BuildFingerprint=Redmi/emerald_global/emerald:16/BP2A.250605.031.A3/OS3.0.302.0.WNFMIXM:user/release-keys \
    DeviceName=$(PRODUCT_SYSTEM_DEVICE) \
    DeviceProduct=$(PRODUCT_SYSTEM_NAME) \
    SystemDevice=$(PRODUCT_SYSTEM_DEVICE) \
    SystemName=$(PRODUCT_SYSTEM_NAME)
