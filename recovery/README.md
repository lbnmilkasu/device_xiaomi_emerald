# Source-built ROM recovery

`BoardConfigRecovery.mk` enables the Lineage/Axion recovery sources in
header-v4 `vendor_boot`. The unnamed PLATFORM fragment contains the complete
source-built static first-stage ramdisk, including empty mount-point directories
and /dev character nodes. It does not contain the recovery marker. The second
fragment, named `recovery`, contains the full source recovery and device USB
configuration. LK requires this second table entry when starting recovery.
OTA target_files and releasetools preserve the same PLATFORM files and metadata.
`boot.img` retains the working OS3 kernel. The device
has no separate `recovery.img` output; recovery is delivered in `vendor_boot.img`
and included in the ROM's A/B OTA partition list.

The DTB, physical header addresses, vendor command line, bootconfig values and
all signed ramdisk modules and load orders come from OS3. Android's module rules
copy modules without stripping and regenerate depmod metadata. Stock recovery executables, libraries,
init scripts and policy are not copied into the new ramdisk.

The first-stage and recovery fstab preserves OS3 storage/encryption settings but
removes HyperOS mi_ext/Pangu mounts. `init.recovery.mt6789.rc` selects the observed
`musb-hdrc` USB controller. Generic recovery boot, fastboot and health services
are compiled from the ROM. The OTA now lists the OS3 firmware partitions.
The recovery starts `emerald_create_pl_dev` at post-fs to expose the two
`preloader_raw` targets after the UFS/eMMC storage headers. These targets
were checked on the handset and allowed sideload to pass its manifest phase.

Build using the configured Android checkout:

```sh
bash device/xiaomi/emerald/tools/build_lineage_release.sh
python3 device/xiaomi/emerald/tools/check_recovery_vendor_boot.py \
  --aosp-root "$PWD" --report out/target/product/emerald/recovery-validation.json
```

The checker compares actual ramdisk binaries with the build staging output,
checks every stock module and both load orders, fstab, USB, recovery policy/keys,
header/DTB/bootconfig, and verifies the boot kernel payload remains unchanged.
Static validation does not prove normal boot, recovery display/input, USB,
data formatting, A/B slot metadata handling or ADB sideload on the handset.
Test those before relying on recovery to install an update. No flashing or
formatting is performed by these scripts.

## Handset findings

Corrected v6 normal boot on slot B succeeded after installing vbmeta_system
matching the actual system/product/system_ext images. Returning manually to
recovery also succeeded. Recovery preloader mappings are created automatically.
Fastbootd and sideload worked on earlier revisions; repeat both tests on a new
full OTA before claiming that its entire recovery/update workflow is validated.

The v5 early reboot was caused by copying init without its mount-point
directories. A prior CRLF fstab also produced invalid partition names such as
vbmeta followed by a carriage return and the A/B suffix. Both packaging defects
are fixed and covered by the ramdisk validator. AVB remains enabled: mixing
images and metadata from different builds is not a supported flashing sequence.
