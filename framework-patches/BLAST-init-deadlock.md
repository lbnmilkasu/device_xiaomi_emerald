# BLAST initialization self-deadlock

The OS3 configuration reports `ro.surface_flinger.max_frame_buffer_acquired_buffers=6`.
In this Android 16 native checkout, `BLASTBufferQueue::initialize()` holds
`mMutex` while calling `BBQBufferQueueProducer::setMaxDequeuedBufferCount(2)`.
Growing frame history synchronously calls `resizeFrameEventHistory()`, which
tries to acquire the same non-recursive mutex. Settings and SystemUI main
threads were captured in this exact call chain before drawing their first window.

`tools/apply_blast_queue_fix.py` limits the initialization lock to a lexical
scope, retains a strong producer reference, and invokes the producer callback
after releasing the lock. It rejects unknown source shapes and is idempotent.
`build.sh` applies it after the SurfaceFlinger extension patch.

Both arm64 and arm libgui variants compiled on the Axion checkout. A native
BLAST creation probe on the affected phone timed out with the original library
(exit 124 after 8.094 seconds) and succeeded with the candidate library loaded
only in that process (exit 0 after 0.146 seconds). Authentication and SELinux
were not disabled. Full UI boot with the corrected system image remains to be tested.

To reproduce from the Android checkout:

```sh
python3 device/xiaomi/emerald/tools/apply_blast_queue_fix.py "$PWD"
build/soong/soong_ui.bash --make-mode -j4 libgui emerald-blast-probe
```

The probe is a diagnostic target, not a product package. Its lifetime is limited
to creating and destroying a BLAST queue; it does not replace SurfaceFlinger or
modify the running system libraries.
