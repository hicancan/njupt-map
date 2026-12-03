//! The two JNI calls transfer an owned Android window into the UniFFI process.
use jni::{
    objects::{JClass, JObject},
    sys::jlong,
    JNIEnv,
};
use raw_window_handle::{
    AndroidDisplayHandle, AndroidNdkWindowHandle, RawDisplayHandle, RawWindowHandle,
};
use std::{
    collections::HashMap,
    ffi::c_void,
    ptr::NonNull,
    sync::{
        atomic::{AtomicU64, Ordering},
        Mutex, OnceLock,
    },
};

#[link(name = "android")]
extern "C" {
    fn ANativeWindow_fromSurface(
        env: *mut jni::sys::JNIEnv,
        surface: jni::sys::jobject,
    ) -> *mut c_void;
    fn ANativeWindow_release(window: *mut c_void);
}

pub struct NativeWindow(NonNull<c_void>);

// The retained NDK window has thread-safe refcounting. Drawing and surface use are
// owned by the render worker, and the window is never used as a Rust reference.
unsafe impl Send for NativeWindow {}

impl Drop for NativeWindow {
    fn drop(&mut self) {
        // SAFETY: exactly one retained reference was acquired in acquire().
        unsafe { ANativeWindow_release(self.0.as_ptr()) };
    }
}

impl NativeWindow {
    pub fn handles(&self) -> wgpu::SurfaceTargetUnsafe {
        wgpu::SurfaceTargetUnsafe::RawHandle {
            raw_display_handle: RawDisplayHandle::Android(AndroidDisplayHandle::new()),
            raw_window_handle: RawWindowHandle::AndroidNdk(AndroidNdkWindowHandle::new(self.0)),
        }
    }
}

static NEXT: AtomicU64 = AtomicU64::new(1);
static WINDOWS: OnceLock<Mutex<HashMap<u64, NativeWindow>>> = OnceLock::new();

pub fn take(token: u64) -> Option<NativeWindow> {
    WINDOWS.get()?.lock().ok()?.remove(&token)
}

#[no_mangle]
pub extern "system" fn Java_twinview_TwinSurfaceHandle_acquire(
    env: JNIEnv<'_>,
    _class: JClass<'_>,
    surface: JObject<'_>,
) -> jlong {
    if surface.is_null() {
        return 0;
    }
    // SAFETY: env and surface are valid JNI locals for this call on the holder thread.
    let Some(window) =
        NonNull::new(unsafe { ANativeWindow_fromSurface(env.get_raw(), surface.as_raw()) })
    else {
        return 0;
    };
    let window = NativeWindow(window);
    let Ok(mut windows) = WINDOWS.get_or_init(|| Mutex::new(HashMap::new())).lock() else {
        return 0;
    };
    let token = NEXT.fetch_add(1, Ordering::Relaxed);
    if token == 0 || token > jlong::MAX as u64 {
        return 0;
    }
    windows.insert(token, window);
    token as jlong
}

#[no_mangle]
pub extern "system" fn Java_twinview_TwinSurfaceHandle_release(
    _env: JNIEnv<'_>,
    _class: JClass<'_>,
    token: jlong,
) {
    // Idempotent cleanup for a callback abandoned before attach.
    drop(take(token as u64));
}
