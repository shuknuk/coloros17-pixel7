// Offline only. A single serialized event loop must supply monotonic timestamps.
// Actions are proposals, never calls into Android. No panel feature is published.
final class AodTrial {
    enum State { IDLE, WAIT_DOZE, RENDERING, WAIT_SUSPEND, SUSPENDED }
    enum Action { NONE, REQUEST_DOZE, REQUEST_SUSPEND, STOCK, CANCEL_FOR_WAKE }
    private final long budget;
    private long start, generation;
    private boolean frame, clockDone, dozeConfirmed;
    private State state = State.IDLE;

    AodTrial(long budget) {
        if (budget <= 0) throw new IllegalArgumentException();
        this.budget = budget;
    }

    State state() { return state; }

    long begin(long now) {
        if (state != State.IDLE) throw new IllegalStateException("Cancel prior session first");
        start = now;
        frame = clockDone = dozeConfirmed = false;
        state = State.WAIT_DOZE;
        return ++generation;
    }

    private Action stop(Action action) {
        state = State.IDLE;
        return action;
    }

    // Feed a snapshot on every callback and at the deadline, even if no callback fires.
    // framePresented and clockFinished must refer to this render request only.
    Action update(long token, long now, boolean waking, boolean clockAlive,
                  boolean isDozing, boolean inDoze, boolean framePresented,
                  boolean clockFinished, boolean inSuspend) {
        if (token != generation || state == State.IDLE) return Action.NONE;
        if (waking) return stop(Action.CANCEL_FOR_WAKE);
        if (!clockAlive || (state != State.WAIT_DOZE && !isDozing))
            return stop(Action.STOCK);
        if (state == State.SUSPENDED)
            return inSuspend ? Action.NONE : stop(Action.STOCK);
        if (now < start || now - start >= budget) return stop(Action.STOCK);
        if (state == State.WAIT_DOZE) {
            if (!isDozing) return Action.NONE;
            state = State.RENDERING;
            return Action.REQUEST_DOZE;
        }
        if (state == State.WAIT_SUSPEND) {
            if (inSuspend) state = State.SUSPENDED;
            return Action.NONE;
        }
        if (inSuspend || (dozeConfirmed && !inDoze)) return stop(Action.STOCK);
        dozeConfirmed |= inDoze;
        if (inDoze) frame |= framePresented;
        clockDone |= clockFinished;
        if (!frame || !clockDone) return Action.NONE;
        state = State.WAIT_SUSPEND;
        return Action.REQUEST_SUSPEND;
    }
}
