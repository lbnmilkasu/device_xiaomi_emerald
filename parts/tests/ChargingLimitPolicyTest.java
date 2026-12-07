/* SPDX-License-Identifier: Apache-2.0 */
import com.xiaomi.settings.battery.ChargingLimitPolicy;

public final class ChargingLimitPolicyTest {
    private static void check(boolean expected, boolean actual, String description) {
        if (expected != actual) throw new AssertionError(description);
    }

    public static void main(String[] args) {
        check(false, ChargingLimitPolicy.shouldSuspend(true, true, 79, 100, 80, false), "Charge below threshold");
        check(true, ChargingLimitPolicy.shouldSuspend(true, true, 80, 100, 80, false), "Stop at threshold");
        check(true, ChargingLimitPolicy.shouldSuspend(true, true, 79, 100, 80, true), "Hold within hysteresis");
        check(false, ChargingLimitPolicy.shouldSuspend(true, true, 78, 100, 80, true), "Resume two percent below threshold");
        check(false, ChargingLimitPolicy.shouldSuspend(false, true, 95, 100, 80, true), "Disabling releases suspend");
        check(false, ChargingLimitPolicy.shouldSuspend(true, false, 95, 100, 80, true), "Unplugging releases suspend");
        check(true, ChargingLimitPolicy.shouldSuspend(true, true, 160, 200, 80, false), "Normalize non-100 scale");
        check(true, ChargingLimitPolicy.shouldSuspend(true, true, -1, 100, 80, true), "Unknown level preserves state");
        check(false, ChargingLimitPolicy.shouldSuspend(true, true, 80, 0, 80, false), "Invalid scale preserves state");
        check(true, ChargingLimitPolicy.shouldSuspend(true, true, 95, 100, 90, false), "Lowering limit stops charge");
        check(false, ChargingLimitPolicy.shouldSuspend(true, true, 80, 100, 90, true), "Raising limit resumes charge");
        System.out.println("PASS: 11 charge-limit transition checks");
    }
}
