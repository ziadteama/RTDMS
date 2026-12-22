# Preserve the private SAH-7 journal across release builds.
-keep class expo.modules.sahinative.** implements java.io.Serializable { *; }
