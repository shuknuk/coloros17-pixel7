package android.content.pm;

/** Compile/test stub only; never packaged in the firmware. */
public final class Signature {
    private final byte[] value;
    public Signature(byte[] value) { this.value = value; }
    public byte[] toByteArray() { return value; }
}
