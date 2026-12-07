#!/usr/bin/env python3
"""Connect fingerprint overlay lifecycle to the emerald-only OS3 FodEngine bridge."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('android_root', nargs='?', default='.')
args = parser.parse_args()
device = Path(__file__).resolve().parents[1]
base = Path(args.android_root) / 'frameworks/base/services/core/java/com/android/server/biometrics/sensors'
path = base / 'SensorOverlays.java'
source = path.read_text()
replacements = [
    ('                            client.onUserCanceled();',
     '                            EmeraldFodEngine.hide();\n                            client.onUserCanceled();'),
    ('                        client.getRequestId(), sensorId, reason, callback);',
     '                        client.getRequestId(), sensorId, reason, callback);\n                EmeraldFodEngine.show(reason);'),
    ('                Slog.e(TAG, "Remote exception when showing the UDFPS overlay", e);',
     '                EmeraldFodEngine.hide();\n                Slog.e(TAG, "Remote exception when showing the UDFPS overlay", e);'),
    ('                mUdfpsOverlayController.get().hideUdfpsOverlay(sensorId);',
     '                mUdfpsOverlayController.get().hideUdfpsOverlay(sensorId);'),
]
# Reset before the UI hide RPC so binder death cannot leave the engine enabled.
hide_anchor = '    public void hide(int sensorId) {\n'
hide_replacement = hide_anchor + '        EmeraldFodEngine.hide();\n'
replacements.append((hide_anchor, hide_replacement))
for old, new in replacements:
    if old == new or new in source:
        continue
    if source.count(old) != 1:
        raise SystemExit('Unexpected SensorOverlays source; no files changed')
    source = source.replace(old, new, 1)
template = (device / 'framework-patches/sources/EmeraldFodEngine.java').read_text()
# All anchors were checked before writing either source file.
path.write_text(source, encoding='utf-8', newline='\n')
(base / 'EmeraldFodEngine.java').write_text(template, encoding='utf-8', newline='\n')
print('OS3 FodEngine lifecycle bridge applied (gated by emerald system marker)')
