/* SPDX-License-Identifier: Apache-2.0 */
package com.android.server.biometrics.sensors;

import android.hardware.biometrics.BiometricRequestConstants;
import android.os.IBinder;
import android.os.Parcel;
import android.os.RemoteException;
import android.os.ServiceManager;
import android.util.Slog;

import java.io.File;

/** Supplies the UI state expected by the pinned OS3 optical fingerprint engine. */
final class EmeraldFodEngine {
    private static final String TAG = "EmeraldFodEngine";
    private static final boolean ENABLED =
            new File("/system/etc/emerald/enable-os3-fod-engine").exists();
    private static final String DESCRIPTOR =
            "vendor.xiaomi.hardware.fingerprintextension.IXiaomiFingerprint";
    private static final String SERVICE = DESCRIPTOR + "/default";
    // OS3 IXiaomiFingerprint V1: int extCmd(int cmd, int param).
    private static final int TRANSACTION_EXT_CMD = IBinder.FIRST_CALL_TRANSACTION;
    private static final int UI_STATE = 1;
    private static final int OPERATION_STATE = 4;
    private static final int IDLE = 0;
    private static final int ENROLL = 1;
    private static final int AUTHENTICATE = 3;

    private EmeraldFodEngine() {}

    static void show(int reason) {
        if (!ENABLED) return;
        final IBinder binder = ServiceManager.checkService(SERVICE);
        if (binder == null) {
            Slog.w(TAG, "OS3 fingerprint extension unavailable");
            return;
        }
        final int state = reason == BiometricRequestConstants.REASON_ENROLL_FIND_SENSOR
                || reason == BiometricRequestConstants.REASON_ENROLL_ENROLLING
                ? ENROLL : AUTHENTICATE;
        try {
            extCmd(binder, OPERATION_STATE, state);
            extCmd(binder, UI_STATE, 1);
        } catch (RemoteException | RuntimeException e) {
            Slog.w(TAG, "Unable to enable OS3 fingerprint UI state", e);
            clear(binder);
        }
    }

    static void hide() {
        if (!ENABLED) return;
        final IBinder binder = ServiceManager.checkService(SERVICE);
        if (binder != null) clear(binder);
    }

    private static void clear(IBinder binder) {
        // Attempt both resets even if the first transaction fails.
        for (int command : new int[] { UI_STATE, OPERATION_STATE }) {
            try {
                extCmd(binder, command, IDLE);
            } catch (RemoteException | RuntimeException e) {
                Slog.w(TAG, "Unable to clear OS3 fingerprint state " + command, e);
            }
        }
    }

    private static void extCmd(IBinder binder, int command, int value)
            throws RemoteException {
        final Parcel data = Parcel.obtain();
        final Parcel reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(DESCRIPTOR);
            data.writeInt(command);
            data.writeInt(value);
            if (!binder.transact(TRANSACTION_EXT_CMD, data, reply, 0)) {
                throw new RemoteException("Unsupported OS3 fingerprint extension transaction");
            }
            reply.readException();
            final int result = reply.readInt();
            if (result != 0) {
                throw new RemoteException("OS3 fingerprint extension error " + result);
            }
        } finally {
            reply.recycle();
            data.recycle();
        }
    }
}
