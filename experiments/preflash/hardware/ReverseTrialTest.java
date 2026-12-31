import java.util.EnumSet;

final class ReverseTrialTest implements ReverseTrial.SimulatedCharger {
    long token;
    int starts, stops;
    boolean supported = true, callback = true, failStop, failStart;
    public boolean isRtxSupported() { return supported; }
    public boolean registerRtxCallback(long id) { token = id; return callback; }
    public boolean setRtxMode(boolean on) {
        if (on) { starts++; return !failStart; }
        stops++;
        if (failStop) throw new IllegalStateException();
        return true;
    }
    static void check(boolean ok) { if (!ok) throw new AssertionError(); }
    public static void main(String[] args) {
        EnumSet<ReverseTrial.Block> safe = EnumSet.allOf(ReverseTrial.Block.class);
        for (ReverseTrial.Block reason : safe) {
            ReverseTrialTest mock = new ReverseTrialTest();
            ReverseTrial r = new ReverseTrial(mock);
            EnumSet<ReverseTrial.Block> unsafe = safe.clone();
            unsafe.remove(reason);
            r.request(true, unsafe);
            r.request(true, null);
            check(mock.starts == 0);
            r.request(true, safe);
            check(r.state() == ReverseTrial.State.STARTING);
            r.status(mock.token, true);
            check(r.state() == ReverseTrial.State.ON);
            r.request(true, unsafe);
            check(mock.stops == 1 && r.state() == ReverseTrial.State.STOPPING);
            r.status(mock.token, false);
            check(r.state() == ReverseTrial.State.OFF);
        }
        ReverseTrialTest mock = new ReverseTrialTest();
        ReverseTrial r = new ReverseTrial(mock);
        mock.supported = false;
        r.request(true, safe);
        mock.supported = true;
        mock.callback = false;
        r.request(true, safe);
        check(mock.starts == 0);
        mock.callback = true;
        r.request(true, safe);
        long prior = mock.token;
        r.deadline(prior);
        check(mock.stops == 1);
        r.status(prior, false);
        mock.failStart = true;
        r.request(true, safe);
        check(mock.stops == 2);
        r.status(mock.token, false);
        mock.failStart = false;
        r.request(true, safe);
        r.status(prior, true);
        r.deadline(prior);
        check(r.state() == ReverseTrial.State.STARTING);
        mock.failStop = true;
        r.request(false, safe);
        check(r.state() == ReverseTrial.State.UNKNOWN);
        r.disconnected();
        r.status(mock.token, false);
        r.request(true, safe);
        check(r.state() == ReverseTrial.State.UNKNOWN && mock.starts == 3);
        System.out.println("Reverse simulation passed");
    }
}
