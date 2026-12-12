"""Independent glTF structural/physical guardrails for the authored models; not a view or gait score."""
import json,math,struct
from pathlib import Path
import numpy as np
import unittest
ROOT=Path(__file__).resolve().parents[2]/'world/mods/campus_life'
class Models(unittest.TestCase):
    def test_geometry_and_rest_pose(self):
        for kind in ['walker','cycle']:
            data=(ROOT/'models'/('campus_life_'+kind+'.glb')).read_bytes()
            magic,num,n=struct.unpack_from('<4sII',data);self.assertEqual((magic,num,n),(b'glTF',2,len(data)))
            size,tag=struct.unpack_from('<I4s',data,12);self.assertEqual(tag,b'JSON');d=json.loads(data[20:20+size]);buf=data[28+size:]
            def acc(idx):
                a=d['accessors'][idx];v=d['bufferViews'][a['bufferView']]
                dims={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[a['type']]
                return np.frombuffer(buf,dtype={5123:'<u2',5126:'<f4'}[a['componentType']],offset=v['byteOffset'],count=a['count']*dims).reshape(a['count'],dims)
            self.assertNotIn('images',d);self.assertEqual(len(d['materials']),1)
            positions={};motions={};tri=0
            for node in d['nodes']:
                p=d['meshes'][node['mesh']]['primitives'][0];xyz=acc(p['attributes']['POSITION']);normal=acc(p['attributes']['NORMAL']);uv=acc(p['attributes']['TEXCOORD_0']);ind=acc(p['indices']).ravel()
                self.assertTrue((np.isfinite(xyz)).all() and (uv>=0).all() and (uv<=1).all() and (ind<len(xyz)).all())
                self.assertTrue(np.allclose(np.linalg.norm(normal,axis=1),1,atol=.0001));self.assertEqual(len(ind)%3,0);tri+=len(ind)//3
                positions[node['name']]=xyz
            for channel in d['animations'][0]['channels']:
                sampler=d['animations'][0]['samplers'][channel['sampler']];times=acc(sampler['input']).ravel();value=acc(sampler['output']);target=channel['target'];name=d['nodes'][target['node']]['name']
                self.assertEqual(len(times),len(value));self.assertTrue((np.diff(times)>0).all());end=int(np.argmin(abs(times-1)))
                if target['path']=='rotation':
                    self.assertTrue(np.allclose(np.linalg.norm(value,axis=1),1,atol=.0001));self.assertAlmostEqual(abs(np.dot(value[0],value[end])),1,places=4)
                else:self.assertTrue(np.allclose(value[0],value[end],atol=1e-5))
                motions[(name,target['path'])]=(times,value)
            if kind=='cycle':
                ts,shoe=motions['shoe--1','translation'];self.assertEqual(ts[-1],2);self.assertLess(abs(positions['shoe--1'][:,1].min()+shoe[-1,1]),.01)
                right=motions['shoe-1','translation'][1];self.assertGreater(right[-1,1],2.5)
                self.assertTrue(np.allclose(shoe[:9,1]+right[:9,1],7.54,atol=.001))
            self.assertLess(tri,1300);print(kind,'triangles',tri)
if __name__=='__main__':unittest.main()
