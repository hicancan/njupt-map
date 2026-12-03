use twinview::{
    camera::{
        BoundsOptions, CameraLimits, CameraModel, CameraPadding, CameraPose, CameraTransition,
        CameraUpdate, TransitionKind, Viewport,
    },
    scene::{Manifest, Scene},
    terrain::Terrain,
};
use glam::{Vec3, Vec4};

const ORIGIN: [f64; 2] = [682095.93, 3554259.07];
fn sloped_terrain() -> Terrain {
    let p = |x, y| [x, y, -14. + 0.035 * x - 0.021 * y];
    let [a, b, c, d] = [
        p(-900., -900.),
        p(900., -900.),
        p(900., 900.),
        p(-900., 900.),
    ];
    let [e, f, g, h] = [
        [90., -80., -3.],
        [170., -80., -3.],
        [170., 40., -3.],
        [90., 40., -3.],
    ];
    Terrain::from_triangles([[a, b, c], [a, c, d], [e, f, g], [e, g, h]])
}
fn pose(model: &CameraModel) -> CameraPose {
    CameraPose {
        center: model.lng_lat([0., 0.]).unwrap(),
        zoom: 18.75,
        bearing: -24.,
        pitch: 52.,
        padding: CameraPadding::default(),
    }
}
fn close(a: f64, b: f64, e: f64) {
    assert!((a - b).abs() <= e, "{a} differs from {b} by more than {e}");
}

#[test]
fn projection_uses_optical_insets_and_matches_the_actual_render_matrix() {
    let terrain = sloped_terrain();
    let model = CameraModel::new(ORIGIN, &terrain).unwrap();
    let mut view = pose(&model);
    view.padding = CameraPadding {
        top: 42.,
        right: 31.,
        bottom: 180.,
        left: 51.,
    };
    let vp = Viewport {
        width: 601.4,
        height: 524.3,
        render_width: 901,
        render_height: 786,
    };
    let cam = model.scene_camera(&view, vp).unwrap();
    let z = model.ground_height(view.center).unwrap();
    close(z, -14., 1e-5);
    let p = model
        .project(&cam, vp, [view.center[0], view.center[1], z])
        .unwrap();
    close(p.x, (vp.width + 20.) / 2., 0.0002);
    close(p.y, (vp.height - 138.) / 2., 0.0002);

    for x in [-150., -70., 0., 40., 100.] {
        for y in [-80., 0., 50.] {
            let [lng, lat] = model.lng_lat([x, y]).unwrap();
            let z = terrain.height([x, y]).unwrap() + 6.;
            let world = Vec3::new(x as f32, y as f32, z as f32);
            let clip = cam.vp() * Vec4::new(world.x, world.y, world.z, 1.);
            let q = model.project(&cam, vp, [lng, lat, z]).unwrap();
            close(
                q.x,
                (1. + f64::from(clip.x / clip.w)) * vp.width / 2.,
                0.003,
            );
            close(
                q.y,
                (1. - f64::from(clip.y / clip.w)) * vp.height / 2.,
                0.003,
            );
            let ray = model.unproject(&cam, vp, [q.x, q.y], Some(z)).unwrap();
            close(ray[0], lng, 1e-8);
            close(ray[1], lat, 1e-8);
            close(ray[2], z, 1e-8);
        }
    }
}

#[test]
fn terrain_intersection_handles_negative_grade_water_and_no_ground() {
    let terrain = sloped_terrain();
    let model = CameraModel::new(ORIGIN, &terrain).unwrap();
    let mut view = pose(&model);
    view.pitch = 0.;
    let vp = Viewport::pixels(900, 610);
    let cam = model.scene_camera(&view, vp).unwrap();
    for [x, y, z] in [[0., 0., -14.], [126., -20., -3.], [-80., 60., -18.06]] {
        let [lng, lat] = model.lng_lat([x, y]).unwrap();
        let p = model.project(&cam, vp, [lng, lat, z]).unwrap();
        let hit = model.unproject(&cam, vp, [p.x, p.y], None).unwrap();
        close(hit[0], lng, 1e-8);
        close(hit[1], lat, 1e-8);
        close(hit[2], z, 9e-6);
    }
    assert!(model.unproject(&cam, vp, [30000., 100.], None).is_none());
    assert!(model
        .ground_height(model.lng_lat([9000., 0.]).unwrap())
        .is_none());
    view.pitch = 72.;
    let high = model.scene_camera(&view, vp).unwrap();
    assert!(model.unproject(&high, vp, [450., 0.], None).is_none());
}

