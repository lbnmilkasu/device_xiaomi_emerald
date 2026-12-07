/*
 * Copyright (C) 2023-2026 Paranoid Android
 * SPDX-License-Identifier: Apache-2.0
 */
package com.xiaomi.settings.battery

import android.os.SystemProperties
import android.util.Log
import java.io.File

object BatteryUtils {
    private const val TAG = "XiaomiBatteryUtils"
    const val PREF_CHARGING_CTRL = "charging_control"
    const val PREF_CHARGING_LIMIT = "charging_limit"
    private const val NODE_SUSPEND = "/sys/class/power_supply/battery/input_suspend"
    private const val PROP_SUSPEND = "sys.emerald.charge_suspend"

    fun isSupported(): Boolean = File(NODE_SUSPEND).exists()

    fun isChargingSuspended(): Boolean = SystemProperties.getBoolean(PROP_SUSPEND, false)

    // init owns the sysfs write. No root process, world-writable node or app
    // sysfs write permission is needed. The request property is boolean-typed.
    fun setChargingSuspendAsync(suspend: Boolean) {
        if (!isSupported()) return
        val value = if (suspend) "1" else "0"
        if (SystemProperties.get(PROP_SUSPEND) == value) return
        try {
            SystemProperties.set(PROP_SUSPEND, value)
        } catch (e: RuntimeException) {
            Log.e(TAG, "Unable to request charging suspend=$suspend", e)
        }
    }
}
