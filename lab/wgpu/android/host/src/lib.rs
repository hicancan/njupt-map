#[cfg(target_os = "android")]
mod file_range;
#[cfg(target_os = "android")]
mod surface;
#[cfg(target_os = "android")]
mod window;

uniffi::setup_scaffolding!();
