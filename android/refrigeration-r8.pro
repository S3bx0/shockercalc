# The native SDL runtime and the bundled Python code call these bootstrap
# classes by name through JNI and PyJNIus.
-keep class org.libsdl.app.** { *; }
-keep interface org.libsdl.app.** { *; }
-keep class org.kivy.android.** { *; }
-keep interface org.kivy.android.** { *; }
-keep class org.renpy.android.** { *; }
-keep interface org.renpy.android.** { *; }
-keep class org.jnius.NativeInvocationHandler { *; }

# Python casts the Activity by name and calls its public Android services
# through PyJNIus. The service implementations use ordinary Java calls.
-keep class pl.smilczarek.refrigerationcalc.RefrigerationCalcActivity { public <methods>; }
