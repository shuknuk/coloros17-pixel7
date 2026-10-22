package com.android.server.pm;

import android.content.pm.SigningDetails;

/** Compile/test stub only; never packaged in the firmware. */
public final class SharedUserSetting {
    private final String name;
    private final SigningDetails details;
    public SharedUserSetting(String name, SigningDetails details) {
        this.name = name;
        this.details = details;
    }
    public String getName() { return name; }
    public SigningDetails getSigningDetails() { return details; }
}
