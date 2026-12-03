package edu.njupt.twin.filament;

import com.google.android.filament.*;
import java.nio.ByteBuffer;
import java.time.OffsetDateTime;

final class Daylight {
    final float[] sun,tint,zenith,horizon,low;
    final float day,lux,ambient,ev,glint; final boolean night;
    static float ramp(double a,double b,double x){double t=Math.max(0,Math.min(1,(x-a)/(b-a)));return (float)(t*t*(3-2*t));}
    static float[] rgb(double r,double g,double b){return new float[]{(float)r,(float)g,(float)b};}
    static float[] mix(float[] a,float[] b,double t){return rgb(a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t,a[2]+(b[2]-a[2])*t);}
    Daylight(String instant,double longitude,double latitude){
        double n=OffsetDateTime.parse(instant).toEpochSecond()/86400.0+2440587.5-2451545;
        double r=Math.PI/180,L=(280.46+.9856474*n)*r,g=(357.528+.9856003*n)*r,l=L+r*(1.915*Math.sin(g)+.020*Math.sin(2*g)),e=(23.439-.0000004*n)*r;
        double dec=Math.asin(Math.sin(e)*Math.sin(l)),h=(280.46061837+360.98564736629*n+longitude)*r-Math.atan2(Math.cos(e)*Math.sin(l),Math.cos(l)),p=latitude*r;
        sun=rgb(-Math.cos(dec)*Math.sin(h),Math.sin(dec)*Math.cos(p)-Math.cos(dec)*Math.cos(h)*Math.sin(p),Math.sin(dec)*Math.sin(p)+Math.cos(dec)*Math.cos(h)*Math.cos(p));
        double z=sun[2],a=Math.sqrt(Math.max(0,z)),high=ramp(.025,.55,z); day=ramp(-.14,.08,z);night=z<-.035;
        lux=(float)((12000+80000*a)*ramp(-.01,.105,z));ambient=(float)(22+day*(4800+7600*a));
        ev=(float)(Math.log(200+.33*lux+.46*ambient)/Math.log(2)+.36*(1-high)*day-.85-.95*(1-high)+.65*(1-high)*day);
        tint=mix(rgb(1,.44,.20),rgb(1,.94,.84),high);
        zenith=mix(rgb(.045,.073,.16),mix(rgb(.16,.28,.59),rgb(.19,.41,.87),high),day);
        horizon=mix(rgb(.097,.16,.31),mix(rgb(.86,.49,.32),rgb(.64,.82,1),high),day);
        low=mix(rgb(.032,.057,.115),mix(rgb(.23,.22,.28),rgb(.35,.47,.59),high),day);glint=ramp(.005,.11,z);
    }
    Texture cube(Engine e){
        final int size=32, levels=6;
        Texture tex=new Texture.Builder().width(size).height(size).levels(levels)
            .sampler(Texture.Sampler.SAMPLER_CUBEMAP).format(Texture.InternalFormat.RGBA8).build(e);
        for(int l=0;l<levels;l++){
            int w=size>>l;ByteBuffer bytes=Packed.nativeBytes(w*w*6*4);
            for(int face=0;face<6;face++)for(int y=0;y<w;y++)for(int x=0;x<w;x++){
                float u=(2*x+1f)/w-1,v=(2*y+1f)/w-1;
                float[] d=face==0?rgb(1,-v,-u):face==1?rgb(-1,-v,u):face==2?rgb(u,1,v):face==3?rgb(u,-1,-v):face==4?rgb(u,-v,1):rgb(-u,-v,-1);
                double len=Math.sqrt(d[0]*d[0]+d[1]*d[1]+d[2]*d[2]),z=d[2]/len,mu=(d[0]*sun[0]+d[1]*sun[1]+d[2]*sun[2])/len;
                double atmos=Math.exp(-4.5*Math.max(0,z)),g=.76;
                float[] color=z<0?mix(horizon,low,1-Math.exp(3.2*z)):mix(zenith,horizon,atmos);
                double scatter=day*(.012*(1-g*g)/Math.pow(Math.max(.08,1+g*g-2*g*mu),1.5)+.17*Math.pow(Math.max(0,mu),32))*(.3+.7*atmos);
                for(int c=0;c<3;c++)color[c]+=tint[c]*scatter;
                double rough=(double)l/(levels-1);color=mix(color,mix(horizon,zenith,.35),rough*rough*.7);
                for(float c:color)bytes.put((byte)Math.round(255*Math.min(1,Math.max(0,c))));bytes.put((byte)255);
            }
            bytes.flip();tex.setImage(e,l,0,0,0,w,w,6,new Texture.PixelBufferDescriptor(bytes,Texture.Format.RGBA,Texture.Type.UBYTE));
        }
        return tex;
    }
    void uniforms(MaterialInstance m,boolean lit){
        m.setParameter("sunVector",sun[0],sun[1],sun[2]);m.setParameter("skyZenith",zenith[0],zenith[1],zenith[2]);
        m.setParameter("skyHorizon",horizon[0],horizon[1],horizon[2]);m.setParameter("skyLow",low[0],low[1],low[2]);
        m.setParameter("skyFlux",ambient);m.setParameter("sunFlux",lux);m.setParameter("glint",glint);m.setParameter("glow",lit&&night?160f:0f);
    }
}
