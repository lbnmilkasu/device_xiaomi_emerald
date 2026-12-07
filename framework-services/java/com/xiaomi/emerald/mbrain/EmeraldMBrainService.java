// SPDX-License-Identifier: Apache-2.0
package com.xiaomi.emerald.mbrain;

import android.app.ActivityManager;
import android.app.usage.NetworkStats;
import android.app.usage.NetworkStatsManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.hardware.display.DisplayManager;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.net.wifi.WifiInfo;
import android.os.BatteryManager;
import android.os.Binder;
import android.os.Build;
import android.os.Debug;
import android.os.IBinder;
import android.os.Parcel;
import android.os.Process;
import android.os.RemoteException;
import android.os.SystemProperties;
import android.provider.Settings;
import android.telephony.TelephonyManager;
import android.telephony.SubscriptionManager;
import android.telephony.SignalStrength;
import android.util.DisplayMetrics;
import android.util.Slog;
import android.view.Display;

import com.android.server.SystemService;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.List;
import java.util.TimeZone;

/** AOSP telemetry query provider implementing the OS3 IMBrainJava V1 wire ABI.
 * No HyperOS JARs, vendor debug commands, filesystem traversal, background event
 * collection or fabricated success responses are used.
 */
public final class EmeraldMBrainService extends SystemService {
    private static final String TAG = "EmeraldMBrain";
    private static final String DESCRIPTOR = "vendor.mediatek.hardware.mbrainj.IMBrainJava";
    private static final String HASH = "9e1750e79506cb9be0113cec395852f90000558d";
    private static final int VERSION = 1;
    private static final int MAX_REQUEST_CHARS = 16384;
    private static final int MAX_PIDS = 64;

    public EmeraldMBrainService(Context context) { super(context); }

    @Override public void onStart() {
        publishBinderService(DESCRIPTOR + "/default", new Endpoint());
        Slog.i(TAG, "Published IMBrainJava V1 AOSP query provider");
    }

    private final class Endpoint extends Binder {
        Endpoint() {
            attachInterface(null, DESCRIPTOR);
            markVintfStability();
        }

        @Override protected boolean onTransact(int code, Parcel data, Parcel reply, int flags)
                throws RemoteException {
            if (code == IBinder.INTERFACE_TRANSACTION) {
                reply.writeString(DESCRIPTOR);
                return true;
            }
            if (code < 1 || code > 0x00ffffff) return super.onTransact(code, data, reply, flags);
            data.enforceInterface(DESCRIPTOR);
            if (reply == null || (flags & IBinder.FLAG_ONEWAY) != 0) {
                throw new IllegalArgumentException("OS3 IMBrainJava methods are synchronous");
            }
            if (code == 0x00ffffff || code == 0x00fffffe) {
                data.enforceNoDataAvail();
                reply.writeNoException();
                if (code == 0x00ffffff) reply.writeInt(VERSION); else reply.writeString(HASH);
                return true;
            }
            if (code != 1 && code != 2) return super.onTransact(code, data, reply, flags);
            int uid = Binder.getCallingUid();
            // The actual stock mtk-mbrain daemon runs as root. System is also
            // permitted for framework callers; apps cannot query private data.
            if (uid != Process.ROOT_UID && uid != Process.SYSTEM_UID) {
                throw new SecurityException("IMBrainJava query caller must be root/system");
            }
            String request = data.readString();
            data.enforceNoDataAvail();
            if (request == null || request.length() > MAX_REQUEST_CHARS) {
                throw new IllegalArgumentException("Invalid IMBrainJava request length");
            }
            String response = null;
            if (code == 2) {
                long identity = Binder.clearCallingIdentity();
                try { response = query(request); }
                finally { Binder.restoreCallingIdentity(identity); }
            }
            // notify(String) is deliberately empty in the original OS3 server.
            reply.writeNoException();
            if (code == 2) reply.writeString(response);
            return true;
        }
    }

    private static JSONObject success() throws JSONException {
        return new JSONObject().put("result", 1);
    }

    private static String failure(String reason) {
        try { return new JSONObject().put("result", 0).put("reason", reason).toString(); }
        catch (JSONException impossible) { throw new IllegalStateException(impossible); }
    }

