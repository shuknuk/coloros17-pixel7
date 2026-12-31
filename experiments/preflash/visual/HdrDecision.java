// Pure decision model only. Production callers would have to verify the owning Activity.
final class HdrDecision {
    private static final String APP = "com.oplus.wallpapers";
    private static final String ACTIVITY = APP + ".personal.PersonalActivity";

    private static boolean target(String hardware, String owner, String activity) {
        return "panther".equals(hardware) && APP.equals(owner) && ACTIVITY.equals(activity);
    }

    static boolean skipColor(String hardware, String owner, String activity, int mode) {
        return mode == 2 && target(hardware, owner, activity);
    }

    static boolean skipHeadroom(String hardware, String owner, String activity, float headroom) {
        return headroom == 1.1f && target(hardware, owner, activity);
    }

    public static void main(String[] args) {
        if (!skipColor("panther", APP, ACTIVITY, 2)
                || !skipHeadroom("panther", APP, ACTIVITY, 1.1f)
                || skipHeadroom("panther", APP, ACTIVITY, 1.0f)
                || skipColor("panther", APP, ACTIVITY, 1)
                || skipColor("panther", APP, ACTIVITY, 0)
                || skipColor("other", APP, ACTIVITY, 2)
                || skipColor("panther", APP, null, 2)
                || skipColor("panther", APP, ACTIVITY + "Preview", 2)
                || skipColor("panther", "com.android.systemui", ACTIVITY, 2))
            throw new AssertionError("HDR isolation failed");
        System.out.println("HDR decision tests passed");
    }
}
