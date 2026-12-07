// SPDX-License-Identifier: Apache-2.0
#pragma once

#include <functional>
#include <binder/IBinder.h>
#include <scheduler/VsyncConfig.h>
#include <utils/Errors.h>

namespace android::emerald {
// Called after Scheduler/EventThreads exist. The refresh callback posts work to
// SF's main thread; Binder threads never mutate Scheduler's private state.
status_t registerMtkSfExt(std::function<void()> refresh);
sp<IBinder> createMtkSfExt(std::function<void()> refresh);
scheduler::VsyncConfigSet applyDurationOverrides(scheduler::VsyncConfigSet configs,
                                               nsecs_t vsyncPeriod);
} // namespace android::emerald