    private String query(String request) {
        try {
            JSONObject task = new JSONObject(request);
            switch (task.optInt("command", 0)) {
                case 1001: return osInfo().toString();
                case 1002: return appInfo(task).toString();
                case 1004: return chargeInfo().toString();
                case 1006: return uidTraffic(task).toString();
                case 1007: return allApplications().toString();
                case 1008: return displayInfo().toString();
                case 1009: return connectivityInfo().put("airplane", Settings.Global.getInt(
                        getContext().getContentResolver(), Settings.Global.AIRPLANE_MODE_ON, 0)).toString();
                case 1010: return systemTraffic().toString();
                case 1012: return processMemory(task).toString();
                // 1011 includes proprietary USB/audio state semantics, 1013
                // reads AEE files, 8001 controls MTKLogger, 9001/99999 require
                // the vendor debug bridge. Explicit failure preserves truth.
                default: return failure("Unsupported task on AOSP: " + task.optInt("command", 0));
            }
        } catch (JSONException | PackageManager.NameNotFoundException | RemoteException | RuntimeException e) {
            return failure(e.getClass().getSimpleName() + ": " + e.getMessage());
        }
    }

    private JSONObject osInfo() throws JSONException {
        String androidId = Settings.Secure.getString(getContext().getContentResolver(), Settings.Secure.ANDROID_ID);
        return success().put("manufacturer", Build.SOC_MANUFACTURER).put("model", Build.SOC_MODEL)
                .put("android_version", Build.VERSION.RELEASE).put("android_sdk", Build.VERSION.SDK_INT)
                .put("serial", Build.SERIAL)
                .put("android_id", androidId == null ? "" : androidId)
                .put("kernel", SystemProperties.get("ro.kernel.version", System.getProperty("os.version", "")))
                .put("product", Build.DEVICE).put("timezone", TimeZone.getDefault().getID());
    }

    private JSONObject packageInfo(String name) throws PackageManager.NameNotFoundException, JSONException {
        PackageInfo p = getContext().getPackageManager().getPackageInfo(name, 0);
        JSONObject result = new JSONObject().put("uid", p.applicationInfo.uid).put("packagename", name);
        if (p.versionName != null) result.put("version", p.versionName);
        if (p.firstInstallTime > 0) result.put("installtime", p.firstInstallTime);
        if (p.lastUpdateTime > 0) result.put("updatetime", p.lastUpdateTime);
        return result;
    }

    private int taskUid(JSONObject task) throws PackageManager.NameNotFoundException {
        int uid = task.has("uid") ? task.optInt("uid", -1)
                : getContext().getPackageManager().getApplicationInfo(task.optString("packagename"), 0).uid;
        if (uid < 0) throw new IllegalArgumentException("Missing/invalid uid");
        return uid;
    }

    private JSONObject appInfo(JSONObject task) throws PackageManager.NameNotFoundException, JSONException {
        int uid = taskUid(task);
        if (!Process.isApplicationUid(uid)) throw new IllegalArgumentException("Not an application uid");
        JSONArray apps = new JSONArray(), processes = new JSONArray();
        String[] names = getContext().getPackageManager().getPackagesForUid(uid);
        if (names == null) throw new IllegalArgumentException("No packages for uid");
        for (String name : names) apps.put(packageInfo(name));
        ActivityManager am = getContext().getSystemService(ActivityManager.class);
        List<ActivityManager.RunningAppProcessInfo> running = am.getRunningAppProcesses();
        if (running != null) for (ActivityManager.RunningAppProcessInfo p : running) {
            if (p.uid == uid) processes.put(new JSONObject().put("pid", p.pid).put("processname", p.processName));
        }
        return success().put("uid", uid).put("apps", apps).put("pids", processes);
    }

