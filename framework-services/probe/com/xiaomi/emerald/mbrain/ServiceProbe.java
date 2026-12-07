// SPDX-License-Identifier: Apache-2.0
package com.xiaomi.emerald.mbrain;

import android.os.IBinder;
import android.os.Parcel;
import android.os.Process;
import android.os.ServiceManager;
import org.json.JSONObject;

/** Read-only integration probe. Run via app_process after adb root.
 * No duration/performance changes, vendor debug actions or private data logging.
 */
public final class ServiceProbe {
    private static final String SF = "vendor.mediatek.framework.mtksf_ext.IMtkSF_ext";
    private static final String JAVA = "vendor.mediatek.hardware.mbrainj.IMBrainJava";

    private static IBinder service(String descriptor) {
        IBinder binder = ServiceManager.checkService(descriptor + "/default");
        if (binder == null) throw new IllegalStateException("Missing service: " + descriptor);
        return binder;
    }

    private static Parcel call(IBinder binder, String descriptor, int code, String argument)
            throws Exception {
        Parcel data = Parcel.obtain(), reply = Parcel.obtain();
        boolean keep = false;
        try {
            data.writeInterfaceToken(descriptor);
            if (argument != null) data.writeString(argument);
            if (!binder.transact(code, data, reply, 0)) throw new IllegalStateException("Unknown transaction " + code);
            reply.readException();
            keep = true;
            return reply;
        } finally {
            data.recycle();
            if (!keep) reply.recycle();
        }
    }

    private static void metadata(IBinder binder, String descriptor, int expectedVersion, String expectedHash)
            throws Exception {
        Parcel version = call(binder, descriptor, 0x00ffffff, null);
        try {
            if (version.readInt() != expectedVersion) throw new IllegalStateException("Unexpected interface version");
        } finally { version.recycle(); }
        Parcel hash = call(binder, descriptor, 0x00fffffe, null);
        try {
            if (!expectedHash.equals(hash.readString())) throw new IllegalStateException("Unexpected interface hash");
        } finally { hash.recycle(); }
    }

    public static void main(String[] args) throws Exception {
        if (Process.myUid() != Process.ROOT_UID) throw new SecurityException("Run after adb root");
        IBinder sf = service(SF), java = service(JAVA);
        metadata(sf, SF, 7, "9d7ef11071cddf9ef54ea4e87c81326d15414593");
        metadata(java, JAVA, 1, "9e1750e79506cb9be0113cec395852f90000558d");
        Parcel frames = call(sf, SF, 4, null);
        try {
            if (frames.readLong() != 0) throw new IllegalStateException("Unexpected OS3 frame-counter semantics");
        } finally { frames.recycle(); }
        Parcel notify = call(java, JAVA, 1, "{}"); notify.recycle();
        for (String request : new String[]{"{\"command\":1001}", "{\"command\":1004}"}) {
            Parcel response = call(java, JAVA, 2, request);
            try {
                if (new JSONObject(response.readString()).optInt("result") != 1) {
                    throw new IllegalStateException("AOSP query failed (inspect service/system logs)");
                }
            } finally { response.recycle(); }
        }
        for (String request : new String[]{"{", "{\"command\":8001}"}) {
            Parcel response = call(java, JAVA, 2, request);
            try {
                if (new JSONObject(response.readString()).optInt("result", -1) != 0) {
                    throw new IllegalStateException("Invalid/unsupported query claimed success");
                }
            } finally { response.recycle(); }
        }
        System.out.println("PASS: registered SF V7 / Java V1 metadata, wire calls and query/failure responses.");
        System.out.println("Scheduler tuning, telemetry event callbacks and all hardware features require separate tests.");
    }
}
