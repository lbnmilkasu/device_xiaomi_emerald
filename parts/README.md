# Emerald device settings

Ported from the emerald 5.10 device tree, preserving its original license headers.
XiaomiParts is a platform-signed system_ext privileged app and is included by
device.mk. Its entries are injected into the Settings Battery and Apps categories;
a GameBar tile can also be added to Quick Settings.

## GameBar

Includes FPS, battery/CPU temperature, CPU frequency/load, RAM, per-app automatic
activation, movable overlay, styling and performance-log export. Android 16's
ACCESS_FPS_COUNTER permission is requested explicitly. CPU thermal sensors are
selected by their type names because zone indices differ between stock kernels.
Unsupported or unreadable sensors may display N/A. Enable Draw over other apps
and Usage access when prompted. Both features are disabled by default.

## Charge limit

Uses the OS3 battery/input_suspend control, verified on the handset at
/sys/devices/platform/soc/soc:hq_chg_manager/power_supply/battery/input_suspend
with sysfs_battery_supply context and 0660 system:system permissions. The app
requests a typed sys.emerald.charge_suspend property; init performs the write.
No world-writable sysfs permissions or app sysfs write grants are added.

The selected threshold is retained in device-protected preferences, restored at
boot, and evaluated from ACTION_BATTERY_CHANGED. Charging is suspended at the
limit and resumed two percentage points below it. Disabling the limit or
unplugging clears this feature's suspend request. The kernel's charge/thermal
protections remain authoritative. This suspends charger input; it is not a claim
of hardware bypass-charging support.

ChargingLimitPolicyTest covers threshold and hysteresis transitions, disabled and
unplugged states, invalid readings, scaling and changes to the selected limit.
This source port still needs its final APK/UI and policy validated on-device.
