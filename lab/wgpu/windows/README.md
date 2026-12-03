# WinUI composition host

Build the x64 binding from this directory under a Visual Studio developer shell:

```powershell
cargo build --locked --release --target x86_64-pc-windows-msvc
```

Use `twinview_native.dll` with [the C ABI](include/twinview_native.h). Query
`ISwapChainPanelNative` from the existing WinUI panel and call the session
functions on that panel's UI thread. Pass physical backing dimensions and
both composition scales, an initial camera and an offset-bearing ISO time.
On resize the presenter reapplies the inverse
composition transform so interaction remains in logical UI coordinates.
Destroy the session before discarding or replacing its panel.

The DX12 surface uses the same packed scene, material passes and picking
as the other clients. It presents eager geometry before loading a shared
palette and one eligible detail chunk per subsequent frame. The adapter
and frame counters are for load and presentation checks, not screen capture
or GPU benchmarks.
