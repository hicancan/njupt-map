use anyhow::{anyhow, ensure, Result};
use serde_json::{json, Value};
use std::{env, fs, fs::File, io::{BufWriter, Write}, path::Path};
use twinview::{
    camera::{CameraLimits, CameraModel, CameraPadding, CameraPose, Viewport},
    input::InputFrame,
    overlay::RoutePoint,
    scene::{Manifest, Scene},
    walk::{WalkController, WalkProgress, WalkSettings, WalkWorld},
};
// Capture literal per-frame bits, not just the final distance or a checksum.
fn trace_frame(
    out: &mut Option<BufWriter<File>>,
    foot: [f64; 3],
    frame: &twinview::walk::WalkFrame,
    next: Option<usize>,
) -> Result<()> {
    if let Some(w) = out {
        for v in foot { w.write_all(&v.to_bits().to_le_bytes())?; }
        w.write_all(&(next.map(|v| v as u64).unwrap_or(u64::MAX)).to_le_bytes())?;
        let semantics = serde_json::to_vec(&(&frame.support,frame.progress))?;
        w.write_all(&(semantics.len() as u32).to_le_bytes())?;
        w.write_all(&semantics)?;
    }
    Ok(())
}
fn main() -> Result<()> {
    let args: Vec<_> = env::args().collect();
    let dir = Path::new(&args[1]);
    let site = Path::new(&args[2]);
    let m: Manifest = serde_json::from_slice(&fs::read(dir.join("manifest.json"))?)?;
    let mut pack = File::open(dir.join(&m.pack))?;
    ensure!(pack.metadata()?.len() == m.pack_size()?, "pack size");
    let eager = m.eager.read(&mut pack)?;
    let mut scene = Scene::from_manifest(m, &eager)?;
    let palette = scene.manifest.palette.span.read(&mut pack)?;
    scene.set_palette(&palette)?;
    for i in 0..scene.manifest.chunks.len() {
        let b = scene.manifest.chunks[i].span.read(&mut pack)?;
        scene.add(i, &b)?;
    }
    let world = WalkWorld::from_artifacts(
        &scene,
        &fs::read_to_string(site.join("entities.json"))?,
        &fs::read_to_string(site.join("model.json"))?,
        &fs::read_to_string(site.join("network.json"))?,
    )?;
    let model = CameraModel::from_scene(&scene)?;
    let (path, dist): (Vec<RoutePoint>, Value) = if args[3] == "--line" {
        let line: Vec<[f64; 2]> = serde_json::from_str(&args[4])?;
        (
            line.iter()
                .map(|&p| RoutePoint::Ground(model.lng_lat(p).unwrap()))
                .collect(),
            Value::Null,
        )
    } else {
        let payload: Value = serde_json::from_slice(&fs::read(&args[3])?)?;
        let route = &payload["routes"][0];
        (
            serde_json::from_value(route["path"].clone())?,
            route["distance_m"].clone(),
        )
    };
    let n = path.len();
    let mut trace = env::var_os("AXIS_FRAME_TRACE").map(File::create).transpose()?.map(BufWriter::new);
    let end = match path.last().ok_or_else(|| anyhow!("empty route"))? {
        RoutePoint::Level { position, .. } | RoutePoint::Ground(position) => model
            .local_xy(*position)
            .ok_or_else(|| anyhow!("unknown projection"))?,
    };
    let mut c = WalkController::new(WalkSettings::default())?;
    let pp = match c.prepare_following(&world, &model, path)? {
        Some(p) => p,
        None => {
            println!(
                "{}",
                json!({"phase":"no_standable_start","nodes":n,"distance_m":dist})
            );
            return Ok(());
        }
    };
    let start = serde_json::to_value(pp.start())?;
    let mut pose = CameraPose {
        center: pp.start().position,
        zoom: 28.,
        pitch: 85.,
        bearing: 0.,
        padding: CameraPadding::default(),
    };
    let vp = Viewport {
        width: 960.,
        height: 540.,
        render_width: 960,
        render_height: 540,
    };
    ensure!(
        c.land_following(pp, &world, &model, pose, vp)?,
        "could not land at prepared original route start"
    );
    let mut prev: Option<[f64; 3]> = None;
    let mut travelled = 0.;
    let mut max_dz = 0f64;
    for i in 0..50000 {
        let requested_index = c.guide(&world).map(|g| g.next_index);
        let f = c.input(
            &world,
            &model,
            pose,
            vp,
            CameraLimits::default(),
            &InputFrame::default(),
            1. / 60.,
        )?;
        let foot = f
            .foot_m
            .ok_or_else(|| anyhow!("lost support at frame {i}"))?;
        trace_frame(&mut trace, foot, &f, c.guide(&world).map(|g| g.next_index))?;
        if let Some(p) = prev {
            travelled += (foot[0] - p[0]).hypot(foot[1] - p[1]);
            max_dz = max_dz.max((foot[2] - p[2]).abs());
        }
        prev = Some(foot);
        pose = f.pose;
        if matches!(f.progress, WalkProgress::Arrived | WalkProgress::Blocked) || i == 49999 {
            let delta = (foot[0] - end[0]).hypot(foot[1] - end[1]);
            let target = c.guide(&world).map(|g| g.next_index).or(requested_index);
            // Observe two idle seconds after the arrival event: the event does not
            // prove a stable wall-side stance or continued dry support.
            let mut idle = Value::Null;
            if matches!(f.progress, WalkProgress::Arrived) {
                let mut qpose = f.pose;
                let mut final_xyz = foot;
                let mut largest_drift: f64 = 0.;
                let mut phases = std::collections::BTreeSet::new();
                let mut supports = std::collections::BTreeSet::new();
                for _ in 0..120 {
                    let q = c.input(
                        &world,
                        &model,
                        qpose,
                        vp,
                        CameraLimits::default(),
                        &InputFrame::default(),
                        1. / 60.,
                    )?;
                    qpose = q.pose;
                    final_xyz = q
                        .foot_m
                        .ok_or_else(|| anyhow!("lost contact after arrival"))?;
                    trace_frame(&mut trace, final_xyz, &q, c.guide(&world).map(|g| g.next_index))?;
                    largest_drift =
                        largest_drift.max((final_xyz[0] - foot[0]).hypot(final_xyz[1] - foot[1]));
                    phases.insert(serde_json::to_string(&q.progress)?);
                    supports.insert(serde_json::to_string(&q.support)?);
                }
                idle = json!({"seconds":2,"final_foot_m":final_xyz,"max_xy_drift_m":largest_drift,"phases_json":phases,"supports_json":supports});
            }
            println!(
                "{}",
                json!({"phase":f.progress,"frames":i+1,"dt_s":1./60.,"requested_target_xy_m":end,"foot_m":foot,"support":f.support,"route_nodes":n,"start":start,"graph_distance_m":dist,"travelled_xy_m":travelled,"max_frame_dz_m":max_dz,"terminal_xy_error_m":delta,"next_route_index":target,"stationary_after_arrival":idle})
            );
            break;
        }
    }
    if let Some(w) = &mut trace { w.flush()?; }
    Ok(())
}
