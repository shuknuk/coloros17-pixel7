package dev.coloros.panther;

import dalvik.system.PathClassLoader;
import java.lang.reflect.Field;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;

/** Tests only object routing in an isolated process; never enrolls or accesses a HAL. */
public final class PixelUdfpsOverlayTest {
    private static Object unsafe;
    private static Method allocate;
    private static Object empty(Class<?> type) throws Exception { return allocate.invoke(unsafe, type); }
    private static Field field(Class<?> type, String name) throws Exception {
        Field f=type.getDeclaredField(name); f.setAccessible(true); return f;
    }
    private static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }
    public static void main(String[] args) throws Exception {
        PathClassLoader helperLoader=new PathClassLoader(args[0],ClassLoader.getSystemClassLoader()) {
            protected Class<?> loadClass(String name,boolean resolve) throws ClassNotFoundException {
                if (name.startsWith("android.hardware.fingerprint.PixelUdfps")) {
                    Class<?> result=findLoadedClass(name);
                    return result!=null ? result : findClass(name);
                }
                return super.loadClass(name,resolve);
            }
        };
        Class<?> helper=helperLoader.loadClass("android.hardware.fingerprint.PixelUdfps");
        Class<?> u=Class.forName("sun.misc.Unsafe");
        unsafe=field(u,"theUnsafe").get(null); allocate=u.getMethod("allocateInstance",Class.class);
        PathClassLoader loader=new PathClassLoader(
            "/system_ext/priv-app/SystemUI/SystemUI.apk",ClassLoader.getSystemClassLoader());
        Class<?> owner=loader.loadClass("com.android.systemui.biometrics.UdfpsController");
        Object controller=empty(owner);
        Object original=empty(loader.loadClass("com.android.systemui.biometrics.OplusBiometricAuthControllerEx"));
        Field control=field(owner,"mControl"), propsField=field(owner,"mSensorProps"), modeField=field(owner,"mUdfpsDisplayMode");
        control.set(controller,original);
        Method adapt=helper.getDeclaredMethod("adapt",Object.class);
        adapt.setAccessible(true);
        check(!(Boolean)adapt.invoke(null,new Object()),"unrelated object changed");
        check(!(Boolean)adapt.invoke(null,new Object[]{null}),"null object accepted");
        check(!(Boolean)adapt.invoke(null,controller),"uninitialized controller accepted");
        check(control.get(controller)==original,"original controller lost before initialization");
        Object props=empty(propsField.getType()); propsField.set(controller,props);
        field(props.getClass(),"sensorType").setInt(props,3);
        check(!(Boolean)adapt.invoke(null,controller),"missing display-mode provider accepted");
        Object mode=Proxy.newProxyInstance(loader,new Class<?>[]{modeField.getType()},(proxy,method,values)->null);
        modeField.set(controller,mode);
        field(props.getClass(),"sensorType").setInt(props,1);
        check(!(Boolean)adapt.invoke(null,controller),"non-optical sensor accepted");
        check(control.get(controller)==original,"non-optical control changed");
        field(props.getClass(),"sensorType").setInt(props,3);
        check((Boolean)adapt.invoke(null,controller),"optical adaptation failed");
        check(control.get(controller)==null,"Android branch not selected");
        check(propsField.get(controller)==props,"sensor properties changed");
        check(modeField.get(controller)==mode,"native display provider changed");
        check((Boolean)adapt.invoke(null,controller),"repeat adaptation failed");
        Method geometry=helper.getDeclaredMethod("targetBounds",android.graphics.Rect.class,int.class,int.class,int.class);
        geometry.setAccessible(true);
        android.graphics.Rect source=new android.graphics.Rect(440,1613,640,1813);
        int[][] expected={{440,1613,640,1813},{1613,440,1813,640},{440,587,640,787},{587,440,787,640}};
        for(int rotation=0;rotation<4;rotation++) {
            int[] b=expected[rotation];
            check(geometry.invoke(null,source,1080,2400,rotation).equals(new android.graphics.Rect(b[0],b[1],b[2],b[3])),"Target rotation mismatch");
        }
        check(source.equals(new android.graphics.Rect(440,1613,640,1813)),"Native sensor bounds mutated");
        check(((android.graphics.Rect)geometry.invoke(null,source,1080,2400,4)).isEmpty(),"Invalid rotation accepted");
        System.out.println("PASS: optical routing, initialization guards, original properties and display provider");
    }
}
