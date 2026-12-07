# SPDX-License-Identifier: Apache-2.0
# Android 16 bring-up using the matched OS3 vendor/kernel stack.
$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/generic_system.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/handheld_system_ext.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/telephony_system_ext.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/aosp_product.mk)
$(call inherit-product, device/xiaomi/emerald/device.mk)

PRODUCT_NAME := aosp_emerald
PRODUCT_DEVICE := emerald
PRODUCT_BRAND := Redmi
PRODUCT_MODEL := 23117RA68G
PRODUCT_MANUFACTURER := Xiaomi