#[test]
fn real_surface_anchor_survives_combined_pan_zoom_and_rotation() {
    let surface = sloped_terrain();
    let model = CameraModel::new(ORIGIN, &surface).unwrap();
    let start = pose(&model);
    let vp = Viewport::pixels(805, 635);
    let before = [336., 395.];
    let after = [422., 378.];
    let cam = model.scene_camera(&start, vp).unwrap();
    let ground = model.unproject(&cam, vp, before, None).unwrap();
    assert!(ground[2] < -12.);
    let target = start
        .updated(
            CameraUpdate {
                zoom: Some(start.zoom + 0.68),
                bearing: Some(start.bearing + 31.),
                ..Default::default()
            },
            CameraLimits::default(),
        )
        .unwrap();
    let result = model.anchored(&start, &target, vp, before, after).unwrap();
    assert_eq!((result.zoom, result.bearing), (target.zoom, target.bearing));
    let next = model.scene_camera(&result, vp).unwrap();
    let p = model.project(&next, vp, ground).unwrap();
    close(p.x, after[0], 0.045);
    close(p.y, after[1], 0.045);
}

#[test]
fn fit_uses_actual_ground_perspective_and_only_persists_existing_padding() {
    let terrain = sloped_terrain();
    let model = CameraModel::new(ORIGIN, &terrain).unwrap();
    let mut p = pose(&model);
    p.padding = CameraPadding {
        top: 10.,
        right: 4.,
        bottom: 8.,
        left: 2.,
    };
    let bounds = [
        model.lng_lat([-100., -120.]).unwrap(),
        model.lng_lat([175., 175.]).unwrap(),
    ];
    let limits = CameraLimits {
        min_zoom: 13.5,
        max_zoom: 21.,
        max_pitch: 72.,
        ..Default::default()
    };
    let inset = CameraPadding {
        top: 70.,
        bottom: 225.,
        right: 40.,
        left: 28.,
    };
    let vp = Viewport::pixels(430, 730);
    let options = BoundsOptions {
        padding: inset,
        bearing: Some(-39.),
        pitch: Some(44.),
        max_zoom: Some(19.1),
    };
    let fit = model
        .fit_bounds(&p, vp, limits, bounds, options)
        .unwrap()
        .unwrap();
    assert_eq!(fit.pitch, 44.);
    assert_eq!(fit.bearing, -39.);
    assert_eq!(fit.padding, p.padding);
    assert!(fit.zoom <= 19.1 && fit.zoom >= 15.5);
    let cam = model.scene_camera(&fit, vp).unwrap();
    for x in 0..=10 {
        for y in 0..=10 {
            let [lng, lat] = std::array::from_fn(|i| {
                let f = if i == 0 { x } else { y };
                bounds[0][i] + (bounds[1][i] - bounds[0][i]) * f64::from(f) / 10.
            });
            let q = model
                .project(
                    &cam,
                    vp,
                    [lng, lat, model.ground_height([lng, lat]).unwrap()],
                )
                .unwrap();
            assert!(
                (29.95..=386.05).contains(&q.x) && (79.95..=497.05).contains(&q.y),
                "{q:?}"
            );
        }
    }
    let tight = [p.center, p.center];
    let closeup = model
        .fit_bounds(&p, vp, limits, tight, options)
        .unwrap()
        .unwrap();
    assert_eq!(closeup.zoom, 19.1);
    assert!(model
        .fit_bounds(
            &p,
            vp,
            limits,
            bounds,
            BoundsOptions {
                padding: CameraPadding::all(400.),
                ..options
            }
        )
        .unwrap()
        .is_none());
}

