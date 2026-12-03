"""A strict single-range local server with resources confined to three roots."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse, re, mimetypes
from urllib.parse import urlsplit,unquote
BASE=Path(__file__).resolve().parents[1]
def serve(data,vendor,port):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path=unquote(urlsplit(self.path).path).strip('/') or 'index.html'
            root,rel=(data,path[5:]) if path.startswith('data/') else (vendor,path[7:]) if path.startswith('vendor/') else (BASE/'web',path)
            root=root.resolve(); src=(root/rel).resolve()
            if not src.is_relative_to(root) or not src.is_file():return self.send_error(404)
            size=src.stat().st_size; a,b=0,size-1; rng=self.headers.get('Range')
            if rng:
                match=re.fullmatch(r'bytes=(\d+)-(\d+)',rng)
                if not match:return self.send_error(416)
                a,b=map(int,match.groups())
                if not 0<=a<=b<size:return self.send_error(416)
            self.send_response(206 if rng else 200)
            self.send_header('Content-Type',mimetypes.guess_type(str(src))[0] or 'application/octet-stream')
            self.send_header('Content-Length',str(b-a+1));self.send_header('Accept-Ranges','bytes')
            if rng:self.send_header('Content-Range',f'bytes {a}-{b}/{size}')
            self.end_headers()
            with src.open('rb') as fp:
                fp.seek(a);left=b-a+1
                while left:
                    chunk=fp.read(min(left,65536));self.wfile.write(chunk);left-=len(chunk)
    ThreadingHTTPServer(('127.0.0.1',port),Handler).serve_forever()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--data',type=Path,required=True);p.add_argument('--vendor',type=Path,default=BASE/'out/vendor');p.add_argument('--port',type=int,default=8862);a=p.parse_args();serve(a.data,a.vendor,a.port)
