// SPDX-License-Identifier: Apache-2.0
// Wire ABI recovered from emerald OS3's mtksf_ext-V7-ndk library.
// This is a bounded AOSP compatibility implementation, not MTK's compositor.
#include "MtkSfExt.h"

#include <binder/Binder.h>
#include <binder/IPCThreadState.h>
#include <binder/IServiceManager.h>
#include <binder/Parcel.h>
#include <binder/Stability.h>
#include <log/log.h>
#include <private/android_filesystem_config.h>

#include <cmath>
#include <cstdint>
#include <map>
#include <mutex>
#include <utility>

namespace android::emerald {
namespace {
constexpr char kDescriptor[] = "vendor.mediatek.framework.mtksf_ext.IMtkSF_ext";
constexpr char kHash[] = "9d7ef11071cddf9ef54ea4e87c81326d15414593";
constexpr int32_t kVersion = 7;
constexpr int64_t kMaximumDurationNs = 100000000;

struct DurationPair { int64_t app; int64_t sf; };
std::mutex gMutex;
std::map<int64_t, DurationPair> gOverrides;

bool updateDurations(int64_t app, int64_t sf, int64_t hz) {
    std::lock_guard lock(gMutex);
    // OS3 clears all per-rate overrides when hz <= 0.
    if (hz <= 0) {
        gOverrides.clear();
        return true;
    }
    if (hz > 1000 || app < 0 || sf < 0 || app > kMaximumDurationNs ||
        sf > kMaximumDurationNs) return false;
    // A physical handset has few display rates. Bound allocation by bad callers.
    if (!gOverrides.contains(hz) && gOverrides.size() >= 32) return false;
    gOverrides.insert_or_assign(hz, DurationPair{app, sf});
    return true;
}

class MtkSfExt final : public BBinder {
public:
    explicit MtkSfExt(std::function<void()> refresh) : mRefresh(std::move(refresh)) {
        internal::Stability::markVintf(this);
    }
    const String16& getInterfaceDescriptor() const override {
        static const String16 descriptor(kDescriptor);
        return descriptor;
    }

protected:
    status_t onTransact(uint32_t code, const Parcel& data, Parcel* reply,
                        uint32_t flags) override {
        if (code == INTERFACE_TRANSACTION) return BBinder::onTransact(code, data, reply, flags);
        if (code < FIRST_CALL_TRANSACTION || code > 0x00ffffff) {
            return BBinder::onTransact(code, data, reply, flags);
        }
        if (!data.checkInterface(this)) return PERMISSION_DENIED;
        if (reply == nullptr || (flags & FLAG_ONEWAY)) return BAD_VALUE;
        if (code == 0x00ffffff || code == 0x00fffffe) {
            if (data.dataAvail() != 0) return BAD_VALUE;
            if (const auto status = reply->writeNoException(); status != OK) return status;
            return code == 0x00ffffff ? reply->writeInt32(kVersion)
                                      : reply->writeString16(String16(kHash));
        }
        const auto uid = IPCThreadState::self()->getCallingUid();
        if (uid != AID_ROOT && uid != AID_SYSTEM && uid != AID_GRAPHICS) return PERMISSION_DENIED;
        bool accepted = false;
        int64_t first = 0, second = 0, hz = 0;
        int32_t first32 = 0, second32 = 0;
        switch (code) {
            case 1: // setDisplayDejitterConfig(long, long): MTK algorithm unavailable.
            case 5: // setLatencyHelper(long, long): not equivalent to a duration override.
                if (data.readInt64(&first) != OK || data.readInt64(&second) != OK) return BAD_VALUE;
                break;
            case 2: // setDuration(app ns, SF ns, refresh rate Hz).
                if (data.readInt64(&first) != OK || data.readInt64(&second) != OK ||
                    data.readInt64(&hz) != OK) return BAD_VALUE;
                break;
            case 3: // OS3 itself reports setPELT32 unsupported (false).
                if (data.readInt64(&first) != OK) return BAD_VALUE;
                break;
            case 4: // OS3 itself returns a frame count of zero.
                break;
            case 6: // setCpuPolicyMask(int, int).
            case 8: // setDisplayDejitterProcessId(int, int).
                if (data.readInt32(&first32) != OK || data.readInt32(&second32) != OK) return BAD_VALUE;
                break;
            case 7: // switchLatchUnsignalConfig(int): MTK-specific reference counting.
                if (data.readInt32(&first32) != OK) return BAD_VALUE;
                break;
            default:
                return UNKNOWN_TRANSACTION; // No V9 camera crop methods are advertised.
        }
        if (data.dataAvail() != 0) return BAD_VALUE;
        if (code == 2) {
            accepted = updateDurations(first, second, hz);
            if (accepted) mRefresh();
        }
        if (const auto status = reply->writeNoException(); status != OK) return status;
        return code == 4 ? reply->writeInt64(0) : reply->writeBool(accepted);
    }

private:
    const std::function<void()> mRefresh;
};
} // namespace

scheduler::VsyncConfigSet applyDurationOverrides(scheduler::VsyncConfigSet configs,
                                               nsecs_t vsyncPeriod) {
    if (vsyncPeriod <= 0) return configs;
    const auto hz = static_cast<int64_t>(std::llround(1000000000.0 /
                                                    static_cast<double>(vsyncPeriod)));
    std::lock_guard lock(gMutex);
    const auto found = gOverrides.find(hz);
    if (found == gOverrides.end()) return configs;
    const auto [app, sf] = found->second;
    for (auto* config : {&configs.early, &configs.earlyGpu, &configs.late}) {
        config->appWorkDuration = std::chrono::nanoseconds(app);
        config->sfWorkDuration = std::chrono::nanoseconds(sf);
        // Same WorkDuration conversion used by AOSP VsyncConfiguration.
        config->sfOffset = vsyncPeriod - sf % vsyncPeriod;
        if (sf >= vsyncPeriod) config->sfOffset -= vsyncPeriod;
        config->appOffset = vsyncPeriod - (app + sf) % vsyncPeriod;
    }
    return configs;
}

status_t registerMtkSfExt(std::function<void()> refresh) {
    const sp<IBinder> service = createMtkSfExt(std::move(refresh));
    const auto status = defaultServiceManager()->addService(
            String16("vendor.mediatek.framework.mtksf_ext.IMtkSF_ext/default"), service);
    ALOGI("emerald IMtkSF_ext V7 registration: %d", status);
    return status;
}

sp<IBinder> createMtkSfExt(std::function<void()> refresh) {
    return sp<MtkSfExt>::make(std::move(refresh));
}
} // namespace android::emerald
