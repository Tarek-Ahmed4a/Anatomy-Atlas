from form import *
from scipy.sparse import coo_matrix,diags
def graph(p,f):
 i=f.ravel();j=np.roll(f,1,axis=1).ravel()
 a=coo_matrix((1/np.maximum(.12,np.linalg.norm(p[i]-p[j],axis=1)),(i,j)),shape=(len(p),len(p))).tocsr()
 a=a+a.T
 return (diags(1/np.asarray(a.sum(1)).ravel())@a).astype('f')
def normal(p,f):
 n=np.zeros_like(p)
 fn=np.cross(p[f[:,1]]-p[f[:,0]],p[f[:,2]]-p[f[:,0]])
 for j in range(3):np.add.at(n,f[:,j],fn)
 return n/np.maximum(1.e-8,np.linalg.norm(n,axis=1)[:,None])
def relax(a,p,r,n):
 for _ in range(n):p=p+(a@p-p)*r[:,None]
 return p
def polish(p,f):
 from scipy.spatial import cKDTree
 n=normal(p,f)
 area=np.zeros(len(p),'f')
 area1=np.linalg.norm(np.cross(p[f[:,1]]-p[f[:,0]],p[f[:,2]]-p[f[:,0]]),axis=1)
 for i in range(3):np.add.at(area,f[:,i],area1)
 x,y,z=p.T
 w=ramp(y,135,300)*(1-ramp(y,1430,1510))*(1-ramp(abs(x),190,227))
 # Normal-aligned moving least squares across regional boundaries.
 tree=cKDTree(p)
 out=p.copy()
 keep=np.nonzero(w>0)[0]
 for start in range(0,len(keep),600):
  k=keep[start:start+600]
  d,ids=tree.query(p[k],k=175)
  dots=(n[ids]*n[k,None]).sum(2)
  scale=(10+8*bell(y[k],565,110)+4*bell(y[k],847,190)-3*bell(y[k],1250,65))
  a=np.exp(-.5*(d/scale[:,None])**2)*area[ids]*ramp(dots,.42,.84)
  a/=np.maximum(a.sum(1,keepdims=True),1.e-8)
  avg=(a[:,:,None]*p[ids]).sum(1)
  nm=(a[:,:,None]*n[ids]).sum(1)
  nm/=np.maximum(np.linalg.norm(nm,axis=1,keepdims=True),1.e-6)
  h=((avg-p[k])*nm).sum(1)
  out[k]+=nm*((np.clip(h,-5,8)+(.72+1.42*bell(y[k],565,115)))*w[k])[:,None]
 return out

def skin():
 data=get('i');points,faces=merge(data)
 p,ids=np.unique(points,axis=0,return_inverse=True)
 f=ids.flatten()[faces]
 a=graph(p,f)
 x,y,z=p.T;u=abs(x)
 s=ramp(y,160,330)*(1-ramp(y,1450,1525))*(1-ramp(u,195,232))
 # Keep fingers, facial features and feet. Smooth thigh and knee transitions across labels.
 s=np.maximum(s,.3*ramp(y,1000,1180)*(1-ramp(y,1390,1450)))
 broad=relax(a,p,.54*s,24)
 baseNormal=normal(p,f)
 vec=broad-p
 d=np.sum(vec*baseNormal,axis=1)
 add=np.minimum(np.maximum(-d,0),8)
 preserve=relax(a,add[:,None],.65*s,42)[:,0]
 p=broad+baseNormal*(preserve*.8+1*s)[:,None]
 p=relax(a,p,.51*s,4)
 x,y,z=p.T;u=abs(x)
 # Blend a second anatomical field into the skin, with a distinct midline,
 # inframammary transition, costal margin and a shallow umbilical depression.
 wall=wallmap()
 skin0=zmap(data)
 chest={n:g for n,g in get('nv').items() if re.search('adipose|areola|nipple',n,re.I)}
 fg=zmap(chest)
 ugrid=abs(X)
 under=sm(wall,9)+15+7*bell(Y,1140,75)
 under-=4*bell(X,0,20)*bell(Y,1330,85)
 mound=sm(np.maximum(ndi.maximum_filter(fg,7)+7,under),7.5)
 mound=mx(mound,sm(np.maximum(under,fg+3.3),2.4),4)
 mound+=2.4*bell(ugrid,93,14)*bell(Y,1264,13)
 # Keep the sides of the trunk convex, including where the fat meets the axilla.
 shaped=sm(mound,3)
 flank=sm(np.maximum(0,skin0),4)
 shaped=mx(shaped,flank-43,10)
 target=interp(shaped,p)
 t=ramp(y,1110,1200)*(1-ramp(y,1375,1432))*(1-ramp(u,142,161))*ramp(z,38,95)
 p[:,2]+=t*(target-z)
 p[:,2]-=(5*bell(y,1036,10)*bell(x,0,9)+3.5*bell(y,1040,115)*bell(x,0,27))*ramp(z,84,111)
 # Soften small pits at the transition from the trunk to the thighs.
 g=bell(y,818,52)*bell(x,0,85)*ramp(z,5,42)
 p=relax(a,p,.62*g,24)
 p=relax(a,p,.56*t,4)
 p=polish(p,f)
 p=polish(p,f)
 # One shared subdivision before the regional IDs are restored.
 edges=np.vstack([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]])
 pairs,which=np.unique(np.sort(edges,axis=1),axis=0,return_inverse=True)
 ab,bc,ca=(len(p)+which.reshape(3,-1))
 A,B,C=f.T
 fine=np.column_stack([A,ab,ca,ab,B,bc,ca,bc,C,ab,bc,ca]).reshape(-1,3)
 finep=np.vstack([p,p[pairs].mean(1)]).astype('f')
 mat=graph(finep,fine)
 xf,yf,zf=finep.T
 strength=.38+.26*ramp(yf,170,320)*(1-ramp(yf,1430,1520))*(1-ramp(abs(xf),197,233))
 finep=relax(mat,finep,strength,3)
 # Surface offset correction using nearest lateral neighbours, including the lower fold.
 for _ in range(2):
  hull=raster(finep+[200,0,0],fine,401,1800)
  gap=np.maximum(0,fg+3-hull)*(fg>0)
  lift=sm(ndi.maximum_filter(gap,9),3.5)
  finep[:,2]+=interp(lift,finep)*ramp(finep[:,2],40,95)
 # Keep the umbilical hollow and patellar transitions visible after subdivision.
 xf,yf,zf=finep.T
 finep[:,2]-=5*bell(xf,0,8)*bell(yf,1036,9)*ramp(zf,90,120)
 norm=normal(finep,fine)
 out={};offset=0
 with open('norm.bin','wb') as stream:
  for name,(po,fo) in data.items():
   end=offset+len(fo)*4
   j,k=np.unique(fine[offset:end],return_inverse=True)
   out[name]=finep[j],k.reshape(-1,3)
   norm[j].astype('f').tofile(stream)
   offset=end
 return out
if __name__=='__main__':save('ni',skin())
