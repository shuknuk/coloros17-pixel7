package com.android.server.pm;

import android.content.pm.Signature;
import android.content.pm.SigningDetails;
import java.io.File;
import java.nio.file.Files;
import java.nio.file.Paths;

public final class PixelOemSharedUidBridgeTest {
    private static int checks;
    private static void expect(boolean expected, PackageSetting pkg, SigningDetails candidate,
            SharedUserSetting owner, String reason) {
        boolean actual = PixelOemSharedUidBridge.allowsImmutableScan(pkg, candidate, owner);
        if (actual != expected) throw new AssertionError(reason + ": " + actual);
        checks++;
    }
    public static void main(String[] args) throws Exception {
        byte[] googleBytes = Files.readAllBytes(Paths.get(args[0]));
        byte[] oemBytes = Files.readAllBytes(Paths.get(args[1]));
        Signature googleSig = new Signature(googleBytes);
        SigningDetails google = new SigningDetails(googleSig);
        SigningDetails oem = new SigningDetails(new Signature(oemBytes));
        SigningDetails wrong = new SigningDetails(new Signature(new byte[] {1, 2, 3}));
        String[][] cases = {
            {"com.google.android.iwlan", "/system_ext/priv-app/Iwlan", "Iwlan.apk", "android.uid.system"},
            {"com.samsung.slsi.telephony.oem.oemrilhookservice", "/system_ext/app/OemRilHookService", "OemRilHookService.apk", "android.uid.phone"},
            {"com.android.qns", "/system_ext/priv-app/PixelQualifiedNetworksService", "PixelQualifiedNetworksService.apk", "android.uid.system"},
        };
        for (String[] row : cases) {
            SharedUserSetting owner = new SharedUserSetting(row[3], oem);
            PackageSetting pkg = new PackageSetting(row[0], new File(row[1]), true);
            expect(true, pkg, google, owner, "immutable directory");
            expect(true, new PackageSetting(row[0], new File(row[1] + "/" + row[2]), true), google, owner, "immutable APK");
            expect(false, new PackageSetting(row[0], new File(row[1]), false), google, owner, "non-system flag");
            expect(false, new PackageSetting(row[0], new File("/data/app/" + row[2]), true), google, owner, "data update");
            expect(false, new PackageSetting(row[0], new File(row[1] + "/unexpected.apk"), true), google, owner, "wrong APK path");
            expect(false, new PackageSetting(row[0], new File(row[1] + "/../../../../data/app/evil.apk"), true), google, owner, "path escape");
            expect(false, new PackageSetting(row[0] + ".suffix", new File(row[1]), true), google, owner, "unlisted package");
            expect(false, pkg, google, new SharedUserSetting("android.uid.root", oem), "wrong shared UID");
            expect(false, pkg, oem, owner, "wrong candidate signer");
            expect(false, pkg, wrong, owner, "unknown candidate signer");
            expect(false, pkg, google, new SharedUserSetting(row[3], google), "wrong UID owner signer");
            expect(false, pkg, new SigningDetails(googleSig, googleSig), owner, "multiple signers");
            expect(false, pkg, new SigningDetails((Signature[]) null), owner, "null signatures");
            expect(false, pkg, new SigningDetails(), owner, "empty signatures");
            expect(false, pkg, new SigningDetails((Signature) null), owner, "null signer");
            expect(false, pkg, google, new SharedUserSetting(row[3], null), "null owner details");
            expect(false, new PackageSetting(row[0], null, true), google, owner, "null path");
            expect(false, pkg, null, owner, "null candidate");
            expect(false, pkg, google, null, "null owner");
        }
        expect(false, null, google, new SharedUserSetting("android.uid.system", oem), "null package");
        System.out.println("Passed " + checks + " bridge trust-boundary checks");
    }
}
