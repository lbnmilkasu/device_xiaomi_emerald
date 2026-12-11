#!/usr/bin/env python3
"""Filter Xiaomi mi_ext mounts only when the emerald system marker is installed."""
from pathlib import Path
import argparse
p = argparse.ArgumentParser()
p.add_argument('android_root', nargs='?', default='.')
a = p.parse_args()
root = Path(a.android_root)
path = root/'system/fs/fs_mgr/libfstab/fstab.cpp'
if not path.is_file():
    path = root/'system/core/fs_mgr/libfstab/fstab.cpp'
s = path.read_text()
start = s.index('bool ReadDefaultFstab(Fstab* fstab) {')
end = s.index('\nstd::vector<FstabEntry*> GetEntriesForMountPoint', start)
f = s[start:end]
marker = '/system/etc/emerald/disable-mi-ext-overlays'
if marker in f:
    print('Emerald mi_ext fstab filter already applied')
else:
    old = '    return !fstab->empty();'
    if f.count(old) != 1:
        raise SystemExit('Unexpected ReadDefaultFstab source; review before patching')
    new = '''    // Emerald ships a stock vendor stack; HyperOS extensions must not overlay
    // Lineage/AOSP packages. Other products do not install this system marker.
    if (access("/system/etc/emerald/disable-mi-ext-overlays", F_OK) == 0) {
        const size_t before = fstab->size();
        auto skip_extension = [](const FstabEntry& entry) {
            const bool extension_mount = entry.blk_device == "mi_ext" ||
                    entry.mount_point == "/mnt/vendor/mi_ext" ||
                    entry.blk_device == "/mnt/vendor/mi_ext";
            const bool extension_overlay = entry.fs_type == "overlay" &&
                    (entry.fs_options.find("/mi_ext/") != std::string::npos ||
                     entry.fs_options.find("/product/pangu/") != std::string::npos);
            return extension_mount || extension_overlay;
        };
        fstab->erase(std::remove_if(fstab->begin(), fstab->end(), skip_extension), fstab->end());
        LINFO << "Emerald: skipped " << before - fstab->size() << " HyperOS extension fstab entries";
    }
    return !fstab->empty();'''
    f = f.replace(old, new, 1)
    path.write_text(s[:start]+f+s[end:])
    print('Applied marker-gated mi_ext/pangu fstab filter')
