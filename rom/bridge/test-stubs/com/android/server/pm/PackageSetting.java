package com.android.server.pm;

import java.io.File;

/** Compile/test stub only; never packaged in the firmware. */
public final class PackageSetting {
    private final String name;
    private final File path;
    private final boolean system;
    public PackageSetting(String name, File path, boolean system) {
        this.name = name;
        this.path = path;
        this.system = system;
    }
    public String getPackageName() { return name; }
    public File getPath() { return path; }
    public boolean isSystem() { return system; }
}
