"""Author tool: accumulate every supplied observer without conflating range with visibility.

Called in an interpreter with osgeo (GDAL >=3.6); inputs/outputs are temporary
NPZ grids. A target value of 1 is zero-height terrain visible from >=1 observer.
"""
import sys
import numpy as np
from osgeo import gdal,osr


def run(args):
    gdal.UseExceptions()
    v=np.load(args[0]); a=v['elevation'][::-1].copy()
    west,north,step=v['grid']; n,m=a.shape
    ds=gdal.GetDriverByName('MEM').Create('',m,n,1,gdal.GDT_Float32)
    gt=(west-step/2,step,0.,north+step/2,0.,-step)
    ds.SetGeoTransform(gt)
    crs=osr.SpatialReference();crs.ImportFromEPSG(32650)
    ds.SetProjection(crs.ExportToWkt())
    b=ds.GetRasterBand(1);b.WriteArray(a)
    result=np.zeros(a.shape,dtype=np.uint8)
    for x,y,eye in v['observers']:
        o=gdal.ViewshedGenerate(b,'MEM','',[],x,y,eye,0.,1.,0.,0.,0.,0.,gdal.GVM_Edge,float(v['reach']))
        w,_,_,h,_,_=o.GetGeoTransform()
        col=round((w-gt[0])/step);row=round((gt[3]-h)/step)
        data=o.ReadAsArray();result[row:row+data.shape[0],col:col+data.shape[1]] |=data
        o=None
    np.savez(args[1],visible=result[::-1],version=gdal.VersionInfo('RELEASE_NAME'))

if __name__=='__main__':
    run(sys.argv[1:])
