from form import *
def abb():
 d=sel('m','rectus_abdominis|abdominal_oblique|transversus_abdominis')
 p,t=merge(d)
 selT=t[(p[t,2].min(1)>24)]
 return -raster((p+[200,0,0])*[1,1,-1],selT,401,1800)
def organs(v):
 # Move the intestinal block together. Limit anterior excursion using the inner wall.
 post=abb()
 plate=ndi.minimum_filter(post,19)
 plate=np.where(plate>800,57,plate)
 bed=sm(plate,5)-3
 group={n:g for n,g in v.items() if re.search('colon|jejunum|ileum|cecum|appendix|ileocecal',n,re.I)}
 for n,(p,f) in group.items():
  q=p.copy()
  q[:,0]*=1-.165*ramp(p[:,1],920,1020)
  group[n]=(q,f)
 outer=zmap(group)
 d=sm(ndi.maximum_filter(outer,25).clip(30,200),6)
 factor=sm(np.clip((d-bed)/(d-12),0,.61),5)
 for n,(q,f) in group.items():
  q[:,2]-=np.maximum(0,q[:,2]-12)*interp(factor,q)
  v[n]=(q,f)
def linea():
 wall=zmap(sel('m','rectus_abdominis|abdominal_oblique'))
 z,y,x=np.ogrid[25:140:.68,870:1272:.68,-19:19:.68]
 widths=np.array([np.argmax(row[200:238]>0) for row in wall])
 widths[:886]=2;widths[1246:]=7
 w=np.interp(y.ravel(),np.arange(1800),ndi.gaussian_filter1d(widths.astype(float),4)).reshape(y.shape)+2.3
 edge=np.arange(880,1266)
 zz=ndi.gaussian_filter1d(np.max(wall[880:1266,200:217],axis=1),5)
 center=-6*ramp(y,1228,1256)+np.interp(y.ravel(),edge,zz).reshape(y.shape)-5-3*bell(y,1040,6)
 field=mn(mn(w-abs(x),3.4-abs(z-center),2.8),np.minimum(y-888,1263-y),2)
 return iso(field,[-19,870,25],.68,.92)
