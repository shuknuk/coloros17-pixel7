// Offline only. No Binder, device permissions, hardware transport or setting writes.
// Calls are serialized. A real integration requires independent hardware cutoffs.
final class ReverseTrial {
    interface SimulatedCharger {
        boolean isRtxSupported();
        boolean registerRtxCallback(long session);
        boolean setRtxMode(boolean enable);
    }
    enum State { OFF, STARTING, ON, STOPPING, UNKNOWN }
    enum Block { LOW_BATTERY, THERMAL, USB, NFC, POWER_SAVE, WIRELESS_INPUT,
                 POLICY_UNKNOWN, ACCESS_DENIED, RECEIVER_TIMEOUT }
    private final SimulatedCharger charger;
    private State state = State.OFF;
    private long session;
    ReverseTrial(SimulatedCharger charger) { this.charger = charger; }
    State state() { return state; }

    // Every policy source must explicitly report safe. Missing data fails closed.
    void request(boolean enabled, java.util.Set<Block> cleared) {
        if (!enabled || cleared == null || !cleared.containsAll(java.util.EnumSet.allOf(Block.class))) {
            stop();
            return;
        }
        if (state != State.OFF) return;
        try {
            if (!charger.isRtxSupported() || !charger.registerRtxCallback(++session)) return;
            state = State.STARTING;
            if (!charger.setRtxMode(true)) stop();
        } catch (RuntimeException fault) {
            if (state == State.STARTING) stop();
        }
    }
    private void stop() {
        if (state == State.OFF || state == State.STOPPING) return;
        state = State.STOPPING;
        try {
            if (!charger.setRtxMode(false)) state = State.UNKNOWN;
        } catch (RuntimeException fault) { state = State.UNKNOWN; }
    }
    void status(long token, boolean enabled) {
        if (token != session) return;
        if (!enabled) state = State.OFF;
        else if (state == State.STARTING || state == State.ON) state = State.ON;
        else {
            state = State.UNKNOWN;
            stop();
        }
    }
    void deadline(long token) {
        if (token != session) return;
        if (state == State.STOPPING) state = State.UNKNOWN;
        else stop();
    }
    void disconnected() {
        ++session;
        state = State.UNKNOWN;
    }
}
