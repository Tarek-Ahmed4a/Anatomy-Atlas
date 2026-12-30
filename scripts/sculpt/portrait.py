"""Offline template extraction. Input is the CC0 hm08 surface in the Open Anatomy 3D frame."""
from geo import *
import sys
from hashlib import sha256

def extract(data):
    mh=json.loads(data)
    p=np.array(mh['pos'],dtype='f').reshape(-1,3)*1065+[0,20,0]
    f=np.array(mh['idx'],dtype='i').reshape(-1,3)
    # Align the eye line and oral commissures to this atlas, work in mm.
    x,y,z=p.T
    x*=1+.065*bell(y,1580,63)
    y-=6.2+1.3*bell(y,1550,45)
    z+=10+2*bell(y,1600,17)-3*bell(y,1565,20)
    a=raster((p+[80,-1500,0])*[3,3,1],f,481,721)
    # Close the template's oral and orbital openings before transferring relief.
    Y,X=np.indices(a.shape)/3
    u=abs(X-80)
    for cy,cx,rx,ry,depth in [(126,31,16,6.5,83),(59,0,28,4,101)]:
        dist=((u-cx)/rx)**2+((Y-cy)/ry)**2
        mask=dist<1.75
        fill=depth-.031*(u-cx)**2-.047*(Y-cy)**2
        if cx==0:fill-=1.2*bell(Y,59,1)
        a[mask]=np.maximum(a[mask],fill[mask])
    a=ndi.gaussian_filter(ndi.grey_closing(a,size=(7,5)),2.7)
    return np.int16(np.rint(np.clip(a,0,150)*100))
if __name__=='__main__':
    data=open(sys.argv[1],'rb').read()
    if sha256(data).hexdigest()!='ebc1c3985c38f77427bf8f3048b934e580ced8cd03f8ac503af3a52b84f478aa':
        raise ValueError('Unexpected MakeHuman reference, see FEMALE_PREVIEW.md')
    np.savez_compressed(sys.argv[2],depth=extract(data))
