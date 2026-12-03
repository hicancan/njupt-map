//! The native, WebGPU, and WebGL 2 paths share the same draw graph and WGSL.
use crate::{
    look::{Crown, GeometryBudget, WaterPlane, CROWN_CARDS},
    scene::*,
};
use anyhow::{Context, Result};
use bytemuck::{Pod, Zeroable};
use glam::{Mat4, Quat, Vec3};
use std::collections::BTreeMap;
use wgpu::{self as w, util::DeviceExt};
const RG: w::TextureFormat = w::TextureFormat::Rgba8Unorm;
const SHADOW_SIZE: u32 = 2048;
const DEP: w::TextureFormat = w::TextureFormat::Depth24Plus;
const ATTRS: [w::VertexAttribute; 7] =
    w::vertex_attr_array![0=>Float32x3,1=>Float32x3,2=>Float32x2,3=>Float32,4=>Uint32,5=>Float32,6=>Uint32];
const SHADOW_ATTRS: [w::VertexAttribute; 2] = [ATTRS[0], ATTRS[6]];
const CANOPY_ATTRS: [w::VertexAttribute; 5] =
    w::vertex_attr_array![0=>Float32x4,1=>Float32x4,2=>Float32x2,3=>Uint32,4=>Float32];
#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
struct Frame {
    vp: [f32; 16],
    inv: [f32; 16],
    near: [f32; 16],
    far: [f32; 16],
    reflected_vp: [f32; 16],
    eye: [f32; 4],
    sun: [f32; 4],
    screen: [f32; 4],
    view: [f32; 4],
    cascade: [f32; 4],
    shadow_texel_m: [f32; 4],
    water: [f32; 4],
    presentation: [f32; 4],
}
#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
struct ShadowFrame {
    vp: [f32; 16],
    presentation: [f32; 4],
}
#[repr(C)]
#[derive(Clone, Copy, Pod, Zeroable)]
struct Mat {
    base: [f32; 4],
    joint: [f32; 4],
    size: [f32; 4],
    extra: [f32; 4],
}
pub struct Renderer {
    pub device: w::Device,
    pub queue: w::Queue,
    pub adapter_name: String,
    pub format: w::TextureFormat,
    eager: Batch,
    detail: BTreeMap<usize, Batch>,
    hidden: usize,
    appearance: RoomAppearance,
    presentation: [f32; 4],
    frame: w::Buffer,
    lights: [w::Buffer; 2],
    shade: PassPipelines,
    shadow: PassPipelines,
    reflect: PassPipelines,
    lake: Option<WaterPlane>,
    post: w::RenderPipeline,
    sh_group: [w::BindGroup; 2],
    surf_group: w::BindGroup,
    post_layout: w::BindGroupLayout,
    post_group: w::BindGroup,
    shadows: [w::TextureView; 2],
    hdr: w::TextureView,
    nd: w::TextureView,
    depth: w::TextureView,
    point: w::Sampler,
    mirror: MirrorTargets,
    mirror_sampler: w::Sampler,
    width: u32,
    height: u32,
}
fn texture(
    d: &w::Device,
    label: &str,
    width: u32,
    height: u32,
    format: w::TextureFormat,
    sample: bool,
) -> w::TextureView {
    d.create_texture(&w::TextureDescriptor {
        label: Some(label),
        size: w::Extent3d {
            width,
            height,
            depth_or_array_layers: 1,
        },
        mip_level_count: 1,
        sample_count: 1,
        dimension: w::TextureDimension::D2,
        format,
        usage: w::TextureUsages::RENDER_ATTACHMENT
            | if sample {
                w::TextureUsages::TEXTURE_BINDING
            } else {
                w::TextureUsages::empty()
            },
        view_formats: &[],
    })
    .create_view(&Default::default())
}
struct MirrorTargets {
    color: w::Texture,
    view: w::TextureView,
    depth: w::TextureView,
}
impl MirrorTargets {
    fn new(d: &w::Device, width: u32, height: u32) -> Self {
        let (width, height) = (width.div_ceil(2), height.div_ceil(2));
        let color = d.create_texture(&w::TextureDescriptor {
            label: Some("planar radiance"),
            size: w::Extent3d {
                width,
                height,
                depth_or_array_layers: 1,
            },
            mip_level_count: 1,
            sample_count: 1,
            dimension: w::TextureDimension::D2,
            format: RG,
            usage: w::TextureUsages::RENDER_ATTACHMENT
                | w::TextureUsages::TEXTURE_BINDING
                | w::TextureUsages::COPY_SRC,
            view_formats: &[],
        });
        let view = color.create_view(&Default::default());
        let depth = texture(d, "mirror depth", width, height, DEP, false);
        Self { color, view, depth }
    }
}
struct PassPipelines {
    mesh: w::RenderPipeline,
    crown: w::RenderPipeline,
}

