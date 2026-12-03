package edu.njupt.twin.filament;

import java.nio.*;
import java.nio.file.*;
import java.util.*;

/** Host-side validation of all payload ranges, including chunks outside the starting frustum. */
public class PackedCheck {
    public static void main(String[] args)throws Exception{
        byte[] data=Files.readAllBytes(Paths.get(args[0]));List<String> lines=Files.readAllLines(Paths.get(args[1]));
        String[] head=lines.get(0).trim().split(" ");int buildings=Integer.parseInt(head[0]),rooms=Integer.parseInt(head[1]),materials=Integer.parseInt(head[2]);
        boolean[] lit=new boolean[rooms];for(int j=0;j<rooms;j+=2)lit[j]=true;
        Packed.Mesh[] palette={};int sections=0,instances=0,triangles=0,zeroMeshes=0;Set<Integer> coarse=new HashSet<>(),replaced=new HashSet<>();
        for(String row:lines.subList(1,lines.size())){
            String[] s=row.trim().split(" ");int off=Integer.parseInt(s[0]),len=Integer.parseInt(s[1]);
            boolean eager=sections++==0;Packed a=new Packed(ByteBuffer.wrap(data,off,len));if(eager)palette=a.palette();instances+=a.instCount;
            for(Packed.Mesh m:a.meshes)if(m.fallback!=null)zeroMeshes++;
            Set<Integer> detail=new HashSet<>();
            for(Packed.Batch b:a.expand(palette,eager,lit,buildings,materials)){
                if(b.vertices.remaining()!=b.vCount*Packed.STRIDE||b.indices.remaining()!=b.iCount*4)throw new AssertionError("buffer length");
                FloatBuffer points=b.vertices.asFloatBuffer();while(points.hasRemaining())if(!Float.isFinite(points.get()))throw new AssertionError("nonfinite vertex");
                IntBuffer ix=b.indices.asIntBuffer();while(ix.hasRemaining()){int k=ix.get();if(k<0||k>=b.vCount)throw new AssertionError("expanded index");}
                triangles+=b.iCount/3;if(b.building!=Packed.NONE){if(b.coarse)coarse.add(b.building);else detail.add(b.building);}
            }
            for(int j=2;j<s.length;j++){int bid=Integer.parseInt(s[j]);if(detail.contains(bid)&&coarse.contains(bid))replaced.add(bid);}
        }
        if(replaced.isEmpty()||triangles<1)throw new AssertionError("no detail geometry");
        try {new Packed(ByteBuffer.wrap(new byte[32]));throw new AssertionError("bad signature accepted");}catch(IllegalArgumentException expected){}
        System.out.println("sections="+sections+" instances="+instances+" submitted_triangles="+triangles+" eager_palette="+palette.length+" repaired_normal_meshes="+zeroMeshes+" replaceable_coarse_buildings="+replaced.size());
    }
}
