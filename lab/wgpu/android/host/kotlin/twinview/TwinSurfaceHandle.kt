package twinview

import android.view.Surface

/** Retains an Android Surface while it crosses into the native renderer. */
object TwinSurfaceHandle {
    init { System.loadLibrary("twinview_native") }
    @JvmStatic external fun acquire(surface: Surface): Long
    @JvmStatic external fun release(token: Long)
}
