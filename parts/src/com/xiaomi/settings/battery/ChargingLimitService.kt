/*
 * Copyright (C) 2023-2026 Paranoid Android
 * SPDX-License-Identifier: Apache-2.0
 */
package com.xiaomi.settings.battery

import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.IBinder
import androidx.preference.PreferenceManager

class ChargingLimitService : Service() {
    private var receiverRegistered = false
    private val batteryReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            if (intent.action == Intent.ACTION_BATTERY_CHANGED) updateChargingState(intent)
        }
    }

    override fun onCreate() {
        super.onCreate()
        registerReceiver(batteryReceiver, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        receiverRegistered = true
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        updateChargingState(registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED)))
        return START_STICKY
    }

    private fun updateChargingState(intent: Intent?) {
        intent ?: return
        val prefs = PreferenceManager.getDefaultSharedPreferences(createDeviceProtectedStorageContext())
        val enabled = prefs.getBoolean(BatteryUtils.PREF_CHARGING_CTRL, false)
        val plugged = intent.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0
        val level = intent.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
        val scale = intent.getIntExtra(BatteryManager.EXTRA_SCALE, 100)
        val limit = prefs.getInt(BatteryUtils.PREF_CHARGING_LIMIT, 80)
        val suspend = ChargingLimitPolicy.shouldSuspend(enabled, plugged, level, scale,
                limit, BatteryUtils.isChargingSuspended())
        BatteryUtils.setChargingSuspendAsync(suspend)
    }

    override fun onDestroy() {
        if (receiverRegistered) unregisterReceiver(batteryReceiver)
        BatteryUtils.setChargingSuspendAsync(false)
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null
}
