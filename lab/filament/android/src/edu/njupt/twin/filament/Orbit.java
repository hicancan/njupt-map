package edu.njupt.twin.filament;

import org.json.JSONArray;
import org.json.JSONObject;

/** Camera and frustum in campus metres, +Z up. */
final class Orbit {
    double[] eye=new double[3],target=new double[3],up={0,0,1},forward=new double[3],right=new double[3],top=new double[3];
    double fov=46,radius=160,yaw,pitch; int width=1,height=1;
    static double[] unit(double[] v){double a=Math.sqrt(dot(v,v));for(int i=0;i<3;i++)v[i]/=a;return v;}
    static double dot(double[] a,double[] b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
    static double[] cross(double[] a,double[] b){return new double[]{a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
    static double[] rotation(double[] v,double x,double y,double z,double w){double[] q={x,y,z},t=cross(q,v),u=cross(q,t);return new double[]{v[0]+2*(w*t[0]+u[0]),v[1]+2*(w*t[1]+u[1]),v[2]+2*(w*t[2]+u[2])};}
    void set(JSONObject camera)throws Exception {
        JSONArray p=camera.getJSONArray("position"),q=camera.getJSONArray("quaternion");
        for(int i=0;i<3;i++)eye[i]=p.getDouble(i);
        double x=q.getDouble(0),y=q.getDouble(1),z=q.getDouble(2),w=q.getDouble(3),l=Math.sqrt(x*x+y*y+z*z+w*w);
        double[] d=rotation(new double[]{0,0,-1},x/l,y/l,z/l,w/l);
        up=rotation(new double[]{0,1,0},x/l,y/l,z/l,w/l);
        // Keep the calibrated ray and roll until the first orbit gesture.
        radius=d[2]<-.035?Math.max(10,Math.min(900,(5-eye[2])/d[2])):150;
        for(int i=0;i<3;i++)target[i]=eye[i]+d[i]*radius;
        yaw=Math.atan2(-d[0],d[1]); pitch=Math.asin(-d[2]); fov=camera.getDouble("fov_v_deg");basis();
    }
    void basis(){
        forward=unit(new double[]{target[0]-eye[0],target[1]-eye[1],target[2]-eye[2]});
        right=unit(cross(forward,up));top=cross(right,forward);
    }
    void orbit(float dx,float dy){
        yaw-=dx*.006;pitch=Math.max(.04,Math.min(1.53,pitch+dy*.006));
        up=new double[]{0,0,1};refresh();
    }
    void move(float dx,float dy,float ratio){
        double unit=radius*2*Math.tan(Math.toRadians(fov/2))/Math.max(1,height);
        target[0]+=unit*(-dx*Math.cos(yaw)+dy*Math.sin(yaw));
        target[1]+=unit*(-dx*Math.sin(yaw)-dy*Math.cos(yaw));
        radius=Math.max(6,Math.min(1900,radius/Math.max(.5,Math.min(2,ratio))));refresh();
    }
    void refresh(){eye[0]=target[0]+radius*Math.sin(yaw)*Math.cos(pitch);eye[1]=target[1]-radius*Math.cos(yaw)*Math.cos(pitch);eye[2]=target[2]+radius*Math.sin(pitch);basis();}
    boolean visible(JSONArray bounds)throws Exception {
        boolean[] inside=new boolean[6];double ty=Math.tan(Math.toRadians(fov/2)),tx=ty*width/Math.max(1,height);
        for(int i=0;i<8;i++){
            double[] p={bounds.getDouble((i&1)==0?0:2)-eye[0],bounds.getDouble((i&2)==0?1:3)-eye[1],((i&4)==0?-20:200)-eye[2]};
            double d=dot(forward,p),h=dot(right,p),v=dot(top,p);
            inside[0]|=d>.2;inside[1]|=d<4500;inside[2]|=h>=-d*tx;inside[3]|=h<=d*tx;inside[4]|=v>=-d*ty;inside[5]|=v<=d*ty;
        }
        for(boolean b:inside)if(!b)return false;return true;
    }
}