    private JSONObject allApplications() throws JSONException, PackageManager.NameNotFoundException {
        JSONArray apps = new JSONArray();
        List<ApplicationInfo> installed = getContext().getPackageManager().getInstalledApplications(0);
        if (installed.size() > 2000) throw new IllegalStateException("Package inventory exceeds response limit");
        for (ApplicationInfo app : installed) {
            JSONObject p = packageInfo(app.packageName);
            // OS3's uids array holds package/uid/version objects, not integers.
            p.remove("installtime"); p.remove("updatetime"); apps.put(p);
        }
        return success().put("uids", apps);
    }

    private JSONObject chargeInfo() throws JSONException {
        Intent battery = getContext().registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if (battery == null) throw new IllegalStateException("Battery state unavailable");
        int status = battery.getIntExtra(BatteryManager.EXTRA_STATUS, BatteryManager.BATTERY_STATUS_UNKNOWN);
        int wireStatus;
        switch (status) {
            case BatteryManager.BATTERY_STATUS_NOT_CHARGING: wireStatus = 0; break;
            case BatteryManager.BATTERY_STATUS_CHARGING: wireStatus = 1; break;
            case BatteryManager.BATTERY_STATUS_DISCHARGING: wireStatus = 2; break;
            case BatteryManager.BATTERY_STATUS_FULL: wireStatus = 3; break;
            default: wireStatus = 4;
        }
        int plugged = battery.getIntExtra(BatteryManager.EXTRA_PLUGGED, -1), approach;
        switch (plugged) {
            case 2: approach = 0; break; // USB
            case 1: approach = 1; break; // AC
            case 4: approach = 2; break; // wireless
            case 8: approach = 3; break; // dock
            case 0: approach = 5; break; // battery
            default: approach = 4;
        }
        return success().put("charge_status", wireStatus).put("charge_approach", approach)
                .put("level", battery.getIntExtra(BatteryManager.EXTRA_LEVEL, -1));
    }

    private JSONObject displayInfo() throws JSONException {
        Display display = getContext().getSystemService(DisplayManager.class).getDisplay(Display.DEFAULT_DISPLAY);
        if (display == null) throw new IllegalStateException("Default display unavailable");
        DisplayMetrics metrics = new DisplayMetrics(); display.getRealMetrics(metrics);
        return success().put("refresh_rate", (int) display.getRefreshRate())
                .put("screen_width", metrics.widthPixels).put("screen_height", metrics.heightPixels)
                .put("brightness", Settings.System.getInt(getContext().getContentResolver(),
                                                         Settings.System.SCREEN_BRIGHTNESS, -1));
    }

