/* SPDX-License-Identifier: Apache-2.0 */
package com.xiaomi.settings.battery;

/** Charge threshold decisions, separate from Android and sysfs access. */
public final class ChargingLimitPolicy {
    private ChargingLimitPolicy() {}

    public static boolean shouldSuspend(boolean enabled, boolean plugged,
            int level, int scale, int limit, boolean wasSuspended) {
        if (!enabled || !plugged) return false;
        if (level < 0 || scale <= 0) return wasSuspended;
        int percent = (int) Math.max(0, Math.min(100, (long) level * 100 / scale));
        int threshold = Math.max(10, Math.min(100, limit));
        return wasSuspended ? percent > threshold - 2 : percent >= threshold;
    }
}
