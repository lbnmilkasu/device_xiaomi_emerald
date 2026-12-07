# MediaTek framework compatibility services

**Experimental source implementations; no full Android build or handset test
has run.** These replace the previous absence of both services with a bounded
AOSP implementation. They do not reproduce all HyperOS/MTK extensions.

## Evidence and interface versions

`stock-wire-abi.json` was extracted from the actual OS3 files with
`tools/recover_service_abi.py`. Native transaction numbers and signatures come
from exported NDK proxy methods/disassembly; Java constants come directly from
DEX static fields. No interface hash was invented.

| Endpoint | Implemented wire version | Original hash |
| --- | --- | --- |
| vendor.mediatek.framework.mtksf_ext.IMtkSF_ext/default | 7 | 9d7ef11071cddf9ef54ea4e87c81326d15414593 |
| vendor.mediatek.hardware.mbrainj.IMBrainJava/default | 1 | 9e1750e79506cb9be0113cec395852f90000558d |

Stock vendor `libmbrainImpl.so` uses mtksf_ext V3 and `libpowerhal.so` uses V7.
The stock framework advertises V9, but no loose vendor ELF in the audited dump
links to that V9 client. The new provider advertises V7 only. V9 camera-crop
transactions are not implemented or advertised. Actual caller behavior still
requires device verification; dependency names alone do not establish which
methods callers use or whether they handle unsupported features gracefully.

## SurfaceFlinger

The patch integrates the Binder endpoint into the real AOSP SurfaceFlinger
process after its scheduler is initialized. Registration is enabled only by
emerald's Soong configuration. Ordinary AOSP products leave it disabled.

| Transaction | Behavior in this port |
| --- | --- |
| 1 setDisplayDejitterConfig(long,long) | returns false; MTK dejitter algorithm unavailable |
| 2 setDuration(appNs,sfNs,hz) | updates per-refresh-rate AOSP VsyncConfig work durations/phase offsets; schedules a refresh on SF's main thread |
| 3 setPELT32(long) | false, matching the actual OS3 implementation |
| 4 getDisplayFrameCount() | zero, matching the actual OS3 implementation |
| 5 setLatencyHelper(long,long) | false; not silently treated as another scheduling API |
| 6 setCpuPolicyMask(int,int) | false; MTK CPU policy control not ported |
| 7 switchLatchUnsignalConfig(int) | false; MTK's reference-counted latch policy not ported |
| 8 setDisplayDejitterProcessId(int,int) | false; no unconsumed process-ID state is stored as success |

The `setDuration` argument order is established by OS3's own format string
`MtkSF_ext::setDuration app:%ld, sf:%ld, hz:%ld` and the helper implementation.
OS3 clears all rate overrides when hz <= 0; the port does the same. Positive
rates are rounded to the current display period for selection. Durations are
bounded to 0..100ms, rates to 1..1000 Hz and the store to 32 rates. These bounds
are defensive differences from stock and require caller testing.

Baseline configuration is cached unchanged, so clearing overrides restores
AOSP's original values. Work is posted to the scheduler thread; Binder threads
do not reach into MTK object layouts or mutate Scheduler private fields.
Root, system and graphics UIDs can call tuning methods; metadata is readable
subject to existing Binder/SELinux access. No kernel sysfs/performance nodes are
written by this implementation.

The payload is in `native`; a reproducible 11-file patch is in
`../framework-patches`. The patch also adds `emerald_mtk_sf_ext_test`, which
tests metadata, transaction decoding, override/reset semantics and rejection of
malformed data without publishing a second real SF service. It is compiled by
the Linux check runner but must be executed on a suitable device separately.

## IMBrainJava

`EmeraldMBrainService` is a source `SystemService` in `/system/framework`, loaded
from the platform system-server classpath through
`config_deviceSpecificSystemServices`. Its framework VINTF fragment installs in
system_ext. No original MediaTek/HyperOS JAR is loaded into system_server.

The V1 endpoint uses the original synchronous transaction IDs: notify=1,
getData=2, getInterfaceHash=16777214, getInterfaceVersion=16777215.
`notify(String)` is empty in the actual OS3 Java server and remains empty here.

Supported getData commands use real AOSP state and the stock JSON field names:

- 1001: OS/SoC/version/time-zone/identity information.
- 1002: app UID/package/version/install/update/process information.
- 1004: battery state with the original MTK status/charging-source enum mapping.
- 1006: per-UID Wi-Fi/mobile network usage from NetworkStatsManager.
- 1007: installed package/UID/version objects.
- 1008: default-display dimensions/refresh rate/brightness.
- 1009: active Wi-Fi or cellular details, with subscription-aware telephony APIs.
- 1010: device Wi-Fi/mobile network usage.
- 1012: bounded process-memory queries with the stock result schema.

Malformed requests, missing platform data, permission errors and unsupported
commands return `result:0` with a reason. Command 1011's combined USB/audio
status, AEE file queries, MTKLogger control, OEM debug bridge operations and
background vendor callback/event forwarding are not ported. No success values
are substituted for those operations. getData is limited to root/system UIDs,
16KiB requests and 64 PIDs. Binder identity is restored on all query exits.

The original OS3 service additionally checks `ro.board.first_api_level >= 34`
and `ro.vendor.mbrain.mode=mtk` before publishing. This dump has effective board
first API 31 and no enabling mbrain mode in vendor build.prop; the native daemon
init RC is also conditional on that mode. The new endpoint is query-only and
does not force those properties or start native telemetry. Registration of a
query provider does not imply that the original telemetry collection is enabled.

## Build and test

From a complete compatible AOSP checkout after copying the overlay:

```sh
python3 device/xiaomi/emerald/tools/apply_framework_patches.py --aosp-root "$PWD" --check
bash device/xiaomi/emerald/build.sh check
```

The runner checks then applies the patch before product parsing, recognizes a
fully applied patch, and refuses mismatched/partly applied patches. It does not
reset, clean or revert the frameworks/native repository. Inspect its changes
with `git -C frameworks/native diff`.

After actual builds and boot on a userdebug device, the read-only wire/query
probe can be run without logging its returned personal/device identifiers:

```sh
adb root
adb shell 'CLASSPATH=/system_ext/framework/emerald-mtk-service-probe.jar app_process /system/bin com.xiaomi.emerald.mbrain.ServiceProbe'
atest emerald_mtk_sf_ext_test
```

The probe checks live version/hash, a stock frame-counter response, Java query
success and explicit invalid/unsupported request failures. It does not tune
durations. The native unit test runs in its own process; it does not register
or modify the actual SurfaceFlinger endpoint. Run it with a trusted test UID.

Local validation completed: patch application/reverse/idempotence against the
downloaded AOSP Android 16 reference, stock ABI recovery, Python contract tests
and Java source compilation against an Android 16 reference class library.
**Soong build, native C++ compilation, combined SELinux/VINTF and device tests
have not passed yet.** Functional equivalence of unsupported MTK features is
not claimed.

References: [AOSP SurfaceFlinger source](https://android.googlesource.com/platform/frameworks/native/+/refs/heads/android16-qpr2-release/services/surfaceflinger/),
[AOSP SystemServer startup](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/android16-qpr2-release/services/java/com/android/server/SystemServer.java),
[AOSP Binder stability](https://android.googlesource.com/platform/frameworks/native/+/refs/heads/android16-qpr2-release/libs/binder/include/binder/Stability.h).
