# OS3 optical fingerprint compatibility

The pinned OS3 fingerprint service relies on `libmifpext`'s FodEngine. Standard
AOSP `onUiReady` callbacks alone leave its operation state and UI state idle.
This prevents touch monitoring and local HBM, even though enrollment starts.

`tools/apply_fod_engine_compat.py` connects the framework's UDFPS overlay lifecycle
to `EmeraldFodEngine.java`. The build hooks apply it automatically. It is enabled
only on images shipping `/system/etc/emerald/enable-os3-fod-engine`.

The stable OS3 Xiaomi fingerprint extension has `extCmd(int, int)` as transaction
1. Command 4 supplies the operation state: 1 for enrollment, 3 for authentication,
0 for idle. Command 1 supplies overlay visibility. Hide, cancellation, and failed
overlay display clear both states. The bridge does not synthesize finger presses,
alter fingerprint decisions, or write panel brightness directly.

Runtime verification on emerald with OS3 vendor/kernel and Infinity Android 16:

- UI visibility alone left `FP:0`, `TouchEnable:0` and enrollment did not progress.
- Enrollment state plus visibility produced finger events and high-brightness
  capture; one fingerprint was enrolled successfully.
- Authentication state plus visibility successfully unlocked the device; the
  framework recorded successful authentications.
- On completion, visibility and operation returned to 0 and local HBM stopped.

The temporary root preview confirmed the wire protocol and HAL behavior. The
integrated framework implementation still requires testing in a newly built ROM.
The display device path/permissions in `configs/ueventd.emerald.rc` are also
required. This change does not address unrelated lockscreen icon rendering.
