//! Usage: render --data build/twin --camera c.json --time ISO --out image.png
#[cfg(all(not(target_arch = "wasm32"), not(target_os = "android")))]
mod native {
    use anyhow::{ensure, Context, Result};
    use campus_render::{
        gpu::Renderer,
        orbit,
        scene::{sun, Camera, Manifest, Scene},
    };
    use glam::Vec3;
    use std::{
        fs::{self, File},
        io::BufWriter,
        path::Path,
        sync::Arc,
        time::Instant,
    };
    use winit::{
        event::{ElementState, Event, MouseButton, MouseScrollDelta, WindowEvent},
        event_loop::{ControlFlow, EventLoop},
        window::Window,
    };
    fn value(k: &str) -> Option<String> {
        std::env::args()
            .collect::<Vec<_>>()
            .windows(2)
            .find(|a| a[0] == k)
            .map(|a| a[1].clone())
    }
    fn visible(
        s: &mut Scene,
        cam: &Camera,
        file: &mut File,
        bytes: &mut u64,
        limit: usize,
    ) -> Result<bool> {
        let ids = s.visible(cam);
        let changed = !ids.is_empty();
        if changed && !s.has_palette() {
            let p = s.manifest.palette.span.read(file)?;
            s.set_palette(&p)?;
            *bytes += s.manifest.palette.span.length;
        }
        for id in ids.into_iter().take(limit) {
            let b = s.manifest.chunks[id].span.read(file)?;
            *bytes += s.manifest.chunks[id].span.length;
            s.add(id, &b)?;
        }
        Ok(changed)
    }
    fn tex(r: &Renderer, w: u32, h: u32) -> wgpu::Texture {
        r.device.create_texture(&wgpu::TextureDescriptor {
            label: Some("output"),
            size: wgpu::Extent3d {
                width: w,
                height: h,
                depth_or_array_layers: 1,
            },
            mip_level_count: 1,
            sample_count: 1,
            dimension: wgpu::TextureDimension::D2,
            format: r.format,
            usage: wgpu::TextureUsages::RENDER_ATTACHMENT | wgpu::TextureUsages::COPY_SRC,
            view_formats: &[],
        })
    }
    fn save(r: &Renderer, t: &wgpu::Texture, w: u32, h: u32, path: &str) -> Result<()> {
        let row = (w * 4).div_ceil(256) * 256;
        let buf = r.device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("readback"),
            size: row as u64 * h as u64,
            usage: wgpu::BufferUsages::COPY_DST | wgpu::BufferUsages::MAP_READ,
            mapped_at_creation: false,
        });
        let mut e = r.device.create_command_encoder(&Default::default());
        e.copy_texture_to_buffer(
            t.as_image_copy(),
            wgpu::ImageCopyBuffer {
                buffer: &buf,
                layout: wgpu::ImageDataLayout {
                    offset: 0,
                    bytes_per_row: Some(row),
                    rows_per_image: Some(h),
                },
            },
            t.size(),
        );
        r.queue.submit(Some(e.finish()));
        let (tx, rx) = std::sync::mpsc::channel();
        buf.slice(..).map_async(wgpu::MapMode::Read, move |s| {
            let _ = tx.send(s);
        });
        r.device.poll(wgpu::Maintain::Wait);
        rx.recv()??;
        let data = buf.slice(..).get_mapped_range();
        let tight: Vec<u8> = data
            .chunks_exact(row as usize)
            .flat_map(|r| r[..w as usize * 4].iter().copied())
            .collect();
        let mut enc = png::Encoder::new(BufWriter::new(File::create(path)?), w, h);
        enc.set_color(png::ColorType::Rgba);
        enc.set_depth(png::BitDepth::Eight);
        enc.write_header()?.write_image_data(&tight)?;
        Ok(())
    }
    pub fn run() -> Result<()> {
        let start = Instant::now();
        let dir = value("--data").unwrap_or("build/twin".into());
        let dir = Path::new(&dir);
        let json = fs::read_to_string(dir.join("manifest.json"))?;
        let m: Manifest = serde_json::from_str(&json)?;
        let pack_size = m.pack_size()?;
        let mut file = File::open(dir.join(&m.pack))?;
        ensure!(
            file.metadata()?.len() == pack_size,
            "pack size disagrees with manifest"
        );
        let eager = m.eager.read(&mut file)?;
        let mut bytes = json.len() as u64 + m.eager.length;
        let mut scene = Scene::from_manifest(m, &eager)?;
        if let Some(l) = value("--lights") {
            scene.set_lights(&serde_json::from_str::<Vec<usize>>(&l)?)?;
        }
        let time = value("--time").unwrap_or("2026-06-21T10:00:00+08:00".into());
        let sun = sun(&time)?;
        let bench = std::env::args().any(|a| a == "--bench");
        let cam = if let Some(p) = value("--camera") {
            ensure!(
                !bench,
                "--bench uses the fixed orbit; use --width/--height for resolution"
            );
            serde_json::from_slice(&fs::read(p)?)?
        } else {
            let dimension = |arg, default| -> Result<u32> {
                value(arg).map_or(Ok(default), |s| {
                    s.parse().with_context(|| format!("invalid {arg}"))
                })
            };
            orbit(0., dimension("--width", 960)?, dimension("--height", 540)?)
        };
        cam.check()?;
        let instance = wgpu::Instance::new(wgpu::InstanceDescriptor {
            backends: wgpu::util::backend_bits_from_env().unwrap_or(wgpu::Backends::PRIMARY),
            ..Default::default()
        });
        if std::env::args().any(|a| a == "--view") {
            return view(instance, scene, file, bytes, sun, cam);
        }
        let (mut r, _) = pollster::block_on(Renderer::create(
            &instance, None, &scene, cam.width, cam.height,
        ))?;
        let out = tex(&r, cam.width, cam.height);
        let target = out.create_view(&Default::default());
        r.draw(&target, &cam, sun, 0.);
        r.device.poll(wgpu::Maintain::Wait);
        let first = start.elapsed().as_secs_f64() * 1000.;
        let firstbytes = bytes;
        if bench {
            let first_detail_id = scene.visible(&cam).first().copied();
            let mut first_detail_ms = None;
            if visible(&mut scene, &cam, &mut file, &mut bytes, 1)? {
                r.reload(&scene);
                r.draw(&target, &cam, sun, 0.);
                r.device.poll(wgpu::Maintain::Wait);
                if r.detail_in_view(first_detail_id.unwrap(), &cam) {
                    first_detail_ms = Some(start.elapsed().as_secs_f64() * 1000.);
                }
            }
            // Match the comparison harness: first visible-chunk load is outside
            // both clocks, later loads count in their completed frame interval.
            if visible(&mut scene, &cam, &mut file, &mut bytes, usize::MAX)? {
                r.reload(&scene);
            }
            let begin = Instant::now();
            let mut previous = begin;
            let mut frames = vec![];
            let mut draws = 0u64;
            let mut duration_ms;
            loop {
                let ts = begin.elapsed().as_secs_f32();
                let c = orbit(ts, cam.width, cam.height);
                if visible(&mut scene, &c, &mut file, &mut bytes, usize::MAX)? {
                    r.reload(&scene);
                }
                draws += r.draw(&target, &c, sun, ts) as u64;
                r.device.poll(wgpu::Maintain::Wait);
                let now = Instant::now();
                frames.push((now - previous).as_secs_f64() * 1000.);
                previous = now;
                duration_ms = (now - begin).as_secs_f64() * 1000.;
                if duration_ms >= 30_000. {
                    break;
                }
            }
            frames.sort_by(f64::total_cmp);
            let n = frames.len();
            let obj = serde_json::json!({
                "first_detail_visible_ms": first_detail_ms,
                "first_detail_chunk": first_detail_id.map(|i| &scene.manifest.chunks[i].id),
                "loaded_chunks": scene.loaded().count(),
                "geometry_budget": r.geometry_budget(),
                "renderer": "wgpu", "backend": r.adapter_name, "time": time,
                "width": cam.width, "height": cam.height, "duration_ms": duration_ms,
                "frame_count": n, "first_frame_ms": first,
                "first_frame_data_bytes": scene.manifest.eager.length,
                "first_frame_eager_wire_bytes": scene.manifest.eager.length,
                "first_frame_decoded_eager_bytes": scene.manifest.eager.raw_length,
                "total_pack_bytes": bytes - json.len() as u64, "manifest_bytes": json.len(),
                "mean_frame_ms": duration_ms / n as f64, "p95_frame_ms": frames[(n * 95).div_ceil(100) - 1],
                "mean_draw_calls": draws as f64 / n as f64, "draw_counter": "wgpu RenderPass draw/draw_indexed calls",
                "frame_completion": "Device::poll(Maintain::Wait); completed GPU work; no frame pipelining",
                "first_frame_scene_bytes": firstbytes, "scene_bytes": bytes, "frames": n,
                "average_frame_ms": duration_ms / n as f64, "draw_calls_per_frame": draws as f64 / n as f64,
                "duration_s": duration_ms / 1000., "mode":"native offscreen"
            });
            println!("{}", serde_json::to_string_pretty(&obj)?);
        } else {
            if visible(&mut scene, &cam, &mut file, &mut bytes, usize::MAX)? {
                r.reload(&scene);
            }
            let draws = r.draw(&target, &cam, sun, 0.);
            if let Some(path) = value("--reflection-out") {
                let mirror = r
                    .mirror_buffer(&cam)
                    .context("no planar water is visible in this camera")?;
                save(&r, mirror, mirror.width(), mirror.height(), &path)?;
            }
            let path = value("--out").context("give --out image.png, --view, or --bench")?;
            save(&r, &out, cam.width, cam.height, &path)?;
            println!(
                "{}",
                serde_json::json!({
                    "adapter":r.adapter_name,"out":path,"scene_bytes":bytes,"triangles":r.triangles(),
                    "first_eager_ms":first,"draw_calls":draws,"geometry_budget":r.geometry_budget(),
                    "first_frame_scene_bytes":firstbytes,
                    "first_frame_eager_wire_bytes":scene.manifest.eager.length,
                    "first_frame_decoded_eager_bytes":scene.manifest.eager.raw_length,
                    "lake_plane_m":r.lake_plane().map(|p| p.level),
                    "planar_pass":r.mirror_buffer(&cam).is_some(),
                })
            );
        }
        Ok(())
    }
    #[allow(deprecated)]
    fn view(
        instance: wgpu::Instance,
        mut scene: Scene,
        mut file: File,
        mut bytes: u64,
        sun: Vec3,
        mut cam: Camera,
    ) -> Result<()> {
        let ev = EventLoop::new()?;
        let win = Arc::new(
            ev.create_window(
                Window::default_attributes()
                    .with_title("NJUPT | Campus")
                    .with_inner_size(winit::dpi::PhysicalSize::new(cam.width, cam.height)),
            )?,
        );
        let surf = instance.create_surface(win.clone())?;
        let (mut r, mut cfg) = pollster::block_on(Renderer::create(
            &instance,
            Some(&surf),
            &scene,
            cam.width,
            cam.height,
        ))?;
        let cfg = cfg.as_mut().context("no surface config")?;
        let start = Instant::now();
        let mut eager_presented = false;
        let mut button = None;
        let mut cursor = [0., 0.];
        let mut travel = 0.;
        let eye: Vec3 = cam.position.into();
        let forward = glam::Quat::from_array(cam.quaternion) * Vec3::NEG_Z;
        let mut radius = if forward.z < -0.01 {
            (8. - eye.z) / forward.z
        } else {
            180.
        };
        radius = radius.clamp(3., 3000.);
        let mut center = eye + forward * radius;
        let delta = eye - center;
        let mut az = delta.x.atan2(-delta.y);
        let mut pitch = (delta.z / radius).asin().clamp(0.03, 1.53);
        ev.run(|event, el| {
            el.set_control_flow(ControlFlow::Wait);
            if let Event::WindowEvent { event, .. } = event {
                match event {
                    WindowEvent::CloseRequested => el.exit(),
                    WindowEvent::Resized(s) => {
                        if s.width > 0 && s.height > 0 {
                            cfg.width = s.width;
                            cfg.height = s.height;
                            surf.configure(&r.device, cfg);
                            r.resize(s.width, s.height);
                            cam.width = s.width;
                            cam.height = s.height;
                            win.request_redraw();
                        }
                    }
                    WindowEvent::CursorMoved { position, .. } => {
                        let now = [position.x as f32, position.y as f32];
                        let dx = now[0] - cursor[0];
                        let dy = now[1] - cursor[1];
                        cursor = now;
                        if let Some(b) = button {
                            travel += dx.abs() + dy.abs();
                            if b == MouseButton::Left {
                                az -= dx * 0.006;
                                pitch = (pitch + dy * 0.005).clamp(0.03, 1.53);
                            } else {
                                let s = radius * 0.0015;
                                center += Vec3::new(
                                    -az.cos() * dx + az.sin() * dy,
                                    -az.sin() * dx - az.cos() * dy,
                                    0.,
                                ) * s;
                            }
                            win.request_redraw();
                        }
                    }
                    WindowEvent::MouseInput {
                        state, button: b, ..
                    } => {
                        if state == ElementState::Pressed {
                            button = Some(b);
                            travel = 0.;
                        } else {
                            if b == MouseButton::Left && travel < 4. {
                                let hit = r
                                    .pick(
                                        &cam,
                                        cursor[0] / cam.width as f32,
                                        cursor[1] / cam.height as f32,
                                    )
                                    .map(|b| scene.manifest.buildings[b as usize].as_str())
                                    .unwrap_or("Campus");
                                win.set_title(hit);
                            }
                            button = None;
                        }
                    }
                    WindowEvent::MouseWheel { delta, .. } => {
                        let y = match delta {
                            MouseScrollDelta::LineDelta(_, y) => y,
                            MouseScrollDelta::PixelDelta(p) => p.y as f32 * 0.015,
                        };
                        radius = (radius * (-0.12 * y).exp()).clamp(3., 3000.);
                        win.request_redraw();
                    }
                    WindowEvent::RedrawRequested => {
                        let p = center
                            + Vec3::new(
                                az.sin() * pitch.cos(),
                                -az.cos() * pitch.cos(),
                                pitch.sin(),
                            ) * radius;
                        cam = Camera::looking(p, center, cam.width, cam.height);
                        match if eager_presented {
                            visible(&mut scene, &cam, &mut file, &mut bytes, 1)
                        } else {
                            Ok(false)
                        } {
                            Ok(true) => r.reload(&scene),
                            Err(e) => {
                                eprintln!("{e}");
                                el.exit();
                                return;
                            }
                            _ => {}
                        }
                        match surf.get_current_texture() {
                            Ok(t) => {
                                r.draw(
                                    &t.texture.create_view(&Default::default()),
                                    &cam,
                                    sun,
                                    start.elapsed().as_secs_f32(),
                                );
                                t.present();
                                eager_presented = true;
                            }
                            Err(wgpu::SurfaceError::OutOfMemory) => el.exit(),
                            Err(_) => surf.configure(&r.device, cfg),
                        }
                        win.request_redraw();
                    }
                    _ => {}
                }
            }
        })?;
        Ok(())
    }
}
#[cfg(all(not(target_arch = "wasm32"), not(target_os = "android")))]
fn main() -> anyhow::Result<()> {
    native::run()
}
#[cfg(any(target_arch = "wasm32", target_os = "android"))]
fn main() {}
