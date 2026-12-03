package edu.njupt.twin.filament;

import android.app.Activity;
import android.os.Bundle;
import android.content.res.AssetFileDescriptor;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.io.*;
import java.util.*;
import java.util.regex.*;
import org.json.JSONArray;
import org.json.JSONObject;

/** The campus pack, Filament runtime and shader are APK assets. No network permission. */
public final class CampusViewer extends Activity {
    static final String HOST="campus.invalid";
    static final Pattern RANGE=Pattern.compile("bytes=(\\d+)-(\\d+)");
    private WebView view;
    @Override public void onCreate(Bundle b){
        super.onCreate(b);view=new WebView(this);setContentView(view);
        view.getSettings().setJavaScriptEnabled(true);view.getSettings().setAllowContentAccess(false);view.getSettings().setAllowFileAccess(false);
        view.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest r){return !HOST.equals(r.getUrl().getHost());}
            @Override public WebResourceResponse shouldInterceptRequest(WebView w,WebResourceRequest r){
                if(!"https".equals(r.getUrl().getScheme())||!HOST.equals(r.getUrl().getHost()))return reply(403,"Forbidden","text/plain",new byte[0]);
                String p=r.getUrl().getPath(); if(p==null||p.contains("..")||p.indexOf('\\')>=0)return reply(400,"Bad Request","text/plain",new byte[0]);
                if(p.equals("/"))p="/index.html";String name="site"+p;
                try{
                    if(p.equals("/data/twin.pack")){
                        String h=null;for(Map.Entry<String,String> e:r.getRequestHeaders().entrySet())if(e.getKey().equalsIgnoreCase("Range"))h=e.getValue();
                        if(h==null)return reply(416,"Range Required","text/plain",new byte[0]);Matcher m=RANGE.matcher(h);
                        if(!m.matches())return reply(416,"Invalid Range","text/plain",new byte[0]);
                        long a=Long.parseLong(m.group(1)),z=Long.parseLong(m.group(2));
                        try(AssetFileDescriptor fd=getAssets().openFd(name); InputStream f=fd.createInputStream()){
                            long size=fd.getLength();if(a<0||z<a||z>=size||z-a>=Integer.MAX_VALUE)return reply(416,"Invalid Range","text/plain",new byte[0]);
                            long pos=0;while(pos<a){long n=f.skip(a-pos);if(n==0){if(f.read()==-1)throw new EOFException();n=1;}pos+=n;}
                            byte[] bytes=new byte[(int)(z-a+1)];new DataInputStream(f).readFully(bytes);
                            WebResourceResponse out=reply(206,"Partial Content","application/octet-stream",bytes);Map<String,String> headers=new HashMap<>(out.getResponseHeaders());
                            headers.put("Content-Range","bytes "+a+"-"+z+"/"+size);headers.put("Accept-Ranges","bytes");out.setResponseHeaders(headers);return out;
                        }
                    }
                    String mime=p.endsWith(".html")?"text/html":p.endsWith(".mjs")||p.endsWith(".js")?"text/javascript":p.endsWith(".wasm")?"application/wasm":p.endsWith(".json")?"application/json":"application/octet-stream";
                    return new WebResourceResponse(mime,null,getAssets().open(name));
                }catch(Exception e){return reply(404,"Not Found","text/plain",new byte[0]);}
            }
        });
        boolean bench=getIntent().getBooleanExtra("benchmark",false);view.loadUrl("https://"+HOST+"/index.html"+(bench?"?bench=1&width=960&height=540":""));if(bench)poll();
    }
    void poll(){view.postDelayed(()->view.evaluateJavascript("JSON.stringify(window.twin && window.twin.benchmark || null)",s->{try{Object raw=new JSONArray("["+s+"]").get(0);if(raw instanceof String&&!raw.equals("null")){JSONObject measured=new JSONObject((String)raw);try(Writer w=new OutputStreamWriter(openFileOutput("benchmark.json",MODE_PRIVATE),"UTF-8")){w.write(measured.toString(2));}return;}}catch(Exception ignored){}if(!isFinishing()&&!isDestroyed())poll();}),1200);}
    static WebResourceResponse reply(int code,String reason,String mime,byte[] data){Map<String,String> h=new HashMap<>();h.put("Content-Length",""+data.length);return new WebResourceResponse(mime,null,code,reason,h,new ByteArrayInputStream(data));}
    @Override public void onPause(){view.onPause();super.onPause();}
    @Override public void onResume(){super.onResume();view.onResume();}
    @Override public void onDestroy(){view.destroy();super.onDestroy();}
}
