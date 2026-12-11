#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Use the OS3 vibratorfeature instance on emerald if no default HAL exists."""
import argparse
from pathlib import Path


def replace_once(source, old, new):
    if new in source:
        return source
    if source.count(old) != 1:
        raise ValueError(f"Unexpected vibrator service source near {old.splitlines()[0]!r}")
    return source.replace(old, new, 1)


def patch_provider(source):
    source = replace_once(source, '#include <binder/IServiceManager.h>\n',
                          '#include <binder/IServiceManager.h>\n#include <unistd.h>\n')
    anchor = 'bool VibratorProvider::isDeclared() {'
    selector = '''std::string getVibratorServiceName() {
    const std::string prefix = std::string(IVibrator::descriptor) + "/";
    const std::string defaultName = prefix + "default";
    if (access("/system/etc/emerald/use-os3-vibratorfeature", F_OK) != 0 ||
        AServiceManager_isDeclared(defaultName.c_str())) {
        return defaultName;
    }
    const std::string stockName = prefix + "vibratorfeature";
    return AServiceManager_isDeclared(stockName.c_str()) ? stockName : defaultName;
}

'''
    return replace_once(source, anchor, selector + anchor)


def patch_provider_header(source):
    anchor = '/* Provider for IVibrator HAL service instances. */'
    source = replace_once(source, anchor, 'std::string getVibratorServiceName();\n\n' + anchor)
    return replace_once(
        source,
        '    VibratorProvider() : mServiceName(std::string(IVibrator::descriptor) + "/default") {}',
        '    VibratorProvider() : mServiceName(getVibratorServiceName()) {}')


def patch_hal_controller(source):
    anchor = '#include <vibratorservice/VibratorCallbackScheduler.h>\n'
    source = replace_once(source, anchor, anchor + '#include <vibratorservice/VibratorController.h>\n')
    source = replace_once(source, '    auto serviceName = std::string(IVibrator::descriptor) + "/default";',
                          '    const auto serviceName = getVibratorServiceName();')
    return replace_once(
        source,
        '            return std::make_shared<AidlHalWrapper>(std::move(scheduler), std::move(hal));',
        '''            auto reconnect = [serviceName]() {
                auto handle = IVibrator::fromBinder(
                        ndk::SpAIBinder(AServiceManager_checkService(serviceName.c_str())));
                return HalResult<std::shared_ptr<IVibrator>>::ok(std::move(handle));
            };
            return std::make_shared<AidlHalWrapper>(std::move(scheduler), std::move(hal),
                                                    std::move(reconnect));''')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('android_root', type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()

    root = args.android_root / 'frameworks/native/services/vibratorservice'
    transforms = {
        'VibratorController.cpp': patch_provider,
        'include/vibratorservice/VibratorController.h': patch_provider_header,
        'VibratorHalController.cpp': patch_hal_controller,
    }
    updated = {}
    for name, transform in transforms.items():
        path = root / name
        original = path.read_text()
        patched = transform(original)
        if patched != original:
            updated[path] = patched

    if args.check:
        print('OS3 vibrator HAL fallback '+('can be applied' if updated else 'already applied'))
        return
    for path, source in updated.items():
        path.write_text(source, newline='\n')
    print('OS3 vibrator HAL fallback '+('applied' if updated else 'already applied'))


if __name__ == '__main__':
    main()
