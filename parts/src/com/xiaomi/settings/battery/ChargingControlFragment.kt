/*
 * Copyright (C) 2023-2026 Paranoid Android
 *
 * SPDX-License-Identifier: Apache-2.0
 */

package com.xiaomi.settings.battery

import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import androidx.preference.Preference
import com.android.settingslib.widget.MainSwitchPreference
import com.android.settingslib.widget.SettingsBasePreferenceFragment
import com.android.settingslib.widget.SliderPreference
import com.xiaomi.settings.R

class ChargingControlFragment : SettingsBasePreferenceFragment(),
    Preference.OnPreferenceChangeListener {

    private var mLimitPref: SliderPreference? = null
    private var mMasterSwitch: MainSwitchPreference? = null

    override fun onCreatePreferences(savedInstanceState: Bundle?, rootKey: String?) {
        setPreferencesFromResource(R.xml.charging_control_settings, rootKey)

        mLimitPref = findPreference<SliderPreference>(BatteryUtils.PREF_CHARGING_LIMIT)?.apply {
            onPreferenceChangeListener = this@ChargingControlFragment
            updateSummary(value)
        }

        mMasterSwitch = findPreference<MainSwitchPreference>(BatteryUtils.PREF_CHARGING_CTRL)?.apply {
            onPreferenceChangeListener = this@ChargingControlFragment
        }
        if (!BatteryUtils.isSupported()) {
            mMasterSwitch?.isEnabled = false
            mMasterSwitch?.summary = getString(R.string.charging_control_unavailable)
            mLimitPref?.isEnabled = false
        }
    }

    override fun onPreferenceChange(preference: Preference, newValue: Any): Boolean {
        if (preference == mLimitPref) updateSummary(newValue as Int)

        // Preference persistence happens after this callback returns. Evaluate
        // on the next main-loop turn so the service reads the new settings.
        val appContext = requireContext().applicationContext
        Handler(Looper.getMainLooper()).post {
            appContext.startService(Intent(appContext, ChargingLimitService::class.java))
        }
        return true
    }

    private fun updateSummary(value: Int) {
        mLimitPref?.summary = getString(R.string.charging_limit_summary, value)
    }

    override fun onDestroyView() {
        mLimitPref?.onPreferenceChangeListener = null
        mMasterSwitch?.onPreferenceChangeListener = null
        mLimitPref = null
        mMasterSwitch = null
        super.onDestroyView()
    }
}
