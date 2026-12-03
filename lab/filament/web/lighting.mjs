// Z-up, linear RGB. The static sky, reflected sky and fog use one solar state.
const sat=x=>Math.max(0,Math.min(1,x)),ramp=(a,b,x)=>{x=sat((x-a)/(b-a));return x*x*(3-2*x);};
const mix=(a,b,t)=>a.map((v,i)=>v+(b[i]-v)*t);
export function lighting(sun){
    const h=sun[2],day=ramp(-.14,.08,h),high=ramp(.025,.55,h),a=Math.sqrt(Math.max(0,h));
    const lux=(12000+80000*a)*ramp(-.01,.105,h),ambient=22+day*(4800+7600*a);
    return {sun,day,high,lux,ambient,ev:Math.log2(200+.33*lux+.46*ambient)+.36*(1-high)*day-.85-.95*(1-high)+.65*(1-high)*day,
        sunTint:mix([1,.44,.20],[1,.94,.84],high),zenith:mix([.045,.073,.16],mix([.16,.28,.59],[.19,.41,.87],high),day),
        horizon:mix([.097,.16,.31],mix([.86,.49,.32],[.64,.82,1],high),day),
        low:mix([.032,.057,.115],mix([.23,.22,.28],[.35,.47,.59],high),day),glint:ramp(.005,.11,h)};
}
export function skyAt(s,d,rough=0){
    const z=d[2],mu=d.reduce((v,x,i)=>v+x*s.sun[i],0),atmos=Math.exp(-4.5*Math.max(z,0));
    const c=z<0?mix(s.horizon,s.low,1-Math.exp(3.2*z)):mix(s.zenith,s.horizon,atmos),g=.76;
    const mie=(1-g*g)/Math.max(.08,1+g*g-2*g*mu)**1.5;
    return mix(c.map((v,i)=>v+s.sunTint[i]*s.day*(.012*mie+.17*Math.max(0,mu)**32)*(.3+.7*atmos)),mix(s.horizon,s.zenith,.35),rough*rough*.7);
}
export function cubeRay(face,u,v){const d=[[1,-v,-u],[-1,-v,u],[u,1,v],[u,-1,-v],[u,-v,1],[-u,-v,-1]][face],l=Math.hypot(...d);return d.map(x=>x/l);}
// Uncompressed KTX1 cubemap with directional roughness levels, no network asset.
export function skyKtx(s,n=64){
    const levels=Math.log2(n)+1,bytes=64+Array.from({length:levels},(_,l)=>4+6*4*(n>>l)**2).reduce((a,b)=>a+b,0);
    const buf=new ArrayBuffer(bytes),b=new Uint8Array(buf),v=new DataView(buf);b.set([0xAB,0x4B,0x54,0x58,0x20,0x31,0x31,0xBB,0x0D,0x0A,0x1A,0x0A]);
    [0x04030201,0x1401,1,0x1908,0x8058,0x1908,n,n,0,0,6,levels,0].forEach((x,i)=>v.setUint32(12+i*4,x,true));
    let o=64;for(let l=0;l<levels;l++){const w=n>>l;v.setUint32(o,w*w*4,true);o+=4;
        for(let face=0;face<6;face++)for(let y=0;y<w;y++)for(let x=0;x<w;x++){
            const ray=cubeRay(face,2*(x+.5)/w-1,2*(y+.5)/w-1);const c=skyAt(s,ray,l/(levels-1));
            for(const k of c)b[o++]=Math.round(255*sat(k));b[o++]=255;
        }}
    return b;
}
