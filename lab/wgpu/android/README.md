# twinview offline Android client

The NativeActivity uses the same Rust scene reader, Vulkan pipelines and picking as the desktop renderer. Its APK stores the compiled scene directly, needs no Internet permission and contains no WebView or WASM. It presents eager first, then seeks to the shared palette and visible detail chunks.

Use the Android Rust target(s), Android SDK platform and build tools 36, NDK r28 or later, a JDK and Python. Set `ANDROID_HOME` and `JAVA_HOME`. From `lab/wgpu`:

```sh
rustup target add aarch64-linux-android x86_64-linux-android
python android/build.py --abi arm64-v8a --profile mobile --data ../../build/twin --out results/arm64.apk
python android/build.py --abi x86_64 --profile mobile --data ../../build/twin --out results/emulator.apk
```

The builder checks 16 KiB ELF and ZIP alignment and verifies its ephemeral test signature. It requires a Vulkan-capable Android 8 or later device. A release needs its own stable signing key.

Drag to orbit, use two fingers to pan/pinch and tap a building to log its ID. Double-tap cycles noon, dusk and night; keys 1/2/3 choose the time. G selects the south gate and T the teaching courtyards. The isolated Windows emulator smoke test can be run with `./android/smoke.ps1 -Apk ./results/emulator.apk -Temp ./results/emulator-profile`. Its results are not physical handset measurements.
