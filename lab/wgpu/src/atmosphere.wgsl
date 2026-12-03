// Analytic single-scattering approximation. RGB coefficients are relative,
// not a calibrated atmosphere; this gives the sky and reflected sky the same light.
const PI = 3.14159265;

fn daylight(h: f32) -> f32 {
    return smoothstep(-0.115, 0.07, h);
}

fn solar_tint(h: f32) -> vec3<f32> {
    let air_mass = 1.0 / (max(h, 0.0) + 0.16);
    let extinction = exp(-vec3<f32>(0.045, 0.14, 0.29) * air_mass);
    return extinction / max(extinction.r, 0.001);
}

fn sky_radiance(direction: vec3<f32>, sun: vec3<f32>, disk: f32) -> vec3<f32> {
    let z = clamp(direction.z, 0.0, 1.0);
    let mu = clamp(dot(direction, sun), -1.0, 1.0);
    let path = 1.0 / (z + 0.16);
    let rayleigh = 0.75 * (1.0 + mu * mu);
    let g = 0.78;
    let mie = (1.0 - g * g) / pow(max(0.06, 1.0 + g * g - 2.0 * g * mu), 1.5);
    let sun_tinted = solar_tint(sun.z);
    let blue = vec3<f32>(0.30, 0.61, 1.19) * (1.0 - exp(-path * 0.36)) * (0.57 + 0.23 * rayleigh);
    let haze = vec3<f32>(0.85, 0.91, 0.97) * exp(-z * 4.8) * (0.29 + min(mie * 0.010, 0.48));
    let sunset = (1.0 - smoothstep(0.02, 0.36, sun.z)) * exp(-z * 5.5);
    let twilight = vec3<f32>(0.013, 0.021, 0.051) + vec3<f32>(0.16, 0.075, 0.037) * sunset
        * smoothstep(-0.22, -0.03, sun.z) * (0.24 + 0.76 * pow(max(0.0, mu), 4.0));
    let glow = sun_tinted * pow(max(mu, 0.0), 38.0) * 0.085;
    let solar_disk = sun_tinted * smoothstep(0.99996, 0.999989, mu) * disk * 5.0;
    let evening=mix(vec3<f32>(1.), vec3<f32>(0.32,0.34,0.47), sunset);
    let belt=vec3<f32>(1.30,0.34,0.075)*sunset*pow(max(0.0,mu)*0.80+0.20,2.)*exp(-z*4.);
    return twilight + (blue*evening + haze * mix(vec3<f32>(1.0), sun_tinted*vec3<f32>(0.95,0.72,0.55), sunset) + belt + glow + solar_disk)
        * daylight(sun.z);
}

fn haze_radiance(direction: vec3<f32>, sun: vec3<f32>) -> vec3<f32> {
    // The air along a downward ray still scatters near-horizon sky radiance.
    let horizon = normalize(vec3<f32>(direction.xy, max(direction.z, 0.0)));
    return sky_radiance(horizon, sun, 0.0);
}
