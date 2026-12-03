package edu.njupt.map.twin;

import android.app.Activity;
import android.content.res.AssetFileDescriptor;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.*;
import java.io.*;
import java.util.*;
import java.util.regex.*;

/** Fully offline host for the same Rust/WASM distribution. Requests never leave this app. */
public final class CampusActivity extends Activity {
    private static final String HOST="campus.invalid";
    private WebView browser;
    @Override public void onCreate(Bundle state){
        super.onCreate(state); browser=new WebView(this); setContentView(browser);
        browser.getSettings().setJavaScriptEnabled(true);
        browser.getSettings().setAllowFileAccess(false); browser.getSettings().setAllowContentAccess(false);
        browser.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView w, WebResourceRequest r){return true;}
            @Override public WebResourceResponse shouldInterceptRequest(WebView w,WebResourceRequest req){return serve(req);}
        });
        browser.loadUrl("https://"+HOST+"/index.html");
    }
    @Override public void onDestroy(){if(browser!=null)browser.destroy();super.onDestroy();}
    private static WebResourceResponse error(int code,String why){
        return new WebResourceResponse("text/plain","utf-8",code,why,Collections.emptyMap(),new ByteArrayInputStream(new byte[0]));
    }
    private WebResourceResponse serve(WebResourceRequest req){
        Uri u=req.getUrl();String p=u.getPath();
        if(!"https".equals(u.getScheme()) || !HOST.equals(u.getHost()) || !"GET".equals(req.getMethod()) || p==null)return error(403,"Forbidden");
        if(!Arrays.asList("/index.html","/app.js","/pkg/campus_render.js","/pkg/campus_render_bg.wasm","/data/manifest.json","/data/twin.pack").contains(p))return error(404,"Not Found");
        p=p.substring(1);
        try{
            if(p.endsWith(".pack")){
                String header=null;for(Map.Entry<String,String> h:req.getRequestHeaders().entrySet())if(h.getKey().equalsIgnoreCase("Range"))header=h.getValue();
                if(header==null)return error(416,"Range Required");Matcher m=Pattern.compile("^bytes=(\\d+)-(\\d+)$").matcher(header);if(!m.matches())return error(416,"Invalid Range");
                long start=Long.parseLong(m.group(1)),end=Long.parseLong(m.group(2));
                // The build stores .pack uncompressed for bounded seeks without inflating the full pack.
                AssetFileDescriptor fd=getAssets().openFd(p);long size=fd.getLength();
                if(start<0||end<start||end>=size){fd.close();return error(416,"Invalid Range");}
                InputStream in=fd.createInputStream();long pos=0;while(pos<start){long step=in.skip(start-pos);if(step<=0){if(in.read()<0)throw new EOFException();step=1;}pos+=step;}
                final long n=end-start+1;Map<String,String> h=new HashMap<>();h.put("Content-Range","bytes "+start+"-"+end+"/"+size);h.put("Content-Length",Long.toString(n));h.put("Accept-Ranges","bytes");
                InputStream limited=new FilterInputStream(in){long left=n;public int read()throws IOException{if(left<=0)return -1;int v=super.read();if(v>=0)left--;return v;}
                    public int read(byte[] b,int off,int len)throws IOException{if(left<=0)return -1;int v=super.read(b,off,(int)Math.min(len,left));if(v>0)left-=v;return v;}};
                return new WebResourceResponse("application/octet-stream",null,206,"Partial Content",h,limited);
            }
            String mime=p.endsWith(".js")?"text/javascript":p.endsWith(".wasm")?"application/wasm":p.endsWith(".json")?"application/json":"text/html";
            return new WebResourceResponse(mime,p.endsWith(".wasm")?null:"UTF-8",getAssets().open(p));
        }catch(Exception e){return error(500,"Asset Read Error");}
    }
}
