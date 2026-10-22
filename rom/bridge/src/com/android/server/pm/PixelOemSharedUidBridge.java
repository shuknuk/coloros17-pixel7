package com.android.server.pm;

import android.content.pm.Signature;
import android.content.pm.SigningDetails;
import java.io.File;
import java.io.IOException;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

/** Narrow compatibility rule for three immutable, original Google-signed APKs.
 * Called only after ordinary per-package signature/update verification succeeds.
 * It does not replace APK verification, signing details or shared UID ownership.
 */
public final class PixelOemSharedUidBridge {
    private static final String GOOGLE =
            "f76b29d3728db38bf9368ebdaf6d3c3065e1f15019cf952d85d5fa0bfc4a0b24";
    private static final String OEM =
            "e49802409584ce53152a9000820a51e4fa8a723b7bcc263e335240acf100bf9e";

    private PixelOemSharedUidBridge() {}

    public static boolean allowsImmutableScan(PackageSetting pkg, SigningDetails candidate,
            SharedUserSetting owner) {
        if (pkg == null || candidate == null || owner == null || !pkg.isSystem()) {
            return false;
        }
        final String name = pkg.getPackageName();
        final String directory;
        final String uid;
        final String apk;
        if ("com.samsung.slsi.telephony.oem.oemrilhookservice".equals(name)) {
            directory = "/system_ext/app/OemRilHookService";
            apk = "OemRilHookService.apk";
            uid = "android.uid.phone";
        } else if ("com.google.android.iwlan".equals(name)) {
            directory = "/system_ext/priv-app/Iwlan";
            apk = "Iwlan.apk";
            uid = "android.uid.system";
        } else if ("com.android.qns".equals(name)) {
            directory = "/system_ext/priv-app/PixelQualifiedNetworksService";
            apk = "PixelQualifiedNetworksService.apk";
            uid = "android.uid.system";
        } else {
            return false;
        }
        if (!uid.equals(owner.getName())) {
            return false;
        }
        final File code = pkg.getPath();
        if (code == null) {
            return false;
        }
        try {
            final String path = code.getCanonicalPath();
            if (!directory.equals(path) && !(directory + "/" + apk).equals(path)) {
                return false;
            }
            return signedOnlyBy(candidate, GOOGLE) && signedOnlyBy(owner.getSigningDetails(), OEM);
        } catch (IOException | NoSuchAlgorithmException | RuntimeException invalid) {
            return false;
        }
    }

    private static boolean signedOnlyBy(SigningDetails details, String expected)
            throws NoSuchAlgorithmException {
        if (details == null) {
            return false;
        }
        Signature[] signatures = details.getSignatures();
        if (signatures == null || signatures.length != 1 || signatures[0] == null) {
            return false;
        }
        byte[] certificate = signatures[0].toByteArray();
        if (certificate == null || certificate.length == 0) {
            return false;
        }
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(certificate);
        StringBuilder hex = new StringBuilder(64);
        for (byte value : digest) {
            hex.append(Character.forDigit((value >>> 4) & 15, 16));
            hex.append(Character.forDigit(value & 15, 16));
        }
        return expected.equals(hex.toString());
    }
}
