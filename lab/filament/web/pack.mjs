const NONE=65535;
export function decode(buf) {
    const d=new DataView(buf), u32=o=>d.getUint32(o,true), u16=o=>d.getUint16(o,true), i16=o=>d.getInt16(o,true), f=o=>d.getFloat32(o,true);
    if (buf.byteLength<32 || u32(0)!==0x53544a4e) throw Error("Invalid NJTS header");
    const [nm,ni,nv,nt]=[4,8,12,16].map(u32), vo=32+24*nm, io=vo+16*nv, xo=io+4*nt;
    if (xo+32*ni!==buf.byteLength) throw Error("NJTS length mismatch");
    const meshes=Array.from({length:nm},(_,i)=>{
        const o=32+24*i,s=f(o+16),f0=u32(o),n=u32(o+4),i0=u32(o+8),nn=u32(o+12);
        if(f0+n>nv||i0+nn>nt||!(s>0))throw Error("Mesh bounds");
        const vert=new Float32Array(n*9);
        for(let j=0;j<n;j++){
            const k=vo+16*(f0+j);vert.set([i16(k)*s,i16(k+2)*s,i16(k+4)*s,d.getInt8(k+6)/127,d.getInt8(k+7)/127,d.getInt8(k+8)/127,d.getUint8(k+9)/255,i16(k+10)/64,i16(k+12)/64],9*j);
        }
        const ix=new Uint32Array(nn);for(let j=0;j<nn;j++){ix[j]=u32(io+4*(i0+j));if(ix[j]>=n)throw Error("Vertex index");}
        repairNormals(vert,ix);return {vert,ix,mat:u16(o+20),flags:u16(o+22)};
    });
    const instances=Array.from({length:ni},(_,i)=>{const o=xo+i*32;return {p:[f(o),f(o+4),f(o+8)],q:unit([12,14,16,18].map(k=>i16(o+k)/32767)),mesh:u16(o+20),building:u16(o+22),room:u16(o+24),flags:u16(o+26)};});
    return {meshes,instances};
}
export function repairNormals(v,ix){
    const n=v.length/9,zero=[];for(let i=0;i<n;i++)if(!(v[i*9+3]||v[i*9+4]||v[i*9+5]))zero.push(i);
    if(!zero.length)return;
    const sums=new Map(zero.map(i=>[i,[0,0,0]])),center=[0,0,0];
    for(let i=0;i<n;i++)for(let k=0;k<3;k++)center[k]+=v[9*i+k]/n;
    for(let t=0;t+2<ix.length;t+=3){
        const [a,b,c]=[ix[t],ix[t+1],ix[t+2]];if(!sums.has(a)&&!sums.has(b)&&!sums.has(c))continue;
        const e=[0,1,2].map(k=>v[9*b+k]-v[9*a+k]),f=[0,1,2].map(k=>v[9*c+k]-v[9*a+k]);
        const face=[e[1]*f[2]-e[2]*f[1],e[2]*f[0]-e[0]*f[2],e[0]*f[1]-e[1]*f[0]];
        for(const id of [a,b,c])if(sums.has(id))for(let k=0;k<3;k++)sums.get(id)[k]+=face[k];
    }
    for(const [id,s] of sums){
        let norm=s;if(Math.hypot(...norm)<1e-6)norm=center.map((x,k)=>v[9*id+k]-x);
        v.set(Math.hypot(...norm)<1e-6?[0,0,1]:unit(norm),9*id+3);
    }
}
export const unit=a=>{const l=Math.hypot(...a);if(!l)throw Error("Zero vector");return a.map(x=>x/l)};
export function rot(q,x,y,z) {
    const [a,b,c,d]=q, tx=2*(b*z-c*y),ty=2*(c*x-a*z),tz=2*(a*y-b*x);
    return [x+d*tx+b*tz-c*ty,y+d*ty+c*tx-a*tz,z+d*tz+a*ty-b*tx];
}
export function batch(section,palette,eager,lit=new Set()) {
    const bins=new Map();
    for(const inst of section.instances) {
        const m=eager?section.meshes[inst.mesh]:inst.mesh<palette.length?palette[inst.mesh]:section.meshes[inst.mesh-palette.length];
        if(!m)throw Error("Missing palette mesh "+inst.mesh);
        const glow=inst.room!==NONE&&lit.has(inst.room), key=[inst.building,(inst.flags&1),m.mat,+glow].join('/');
        let b=bins.get(key);
        if(!b)bins.set(key,b={building:inst.building,coarse:!!(inst.flags&1),mat:m.mat,glow,parts:[],nv:0,ni:0});
        b.parts.push([inst,m]);b.nv+=m.vert.length/9;b.ni+=m.ix.length;
    }
    const result=[];
    for(const b of bins.values()){
        const vb=new Float32Array(b.nv*13), ix=new Uint32Array(b.ni), lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];let v=0,i=0;
        for(const [inst,m] of b.parts){
            const off=v; for(let j=0;j<m.vert.length;j+=9,v++){
                const a=m.vert, p=rot(inst.q,a[j],a[j+1],a[j+2]), n=unit(rot(inst.q,a[j+3],a[j+4],a[j+5]));
                for(let k=0;k<3;k++){p[k]+=inst.p[k];lo[k]=Math.min(lo[k],p[k]);hi[k]=Math.max(hi[k],p[k]);}
                // Shortest rotation from tangent-frame +Z to the surface normal.
                const tq=n[2]<-.99999?[1,0,0,0.00001]:unit([-n[1],n[0],0,1+n[2]]);
                vb.set([...p,...tq,a[j+7],a[j+8],a[j+6],1,1,1],v*13);
            }
            for(const idx of m.ix)ix[i++]=off+idx;
        }
        if(v&&i)result.push({building:b.building,coarse:b.coarse,mat:b.mat,glow:b.glow,vb,ix,box:{center:hi.map((x,k)=>(x+lo[k])/2),halfExtent:hi.map((x,k)=>Math.max(.01,(x-lo[k])/2))}});
    }
    return result;
}
export function solar(iso,lat=32.11,lon=118.93){
    const date=new Date(iso);if(!Number.isFinite(+date)||!/(Z|[+-]\d\d:\d\d)$/.test(iso))throw Error("Time needs UTC offset");
    const jd=(+date/86400000)+2440587.5,n=jd-2451545,r=Math.PI/180,L=(280.46+.9856474*n)*r,g=(357.528+.9856003*n)*r;
    const lam=L+r*(1.915*Math.sin(g)+.020*Math.sin(2*g)),eps=(23.439-.0000004*n)*r;
    const dec=Math.asin(Math.sin(eps)*Math.sin(lam)),ra=Math.atan2(Math.cos(eps)*Math.sin(lam),Math.cos(lam)),h=(280.46061837+360.98564736629*n+lon)*r-ra,phi=lat*r;
    return [-Math.cos(dec)*Math.sin(h),Math.sin(dec)*Math.cos(phi)-Math.cos(dec)*Math.cos(h)*Math.sin(phi),Math.sin(dec)*Math.sin(phi)+Math.cos(dec)*Math.cos(h)*Math.cos(phi)];
}
export const orbit=(s=0)=>({eye:[-40+160*Math.sin(s*2*Math.PI/30),-545-160*Math.cos(s*2*Math.PI/30),113],at:[-40,-545,8],up:[0,0,1],fovy:50});
export function fromCamera(c){
    if(!Array.isArray(c.position)||c.position.length!==3||!Array.isArray(c.quaternion)||c.quaternion.length!==4||!(c.fov_v_deg>0&&c.fov_v_deg<179)||!(c.width>0&&c.height>0))throw Error("Invalid camera JSON");
    const q=unit(c.quaternion),z=rot(q,0,0,-1);return {eye:c.position,at:z.map((x,k)=>x+c.position[k]),up:rot(q,0,1,0),fovy:c.fov_v_deg};
}
export function visible(bounds,c,aspect) {
    const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
    const f=unit(c.at.map((x,i)=>x-c.eye[i])),s=unit(cross(f,c.up)),u=cross(s,f),t=Math.tan(c.fovy*Math.PI/360);
    const planes=[[],[],[],[],[],[]];
    for(const x of [bounds[0],bounds[2]])for(const y of [bounds[1],bounds[3]])for(const z of [-20,200]){
        const v=[x-c.eye[0],y-c.eye[1],z-c.eye[2]],d=dot(v,f),sx=dot(v,s),uy=dot(v,u);
        [d-.1,4000-d,d*t*aspect+sx,d*t*aspect-sx,d*t+uy,d*t-uy].forEach((n,i)=>planes[i].push(n));
    }
    return !planes.some(p=>p.every(x=>x<0));
}
