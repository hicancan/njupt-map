# Embedded Android SurfaceView host

Unlike the standalone NativeActivity, this library renders inside another
application's Android SurfaceView. It never takes over the window or UI.
The shared Vulkan renderer decodes the exact same twin v2 pack as the other
platforms. The caller gives it a seekable, uncompressed pack asset's descriptor,
byte offset, and length. It duplicates the descriptor and reads only the
compressed eager span before the first present. Later draws take the shared
palette and visible chunks, at most one chunk per draw.

With Android NDK r28+, a JDK, Python and the Android Rust targets:

```sh
rustup target add aarch64-linux-android x86_64-linux-android
python android/host/build.py --out /path/to/studev/android/kernels/twin
```

The build writes generated Kotlin and the two shipped
`libtwinview_native.so` libraries, verifies the binding's load name and
checks ELF segment alignment. Do not store those outputs in source control.

The app calls the JNI bridge only to retain the Surface and get a one-use
window token. The Kotlin bindings cover open, attach, resize, draw, and
detach. Call the renderer on one worker; return from the holder's
`surfaceDestroyed` only after that worker has detached the surface. Tokens
not consumed by attach must be released by the caller. Once attach consumes
a token, even an attach error releases its reference. An acquire error returns
zero and does not allocate a token. Where available, treat present timing as
submission timing rather than scan-out timing.
