from geo import *
import vtk
from vtk.util.numpy_support import numpy_to_vtk,vtk_to_numpy
def iso(sdf,origin,step,red=.8):
 im=vtk.vtkImageData();im.SetDimensions(*sdf.shape[::-1]);im.SetOrigin(*origin);im.SetSpacing(*([step]*3))
 vals=numpy_to_vtk(np.ascontiguousarray(sdf,'f').ravel(),deep=True)
 im.GetPointData().SetScalars(vals)
 c=vtk.vtkFlyingEdges3D();c.SetInputData(im);c.SetValue(0,0);c.ComputeNormalsOff()
 d=vtk.vtkQuadricDecimation();d.SetInputConnection(c.GetOutputPort());d.SetTargetReduction(red);d.VolumePreservationOn();d.Update()
 o=d.GetOutput()
 p=vtk_to_numpy(o.GetPoints().GetData()).copy()
 t=vtk_to_numpy(o.GetPolys().GetConnectivityArray()).reshape(-1,3).copy()
 return p,t
def save(key,D):
 l=[]
 with open(key+'.bin','wb') as out:
  for n,(p,t) in D.items():
   l.append([n,len(p),t.size,p.min(0).tolist(),p.max(0).tolist()])
   p.astype('f').tofile(out);t.astype('I').tofile(out)
 json.dump(l,open(key+'.json','w'))
def mx(a,b,r):
 return np.maximum(a,b)+np.maximum(0,r-np.abs(a-b))**2/(4*r)
def mn(a,b,r):return -mx(-a,-b,r)
def sm(a,s):
 return ndi.gaussian_filter(a,s)
Y,X=np.indices((1800,401),dtype='f');X-=200
def wallmap():
 surf=zmap({**sel('m','pectoralis_major|abdominal_oblique|rectus_abdominis|serratus_ant|intercostal'),**sel('b','rib|sternum|costal_cartilage')})
 # Avoid hollows between muscle slips. Do not average the sides together.
 env=np.maximum(32,surf)
 for r in (8,4,2,1):
  env=mx(env,sm(env,r),2.0)
 return sm(ndi.maximum_filter(env,size=3),1.5)+1.6
def surface(wall,side):
 z,y,x=np.ogrid[0:221,1170:1430,-2:161]
 x=x.astype('f'); y=y.astype('f');z=z.astype('f')
 # Narrow upper continuation and a broad lower pole over the thoracic wall
 yy=y-1269
 xc=80+13*ramp(yy,5,115)
 w=66-8*ramp(yy,32,118)
 u=(x-xc)/w
 v=yy/(68+32*ramp(yy,-18,79))
 level=117-.29*(x-80)-.21*yy-14*ramp(yy,5,85)
 t=(z-level)/68
 field=(1-np.sqrt(u*u+v*v+t*t))*67
 tail=(1-np.sqrt(((x-104)/35)**2+((y-1326)/47)**2+((z-85+.32*(y-1332)+.45*(x-106))/31)**2))*33
 field=mx(field,tail,28)
 bed=wall[1170:1430,200+side*np.arange(-2,161)]
 # The gland lies superficial to the fascia. Preserve the sliding plane.
 field=mn(field,z-bed,16)
 rng=np.random.default_rng(722+side)
 noise=sm(rng.standard_normal(field.shape,dtype=np.float32),2.5)
 field+=.23*(noise/noise.std())*ramp(z-bed,4,23)*(1-.85*bell(x,93,21)*bell(y,1264,22))
 p,f=iso(field,[-2,1170,0],1,.90)
 p[:,0]*=side
 return p,f if side>0 else f[:,::-1]
def shape():
 v=get('v').copy();wall=wallmap()
 for side in (1,-1):
  n='VH_F_Mammary_adipose_tissue_'+('left' if side==1 else 'right')
  v[n]=surface(wall,side)
 fat={n:g for n,g in v.items() if 'adipose' in n}
 front=zmap(fat)
 fore=smooth(front,2.3)
 for n,(p,t) in list(v.items()):
  if not re.search('lobes|areola|nipple|lactiferous|of_breast',n,re.I):continue
  s=1 if 'left' in n else -1
  q=p.copy()
  q[:,0]=s*(93+.89*(s*p[:,0]-106))
  q[:,1]=1264+.91*(p[:,1]-(1258 if s>0 else 1259))
  x,y,z=q.T
  deep=interp(wall,q)
  top=interp(fore,q)
  # Transport tissue in the same local frame, including the terminal ducts.
  old=199-.31*(np.abs(p[:,0])-106)-.004*(p[:,1]-1258)**2-.004*(abs(p[:,0])-106)**2
  off=(p[:,2]-old)
  d=top+off*.92
  d=mx(deep+4,d,9)
  if 'Nipple' in n or 'Areol' in n:d=top+off*.85+1.55
  elif 'ducts' not in n:d=mn(d,top-2,3)
  q[:,2]=d
  v[n]=q,t
 return v

def sliding_plane(v,side):
 # A narrow independent sheet of loose tissue lies behind the gland.
 bed=wallmap()
 deep=zmap({n:g for n,g in v.items() if 'adipose' in n},-1)
 limits=ndi.distance_transform_edt(deep>-999)
 z,y,x=np.ogrid[20:175:.8,1185:1390:.8,0:159:.8]
 coords=np.broadcast_arrays(y,200+side*x)
 def sample(a):
  return ndi.map_coordinates(a,coords,order=1)
 w=sample(bed)
 back=sample(sm(np.where(deep>-999,-deep,bed),2.5))
 # Roll the margin under the adipose layer. Restrict it to the stable part
 # of the chest wall rather than spanning lateral gaps between muscle slips.
 margin=mn(sample(sm(limits,3))-8,127-x-8*bell(y,1220,38),6)
 field=mn(np.minimum(z-(w-1.62),back+.35-z),margin,2.5)
 p,f=iso(field,[0,1185,20],.8,.91)
 p[:,0]*=side
 return p,f if side==1 else f[:,::-1]
