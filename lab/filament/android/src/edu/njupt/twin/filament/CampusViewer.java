package edu.njupt.twin.filament;

import android.app.Activity;
import android.os.Bundle;
import android.view.*;
import android.widget.*;
import android.util.Log;
import android.graphics.Color;

/** A local SurfaceView owns the Filament swap chain; no browser or network is involved. */
public final class CampusViewer extends Activity implements SurfaceHolder.Callback,Choreographer.FrameCallback {
    CampusScene campus; SurfaceView surface; TextView caption; boolean running,scheduled,multitouch,dragged;
    float lx,ly,startX,startY,span; int preset,time;
    final String[] names={"teaching","gate"}, times={"12:00","17:30","20:00"};
    int dp(float x){return Math.round(getResources().getDisplayMetrics().density*x);}
    void label(String s){caption.setText(s);}
    @Override public void onCreate(Bundle b){
        super.onCreate(b);getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        FrameLayout frame=new FrameLayout(this);surface=new SurfaceView(this);surface.getHolder().setFormat(android.graphics.PixelFormat.RGBA_8888);frame.addView(surface,new FrameLayout.LayoutParams(-1,-1));
        LinearLayout row=new LinearLayout(this);row.setGravity(Gravity.CENTER_VERTICAL);row.setPadding(dp(8),0,dp(8),0);row.setBackgroundColor(0xcc17242c);
        caption=new TextView(this);caption.setTextColor(Color.WHITE);caption.setTextSize(13);caption.setPadding(dp(8),0,dp(8),0);label("加载校园…");
        Button place=new Button(this);Button clock=new Button(this);row.addView(place);row.addView(clock);row.addView(caption);
        FrameLayout.LayoutParams at=new FrameLayout.LayoutParams(-2,-2,Gravity.BOTTOM|Gravity.START);frame.addView(row,at);setContentView(frame);
        String v=getIntent().getStringExtra("preset");preset="gate".equals(v)?1:0;time=Math.min(2,Math.max(0,getIntent().getIntExtra("time",0)));
        String[] places={"教学组团","南门广场"};place.setText(places[preset]);clock.setText(times[time]);
        String backend=getIntent().getStringExtra("backend");
        boolean vulkan="vulkan".equals(backend)||(backend==null&&getPackageManager().hasSystemFeature("android.hardware.vulkan.version",0x00401000));
        try{campus=new CampusScene(getAssets(),this::label,names[preset],"2026-09-21T"+times[time]+":00+08:00",vulkan);}
        catch(Throwable e){Log.e(CampusScene.TAG,"Startup failed",e);label("初始化失败："+e.getMessage());return;}
        place.setOnClickListener(x->{try{preset=1-preset;campus.preset(names[preset]);place.setText(places[preset]);}catch(Exception e){campus.fail(e);}});
        clock.setOnClickListener(x->{try{time=(time+1)%3;campus.time(time);clock.setText(times[time]);}catch(Exception e){campus.fail(e);}});
        surface.getHolder().addCallback(this);surface.setOnTouchListener((view,event)->gesture(event));
        surface.setContentDescription("仙林校园三维视图：单指旋转，双指平移缩放，轻触识别建筑");
    }
    boolean gesture(MotionEvent e){
        switch(e.getActionMasked()){
        case MotionEvent.ACTION_DOWN:lx=startX=e.getX();ly=startY=e.getY();dragged=false;multitouch=false;return true;
        case MotionEvent.ACTION_POINTER_DOWN:if(e.getPointerCount()==2){multitouch=true;dragged=true;lx=(e.getX(0)+e.getX(1))/2;ly=(e.getY(0)+e.getY(1))/2;span=Math.max(1,(float)Math.hypot(e.getX(0)-e.getX(1),e.getY(0)-e.getY(1)));}return true;
        case MotionEvent.ACTION_MOVE:
            if(e.getPointerCount()==2){float cx=(e.getX(0)+e.getX(1))/2,cy=(e.getY(0)+e.getY(1))/2,d=Math.max(1,(float)Math.hypot(e.getX(0)-e.getX(1),e.getY(0)-e.getY(1)));
                campus.orbit.move(cx-lx,cy-ly,d/span);lx=cx;ly=cy;span=d;
            }else if(!multitouch){float x=e.getX(),y=e.getY();if(Math.hypot(x-startX,y-startY)>dp(4))dragged=true;if(dragged)campus.orbit.orbit(x-lx,y-ly);lx=x;ly=y;}return true;
        case MotionEvent.ACTION_UP:if(!dragged)campus.pick((int)e.getX(),(int)e.getY());return true;default:return true;
        }
    }
    void schedule(){if(running&&campus!=null&&campus.swap!=null&&!scheduled){scheduled=true;Choreographer.getInstance().postFrameCallback(this);}}
    void unschedule(){Choreographer.getInstance().removeFrameCallback(this);scheduled=false;}
    @Override public void doFrame(long time){scheduled=false;if(running&&campus!=null){campus.frame(time);schedule();}}
    @Override public void surfaceCreated(SurfaceHolder h){if(campus!=null){campus.attach(h.getSurface());schedule();}}
    @Override public void surfaceChanged(SurfaceHolder h,int format,int w,int hgt){if(campus!=null)campus.resize(w,hgt);}
    @Override public void surfaceDestroyed(SurfaceHolder h){unschedule();if(campus!=null)campus.detach();}
    @Override public void onResume(){super.onResume();running=true;schedule();}
    @Override public void onPause(){running=false;unschedule();super.onPause();}
    @Override public void onDestroy(){unschedule();if(campus!=null){campus.close();campus=null;}super.onDestroy();}
}
