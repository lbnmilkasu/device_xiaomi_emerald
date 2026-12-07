#!/usr/bin/env python3
"""Generate the reviewed SF integration patch against an unmodified reference."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path

DEVICE = Path(__file__).resolve().parents[1]


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Reference changed; anchor must occur exactly once: '+old[:100])
    return text.replace(old, new)


def generate(reference, destination):
    files = {}
    def edit(name, old, new):
        original, value = files.get(name, ((reference/name).read_text(), (reference/name).read_text()))
        files[name] = (original, replace_once(value, old, new))
    for name in ['SurfaceFlinger.cpp', 'Scheduler/Scheduler.cpp', 'Scheduler/VsyncConfiguration.cpp']:
        anchor = '#include "SurfaceFlinger.h"' if name == 'SurfaceFlinger.cpp' else (
            '#include "Scheduler.h"' if name == 'Scheduler/Scheduler.cpp' else '#include "VsyncConfiguration.h"')
        edit(name, anchor, anchor+'\n#ifdef EMERALD_MTK_SF_EXT\n#include "Emerald/MtkSfExt.h"\n#endif')
    edit('SurfaceFlinger.h', '    void init() ANDROID_API;',
         '    void init() ANDROID_API;\n#ifdef EMERALD_MTK_SF_EXT\n'
         '    void initEmeraldMtkSfExt() ANDROID_API;\n#endif')
    edit('main_surfaceflinger.cpp', '    flinger->init();',
         '    flinger->init();\n#ifdef EMERALD_MTK_SF_EXT\n    flinger->initEmeraldMtkSfExt();\n#endif')
    edit('SurfaceFlinger.cpp', 'void SurfaceFlinger::initializeDisplays() {', '''#ifdef EMERALD_MTK_SF_EXT
void SurfaceFlinger::initEmeraldMtkSfExt() {
    LOG_ALWAYS_FATAL_IF(!mScheduler, "emerald SF extension requires an initialized scheduler");
    const auto status = emerald::registerMtkSfExt([this] {
        static_cast<void>(mScheduler->schedule([this] {
            mScheduler->refreshEmeraldDurationOverrides();
        }));
    });
    LOG_ALWAYS_FATAL_IF(status != OK, "emerald IMtkSF_ext registration failed: %d", status);
}
#endif

void SurfaceFlinger::initializeDisplays() {''')
    edit('Scheduler/Scheduler.h', '    VsyncModulator& vsyncModulator() { return *mVsyncModulator; }',
         '''#ifdef EMERALD_MTK_SF_EXT
    void refreshEmeraldDurationOverrides();
#endif

    VsyncModulator& vsyncModulator() { return *mVsyncModulator; }''')
    edit('Scheduler/Scheduler.cpp', 'void Scheduler::setVsyncConfig(const VsyncConfig& config, Period vsyncPeriod) {',
         '''#ifdef EMERALD_MTK_SF_EXT
void Scheduler::refreshEmeraldDurationOverrides() {
    const auto configs = getCurrentVsyncConfigs();
    setVsyncConfig(mVsyncModulator->setVsyncConfigSet(configs), getPacesetterVsyncPeriod());
}
#endif

void Scheduler::setVsyncConfig(const VsyncConfig& config, Period vsyncPeriod) {''')
    edit('Scheduler/VsyncConfiguration.cpp', '''VsyncConfigSet VsyncConfiguration::getConfigsForRefreshRateLocked(Fps fps) const {
    if (const auto offsets = mOffsetsCache.get(fps)) {
        return offsets->get();
    }

    const auto [it, _] = mOffsetsCache.try_emplace(fps, constructOffsets(fps.getPeriodNsecs()));
    return it->second;
}''', '''VsyncConfigSet VsyncConfiguration::getConfigsForRefreshRateLocked(Fps fps) const {
    VsyncConfigSet result;
    if (const auto offsets = mOffsetsCache.get(fps)) {
        result = offsets->get();
    } else {
        const auto [it, _] = mOffsetsCache.try_emplace(fps, constructOffsets(fps.getPeriodNsecs()));
        result = it->second;
    }
#ifdef EMERALD_MTK_SF_EXT
    return android::emerald::applyDurationOverrides(result, fps.getPeriodNsecs());
#else
    return result;
#endif
}''')
    edit('Android.bp', '    name: "libsurfaceflinger_defaults",\n    defaults: [',
         '    name: "libsurfaceflinger_defaults",\n    defaults: [\n        "emerald_sf_library_defaults",')
    edit('Android.bp', '    name: "surfaceflinger",\n    defaults: ["libsurfaceflinger_binary"],',
         '    name: "surfaceflinger",\n    defaults: ["libsurfaceflinger_binary", "emerald_sf_manifest_defaults"],')
    original, value = files['Android.bp']
    value += '''
// Only emerald enables these additions. Other products keep ordinary AOSP SF.
soong_config_module_type {
    name: "emerald_sf_defaults_type",
    module_type: "cc_defaults",
    config_namespace: "emerald",
    bool_variables: ["mtk_sf_ext"],
    properties: ["cflags", "srcs", "vintf_fragment_modules"],
}

emerald_sf_defaults_type {
    name: "emerald_sf_library_defaults",
    soong_config_variables: {
        mtk_sf_ext: {
            cflags: ["-DEMERALD_MTK_SF_EXT"],
            srcs: [":emerald_mtk_sf_ext_sources"],
        },
    },
}

emerald_sf_defaults_type {
    name: "emerald_sf_manifest_defaults",
    soong_config_variables: {
        mtk_sf_ext: {
            vintf_fragment_modules: ["emerald_mtksf_framework_manifest"],
        },
    },
}

filegroup {
    name: "emerald_mtk_sf_ext_sources",
    srcs: ["Emerald/MtkSfExt.cpp"],
}

vintf_fragment {
    name: "emerald_mtksf_framework_manifest",
    src: "Emerald/mtksf_ext.xml",
}

soong_config_module_type {
    name: "emerald_sf_test_type",
    module_type: "cc_test",
    config_namespace: "emerald",
    bool_variables: ["mtk_sf_ext"],
    properties: ["enabled"],
}

emerald_sf_test_type {
    name: "emerald_mtk_sf_ext_test",
    enabled: false,
    srcs: ["Emerald/MtkSfExt.cpp", "Emerald/MtkSfExtTest.cpp"],
    header_libs: ["libscheduler_headers", "libcutils_headers"],
    shared_libs: ["libbinder", "libutils", "liblog"],
    test_suites: ["device-tests"],
    soong_config_variables: {
        mtk_sf_ext: { enabled: true },
    },
}
'''
    files['Android.bp'] = (original, value)
    for name in ['MtkSfExt.cpp', 'MtkSfExt.h', 'MtkSfExtTest.cpp', 'mtksf_ext.xml']:
        files['Emerald/'+name] = ('', (DEVICE/'framework-services/native'/name).read_text())
    patch, manifest = [], []
    for name, (before, after) in sorted(files.items()):
        relative = 'services/surfaceflinger/'+name
        patch.append(f'diff --git a/{relative} b/{relative}\n')
        if not before:
            patch.append('new file mode 100644\n')
        patch.extend(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
            fromfile='a/'+relative if before else '/dev/null', tofile='b/'+relative))
        manifest.append({'path': relative,
            'reference_sha256': hashlib.sha256(before.encode()).hexdigest() if before else None,
            'patched_sha256': hashlib.sha256(after.encode()).hexdigest()})
    destination.parent.mkdir(parents=True, exist_ok=True)
    patch_text = ''.join(patch)
    destination.write_text(patch_text, newline='\n')
    destination.with_suffix('.json').write_text(json.dumps({'patch_sha256': hashlib.sha256(patch_text.encode()).hexdigest(), 'reference':
        'https://android.googlesource.com/platform/frameworks/native/+/refs/heads/android16-qpr2-release/services/surfaceflinger/',
        'files': manifest}, indent=2)+'\n')
    print('Generated', destination, 'with', len(files), 'files')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=DEVICE/'framework-patches/0001-emerald-mtk-sf-ext.patch')
    args = parser.parse_args()
    generate(args.reference, args.output)