    private JSONObject connectivityInfo() throws JSONException {
        ConnectivityManager cm = getContext().getSystemService(ConnectivityManager.class);
        NetworkCapabilities caps = cm.getNetworkCapabilities(cm.getActiveNetwork());
        if (caps == null) return success().put("isConnected", 0);
        if (caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) {
            if (!(caps.getTransportInfo() instanceof WifiInfo)) {
                throw new IllegalStateException("Wi-Fi transport details unavailable");
            }
            WifiInfo wifi = (WifiInfo) caps.getTransportInfo();
            return success().put("isConnected", 1).put("wifiInfo", new JSONObject()
                    .put("standard", wifi.getWifiStandard()).put("frequency", wifi.getFrequency()));
        }
        if (caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)) {
            int subscription = SubscriptionManager.getDefaultDataSubscriptionId();
            if (!SubscriptionManager.isValidSubscriptionId(subscription)) {
                throw new IllegalStateException("Default data subscription unavailable");
            }
            TelephonyManager tm = getContext().getSystemService(TelephonyManager.class)
                    .createForSubscriptionId(subscription);
            SignalStrength signal = tm.getSignalStrength();
            String operator = tm.getSimOperator();
            if (signal == null || operator == null || operator.isEmpty()) {
                throw new IllegalStateException("Cellular details unavailable");
            }
            return success().put("isConnected", 1).put("cellularInfo", new JSONObject()
                    .put("type", tm.getDataNetworkType()).put("signal_strength_level", signal.getLevel())
                    .put("sim_operator", Integer.parseInt(operator)));
        }
        return success().put("isConnected", 0);
    }

    private String subscriber(int networkType) {
        return networkType == ConnectivityManager.TYPE_MOBILE
                ? getContext().getSystemService(TelephonyManager.class).getSubscriberId() : "";
    }

    private long[] traffic(int networkType, Integer uid) throws RemoteException {
        NetworkStatsManager manager = getContext().getSystemService(NetworkStatsManager.class);
        long[] totals = new long[4];
        if (uid == null) {
            NetworkStats.Bucket b = manager.querySummaryForDevice(networkType, subscriber(networkType),
                                                                 Long.MIN_VALUE, Long.MAX_VALUE);
            totals[0] = b.getTxBytes(); totals[1] = b.getTxPackets();
            totals[2] = b.getRxBytes(); totals[3] = b.getRxPackets();
        } else {
            try (NetworkStats stats = manager.queryDetailsForUid(networkType, subscriber(networkType),
                    Long.MIN_VALUE, Long.MAX_VALUE, uid)) {
                if (stats == null) throw new IllegalStateException("Network stats unavailable");
                NetworkStats.Bucket b = new NetworkStats.Bucket();
                while (stats.hasNextBucket()) {
                    if (!stats.getNextBucket(b)) break;
                    totals[0] += b.getTxBytes(); totals[1] += b.getTxPackets();
                    totals[2] += b.getRxBytes(); totals[3] += b.getRxPackets();
                }
            }
        }
        return totals;
    }

    private JSONObject uidTraffic(JSONObject task) throws JSONException, PackageManager.NameNotFoundException, RemoteException {
        int uid = taskUid(task);
        long[] wifi = traffic(ConnectivityManager.TYPE_WIFI, uid), mobile = traffic(ConnectivityManager.TYPE_MOBILE, uid);
        return success().put("txByte", wifi[0] + mobile[0]).put("txPacket", wifi[1] + mobile[1])
                .put("rxByte", wifi[2] + mobile[2]).put("rxPacket", wifi[3] + mobile[3]);
    }

    private JSONObject systemTraffic() throws JSONException, RemoteException {
        long[] wifi = traffic(ConnectivityManager.TYPE_WIFI, null), mobile = traffic(ConnectivityManager.TYPE_MOBILE, null);
        return success().put("wifiTxByte", wifi[0]).put("wifiTxPacket", wifi[1])
                .put("wifiRxByte", wifi[2]).put("wifiRxPacket", wifi[3])
                .put("mobileTxByte", mobile[0]).put("mobileTxPacket", mobile[1])
                .put("mobileRxByte", mobile[2]).put("mobileRxPacket", mobile[3]);
    }

    private JSONObject processMemory(JSONObject task) throws JSONException {
        JSONArray requested = task.optJSONArray("pid");
        if (requested == null || requested.length() == 0 || requested.length() > MAX_PIDS) {
            throw new IllegalArgumentException("Expected 1..64 pids");
        }
        int[] pids = new int[requested.length()];
        for (int i = 0; i < pids.length; i++) {
            pids[i] = requested.getInt(i);
            if (pids[i] <= 0) throw new IllegalArgumentException("Invalid pid");
        }
        Debug.MemoryInfo[] memories;
        if (task.optInt("ams", 1) == 1) {
            memories = getContext().getSystemService(ActivityManager.class).getProcessMemoryInfo(pids);
        } else {
            memories = new Debug.MemoryInfo[pids.length];
            for (int i = 0; i < pids.length; i++) {
                memories[i] = new Debug.MemoryInfo(); Debug.getMemoryInfo(pids[i], memories[i]);
            }
        }
        if (memories == null || memories.length != pids.length) throw new IllegalStateException("Incomplete memory data");
        JSONArray result = new JSONArray();
        for (int i = 0; i < pids.length; i++) {
            Debug.MemoryInfo m = memories[i];
            int uss = m.getTotalPrivateDirty() + m.getTotalPrivateClean();
            result.put(new JSONObject().put("pid", pids[i]).put("pss", m.getTotalPss()).put("uss", uss)
                    .put("rss", uss + m.getTotalSharedDirty() + m.getTotalSharedClean())
                    .put("swap", m.getTotalSwappablePss()).put("javaHeap", m.dalvikPss).put("nativeHeap", m.nativePss));
        }
        return success().put("process", result);
    }
}
