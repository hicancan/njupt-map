//! Bridge the composition swap chain to a WinUI SwapChainPanel, retaining its
//! native DPI transform without making the renderer depend on a XAML runtime.
use anyhow::{ensure, Result};
use std::{
    cell::Cell,
    ffi::c_void,
    ptr,
    sync::atomic::{fence, AtomicU32, Ordering},
    thread::{self, ThreadId},
};
use winapi::{
    shared::{
        dxgi1_2::IDXGISwapChain1,
        dxgi1_3::{IDXGISwapChain2, DXGI_MATRIX_3X2_F},
        guiddef::GUID,
    },
    um::unknwnbase::IUnknown,
    Interface,
};

const PANEL: GUID = GUID {
    Data1: 0x63aad0b8,
    Data2: 0x7c24,
    Data3: 0x40ff,
    Data4: [0x85, 0xa8, 0x64, 0x0d, 0x94, 0x4c, 0xc3, 0x25],
};
const NO_INTERFACE: i32 = 0x80004002_u32 as i32;
const BAD_POINTER: i32 = 0x80004003_u32 as i32;
const WRONG_THREAD: i32 = 0x8001010e_u32 as i32;

#[repr(C)]
struct NativePanel {
    table: *const PanelTable,
}

#[repr(C)]
struct PanelTable {
    query: unsafe extern "system" fn(*mut NativePanel, *const GUID, *mut *mut c_void) -> i32,
    retain: unsafe extern "system" fn(*mut NativePanel) -> u32,
    release: unsafe extern "system" fn(*mut NativePanel) -> u32,
    set_chain: unsafe extern "system" fn(*mut NativePanel, *mut IDXGISwapChain1) -> i32,
}

#[repr(C)]
struct Proxy {
    interface: NativePanel,
    references: AtomicU32,
    owner: ThreadId,
    panel: *mut NativePanel,
    swap_chain: Cell<*mut IDXGISwapChain2>,
    scale: Cell<[f32; 2]>,
}

unsafe extern "system" fn query(
    this: *mut NativePanel,
    iid: *const GUID,
    out: *mut *mut c_void,
) -> i32 {
    if iid.is_null() || out.is_null() {
        return BAD_POINTER;
    }
    *out = ptr::null_mut();
    let matches = |candidate: GUID| {
        let given = &*iid;
        given.Data1 == candidate.Data1
            && given.Data2 == candidate.Data2
            && given.Data3 == candidate.Data3
            && given.Data4 == candidate.Data4
    };
    if !matches(PANEL) && !matches(IUnknown::uuidof()) {
        return NO_INTERFACE;
    }
    retain(this);
    *out = this.cast();
    0
}

unsafe extern "system" fn retain(this: *mut NativePanel) -> u32 {
    (*this.cast::<Proxy>())
        .references
        .fetch_add(1, Ordering::Relaxed)
        + 1
}

unsafe extern "system" fn release(this: *mut NativePanel) -> u32 {
    let proxy = this.cast::<Proxy>();
    let remaining = (*proxy).references.fetch_sub(1, Ordering::Release) - 1;
    if remaining == 0 {
        fence(Ordering::Acquire);
        drop(Box::from_raw(proxy));
    }
    remaining
}

unsafe fn set_transform(chain: *mut IDXGISwapChain2, [x, y]: [f32; 2]) -> i32 {
    (*chain).SetMatrixTransform(&DXGI_MATRIX_3X2_F {
        _11: x.recip(),
        _12: 0.,
        _21: 0.,
        _22: y.recip(),
        _31: 0.,
        _32: 0.,
    })
}

unsafe extern "system" fn set_chain(this: *mut NativePanel, chain: *mut IDXGISwapChain1) -> i32 {
    let proxy = &*this.cast::<Proxy>();
    if thread::current().id() != proxy.owner {
        return WRONG_THREAD;
    }
    let mut scaled: *mut IDXGISwapChain2 = ptr::null_mut();
    if !chain.is_null() {
        let result = (*(chain.cast::<IUnknown>())).QueryInterface(
            &IDXGISwapChain2::uuidof(),
            (&mut scaled as *mut *mut IDXGISwapChain2).cast(),
        );
        if result < 0 {
            return result;
        }
        let result = set_transform(scaled, proxy.scale.get());
        if result < 0 {
            (*(scaled.cast::<IUnknown>())).Release();
            return result;
        }
    }
    let result = ((*(*proxy.panel).table).set_chain)(proxy.panel, chain);
    if result < 0 {
        if !scaled.is_null() {
            (*(scaled.cast::<IUnknown>())).Release();
        }
        return result;
    }
    let old = proxy.swap_chain.replace(scaled);
    if !old.is_null() {
        (*(old.cast::<IUnknown>())).Release();
    }
    0
}

static TABLE: PanelTable = PanelTable {
    query,
    retain,
    release,
    set_chain,
};

impl Drop for Proxy {
    fn drop(&mut self) {
        unsafe {
            let chain = self.swap_chain.get();
            if !chain.is_null() {
                (*(chain.cast::<IUnknown>())).Release();
            }
            ((*(*self.panel).table).release)(self.panel);
        }
    }
}

pub struct Panel(*mut NativePanel);

impl Panel {
    /// The caller supplies an ISwapChainPanelNative pointer queried on its UI thread.
    pub unsafe fn new(panel: *mut c_void, scale: [f32; 2]) -> Self {
        let panel = panel.cast::<NativePanel>();
        ((*(*panel).table).retain)(panel);
        Self(
            Box::into_raw(Box::new(Proxy {
                interface: NativePanel { table: &TABLE },
                references: AtomicU32::new(1),
                owner: thread::current().id(),
                panel,
                swap_chain: Cell::new(ptr::null_mut()),
                scale: Cell::new(scale),
            }))
            .cast(),
        )
    }

    pub fn target(&self) -> wgpu::SurfaceTargetUnsafe {
        wgpu::SurfaceTargetUnsafe::SwapChainPanel(self.0.cast())
    }

    pub fn set_scale(&self, scale: [f32; 2]) -> Result<()> {
        let p = unsafe { &*self.0.cast::<Proxy>() };
        let chain = p.swap_chain.get();
        if !chain.is_null() {
            let hr = unsafe { set_transform(chain, scale) };
            ensure!(hr >= 0, "setting presentation scale failed: {hr:#x}");
        }
        p.scale.set(scale);
        Ok(())
    }
}

impl Drop for Panel {
    fn drop(&mut self) {
        unsafe {
            set_chain(self.0, ptr::null_mut());
            release(self.0);
        }
    }
}
