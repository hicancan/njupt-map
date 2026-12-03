# Android native viewer

This offline application renders the paired `manifest.json` and `twin.pack` on an Android `SurfaceView`. The Android runtime contains Google's official Filament 1.81.0 JNI library for both arm64-v8a and x86_64. Java creates the Filament engine, scene, vertex and index buffers, renderables, PBR materials, camera and native swap chain. There is no WebView, JavaScript, HTML, WASM, network permission or external scene download.

## Build and verify

Use Windows PowerShell 7, a JDK, Android platform 36 and build tools 36.0.0. Use the official **matching** Filament 1.81.0 `matc`; the build compiles the same `materials/surface.mat` as the desktop viewer for both mobile OpenGL ES and Vulkan. From `lab/filament`:

```powershell
./tools/android.ps1 -Data ../../build/twin -Matc 'D:/SDK/filament/bin/matc.exe'
./android/test-pack.ps1 -Data ../../build/twin
```

The build downloads the official [Filament Android AAR](https://repo.maven.apache.org/maven2/com/google/android/filament/filament-android/1.81.0/filament-android-1.81.0.aar) unless `-Aar` supplies a local copy. Its SHA-256 is pinned. The APK in `out/android-native/campus-filament-native.apk` is signed with a local test key, not a distribution key. Signing, 16-KiB alignment of uncompressed native libraries, ABI presence and the identities of both embedded data files are checked after packaging. The test key, APK and extracted libraries do not belong in source control.

## Using the viewer

The starting view is the same teaching-group camera as the desktop comparison. Tap **教学组团 / 南门广场** to switch between the exact two calibrated poses. The time button cycles through 12:00, 17:30, 20:00 Beijing time on 2026-09-21. Drag one finger to orbit or tilt; drag two to pan, or pinch to zoom. Tap a building to read its authored ID. A capability check selects Vulkan on Android devices advertising Vulkan 1.1; other devices use OpenGL ES. On a dedicated test device the optional Activity extras `preset` (`teaching`, `gate`), `time` (0–2) and `backend` (`vulkan`, `opengl`) make a capture repeatable. The viewer requests no access to other applications or remote services.

The reader uses exact ranges of the uncompressed bundled pack. It draws the eager section first, then expands only chunks intersecting the camera frustum on a separate I/O/geometry thread. Scene changes stay on the Android main thread. Batches preserve the real instance quaternion, position, metre UVs, vertex AO, material and room binding. At a foliage pole the source can quantize a degenerate face to zero area; missing normals use incident area-weighted normals with a local up fallback for fully collapsed vertices. Declared coarse IDs are removed only after the same building's fine drawable has been uploaded. The sky and atmospheric shading use campus ENU coordinates; room lights use the same SHA-256 ranking as the desktop comparison.

`android/test-pack.ps1` expands **every** section using the same Java reader as the app, validates every generated vertex/index and checks coarse-to-detail matching. For the paired pack `e3043752e84d050ec9eae2233b3d9a5717e0eb9cbd3cd3d74d60f840ddd96595`: 21 sections, 15,101 source instances, 167 palette meshes, six meshes with repaired normals, and eight replaceable coarse buildings. The 667,723 submitted triangles include coarse and fine representations; they are not a simultaneous visible triangle count.

## Isolated Android smoke test

```powershell
./android/smoke.ps1 -Apk ./out/android-native/campus-filament-native.apk -Temp 'D:/Temp/filament-native-smoke'
```

This creates or reuses **only** the disposable API-36 virtual device beneath the supplied temporary directory. It starts a dedicated loopback ADB server on an unused port, targets a single named emulator serial, caps the guest at two CPU cores and selects software rendering. No personal device or existing virtual-device data is needed. The harness requires both a logged native scene submission and spatially varied non-black pixels in the middle of the app surface, excluding the Android controls. It writes a screenshot and log to the supplied directory and shuts the emulator and its ADB server down. This is a rendering smoke test, not a handset timing measurement.

**Verified pairing.** The x86_64 Android 36 virtual device installed the signed APK, selected native Vulkan on SwiftShader, uploaded 13 visible chunks, and replaced six buildings' coarse meshes in the teaching view at 640 × 480. The surface pixel gate counted 2,432 of 2,432 non-black samples across 44 quantized colors; the screenshot shows the teaching courtyards, windows, roof structures, trees and their shadows. An initial run on the older emulator GLES translator produced a black surface despite correct scene-submission logs; that run did not pass. The released visual check is Vulkan, not GLES or a physical phone. ARM64 library packaging is verified but ARM64 frame timing is not measured.
