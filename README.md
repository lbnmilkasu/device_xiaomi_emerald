# Redmi Note 13 Pro 4G / POCO M6 Pro (emerald) — Android 17 bring-up

`test-lineage-24.0` targets LineageOS 24.0 and compatible Android 17 ROMs.
The product is `lineage_emerald`. Android builds `vendor.img` from individual
OS3 inputs and generates `vendor_dlkm`, `system_dlkm` and `odm_dlkm` using
the matching kernel modules and partition metadata.

## Pinned stock base

- Firmware: `OS3.0.302.0.WNFMIXM_16.0`, platform `mt6789`.
- Kernel: `6.12.30-android16-5-g6e872b4863d6-ab13847919-4k`, 4 KiB pages.
- Kernel and modules are stock prebuilts, not a kernel source release.
- App zygote: 64-bit only. Native 32-bit vendor clients retain their libraries.
- Screen density: 420; device cutout, status-bar and rounded-corner overlays.

## Download the three matching trees

Git LFS is required. Do not use GitHub's source ZIP as a substitute for LFS files.
Run these commands from the root of the synced Android 17 checkout.

```sh
git lfs install
git clone -b test-lineage-24.0 https://github.com/lbnmilkasu/device_xiaomi_emerald device/xiaomi/emerald
git clone -b lineage-23.2-k6.12 https://github.com/lbnmilkasu/device_xiaomi_emerald-kernel device/xiaomi/emerald-kernel
git clone -b test https://github.com/lbnmilkasu/vendor_xiaomi_emerald vendor/xiaomi/emerald
```

Run `git lfs pull` inside each checkout if LFS download was skipped. Use
`lineage-23.2-k6.12` for the kernel and `test` for vendor. The VINTF inputs
are under `vendor/xiaomi/emerald/proprietary/vendor/etc/vintf`.
Use the ROM's compatible MediaTek/Xiaomi hardware, IMS and sepolicy dependencies.
The trees do not include a complete Android checkout.

## LineageOS 24.0 build

```sh
python3 device/xiaomi/emerald/tools/apply_framework_patches.py --aosp-root "$PWD" --check
source build/envsetup.sh
lunch lineage_emerald-cp2a-userdebug
m bacon
```

The MediaTek SurfaceFlinger patch passed apply and reverse checks against the
LineageOS 24.0 native framework at `2366c0f273df2d37a667e96c1c267d3459bf4568`.
The earlier `lineage-24.0-k6.12` build with prebuilt vendor images booted on
emerald. The per-file vendor build requires its own handset test. Signing
uses the build environment configuration.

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

## Previous Android 16 validation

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
