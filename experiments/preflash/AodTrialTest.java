final class AodTrialTest {
    static void expect(AodTrial.Action actual, String expected) {
        if (!actual.name().equals(expected)) throw new AssertionError(actual + " != " + expected);
    }

    public static void main(String[] args) {
        // Synthetic ticks only. No device timing assumptions.
        AodTrial t = new AodTrial(10);
        long id = t.begin(0);
        expect(t.update(id, 1,false,true,false,false,false,false,false), "NONE");
        expect(t.update(id, 2,false,true,true,false,false,false,false), "REQUEST_DOZE");
        expect(t.update(id, 3,false,true,true,false,true,true,false), "NONE");
        expect(t.update(id, 4,false,true,true,true,false,false,false), "NONE");
        expect(t.update(id, 5,false,true,true,true,true,false,false), "REQUEST_SUSPEND");
        expect(t.update(id, 6,false,true,true,true,true,true,false), "NONE");
        expect(t.update(id, 7,false,true,true,false,false,false,true), "NONE");
        if (t.state() != AodTrial.State.SUSPENDED) throw new AssertionError();
        expect(t.update(id, 20,true,false,false,false,false,false,false), "CANCEL_FOR_WAKE");
        long next = t.begin(30);
        expect(t.update(id, 31,true,true,true,true,true,true,true), "NONE");
        expect(t.update(next, 40,false,true,false,false,false,false,false), "STOCK");
        for (int stage = 0; stage <= 2; stage++) {
            for (int fault = 0; fault < 4; fault++) {
                id = t.begin(0);
                if (stage > 0) expect(t.update(id,1,false,true,true,false,false,false,false),"REQUEST_DOZE");
                if (stage > 1) {
                    expect(t.update(id,2,false,true,true,true,true,false,false),"NONE");
                    expect(t.update(id,3,false,true,true,true,false,true,false),"REQUEST_SUSPEND");
                }
                expect(t.update(id,fault == 0 ? 10 : 4,fault == 1,fault != 2,fault != 3,
                                false,false,false,false),
                       fault == 1 ? "CANCEL_FOR_WAKE" : stage == 0 && fault == 3 ? "NONE" : "STOCK");
                expect(t.update(id,11,false,true,true,true,true,true,true),
                       stage == 0 && fault == 3 ? "STOCK" : "NONE");
            }
        }
        System.out.println("AOD simulation passed");
    }
}
