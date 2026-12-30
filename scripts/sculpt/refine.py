"""Registered educational surface, atlas units in millimetres."""
from skin import graph, normal, relax
from form import save
from geo import *
from pathlib import Path

def portrait(p):
    depth=np.load(Path(__file__).with_name('relief.npz'))['depth'].astype('f')*.01
    x,y,z=p.T
    u=abs(x)
    face=ramp(y,1528,1549)*(1-ramp(y,1670,1710))*ramp(z,45,71)*(1-ramp(u,48,62))
    donor=ndi.map_coordinates(depth,[(y-1500)*3,(x+80)*3],order=1)
    # Keep the original nasal skeleton covered, retain the chin and both auricles.
    nose=bell(x,0,19)*bell(y,1593,19)
    change=np.clip(donor-z,-2.6,6)
    z+=face*(change*(1-.72*nose)+2.1*bell(u,41,19)*bell(y,1602,19))
    lid_surface=85.7-.019*(u-28)**2-.012*(y-1627)**2
    zone=(1-ramp(abs(u-31),8,19))*(1-ramp(abs(y-1627),5,14))
    z+=face*zone*.83*(lid_surface-z)
    # Closed lids over the atlas globes. No extra eyeballs.
    lid=1622.9+.008*(u-31)**2
    z+=face*bell(u,31,13)*(1.45*bell(y,1629,6)-1.45*bell(y,lid,1.45))

def fair(p,f,scale,amount):
    """Area-weighted tangent-plane fits across the anatomical region boundaries."""
    from scipy.spatial import cKDTree
    tree=cKDTree(p)
    n=normal(p,f)
    area=np.zeros(len(p),'f')
    q=p[f]
    ar=np.linalg.norm(np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0]),axis=1)
    for i in range(3): np.add.at(area,f[:,i],ar)
    keys=np.flatnonzero(amount>.001)
    output=p.copy()
    for start in range(0,len(keys),850):
        k=keys[start:start+850]
        d,j=tree.query(p[k],k=108)
        w=np.exp(-.5*(d/scale[k,None])**2)*area[j]*ramp(np.sum(n[k,None]*n[j],2),.35,.81)
        w/=np.maximum(w.sum(1)[:,None],1e-6)
        direction=(n[j]*w[:,:,None]).sum(1)
        direction/=np.maximum(np.linalg.norm(direction,axis=1)[:,None],1e-6)
        h=np.sum(((p[j]*w[:,:,None]).sum(1)-p[k])*direction,1)
        output[k]+=direction*(amount[k]*np.clip(h,-1.55,4))[:,None]
    return output

def tint(p,f,a,n):
    """Baked diffuse tints in linear RGB, without extra textures or draw calls."""
    x,y,z=p.T
    u=abs(x)
    front=ramp(z,54,78)
    # Local curvature, deliberately low contrast so it won't read as a boundary.
    h=((relax(a,p,np.full(len(p),.65,'f'),14)-p)*n).sum(1)
    rgb=np.tile([.713,.423,.30],(len(p),1))
    def stain(factor,tone):
        rgb[:]+=(np.array(tone)-rgb)*np.clip(factor,0,1)[:,None]
    stain(.29*bell(u,42,25)*bell(y,1596,19)*front,[.74,.265,.21])
    stain(.26*bell(z,0,22)*ramp(u,64,78)*bell(y,1608,32),[.72,.255,.18])
    ly=y-1560.8
    stain(front*(1-ramp(u,17,28))*bell(ly,1,7),[.53,.18,.145])
    stain(.8*front*(1-ramp(u,21,28))*bell(ly,.6,1.28),[.12,.035,.026])
    stain(.65*front*bell(u,10,4.2)*bell(y,1584,2.4),[.16,.06,.035])
    arch=1649.5+.085*(u-22)-.014*(u-29)**2
    stain(.70*front*bell(y,arch,4.5)*(1-ramp(u,36,51))*ramp(u,10,18),[.118,.065,.045])
    stain(.21*front*bell(y,1628,10)*bell(u,31,16),[.27,.113,.08])
    stain(.88*front*bell(y,1622.9+.008*(u-31)**2,1.48)*bell(u,31,12),[.075,.037,.03])
    stain(.2*bell(y,505,46)*bell(u,80,53)*ramp(z,10,61)+.18*bell(y,778,60)*ramp(u,220,246),[.70,.29,.2])
    # Schematic surface pigmentation projected from the two underlying atlas
    # areolae. Their individual selectable structures stay in the visceral layer.
    for name,(q,_) in get('marks').items():
        centre=q.mean(0)
        radii=np.ptp(q,axis=0)*.5
        radius=np.hypot((x-centre[0])/radii[0],(y-centre[1])/radii[1])
        stain(.67*(1-ramp(radius,.76,1.22))*ramp(z,145,167),[.455,.16,.14])
    shade=1-np.clip(.15*h,-.04,.26)
    return np.uint8(np.rint(255*rgb*shade[:,None]))

def refine():
    data=get('i')
    points,faces=merge(data)
    p,ids=np.unique(points,axis=0,return_inverse=True)
    ids=ids.ravel()
    f=ids[faces]
    a=graph(p,f)
    x,y,z=p.T
    u=abs(x)
    nm=normal(p,f)
    # Fair the large planes across regional borders, protect small structures.
    body=ramp(y,118,300)*(1-ramp(y,1460,1520))*np.maximum(1-ramp(u,185,218),ramp(y,888,955))
    body*=1-.85*bell(x,0,19)*bell(y,1036,19)
    body*=1-.88*bell(u,88,40)*bell(y,1255,39)
    head=ramp(y,1470,1540)*(1-ramp(u,62,74)*(1-ramp(y,1635,1660))*bell(z,0,39))
    amt=.64*body+.34*head
    delta=relax(a,p,amt,38)-p
    # Apply normal component only. Locally compensate convex volume loss.
    d=(delta*nm).sum(1)
    loss=relax(a,np.maximum(0,-d[:,None]),amt,38)[:,0]
    shift=np.clip(d+.95*loss,-1.35,3.0)+.68*body+.55*head
    shift+=2.4*bell(y,595,75)*ramp(u,13,68)
    # Local clearance over distal phalanges, digital vessels and basilic veins.
    shift+=1.12*ramp(u,198,223)*(1-ramp(y,797,870))
    shift+=1.55*bell(y,1026,108)*ramp(u,153,183)
    shift+=1.02*(1-ramp(y,39,70))*ramp(z,32,66)
    shift+=2.6*bell(u,140,25)*bell(y,1255,36)*ramp(z,50,100)
    p+=nm*shift[:,None]
    amount=body+.89*head
    # Suppress ridges on the large planes without flattening features.
    amount*=1-.83*ramp(z,48,76)*bell(y,1590,66)*bell(u,0,46)
    p=fair(p,f,10*body+5*head+.1,amount)
    portrait(p)
    p=relax(a,p,.3*body+.19*head,3)
    norm=normal(p,f)
    # Smooth lighting across the large planes only. Preserve eyelids and lips.
    norm=relax(a,norm,.45*body+.3*head*(1-ramp(z,44,76)*bell(y,1594,69)),6)
    norm/=np.maximum(1.e-8,np.linalg.norm(norm,axis=1)[:,None])
    tint(p,f,a,norm)[ids].tofile('tint.bin')
    out={}
    with open('norm.bin','wb') as stream:
        norm[ids].astype('f').tofile(stream)
    start=0
    for name,(q,tri) in data.items():
        end=start+len(q)
        out[name]=p[ids[start:end]],tri
        start=end
    save('ni',out)
if __name__=='__main__':refine()
