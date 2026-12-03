//! Intersection with the eager terrain and water geometry, independent of detail LOD.
use glam::DVec3;

#[derive(Clone, Copy)]
struct Bounds {
    min: DVec3,
    max: DVec3,
}
impl Bounds {
    fn merge(self, other: Self) -> Self {
        Self {
            min: self.min.min(other.min),
            max: self.max.max(other.max),
        }
    }
    fn range(self, origin: DVec3, direction: DVec3, mut near: f64, mut far: f64) -> Option<f64> {
        for axis in 0..3 {
            let (lo, hi) = (self.min[axis] - 1e-7, self.max[axis] + 1e-7);
            let (o, d) = (origin[axis], direction[axis]);
            if d.abs() < 1e-12 {
                if o < lo || o > hi {
                    return None;
                }
            } else {
                let (a, b) = ((lo - o) / d, (hi - o) / d);
                near = near.max(a.min(b));
                far = far.min(a.max(b));
                if near > far {
                    return None;
                }
            }
        }
        Some(near)
    }
}

struct Triangle {
    vertices: [[f32; 3]; 3],
    bounds: Bounds,
}
impl Triangle {
    fn new(vertices: [[f32; 3]; 3]) -> Option<Self> {
        let [a, b, c] = vertices.map(|p| DVec3::from_array(p.map(f64::from)));
        ((b - a).cross(c - a).length_squared() > 1e-18).then(|| Self {
            vertices,
            bounds: Bounds {
                min: a.min(b).min(c),
                max: a.max(b).max(c),
            },
        })
    }
    fn range(&self, origin: DVec3, direction: DVec3, near: f64, far: f64) -> Option<f64> {
        let [a, b, c] = self.vertices.map(|p| DVec3::from_array(p.map(f64::from)));
        let (e, f) = (b - a, c - a);
        let h = direction.cross(f);
        let d = e.x * h.x + e.y * h.y + e.z * h.z;
        if d.abs() < 1e-12 {
            return None;
        }
        let s = origin - a;
        let u = (s.x * h.x + s.y * h.y + s.z * h.z) / d;
        if !(-1e-9..=1. + 1e-9).contains(&u) {
            return None;
        }
        let q = s.cross(e);
        let v = (direction.x * q.x + direction.y * q.y + direction.z * q.z) / d;
        if v < -1e-9 || u + v > 1. + 1e-9 {
            return None;
        }
        let t = (f.x * q.x + f.y * q.y + f.z * q.z) / d;
        (t >= near && t <= far).then_some(t)
    }
}
enum NodeKind {
    Leaf(std::ops::Range<usize>),
    Branch(usize, usize),
}
struct Node {
    bounds: Bounds,
    kind: NodeKind,
}

/// Immutable piecewise-planar surface in the pack's campus-local metre frame.
#[derive(Default)]
pub struct Terrain {
    triangles: Vec<Triangle>,
    nodes: Vec<Node>,
}

impl Terrain {
    pub fn from_triangles(source: impl IntoIterator<Item = [[f32; 3]; 3]>) -> Self {
        let mut triangles: Vec<_> = source.into_iter().filter_map(Triangle::new).collect();
        let mut nodes = Vec::new();
        fn build(nodes: &mut Vec<Node>, ts: &mut [Triangle], start: usize) -> usize {
            let bounds = ts.iter().map(|t| t.bounds).reduce(Bounds::merge).unwrap();
            let kind = if ts.len() <= 8 {
                NodeKind::Leaf(start..start + ts.len())
            } else {
                let extent = bounds.max - bounds.min;
                let axis = if extent.x >= extent.y { 0 } else { 1 };
                let middle = ts.len() / 2;
                ts.select_nth_unstable_by(middle, |a, b| {
                    let center = |t: &Triangle| t.bounds.min[axis] + t.bounds.max[axis];
                    center(a).total_cmp(&center(b))
                });
                let (left, right) = ts.split_at_mut(middle);
                NodeKind::Branch(
                    build(nodes, left, start),
                    build(nodes, right, start + middle),
                )
            };
            let index = nodes.len();
            nodes.push(Node { bounds, kind });
            index
        }
        if !triangles.is_empty() {
            build(&mut nodes, &mut triangles, 0);
        }
        Self { triangles, nodes }
    }

    /// Actual eager faces whose horizontal bounds overlap the given local metre rectangle.
    pub fn triangles_in(
        &self,
        [left, bottom, right, top]: [f64; 4],
    ) -> impl Iterator<Item = [[f64; 3]; 3]> + '_ {
        let overlaps = move |b: Bounds| {
            b.min.x <= right && b.max.x >= left && b.min.y <= top && b.max.y >= bottom
        };
        let mut nodes: Vec<usize> = self.nodes.len().checked_sub(1).into_iter().collect();
        let mut leaf = 0..0;
        std::iter::from_fn(move || loop {
            if let Some(i) = leaf.next() {
                let t = &self.triangles[i];
                if overlaps(t.bounds) {
                    return Some(t.vertices.map(|v| v.map(f64::from)));
                }
                continue;
            }
            let node = &self.nodes[nodes.pop()?];
            if !overlaps(node.bounds) {
                continue;
            }
            match &node.kind {
                NodeKind::Leaf(indices) => leaf = indices.clone(),
                NodeKind::Branch(a, b) => nodes.extend([*b, *a]),
            }
        })
    }

    pub fn height_range(&self) -> Option<[f64; 2]> {
        self.nodes
            .last()
            .map(|node| [node.bounds.min.z, node.bounds.max.z])
    }

    /// Highest represented ground or water at [east, north], or None outside coverage.
    pub fn height(&self, [x, y]: [f64; 2]) -> Option<f64> {
        let [bottom, top] = self.height_range()?;
        if !x.is_finite() || !y.is_finite() {
            return None;
        }
        self.intersect(
            DVec3::new(x, y, top + 1.),
            DVec3::NEG_Z,
            0.,
            top - bottom + 2.,
        )
        .map(|p| p.z)
    }

    pub(crate) fn intersect(
        &self,
        origin: DVec3,
        direction: DVec3,
        near: f64,
        far: f64,
    ) -> Option<DVec3> {
        fn traverse(
            terrain: &Terrain,
            index: usize,
            origin: DVec3,
            direction: DVec3,
            near: f64,
            closest: &mut f64,
            found: &mut bool,
        ) {
            let node = &terrain.nodes[index];
            if node
                .bounds
                .range(origin, direction, near, *closest)
                .is_none()
            {
                return;
            }
            match &node.kind {
                NodeKind::Leaf(indices) => {
                    for t in &terrain.triangles[indices.clone()] {
                        if let Some(d) = t.range(origin, direction, near, *closest) {
                            *found = true;
                            *closest = d;
                        }
                    }
                }
                NodeKind::Branch(a, b) => {
                    let mut pair = [*a, *b];
                    let entry = |i: usize| {
                        terrain.nodes[i]
                            .bounds
                            .range(origin, direction, near, *closest)
                            .unwrap_or(f64::INFINITY)
                    };
                    if entry(pair[1]) < entry(pair[0]) {
                        pair.swap(0, 1);
                    }
                    for id in pair {
                        traverse(terrain, id, origin, direction, near, closest, found);
                    }
                }
            }
        }
        let mut closest = far;
        let mut found = false;
        traverse(
            self,
            self.nodes.len().checked_sub(1)?,
            origin,
            direction,
            near,
            &mut closest,
            &mut found,
        );
        found.then(|| origin + direction * closest)
    }
}