fn mesh_buffers(d: &w::Device, g: &Geometry) -> (w::Buffer, w::Buffer, u32) {
    let buf = |name, bytes: &[u8], usage| {
        d.create_buffer_init(&w::util::BufferInitDescriptor {
            label: Some(name),
            contents: if bytes.is_empty() { &[0u8; 4] } else { bytes },
            usage,
        })
    };
    (
        buf(
            "world vertices",
            bytemuck::cast_slice(&g.v),
            w::BufferUsages::VERTEX,
        ),
        buf(
            "indices",
            bytemuck::cast_slice(&g.i),
            w::BufferUsages::INDEX,
        ),
        g.i.len() as u32,
    )
}
struct Batch {
    geometry: Geometry,
    vertex: w::Buffer,
    index: w::Buffer,
    count: u32,
    crown: Option<w::Buffer>,
}
impl Batch {
    fn new(device: &w::Device, geometry: Geometry) -> Self {
        let (vertex, index, count) = mesh_buffers(device, &geometry);
        let crown = (!geometry.crowns.is_empty()).then(|| {
            device.create_buffer_init(&w::util::BufferInitDescriptor {
                label: Some("instanced canopies"),
                contents: bytemuck::cast_slice(&geometry.crowns),
                usage: w::BufferUsages::VERTEX,
            })
        });
        Self {
            geometry,
            vertex,
            index,
            count,
            crown,
        }
    }
    fn visible(&self, matrix: Mat4, flatten: f32) -> bool {
        self.geometry
            .scaled_bounds(flatten)
            .is_some_and(|(a, b)| intersects(matrix, a, b))
    }
    fn crown_visible(&self, matrix: Mat4) -> bool {
        self.geometry
            .crown_bounds
            .is_some_and(|(a, b)| intersects(matrix, a, b))
    }
    fn draw_crowns<'a>(&'a self, pass: &mut w::RenderPass<'a>) {
        if let Some(b) = &self.crown {
            pass.set_vertex_buffer(0, b.slice(..));
            pass.draw(0..6 * CROWN_CARDS, 0..self.geometry.crowns.len() as u32);
        }
    }
    fn draw<'a>(&'a self, p: &mut w::RenderPass<'a>) {
        p.set_vertex_buffer(0, self.vertex.slice(..));
        p.set_index_buffer(self.index.slice(..), w::IndexFormat::Uint32);
        p.draw_indexed(0..self.count, 0, 0..1);
    }
}
fn uniform(d: &w::Device, label: &str, bytes: &[u8]) -> w::Buffer {
    d.create_buffer_init(&w::util::BufferInitDescriptor {
        label: Some(label),
        contents: bytes,
        usage: w::BufferUsages::UNIFORM | w::BufferUsages::COPY_DST,
    })
}
fn group(d: &w::Device, l: &w::BindGroupLayout, entries: &[w::BindingResource]) -> w::BindGroup {
    d.create_bind_group(&w::BindGroupDescriptor {
        label: None,
        layout: l,
        entries: &entries
            .iter()
            .cloned()
            .enumerate()
            .map(|(i, resource)| w::BindGroupEntry {
                binding: i as u32,
                resource,
            })
            .collect::<Vec<_>>(),
    })
}
fn layout(d: &w::Device, items: &[(w::ShaderStages, w::BindingType)]) -> w::BindGroupLayout {
    d.create_bind_group_layout(&w::BindGroupLayoutDescriptor {
        label: None,
        entries: &items
            .iter()
            .cloned()
            .enumerate()
            .map(|(i, (visibility, ty))| w::BindGroupLayoutEntry {
                binding: i as u32,
                visibility,
                ty,
                count: None,
            })
            .collect::<Vec<_>>(),
    })
}
#[derive(Clone, Copy)]
enum Input {
    Mesh,
    Crown,
    Screen,
}
fn shader(d: &w::Device, name: &str, src: &'static str) -> w::ShaderModule {
    d.create_shader_module(w::ShaderModuleDescriptor {
        label: Some(name),
        source: w::ShaderSource::Wgsl(src.into()),
    })
}
fn draw_pipe(
    d: &w::Device,
    name: &str,
    module: &w::ShaderModule,
    bind: &w::BindGroupLayout,
    formats: &[w::TextureFormat],
    input: Input,
    entries: (&str, Option<&str>),
) -> w::RenderPipeline {
    let pipe_layout = d.create_pipeline_layout(&w::PipelineLayoutDescriptor {
        label: Some(name),
        bind_group_layouts: &[bind],
        push_constant_ranges: &[],
    });
    let targets = formats
        .iter()
        .map(|f| {
            Some(w::ColorTargetState {
                format: *f,
                blend: None,
                write_mask: w::ColorWrites::ALL,
            })
        })
        .collect::<Vec<_>>();
    let vertices = [match input {
        Input::Crown => w::VertexBufferLayout {
            array_stride: std::mem::size_of::<Crown>() as u64,
            step_mode: w::VertexStepMode::Instance,
            attributes: &CANOPY_ATTRS,
        },
        _ => w::VertexBufferLayout {
            array_stride: std::mem::size_of::<Vertex>() as u64,
            step_mode: w::VertexStepMode::Vertex,
            attributes: if formats.is_empty() {
                &SHADOW_ATTRS
            } else {
                &ATTRS
            },
        },
    }];
    d.create_render_pipeline(&w::RenderPipelineDescriptor {
        label: Some(name),
        layout: Some(&pipe_layout),
        vertex: w::VertexState {
            module,
            entry_point: entries.0,
            compilation_options: Default::default(),
            buffers: if matches!(input, Input::Screen) {
                &[]
            } else {
                &vertices
            },
        },
        fragment: entries.1.map(|entry_point| w::FragmentState {
            module,
            entry_point,
            compilation_options: Default::default(),
            targets: &targets,
        }),
        primitive: w::PrimitiveState {
            cull_mode: None,
            ..Default::default()
        },
        depth_stencil: (!matches!(input, Input::Screen)).then_some(w::DepthStencilState {
            format: DEP,
            depth_write_enabled: true,
            depth_compare: w::CompareFunction::LessEqual,
            stencil: Default::default(),
            bias: if formats.is_empty() {
                w::DepthBiasState {
                    constant: 1,
                    slope_scale: 1.2,
                    clamp: 0.,
                }
            } else {
                Default::default()
            },
        }),
        multisample: Default::default(),
        multiview: None,
    })
}
impl Renderer {
    pub async fn create(
        instance: &w::Instance,
        surface: Option<&w::Surface<'_>>,
        scene: &Scene,
        width: u32,
        height: u32,
    ) -> Result<(Self, Option<w::SurfaceConfiguration>)> {
        Self::create_with_alpha(instance,surface,scene,width,height,false).await
    }

