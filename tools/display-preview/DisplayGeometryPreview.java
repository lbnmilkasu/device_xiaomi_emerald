// SPDX-License-Identifier: Apache-2.0
package com.xiaomi.emerald.preview;

import java.io.BufferedReader;
import java.io.FileReader;
import java.lang.reflect.Method;

/** Root-only, DSU-only preview of dimension resources. Not a ROM product package. */
public final class DisplayGeometryPreview {
    public static void main(String[] args) throws Exception {
        Class<?> process = Class.forName("android.os.Process");
        if (((Integer) process.getMethod("myUid").invoke(null)) != 0) {
            throw new SecurityException("Root is required");
        }
        Class<?> props = Class.forName("android.os.SystemProperties");
        String version = (String) props.getMethod("get", String.class).invoke(null, "ro.axion.version");
        if (!version.contains("NOESIS") || args.length != 3) {
            throw new IllegalArgumentException("Use only in the Axion DSU: target name values.tsv");
        }
        String target = args[0], name = args[1];
        if (!(target.equals("android") || target.equals("com.android.systemui"))
                || !name.matches("EmeraldUi[A-Za-z0-9_]+")) {
            throw new IllegalArgumentException("Unexpected target or overlay name");
        }
        Class<?> fabricated = Class.forName("android.content.om.FabricatedOverlay");
        Object overlay = fabricated.getConstructor(String.class, String.class).newInstance(name, target);
        fabricated.getMethod("setOwningPackage", String.class).invoke(overlay, "com.android.shell");
        Method dimension = fabricated.getMethod("setResourceValue", String.class,
                float.class, int.class, String.class);
        int count = 0;
        try (BufferedReader input = new BufferedReader(new FileReader(args[2]))) {
            String line;
            while ((line = input.readLine()) != null) {
                if (line.isEmpty()) continue;
                String[] row = line.split("\t", -1);
                if (row.length != 4 || !row[0].startsWith(target + ":dimen/")) {
                    throw new IllegalArgumentException("Malformed dimension row");
                }
                int unit;
                if (row[2].equals("px")) unit = 0;
                else if (row[2].equals("dp")) unit = 1;
                else throw new IllegalArgumentException("Only px and dp are supported");
                float value = Float.parseFloat(row[1]);
                if (!Float.isFinite(value) || value < 0 || value > 256) {
                    throw new IllegalArgumentException("Dimension outside geometry preview range");
                }
                dimension.invoke(overlay, row[0], value, unit, row[3].isEmpty() ? null : row[3]);
                count++;
            }
        }
        if (count == 0) throw new IllegalArgumentException("No dimensions supplied");
        Class<?> builderType = Class.forName("android.content.om.OverlayManagerTransaction$Builder");
        Object builder = builderType.getConstructor().newInstance();
        builderType.getMethod("registerFabricatedOverlay", fabricated).invoke(builder, overlay);
        Object transaction = builderType.getMethod("build").invoke(builder);
        Class<?> services = Class.forName("android.os.ServiceManager");
        Object binder = services.getMethod("getService", String.class).invoke(null, "overlay");
        Class<?> stub = Class.forName("android.content.om.IOverlayManager$Stub");
        Object manager = stub.getMethod("asInterface", Class.forName("android.os.IBinder"))
                .invoke(null, binder);
        Class.forName("android.content.om.IOverlayManager").getMethod("commit",
                Class.forName("android.content.om.OverlayManagerTransaction"))
                .invoke(manager, transaction);
        System.out.println("Registered com.android.shell:" + name + " with " + count + " dimensions");
    }
}
