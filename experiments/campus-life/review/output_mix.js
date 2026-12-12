// Observe the final bus of this disposable game's own AudioContext only. No microphone,
// OS output capture, external file playback, audio-source substitutions or game gain changes.
(()=>{
 const connect=AudioNode.prototype.connect,disconnect=AudioNode.prototype.disconnect,records=new Map(),sends=new WeakMap();
 window.campusMix=records;
 AudioNode.prototype.connect=function(target,...parts){
   const result=Reflect.apply(connect,this,[target,...parts]);
   if(target instanceof AudioDestinationNode && target===this.context.destination && typeof MediaRecorder!=='undefined'){
     let rc=records.get(this.context);if(!rc){const stream=this.context.createMediaStreamDestination();const chunks=[];
       const rec=new MediaRecorder(stream.stream,{mimeType:'audio/webm;codecs=opus'});const data={stream,chunks,rec,start:Date.now(),nodes:0,context:this.context};
       rec.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};rec.start(400);records.set(this.context,data);rc=data;}
     Reflect.apply(connect,this,[rc.stream,parts[0]||0,0]);sends.set(this,rc);rc.nodes++;
   }
   return result;
 };
 AudioNode.prototype.disconnect=function(...args){const rc=sends.get(this);
   if(rc&&args[0]===this.context.destination){try{Reflect.apply(disconnect,this,[rc.stream,...args.slice(1)])}catch{}}
   return Reflect.apply(disconnect,this,args);
 };
})();