    pub async fn create_with_alpha(
        instance: &w::Instance,
        surface: Option<&w::Surface<'_>>,
        scene: &Scene,
        width: u32,
        height: u32,
        transparent_sky: bool,
    ) -> Result<(Self, Option<w::SurfaceConfiguration>)> {
        let ad = instance
            .request_adapter(&w::RequestAdapterOptions {
                power_preference: w::PowerPreference::HighPerformance,
                force_fallback_adapter: false,
                compatible_surface: surface,
            })
            .await
            .context("no compatible GPU adapter")?;
        let info = ad.get_info();
        let adapter_name = format!("{:?}: {}", info.backend, info.name);
        let mut config = surface.and_then(|s| s.get_default_config(&ad, width, height));
        if transparent_sky && info.backend == w::Backend::BrowserWebGpu {
            if let Some(c) = &mut config {
                c.alpha_mode = w::CompositeAlphaMode::PreMultiplied;
            }
        }
        let format = config
            .as_ref()
            .map_or(w::TextureFormat::Rgba8UnormSrgb, |c| c.format);
        let (d, q) = ad
            .request_device(
                &w::DeviceDescriptor {
                    label: Some("campus GPU"),
                    required_features: w::Features::empty(),
                    required_limits: w::Limits::downlevel_webgl2_defaults()
                        .using_resolution(ad.limits()),
                },
                None,
            )
            .await?;
        if let (Some(s), Some(c)) = (surface, config.as_ref()) {
            s.configure(&d, c);
        }
        let mut mats = [Mat::zeroed(); 64];
        for (j, m) in scene.manifest.materials.iter().enumerate() {
            let b = rgb(&m.base_color)?;
            let jc = rgb(m.pattern.joint_color.as_ref().unwrap_or(&m.base_color))?;
            let sz = m.pattern.size_m.unwrap_or([1., 1.]);
            let k = [
                "plain", "tile", "brick", "stone", "paving", "asphalt", "grass", "glass", "metal",
                "water", "foliage", "bark",
            ]
            .iter()
            .position(|s| *s == m.pattern.kind)
            .unwrap_or(0);
            mats[j] = Mat {
                base: [b[0], b[1], b[2], m.roughness],
                joint: [jc[0], jc[1], jc[2], m.metallic],
                size: [sz[0], sz[1], m.pattern.joint_m.unwrap_or(0.005), k as f32],
                extra: [
                    m.pattern.variation.unwrap_or(0.),
                    (m.emission.as_deref() == Some("room")) as u8 as f32,
                    0.,
                    0.,
                ],
            };
        }
        let palette = uniform(&d, "materials", bytemuck::cast_slice(&mats));
        let frame = uniform(&d, "frame", bytemuck::bytes_of(&Frame::zeroed()));
        let lights = [0, 1].map(|_| uniform(&d, "cascade", bytemuck::bytes_of(&ShadowFrame::zeroed())));
        let shadows =
            [0, 1].map(|_| texture(&d, "shadow atlas tile", SHADOW_SIZE, SHADOW_SIZE, DEP, true));
        let comp = d.create_sampler(&w::SamplerDescriptor {
            label: Some("shadow PCF"),
            compare: Some(w::CompareFunction::LessEqual),
            mag_filter: w::FilterMode::Linear,
            min_filter: w::FilterMode::Linear,
            ..Default::default()
        });
        let uni = w::BindingType::Buffer {
            ty: w::BufferBindingType::Uniform,
            has_dynamic_offset: false,
            min_binding_size: None,
        };
        let tex = |sample_type| w::BindingType::Texture {
            sample_type,
            view_dimension: w::TextureViewDimension::D2,
            multisampled: false,
        };
        let fr = w::ShaderStages::FRAGMENT;
        let vx = w::ShaderStages::VERTEX;
        let sf = layout(
            &d,
            &[
                (fr | vx, uni),
                (fr, uni),
                (fr, tex(w::TextureSampleType::Depth)),
                (fr, tex(w::TextureSampleType::Depth)),
                (
                    fr,
                    w::BindingType::Sampler(w::SamplerBindingType::Comparison),
                ),
            ],
        );
        let sl = layout(&d, &[(vx, uni)]);
        let pl = layout(
            &d,
            &[
                (fr, uni),
                (fr, tex(w::TextureSampleType::Float { filterable: true })),
                (fr, tex(w::TextureSampleType::Float { filterable: true })),
                (
                    fr,
                    w::BindingType::Sampler(w::SamplerBindingType::Filtering),
                ),
                (fr, tex(w::TextureSampleType::Float { filterable: true })),
                (
                    fr,
                    w::BindingType::Sampler(w::SamplerBindingType::Filtering),
                ),
            ],
        );
        let sh_group = [0, 1].map(|i| group(&d, &sl, &[lights[i].as_entire_binding()]));
        let tv = w::BindingResource::TextureView;
        let sp = w::BindingResource::Sampler;
        let surf_group = group(
            &d,
            &sf,
            &[
                frame.as_entire_binding(),
                palette.as_entire_binding(),
                tv(&shadows[0]),
                tv(&shadows[1]),
                sp(&comp),
            ],
        );
        let hdr = texture(&d, "linear compressed radiance", width, height, RG, true);
        let nd = texture(&d, "normal and depth", width, height, RG, true);
        let depth = texture(&d, "depth", width, height, DEP, false);
        let point = d.create_sampler(&Default::default());
        let mirror = MirrorTargets::new(&d, width, height);
        let mirror_sampler = d.create_sampler(&w::SamplerDescriptor {
            mag_filter: w::FilterMode::Linear,
            min_filter: w::FilterMode::Linear,
            ..Default::default()
        });
        let post_group = group(
            &d,
            &pl,
            &[
                frame.as_entire_binding(),
                tv(&hdr),
                tv(&nd),
                sp(&point),
                tv(&mirror.view),
                sp(&mirror_sampler),
            ],
        );
        let surface_module = shader(
            &d,
            "surface and reflected materials",
            concat!(
                include_str!("frame.wgsl"),
                include_str!("atmosphere.wgsl"),
                include_str!("crown.wgsl"),
                include_str!("building_view.wgsl"),
                include_str!("surface.wgsl")
            ),
        );
        let shadow_module = shader(
            &d,
            "cascade material cutouts",
            concat!(
                include_str!("crown.wgsl"),
                include_str!("building_view.wgsl"),
                include_str!("shadow.wgsl"),
            ),
        );
        let post_module = shader(
            &d,
            "tone and aerial perspective",
            concat!(
                include_str!("frame.wgsl"),
                include_str!("atmosphere.wgsl"),
                include_str!("post.wgsl")
            ),
        );
        let shade = PassPipelines {
            mesh: draw_pipe(
                &d,
                "materials",
                &surface_module,
                &sf,
                &[RG, RG],
                Input::Mesh,
                ("vs", Some("fs")),
            ),
            crown: draw_pipe(
                &d,
                "canopy materials",
                &surface_module,
                &sf,
                &[RG, RG],
                Input::Crown,
                ("vs_crown", Some("fs")),
            ),
        };
        let shadow = PassPipelines {
            mesh: draw_pipe(
                &d,
                "solid shadow",
                &shadow_module,
                &sl,
                &[],
                Input::Mesh,
                ("vs", None),
            ),
            crown: draw_pipe(
                &d,
                "canopy shadow",
                &shadow_module,
                &sl,
                &[],
                Input::Crown,
                ("vs_crown", Some("fs_crown")),
            ),
        };
        let reflect = PassPipelines {
            mesh: draw_pipe(
                &d,
                "mirror surfaces",
                &surface_module,
                &sf,
                &[RG],
                Input::Mesh,
                ("vs_reflected", Some("fs_reflected")),
            ),
            crown: draw_pipe(
                &d,
                "mirror canopies",
                &surface_module,
                &sf,
                &[RG],
                Input::Crown,
                ("vs_reflected_crown", Some("fs_reflected")),
            ),
        };
        let post = draw_pipe(
            &d,
            "resolve",
            &post_module,
            &pl,
            &[format],
            Input::Screen,
            ("vs", Some("fs")),
        );
        let eager = Batch::new(&d, scene.bake_section(None));
        let detail = scene
            .loaded()
            .map(|id| (id, Batch::new(&d, scene.bake_view(Some(id), true))))
            .collect();
        Ok((
            Self {
                device: d,
                queue: q,
                adapter_name,
                format,
                eager,
                detail,
                hidden: scene.hidden_count(),
                appearance: scene.appearance.clone(),
                presentation: [1.,0.,transparent_sky as u8 as f32,0.],
                frame,
                lights,
                shade,
                shadow,
                reflect,
                lake: scene.reflection_plane(),
                post,
                sh_group,
                surf_group,
                post_layout: pl,
                post_group,
                shadows,
                hdr,
                nd,
                depth,
                point,
                mirror,
                mirror_sampler,
                width,
                height,
            },
            config,
        ))
    }
    pub fn reload(&mut self, s: &Scene) {
        let changed = self.appearance != s.appearance;
        if self.hidden != s.hidden_count()
            || (changed && s.section_appearance_changed(None, &self.appearance))
        {
            self.eager = Batch::new(&self.device, s.bake_section(None));
            self.hidden = s.hidden_count();
        }
        if changed {
            self.detail
                .retain(|id, _| !s.section_appearance_changed(Some(*id), &self.appearance));
            self.appearance.clone_from(&s.appearance);
        }
        for id in s.loaded() {
            self.detail
                .entry(id)
                .or_insert_with(|| Batch::new(&self.device, s.bake_view(Some(id), true)));
        }
    }
    pub fn set_building_view(&mut self, flatten: f32, fade: f32) -> Result<()> {
        anyhow::ensure!((0.0..=1.0).contains(&flatten) && (0.0..=1.0).contains(&fade),
            "flatten and fade must be within [0, 1]");
        self.presentation[0] = flatten;
        self.presentation[1] = fade;
        Ok(())
    }
    fn batches(&self) -> impl Iterator<Item = &Batch> {
        std::iter::once(&self.eager).chain(self.detail.values())
    }
    pub fn triangles(&self) -> u64 {
        self.batches()
            .map(|b| b.count as u64 / 3 + b.geometry.crowns.len() as u64 * 2 * CROWN_CARDS as u64)
            .sum()
    }
    pub fn detail_in_view(&self, id: usize, cam: &Camera) -> bool {
        self.detail.get(&id).is_some_and(|b| b.visible(cam.vp(),self.presentation[0]))
    }
    pub fn pick(&self, cam: &Camera, x: f32, y: f32) -> Option<u16> {
        self.pick_entity(cam, x, y).map(|h| h.building)
    }
    pub fn pick_entity(&self, cam: &Camera, x: f32, y: f32) -> Option<EntityHit> {
        let vp = cam.vp();
        let flatten = self.presentation[0];
        self.batches()
            .filter(|b| b.visible(vp,flatten))
            .filter_map(|b| b.geometry.ray_hit_scaled(cam, x, y, flatten))
            .min_by(|a, b| a.distance.total_cmp(&b.distance))
            .filter(|h| h.building != u16::MAX)
    }
    pub fn geometry_budget(&self) -> GeometryBudget {
        let mut sum = GeometryBudget::default();
        for b in self.batches() {
            sum.merge(b.geometry.budget());
        }
        sum
    }
    pub fn lake_plane(&self) -> Option<WaterPlane> {
        self.lake
    }
    pub fn mirror_buffer(&self, cam: &Camera) -> Option<&w::Texture> {
        self.visible_lake(cam, cam.vp()).map(|_| &self.mirror.color)
    }
    fn visible_lake(&self, cam: &Camera, vp: Mat4) -> Option<WaterPlane> {
        self.lake
            .filter(|p| cam.position[2] > p.level + 0.05 && intersects(vp, p.min, p.max))
    }
    fn draw_pass<'a>(
        &'a self,
        p: &mut w::RenderPass<'a>,
        parts: &'a PassPipelines,
        matrix: Mat4,
        clip_z: f32,
    ) -> u32 {
        let mut count = 0;
        p.set_pipeline(&parts.mesh);
        for b in self.batches().filter(|b| {
            b.count > 0
                && b.geometry.scaled_bounds(self.presentation[0])
                    .is_some_and(|(lo, hi)| hi.z >= clip_z && intersects(matrix,lo,hi))
        }) {
            b.draw(p);
            count += 1;
        }
        p.set_pipeline(&parts.crown);
        for b in self.batches().filter(|b| {
            b.crown_visible(matrix)
                && b.geometry
                    .crown_bounds
                    .is_some_and(|(_, hi)| hi.z >= clip_z)
        }) {
            b.draw_crowns(p);
            count += 1;
        }
        count
    }
    pub fn resize(&mut self, width: u32, height: u32) {
        if self.width == width && self.height == height {
            return;
        }
        self.width = width;
        self.height = height;
        let d = &self.device;
        self.hdr = texture(d, "radiance", width, height, RG, true);
        self.nd = texture(d, "normal depth", width, height, RG, true);
        self.depth = texture(d, "depth", width, height, DEP, false);
        self.mirror = MirrorTargets::new(d, width, height);
        self.post_group = group(
            d,
            &self.post_layout,
            &[
                self.frame.as_entire_binding(),
                w::BindingResource::TextureView(&self.hdr),
                w::BindingResource::TextureView(&self.nd),
                w::BindingResource::Sampler(&self.point),
                w::BindingResource::TextureView(&self.mirror.view),
                w::BindingResource::Sampler(&self.mirror_sampler),
            ],
        );
    }
    pub fn draw(&self, target: &w::TextureView, cam: &Camera, sun: Vec3, anim: f32) -> u32 {
        let vp = cam.vp();
        let eye: Vec3 = cam.position.into();
        let dir = Quat::from_array(cam.quaternion).normalize() * Vec3::NEG_Z;
        let light = if sun.z < 0.025 {
            Vec3::new(sun.x, sun.y, 0.025).normalize()
        } else {
            sun
        };
        let up = if light.z.abs() > 0.97 {
            Vec3::Y
        } else {
            Vec3::Z
        };
        let aspect = cam.width as f32 / cam.height as f32;
        let tan_y = (cam.fov_v_deg.to_radians() * 0.5).tan();
        let split = (100.0 + eye.z.max(0.0) * 0.95).clamp(100.0, 520.0);
        let overlap = (split * 0.12).max(15.0);
        let far = (eye.z.max(0.0) * 2.4 + 800.0).clamp(850.0, 2200.0);
        let rot = Mat4::look_at_rh(Vec3::ZERO, -light, up);
        let shadow = [(0.5, split + overlap), (split - overlap, far)].map(|(a, b)| {
            // Fit a stabilized square over the 8 receiver-frustum corners.
            let middle = (a + b) * 0.5;
            let r = ((b * tan_y).powi(2) * (1.0 + aspect * aspect) + (b - middle).powi(2)).sqrt();
            // Square fit remains stable during rotation; soften edges while allowing off-screen casters.
            let r = (r * 1.06).ceil();
            let ctr = rot.transform_point3(eye + dir * middle);
            let texel = 2.0 * r / SHADOW_SIZE as f32;
            let snapped = rot.inverse().transform_point3(Vec3::new(
                (ctr.x / texel).round() * texel,
                (ctr.y / texel).round() * texel,
                ctr.z,
            ));
            // Depth runs upstream enough to retain e.g. a building just outside the framing.
            let light_offset = r + 200.0;
            (
                Mat4::orthographic_rh(-r, r, -r, r, 0.1, 2.0 * light_offset)
                    * Mat4::look_at_rh(snapped + light * light_offset, snapped, up),
                texel,
            )
        });
        let lake = self.visible_lake(cam, vp);
        let reflected_vp = lake.map_or(Mat4::IDENTITY, |p| p.view_projection(vp));
        self.queue.write_buffer(
            &self.frame,
            0,
            bytemuck::bytes_of(&Frame {
                vp: vp.to_cols_array(),
                inv: vp.inverse().to_cols_array(),
                near: shadow[0].0.to_cols_array(),
                far: shadow[1].0.to_cols_array(),
                reflected_vp: reflected_vp.to_cols_array(),
                eye: eye.extend(1.).to_array(),
                sun: sun.extend(0.).to_array(),
                view: dir.extend(0.).to_array(),
                cascade: [split, overlap, 1.0 / SHADOW_SIZE as f32, far],
                shadow_texel_m: [shadow[0].1, shadow[1].1, 0., 0.],
                water: lake.map_or([0.; 4], |p| [p.level, 1., 0., 0.]),
                presentation: self.presentation,
                screen: [
                    self.width as f32,
                    self.height as f32,
                    anim,
                    (!self.format.is_srgb()) as u8 as f32,
                ],
            }),
        );
        let mut e = self.device.create_command_encoder(&Default::default());
        let op = |x| w::Operations {
            load: w::LoadOp::Clear(x),
            store: w::StoreOp::Store,
        };
        let depth = |view| w::RenderPassDepthStencilAttachment {
            view,
            depth_ops: Some(w::Operations {
                load: w::LoadOp::Clear(1.),
                store: w::StoreOp::Store,
            }),
            stencil_ops: None,
        };
        let mut draws = 1; // full-screen resolve
        for j in 0..2 {
            self.queue.write_buffer(
                &self.lights[j],
                0,
                bytemuck::bytes_of(&ShadowFrame {
                    vp:shadow[j].0.to_cols_array(),
                    presentation:self.presentation,
                }),
            );
            let mut p = e.begin_render_pass(&w::RenderPassDescriptor {
                label: Some("cascade"),
                color_attachments: &[],
                depth_stencil_attachment: Some(depth(&self.shadows[j])),
                timestamp_writes: None,
                occlusion_query_set: None,
            });
            p.set_bind_group(0, &self.sh_group[j], &[]);
            if sun.z >= -0.008 {
                draws += self.draw_pass(&mut p, &self.shadow, shadow[j].0, f32::NEG_INFINITY);
            }
        }
        if let Some(p) = lake {
            let mut pass = e.begin_render_pass(&w::RenderPassDescriptor {
                label: Some("planar lake reflection"),
                color_attachments: &[Some(w::RenderPassColorAttachment {
                    view: &self.mirror.view,
                    resolve_target: None,
                    ops: op(w::Color::TRANSPARENT),
                })],
                depth_stencil_attachment: Some(depth(&self.mirror.depth)),
                timestamp_writes: None,
                occlusion_query_set: None,
            });
            pass.set_bind_group(0, &self.surf_group, &[]);
            draws += self.draw_pass(&mut pass, &self.reflect, reflected_vp, p.level + 0.019);
        }
        // WebGL 2 forbids drawBuffers([COLOR_ATTACHMENT1]) without a NONE slot 0.
        // Clear the second MRT as attachment 0, then load it in the geometry pass.
        {
            let _clear = e.begin_render_pass(&w::RenderPassDescriptor {
                label: Some("clear normal/depth"),
                color_attachments: &[Some(w::RenderPassColorAttachment {
                    view: &self.nd,
                    resolve_target: None,
                    ops: op(w::Color::WHITE),
                })],
                depth_stencil_attachment: None,
                timestamp_writes: None,
                occlusion_query_set: None,
            });
        }
        {
            let mut p = e.begin_render_pass(&w::RenderPassDescriptor {
                label: Some("opaque geometry"),
                color_attachments: &[
                    Some(w::RenderPassColorAttachment {
                        view: &self.hdr,
                        resolve_target: None,
                        ops: op(w::Color::TRANSPARENT),
                    }),
                    Some(w::RenderPassColorAttachment {
                        view: &self.nd,
                        resolve_target: None,
                        ops: w::Operations {
                            load: w::LoadOp::Load,
                            store: w::StoreOp::Store,
                        },
                    }),
                ],
                depth_stencil_attachment: Some(depth(&self.depth)),
                timestamp_writes: None,
                occlusion_query_set: None,
            });
            p.set_bind_group(0, &self.surf_group, &[]);
            draws += self.draw_pass(&mut p, &self.shade, vp, f32::NEG_INFINITY);
        }
        {
            let mut p = e.begin_render_pass(&w::RenderPassDescriptor {
                label: Some("SSAO + bloom + AA + filmic output"),
                color_attachments: &[Some(w::RenderPassColorAttachment {
                    view: target,
                    resolve_target: None,
                    ops: op(w::Color::BLACK),
                })],
                depth_stencil_attachment: None,
                timestamp_writes: None,
                occlusion_query_set: None,
            });
            p.set_pipeline(&self.post);
            p.set_bind_group(0, &self.post_group, &[]);
            p.draw(0..3, 0..1);
        }
        self.queue.submit(Some(e.finish()));
        draws
    }
}
