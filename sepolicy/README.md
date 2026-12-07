# OS3 system_ext policy ABI bridge

`public/stock_abi.te` and `private/stock_abi.te` reconstruct declarations and
named attribute memberships from the pinned OS3 system_ext CIL. The bridge has
638 types, split into public/private declarations, plus 171 named attributes.
All 268 targets of the stock system_ext 202504 mapping are represented.
The source is included through `SYSTEM_EXT_PUBLIC_SEPOLICY_DIRS` and
`SYSTEM_EXT_PRIVATE_SEPOLICY_DIRS`; AOSP must generate its own mapping files.

This is an **ABI/label bridge**, not a complete behavior/rule port. It imports
no stock allow/allowxperm rules, neverallow exceptions or permissive domains.
Normal attribute classification still affects existing AOSP access rules.
One stock `_violators` membership is deliberately omitted and recorded in the
report; its domain must satisfy the ordinary AOSP rules if ever enabled.
No artificial `base_typeattr_*` compiler identifiers are reused in source.
`private/framework_services.te` separately adds the observed SF server role,
service registration and Binder client/server rules for the new provider.
The generator's zero imported-allow count describes its generated ABI files,
not the complete effective policy. Vendor's existing system_server add/find
grant for IMBrainJava remains in the pinned vendor CIL.
Fifteen attribute-less `*_userfaultfd` anon_inode types retain that classification
instead of being incorrectly marked as files or domains.

Private contexts retain only labels whose target type belongs to this bridge:
file, property, service and genfs labels. The corresponding apps/services are
not thereby installed or implemented. No stock seapp_contexts or broad Xiaomi
app privilege assignments are imported.

`stock-inputs` preserves the exact original CIL/mappings/context evidence. These
files are not installed over generated AOSP policy. The compiled stock vendor
policy remains in the unchanged vendor image and is used as an input to the
Linux integration check.

## Regenerate

Use AOSP's frozen API 202504 source policy as a comparison baseline:

```sh
python3 device/xiaomi/emerald/tools/policy_bridge.py \
  --inputs device/xiaomi/emerald/sepolicy/stock-inputs \
  --aosp-policy system/sepolicy/prebuilts/api/202504 \
  --output device/xiaomi/emerald/sepolicy \
  --report /tmp/emerald-selinux-bridge.json
```

The generator fails on unknown/cyclic attribute membership, source type
collisions, missing mapping targets and unexpected unclassified types. Its
source-symbol comparison is a static check, not a checkpolicy/secilc compiler.

## Integration gate

`build.sh check` first builds AOSP's policy, then `check_built_tree.py` compiles
the generated platform/system_ext/product policy **with the actual stock vendor
CIL and stock exported public CIL**. It follows init's split-policy inputs,
including mapping and genfs versions, but omits init's `-N` flag so neverallow
assertions remain checked. No merged policy is installed automatically.

The gate rejects new permissive domains. AOSP's own `su` domain is already
permissive on userdebug/eng; that inherited debug behavior is reported
separately. A user build permits no permissive domains.

Policy compilation and runtime AVC verification have **not been run** in this
Windows workspace. If strict compilation fails, fix the specific rule or ABI
definition; do not disable neverallows or change vendor's contracts to hide it.

Reference: [AOSP Android 16 init SELinux compilation](https://android.googlesource.com/platform/system/core/+/refs/heads/android16-qpr2-release/init/selinux.cpp)
and [SELinux source/build definitions](https://android.googlesource.com/platform/system/sepolicy/+/refs/heads/android16-qpr2-release/).

## Axion/Lineage public type collision

The live Axion build also declares `sdcard_posix` in Lineage private policy.
`tools/apply_lineage_policy.py` adds an emerald-only M4 guard to that declaration,
keeping the stock public type and its generated mapping while retaining
Lineage's extra attribute memberships. Other products keep the original Lineage
declaration. `BOARD_SEPOLICY_M4DEFS` enables the guard for `lineage_emerald`.
The build runner applies this edit reproducibly; no neverallow is disabled.

The corrected expanded system_ext configuration passed checkpolicy and secilc
with the server's actual built platform policy. This does not establish stock
vendor policy integration or runtime access behavior.

## Axion MediaTek diagnostics thermal type

Axion's vendor diagnostics rules reference `sysfs_therm`. The pinned OS3 vendor
CIL declares this type and assigns its thermal genfs labels; it is distinct from
AOSP's `sysfs_thermal`. `vendor/file.te` supplies its `fs_type` and `sysfs_type`
declaration for source vendor policy compilation through
`BOARD_VENDOR_SEPOLICY_DIRS`. It imports no allow rules or duplicate genfs labels
and does not replace the policy inside the preserved stock vendor image.

## First DSU boot: duplicate camera property prefix

The device's saved kernel console reached second-stage init, then reported
`Duplicate prefix match detected for 'vendor.camera.aux.packagelist'` and
`Failed to initialize property area`. Lineage's system_ext property contexts
and stock OS3 vendor contexts both define this prefix with the same label.
`apply_lineage_policy.py` guards Lineage's entry with the existing emerald M4
flag, leaving the stock vendor entry intact. This source fix requires rebuilt
system_ext/OTA images; it does not modify images already installed in DSU.

## Zygote preload: AOSP framework resource label

After correcting the zygote selector, the `axion_new` DSU log showed zygote
starting, then failing to open `/system/framework/framework-res.apk` with
`Permission denied`. The kernel AVC identified `system_mtk_pmb_file` as the
target label, followed by `Failed to create system AssetManager` and zygote
restarts. OS3's system_ext contexts supplied that OEM label, but its stock-only
access grants do not belong to the rebuilt AOSP framework.

The bridge now omits imported file-context patterns that match this core AOSP
resource path. It retains the ordinary platform `system_file` label and keeps
the OEM type declaration for vendor ABI references. No broad allow rule is
added. Rebuild both `systemimage` (the inode label) and `systemextimage` (the
installed context text); retain the product image containing the zygote fix.