#[test]
fn transitions_obey_duration_curve_shortest_bearing_and_limits() {
    let terrain = sloped_terrain();
    let model = CameraModel::new(ORIGIN, &terrain).unwrap();
    let mut p = pose(&model);
    p.bearing = 179.;
    p.zoom = 20.;
    let to = CameraPose {
        center: model.lng_lat([440., 280.]).unwrap(),
        bearing: -177.,
        pitch: 43.,
        padding: CameraPadding::all(32.),
        ..p
    };
    let a = CameraTransition::new(p, to, TransitionKind::Fly, 1050., 1.3).unwrap();
    let b = CameraTransition::new(p, to, TransitionKind::Fly, 1050., 1.9).unwrap();
    let ease = CameraTransition::new(p, to, TransitionKind::Ease, 1050., 1.3).unwrap();
    assert_eq!(a.at(-1.), p);
    assert_eq!(a.at(1050.), to);
    assert_eq!(a.duration_ms(), 1050.);
    let middle = a.at(525.);
    assert!(middle.zoom < p.zoom);
    assert!(b.at(525.).zoom < middle.zoom);
    close(ease.at(525.).zoom, p.zoom, 1e-10);
    assert!(middle.bearing.abs() > 175. && middle.pitch < 52. && middle.pitch > 43.);
    let zero = CameraTransition::new(p, to, TransitionKind::Fly, 0., 1.3).unwrap();
    assert_eq!(zero.at(0.), to);
    let caps = CameraLimits {
        min_zoom: 13.5,
        max_zoom: 21.,
        max_pitch: 72.,
        ..Default::default()
    };
    let clamped = p
        .updated(
            CameraUpdate {
                pitch: Some(98.),
                zoom: Some(32.),
                ..Default::default()
            },
            caps,
        )
        .unwrap();
    assert_eq!((clamped.pitch, clamped.zoom), (72., 21.));
    assert_eq!(clamped.steer(2., -100., caps).unwrap().pitch, 0.);
}

#[test]
#[ignore = "set CAMERA_TWIN_PACK_DIR to terrain-enabled campus artifacts"]
fn compiler_eager_has_real_negative_grade_water_and_pick_rays() {
    let dir = std::path::PathBuf::from(std::env::var_os("CAMERA_TWIN_PACK_DIR").unwrap());
    let json = std::fs::read_to_string(dir.join("manifest.json")).unwrap();
    let manifest: Manifest = serde_json::from_str(&json).unwrap();
    let mut file = std::fs::File::open(dir.join("twin.pack")).unwrap();
    let bytes = manifest.eager.read(&mut file).unwrap();
    let scene = Scene::from_manifest(manifest, &bytes).unwrap();
    let model = CameraModel::from_scene(&scene).unwrap();
    let [min, max] = scene.terrain().height_range().unwrap();
    assert!(min < -9. && max > 0.);
    let water = scene.reflection_plane().unwrap();
    let samples = [water.min.x, water.min.y, water.max.x, water.max.y];
    let p = (0..16)
        .flat_map(|x| {
            (0..16).map(move |y| {
                [
                    f64::from(samples[0] + (samples[2] - samples[0]) * x as f32 / 16.),
                    f64::from(samples[1] + (samples[3] - samples[1]) * y as f32 / 16.),
                ]
            })
        })
        .find(|xy| {
            scene
                .terrain()
                .height(*xy)
                .is_some_and(|z| (z - f64::from(water.level)).abs() < 0.001)
        })
        .expect("compiled water should be among the pickable ground");
    let view = CameraPose {
        center: model.lng_lat(p).unwrap(),
        pitch: 63.,
        zoom: 19.2,
        ..pose(&model)
    };
    let vp = Viewport::pixels(900, 600);
    let camera = model.scene_camera(&view, vp).unwrap();
    let hit = model.unproject(&camera, vp, [450., 300.], None).unwrap();
    close(hit[2], f64::from(water.level), 0.001);
    let q = model.project(&camera, vp, hit).unwrap();
    close(q.x, 450., 0.003);
    close(q.y, 300., 0.003);
    // Detail streaming cannot exclude the chunk merely because its whole viewport is below -2 m.
    let near_view = Viewport::pixels(340, 220);
    let low = scene
        .manifest
        .chunks
        .iter()
        .flat_map(|chunk| {
            let [x0, y0, x1, y1] = chunk.bounds.map(f64::from);
            [0.25, 0.5, 0.75].into_iter().flat_map(move |u| {
                [0.25, 0.5, 0.75]
                    .into_iter()
                    .map(move |v| [x0 + (x1 - x0) * u, y0 + (y1 - y0) * v])
            })
        })
        .filter(|q| scene.terrain().height(*q).is_some_and(|z| z < -4.))
        .filter_map(|q| model.lng_lat(q))
        .map(|center| {
            model
                .scene_camera(
                    &CameraPose {
                        center,
                        zoom: 23.7,
                        pitch: 0.,
                        ..view
                    },
                    near_view,
                )
                .unwrap()
        })
        .find(|c| c.position[2] < -2. && !scene.visible(c).is_empty());
    assert!(
        low.is_some(),
        "expected a real below-datum view with detail candidates"
    );
    eprintln!(
        "compiled terrain range {min:.3}..{max:.3} m, water ray z {:.3} m",
        hit[2]
    );
}
