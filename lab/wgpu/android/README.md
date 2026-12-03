# Offline native Android client

The Android entry point is [NativeActivity](https://developer.android.com/reference/android/app/NativeActivity), using winit and a native Vulkan Surface. The existing Rust scene reader, coarse-to-detailed replacement, window lighting, material shaders, sky, shadows and picking are reused. The source app hosts no WebView and ships no JavaScript, WASM, HTML, DEX or Internet permission. It draws the eager scene first and then seeks to visible ranges directly in the stored APK asset. The demo pack is the same pinned round-two scene as the native Windows comparison.

## Build

Use Rust with both Android targets, an Android SDK with platform 36 and build-tools 36, NDK r28 or later, a JDK and Python. Set `ANDROID_HOME` and `JAVA_HOME`; provide `--ndk` to choose an NDK explicitly. From `lab/wgpu`:

```sh
rustup target add aarch64-linux-android x86_64-linux-android
python android/build.py --data ../../build/twin --out results/campus-wgpu-native.apk
```

Both ABI libraries must expose the NativeActivity entry point and have 16 KiB-aligned ELF load segments and [APK ZIP entries](https://developer.android.com/guide/practices/page-sizes). The package includes the input scene verbatim and is verified after v2/v3 test signing. It requires a Vulkan-capable Android 8 (API 26) or later device. The per-build signing key is only for local testing; use a stable release key for upgrades.

For the size-optimized device package, build **ARM64 only**. For a desktop Android emulator, build x86_64 separately:

```sh
python android/build.py --abi arm64-v8a --profile mobile --data ../../build/twin --out results/campus-wgpu-native-arm64-release.apk
python android/build.py --abi x86_64 --profile mobile --data ../../build/twin --out results/campus-wgpu-native-x86_64-emulator.apk
```

The mobile Cargo profile is release-derived, size-optimized with thin LTO, abort-on-panic and stripped; the NDK still checks ELF load segments and strips unneeded symbols. The build uses a local test signing identity, which is distinct from the optimization profile. The measured ARM64 artifact is **6,816,369 B**, 56.5% smaller than the round-two dual-ABI package (15,671,997 B), including the identical scene. The separate x86_64 emulator APK is **7,266,926 B**. Both verify v2/v3 signatures, the sole ABI and 16 KiB ZIP/ELF alignment. The Android 36 emulator resumed the native Vulkan surface and reproduced byte-identical day and night screenshots. The ARM64 APK was inspected and signed, not run on a physical handset.

## Controls

The viewer opens over the teaching courtyards. Drag to orbit, or use two fingers to pan and pinch. Tap a building to log its stable ID. Double-tap to cycle Beijing time **12:00 → 17:30 → 20:00** on 2026-09-21. The night scene enables the same deterministic half-room selection as the desktop captures. On a keyboard, **1/2/3** select the time directly, **G** selects the south gate and **T** the teaching view. Pause discards the swapchain; resume recreates it while retaining the camera, time and loaded chunks.

## Isolated emulator test

Use Windows PowerShell, the API 36 Google APIs x86_64 image and the Android emulator. The test uses a task-local virtual device, dedicated loopback ADB port and software Vulkan, disconnects its Wi-Fi/mobile data, validates day/night pixels and pause/resume, then shuts down only that emulator and its ADB server.

```powershell
./android/smoke.ps1 -Apk ./results/campus-wgpu-native.apk -Temp D:/Temp/wgpu-native-smoke
```


The signed **15,671,997-byte** APK passed the isolated Android 36 x86_64 smoke. Native Vulkan on SwiftShader presented 640×480 frames, read 14 pack ranges, drew 534,056 triangles in four draws and picked `仙林/教4`. The 20:00 state lit 314 rooms; the sampled median luma fell from 104 to 42. Returning from the system Home screen rebuilt the Vulkan surface and restored that night view. Both day and night captures were visually checked. The ARM64 library is packaged and verified; no physical handset performance was measured. See [android-native.json](../benchmarks/round2/android-native.json) for exact evidence.
