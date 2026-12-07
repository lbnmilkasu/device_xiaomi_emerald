# emerald firmware from OS3.0.302.0.WNFMIXM

These eleven images correspond to the firmware partitions shipped in the 5.10
ROM that were absent from the 6.12 package. The source is Xiaomi's emerald
Global OS3 fastboot package. `manifest.json` lists the source filenames, sizes,
and SHA-256 values.

The Xiaomi package supplies `preloader_emerald.bin` for its fastboot `preloader`
partition. Its raw GFH content also matches the format used by the 5.10 OTA
`preloader_raw` partition. The OTA build verifies every source image and pads
the images to 4096-byte blocks for `payload.bin`. The firmware companion ZIP
preserves the stock filenames and sizes.

The release build adds these partitions to the A/B payload and produces a
separate archive of unmodified OS3 files. Device testing must verify that the
installer resolves the firmware block nodes, including `preloader_raw_a` and
`preloader_raw_b`, before relying on the payload to update firmware.
