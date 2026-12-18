# Redmi Note 13 Pro 4G / POCO M6 Pro (emerald) — Android 16

The `test-lineage-23.2` branch targets LineageOS 23.2 and compatible Android 16 ROMs.
It keeps the `lineage_emerald` product and builds `vendor.img` from individual
OS3 files. Android also builds `vendor_dlkm.img`, `system_dlkm.img` and
`odm_dlkm.img` from the kernel module sets and partition metadata.

## Pinned stock base

- Firmware: `OS3.0.302.0.WNFMIXM_16.0`, platform `mt6789`.
- Kernel: `6.12.30-android16-5-g6e872b4863d6-ab13847919-4k`, 4 KiB pages.
- Kernel and modules are stock prebuilts, not a kernel source release.
- App zygote: 64-bit only. Native 32-bit vendor clients retain their libraries.
- Screen density: 420; device cutout, status-bar and rounded-corner overlays.

## Matching trees

Run these commands from the root of a synced Android 16 checkout. The device
branch pairs with `test` for vendor and `lineage-23.2-k6.12` for the kernel.

```sh
git lfs install
git clone -b test-lineage-23.2 https://github.com/lbnmilkasu/device_xiaomi_emerald.git device/xiaomi/emerald
git clone -b lineage-23.2-k6.12 https://github.com/lbnmilkasu/device_xiaomi_emerald-kernel device/xiaomi/emerald-kernel
git clone -b test https://github.com/lbnmilkasu/vendor_xiaomi_emerald vendor/xiaomi/emerald
```

Run `git lfs pull` in each checkout if LFS download was skipped. Keep the ROM's
compatible MediaTek/Xiaomi hardware, IMS and sepolicy dependencies.

The vendor tree supplies VINTF files under `proprietary/vendor/etc/vintf` and
filesystem metadata under `filesystem/`. See the [vendor build notes](https://github.com/lbnmilkasu/vendor_xiaomi_emerald/blob/test/README.md)
for extraction and image verification. Run these checks from the Android root
before editing the stock inputs.

```sh
python3 device/xiaomi/emerald/tools/vendor_blobs.py verify --stock
python3 device/xiaomi/emerald/tools/verify_stock.py
```

## Build

```sh
bash device/xiaomi/emerald/tools/build_lineage_release.sh
```

The runner defaults to `lineage_emerald-bp4a-userdebug`. Set `EMERALD_RELEASE`,
`EMERALD_PRODUCT` or `EMERALD_JOBS` for a compatible checkout as needed. It applies
the device-scoped framework, libfstab, Soong and OTA packaging helpers before
building, checks stock hashes and ramdisk completeness, then builds `bacon`.
Do not skip these helpers and assume a plain lunch/m invocation is equivalent.
The more restrictive diagnostic runner is documented in [BRINGUP.md](BRINGUP.md).

## Fixes included

- Source MTK SF/Java extension providers; advanced OEM features remain partial.
- libgui BLAST initialization fix and AOSP-readable framework resource labels.
- Marker-gated removal of HyperOS `mi_ext`/Pangu overlay mounts.
- Correct app ABI/zygote properties and OS3 product/attestation identity fields.
- Source recovery inside header-v4 `vendor_boot`, with separate PLATFORM and
  RECOVERY fragments. PLATFORM includes the complete static first-stage ramdisk,
  empty mount points and character devices; OTA repacking preserves them.
- Unix line endings for fstab/init inputs; correct A/B mount flags.
- Recovery misc labels, USB configuration and preloader device-mapper service.
- Recovery load list excludes the observed crashing metis scheduler extensions;
  original signed module bytes and the normal-boot load list are retained.
- Eleven pinned OS3 firmware images included in the OTA payload.

Optional local ADB authorization belongs only in `build-local/adbkey.pub`.
That directory is ignored and no host authorization key is published. Normal
USB debugging remains authenticated.

## Validation and limits

Axion 2.9 NOESIS completed both VANILLA and GMS builds on 2026-12-18 with
the per-file vendor configuration. OTA payload inspection and handset boot
tests are still pending for these builds. The results below apply to the
earlier `lineage-23.2-k6.12` configuration with prebuilt vendor images.

### Earlier validation

The corrected images booted AOSP on the handset; normal boot on slot B with the
corrected recovery and matching `vbmeta_system` succeeded, followed by a manual
return to recovery. Earlier recovery revisions passed fastbootd and sideload.
These results do not establish all hardware functionality or every A/B update.

The final trial OTA built successfully. Its actual payload was checked for all
11 firmware images, corrected ramdisk contents and metadata, OS3 identity,
libgui/mi_ext/display fixes, partition hashes, and the complete AVB chain and
hashtrees. This newly packaged full OTA still needs handset installation testing.
Do not mix system images and vbmeta files from different builds: a mismatched
`vbmeta_system` caused the observed dm-verity reboot loop.

Standard build policy checks pass. The separate strict combined stock-vendor
SELinux audit still reports 22 known assertion failures; they are not disabled.
Calls/data/IMS, cameras, audio, wireless, biometrics, encryption, suspend and
long-term stability need a complete device test pass. Attestation identity
properties do not guarantee Play Integrity results.

See [recovery/README.md](recovery/README.md), [BRINGUP.md](BRINGUP.md) and
[framework-services/README.md](framework-services/README.md) for implementation
notes and remaining work. Do not relock the bootloader with development images.
