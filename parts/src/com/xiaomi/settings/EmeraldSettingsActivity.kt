// SPDX-License-Identifier: Apache-2.0
package com.xiaomi.settings

import android.content.Intent
import android.os.Bundle
import androidx.preference.Preference
import androidx.preference.PreferenceFragmentCompat
import com.android.settingslib.collapsingtoolbar.CollapsingToolbarBaseActivity
import com.android.settingslib.collapsingtoolbar.R as CollapsingToolbarR
import com.xiaomi.settings.battery.ChargingControlActivity
import com.xiaomi.settings.gamebar.GameBarSettingsActivity

class EmeraldSettingsActivity : CollapsingToolbarBaseActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (savedInstanceState == null) {
            supportFragmentManager.beginTransaction()
                .replace(CollapsingToolbarR.id.content_frame, MenuFragment())
                .commit()
        }
    }

    class MenuFragment : PreferenceFragmentCompat() {
        override fun onCreatePreferences(savedInstanceState: Bundle?, rootKey: String?) {
            val context = requireContext()
            preferenceScreen = preferenceManager.createPreferenceScreen(context).apply {
                addPreference(Preference(context).apply {
                    setTitle(R.string.charging_control_title)
                    setSummary(R.string.charging_control_summary)
                    intent = Intent(context, ChargingControlActivity::class.java)
                })
                addPreference(Preference(context).apply {
                    setTitle(R.string.game_bar_title)
                    setSummary(R.string.game_bar_summary)
                    intent = Intent(context, GameBarSettingsActivity::class.java)
                })
            }
        }
    }
}
