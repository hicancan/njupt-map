package edu.njupt.twin.filament;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.Map;

/** The NJTS reader is pure Java: the same parser and vertex expansion run in host tests. */
final class Packed {
    static final int NONE=0xffff, STRIDE=52;
    static void require(boolean ok, String why) { if (!ok) throw new IllegalArgumentException(why); }
    static ByteBuffer nativeBytes(int size) {
        return ByteBuffer.allocateDirect(size).order(ByteOrder.nativeOrder());
    }
    static final class Mesh {
        final ByteBuffer b; final int v,i,n,t,mat,flags; final float scale;
        float[] fallback;
        Mesh(ByteBuffer b,int v,int i,int n,int t,int mat,int flags,float scale) {
            this.b=b;this.v=v;this.i=i;this.n=n;this.t=t;this.mat=mat;this.flags=flags;this.scale=scale;
        }
        void recoverNormals(){
            for(int j=0;j<n;j++){int h=v+16*j;if(b.get(h+6)==0&&b.get(h+7)==0&&b.get(h+8)==0){fallback=new float[3*n];break;}}
            if(fallback==null)return;
            for(int j=0;j<t;j+=3){
                int a=b.getInt(i+4*j),c=b.getInt(i+4*(j+1)),d=b.getInt(i+4*(j+2));
                int a0=v+16*a,c0=v+16*c,d0=v+16*d;
                float ux=b.getShort(c0)-b.getShort(a0),uy=b.getShort(c0+2)-b.getShort(a0+2),uz=b.getShort(c0+4)-b.getShort(a0+4);
                float vx=b.getShort(d0)-b.getShort(a0),vy=b.getShort(d0+2)-b.getShort(a0+2),vz=b.getShort(d0+4)-b.getShort(a0+4);
                float nx=uy*vz-uz*vy,ny=uz*vx-ux*vz,nz=ux*vy-uy*vx;
                for(int at:new int[]{a,c,d}){fallback[3*at]+=nx;fallback[3*at+1]+=ny;fallback[3*at+2]+=nz;}
            }
        }
    }
    final Mesh[] meshes;
    final int instCount,instStart;
    final ByteBuffer raw;
    Packed(ByteBuffer data) {
        raw=data.slice().order(ByteOrder.LITTLE_ENDIAN);
        require(raw.remaining()>=32 && raw.getInt(0)==0x53544a4e,"Invalid NJTS signature");
        int m=raw.getInt(4),ni=raw.getInt(8),nv=raw.getInt(12),nt=raw.getInt(16);
        require(m>=0&&ni>=0&&nv>=0&&nt>=0,"Negative NJTS count");
        long verts=32+24L*m,ix=verts+16L*nv,ins=ix+4L*nt;
        require(ins+32L*ni==raw.capacity(),"Truncated NJTS section");
        instCount=ni; instStart=(int)ins; meshes=new Mesh[m];
        for(int k=0;k<m;k++){
            int o=32+k*24, v=raw.getInt(o),n=raw.getInt(o+4),i=raw.getInt(o+8),t=raw.getInt(o+12);
            float scale=raw.getFloat(o+16);
            require(v>=0 && n>=0 && (long)v+n<=nv && i>=0 && t>=0 && (long)i+t<=nt
                && t%3==0 && Float.isFinite(scale) && scale>0,"Invalid mesh bounds");
            Mesh a=meshes[k]=new Mesh(raw,(int)(verts+16L*v),(int)(ix+4L*i),n,t,u16(raw,o+20),u16(raw,o+22),scale);
            for(int j=0;j<t;j++){int x=raw.getInt(a.i+4*j);require(x>=0 && x<n,"Mesh index out of bounds");}
            a.recoverNormals();
        }
    }
    static int u16(ByteBuffer b,int off){return b.getShort(off)&65535;}
    Mesh[] palette(){
        int n=0;while(n<meshes.length && (meshes[n].flags&1)!=0)n++;
        for(int j=n;j<meshes.length;j++)require((meshes[j].flags&1)==0,"Non-contiguous palette");
        return Arrays.copyOf(meshes,n);
    }
    static final class Batch {
        final int building,mat; final boolean coarse,lit;
        int vCount,iCount,cursor; ByteBuffer vertices,indices;
        final float[] lo={Float.MAX_VALUE,Float.MAX_VALUE,Float.MAX_VALUE};
        final float[] hi={-Float.MAX_VALUE,-Float.MAX_VALUE,-Float.MAX_VALUE};
        Batch(int b,int m,boolean c,boolean l){building=b;mat=m;coarse=c;lit=l;}
    }
    ArrayList<Batch> expand(Mesh[] palette,boolean eager,boolean[] lights,int buildings,int materials){
        Map<Long,Batch> map=new LinkedHashMap<>();
        Mesh[] uses=new Mesh[instCount]; Batch[] groups=new Batch[instCount];
        for(int i=0;i<instCount;i++){
            int p=instStart+i*32, id=u16(raw,p+20), b=u16(raw,p+22),room=u16(raw,p+24);
            boolean c=(u16(raw,p+26)&1)!=0;
            require(b==NONE||b<buildings,"Bad building id");require(room==NONE||room<lights.length,"Bad room id");
            boolean l=room!=NONE&&lights[room];
            Mesh mesh;
            if(!eager&&id<palette.length)mesh=palette[id];
            else{int j=eager?id:id-palette.length;require(j>=0&&j<meshes.length,"Bad palette reference");mesh=meshes[j];}
            require(mesh.mat<materials,"Bad material id");
            long key=(((long)b<<18)|((long)mesh.mat<<2)|(c?2:0)|(l?1:0));
            Batch batch=map.get(key);if(batch==null){batch=new Batch(b,mesh.mat,c,l);map.put(key,batch);}
            batch.vCount=Math.addExact(batch.vCount,mesh.n);batch.iCount=Math.addExact(batch.iCount,mesh.t);
            uses[i]=mesh;groups[i]=batch;
        }
        ArrayList<Batch> result=new ArrayList<>();
        for(Batch b:map.values())if(b.iCount!=0){b.vertices=nativeBytes(Math.multiplyExact(b.vCount,STRIDE));b.indices=nativeBytes(Math.multiplyExact(b.iCount,4));result.add(b);}
        for(int i=0;i<instCount;i++){
            Mesh m=uses[i];Batch g=groups[i];if(g.iCount==0)continue;
            int p=instStart+i*32;float tx=raw.getFloat(p),ty=raw.getFloat(p+4),tz=raw.getFloat(p+8);
            require(Float.isFinite(tx)&&Float.isFinite(ty)&&Float.isFinite(tz),"Invalid instance position");
            float x=raw.getShort(p+12),y=raw.getShort(p+14),z=raw.getShort(p+16),w=raw.getShort(p+18);
            float len=(float)Math.sqrt(x*x+y*y+z*z+w*w);require(len>0,"Zero instance rotation");
            x/=len;y/=len;z/=len;w/=len;
            float xx=1-2*(y*y+z*z),xy=2*(x*y-z*w),xz=2*(x*z+y*w);
            float yx=2*(x*y+z*w),yy=1-2*(x*x+z*z),yz=2*(y*z-x*w);
            float zx=2*(x*z-y*w),zy=2*(y*z+x*w),zz=1-2*(x*x+y*y);
            for(int j=0;j<m.n;j++){
                int a=m.v+j*16; float ax=m.b.getShort(a)*m.scale,ay=m.b.getShort(a+2)*m.scale,az=m.b.getShort(a+4)*m.scale;
                float px=xx*ax+xy*ay+xz*az+tx,py=yx*ax+yy*ay+yz*az+ty,pz=zx*ax+zy*ay+zz*az+tz;
                g.lo[0]=Math.min(px,g.lo[0]);g.lo[1]=Math.min(py,g.lo[1]);g.lo[2]=Math.min(pz,g.lo[2]);
                g.hi[0]=Math.max(px,g.hi[0]);g.hi[1]=Math.max(py,g.hi[1]);g.hi[2]=Math.max(pz,g.hi[2]);
                float a0=m.b.get(a+6),a1=m.b.get(a+7),a2=m.b.get(a+8);
                if(a0==0&&a1==0&&a2==0){a0=m.fallback[3*j];a1=m.fallback[3*j+1];a2=m.fallback[3*j+2];if(a0==0&&a1==0&&a2==0)a2=1;}
                float nl=(float)Math.sqrt(a0*a0+a1*a1+a2*a2);
                float nx=(xx*a0+xy*a1+xz*a2)/nl,ny=(yx*a0+yy*a1+yz*a2)/nl,nz=(zx*a0+zy*a1+zz*a2)/nl;
                float qx=1,qy=0,qw=.00001f;if(nz>-.99999f){float nq=(float)Math.sqrt(nx*nx+ny*ny+(1+nz)*(1+nz));qx=-ny/nq;qy=nx/nq;qw=(1+nz)/nq;}
                g.vertices.putFloat(px).putFloat(py).putFloat(pz).putFloat(qx).putFloat(qy).putFloat(0).putFloat(qw)
                  .putFloat(m.b.getShort(a+10)/64f).putFloat(m.b.getShort(a+12)/64f)
                  .putFloat((m.b.get(a+9)&255)/255f).putFloat(1).putFloat(1).putFloat(1);
            }
            for(int j=0;j<m.t;j++)g.indices.putInt(g.cursor+m.b.getInt(m.i+4*j));
            g.cursor+=m.n;
        }
        for(Batch g:result){g.vertices.flip();g.indices.flip();}
        return result;
    }
}
