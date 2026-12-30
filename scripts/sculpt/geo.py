import numpy as np, json, re
from functools import lru_cache
@lru_cache(None)
def get(key):
 data={}
 with open(key+'.bin','rb') as f:
  for n,l,k,*_ in json.load(open(key+'.json')):
   data[n]=(np.fromfile(f,'f',3*l).reshape(-1,3),np.fromfile(f,'I',k).reshape(-1,3))
 return data
def sel(key,r='.',exclude='zxxy'):
 return {n:g for n,g in get(key).items() if re.search(r,n,re.I) and not re.search(exclude,n,re.I)}
def merge(D):
 p=[];t=[];k=0
 for v,f in D.values():
  p.append(v);t.append(f+k);k+=len(v)
 return np.vstack(p),np.vstack(t)
import ctypes
from scipy import ndimage as ndi
pr=ctypes.CDLL('./proj.so').proj
pr.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_int,ctypes.c_void_p,ctypes.c_int,ctypes.c_int]
def raster(P,F,w,h):
 p=np.ascontiguousarray(P,dtype='f');f=np.ascontiguousarray(F,dtype='i')
 a=np.full((h,w),-1000,dtype='f')
 pr(p.ctypes.data,f.ctypes.data,len(f),a.ctypes.data,w,h)
 return a
def zmap(D,sign=1):
 p,f=merge(D)
 return raster((p+[200,0,0])*[1,1,sign],f,401,1800)
def smooth(a,s):
 return ndi.gaussian_filter(np.where(a>-999,a,0.),s)/np.maximum(1e-6,ndi.gaussian_filter((a>-999).astype('f'),s))
def interp(a,p):
 return ndi.map_coordinates(a,[p[:,1],p[:,0]+200],order=1,mode='nearest')
def ramp(a,m,M):
 r=np.clip((a-m)/(M-m),0,1)
 return r*r*(3-2*r)
def bell(a,x,d):return np.exp(-((a-x)/d)**2)
