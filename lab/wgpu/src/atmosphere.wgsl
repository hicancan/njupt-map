// Analytic atmosphere shared by the visible sky, material reflections, and haze.
// The solar direction is geographic; clouds, weather and air quality are not fitted.
const PI = 3.14159265;

fn daylight(h:f32)->f32 {return smoothstep(-.125,.085,h);}
fn solar_tint(h:f32)->vec3<f32> {
    let air=1./(max(h,0.)+.16);
    let extinction=exp(-vec3<f32>(.045,.14,.29)*air);
    return extinction/max(extinction.r,.001);
}

fn sky_radiance(rd:vec3<f32>,sun:vec3<f32>,disk:f32)->vec3<f32>{
    let z=clamp(rd.z,0.,1.);
    let mu=clamp(dot(rd,sun),-1.,1.);
    let h=sun.z;
    let solar=solar_tint(h);
    let horizon=exp(-z*5.2);
    let forward=pow(max(0.,mu),3.6);
    let is_day=smoothstep(-.025,.27,h);
    let civil=smoothstep(-.20,-.085,h)*(1.-smoothstep(-.025,.235,h));
    let deep=smoothstep(-.34,-.10,h)*(1.-smoothstep(-.10,.14,h));
    let night=vec3<f32>(.0065,.0115,.029)*(1.+.42*horizon);
    let air=1.-exp(-.29/(z+.125));
    // Restrained daylight colour fit in display space; not a weather estimate.
    let sky_blue=vec3<f32>(.228,.473,.926)*air*(.65+.20*mu*mu);
    let forward_haze=pow(max(mu,0.),16.);
    let day_white=vec3<f32>(.655,.772,.914)*horizon*(.32+.17*forward_haze);
    let twilight_blue=vec3<f32>(.050,.089,.221)*deep*(.69+.31*(1.-z));
    let warm_belt=vec3<f32>(.72,.184,.038)*civil*horizon*(.14+1.28*forward);
    let anti_solar=vec3<f32>(.145,.047,.082)*civil*exp(-abs(z-.16)*5.3)*pow(max(0.,-mu),1.75);
    let visible=smoothstep(-.017,.006,h);
    let sun_disk=solar*smoothstep(.999979,.999989,mu)*disk*visible*5.5;
    let aureole=solar*visible*(.041*forward_haze+.11*pow(max(mu,0.),89.));
    return night+(sky_blue+day_white)*is_day+twilight_blue+warm_belt+anti_solar+aureole+sun_disk;
}

fn haze_radiance(direction:vec3<f32>,sun:vec3<f32>)->vec3<f32>{
    let horizon=normalize(vec3<f32>(direction.xy,max(direction.z,0.)));
    return sky_radiance(horizon,sun,0.);
}

fn surface_fresnel(facing:f32,water:bool)->f32{
    let f0=select(.038,.020,water);
    return f0+(1.-f0)*pow(1.-max(0.,facing),5.);
}

fn reflected_sky(rd:vec3<f32>,sun:vec3<f32>)->vec3<f32>{
    let ground=vec3<f32>(.11,.145,.105)*(.11+.89*daylight(sun.z));
    return mix(ground,sky_radiance(rd,sun,0.),smoothstep(-.15,.12,rd.z));
}

// Sparse, deterministic night sky points. This is a style cue, not an ephemeris.
fn sky_stars(rd:vec3<f32>,sun:vec3<f32>,pixel:f32)->f32{
    if sun.z>-.18 || rd.z<.025 {return 0.;}
    let hor=atan2(rd.y,rd.x)/PI*.5+.5;
    let uv=vec2<f32>(hor,clamp(rd.z,0.,1.))*vec2<f32>(320.,205.);
    let cell=floor(uv);
    let ix=fract(sin(dot(cell,vec2<f32>(27.673,71.816)))*37461.73);
    let iy=fract(sin(dot(cell,vec2<f32>(18.433,32.636)))*52319.31);
    let center=.22+vec2<f32>(ix,iy)*.56;
    let r=length(fract(uv)-center);
    let radius=clamp(150.*pixel,.075,.22);
    return select(0.,(.11+iy*.25)*(1.-smoothstep(radius*.44,radius,r)),ix>.982)
        *smoothstep(.022,.31,rd.z)*(1.-smoothstep(-.30,-.18,sun.z));
}
