#include <cmath>
#include <algorithm>
using namespace std;
extern "C" void proj(float *v,int *ids,int nt,float *depth,int w,int h){
 for(int i=0;i<nt*3;i+=3){
 auto a=v+3*ids[i],b=v+3*ids[i+1],c=v+3*ids[i+2];
 int x0=max(0,(int)ceil(min(a[0],min(b[0],c[0])))),x1=min(w-1,(int)floor(max(a[0],max(b[0],c[0]))));
 int y0=max(0,(int)ceil(min(a[1],min(b[1],c[1])))),y1=min(h-1,(int)floor(max(a[1],max(b[1],c[1]))));
 float u=b[0]-a[0],p=b[1]-a[1],l=c[0]-a[0],r=c[1]-a[1],det=u*r-p*l;
 if(fabs(det)<1.e-9)continue;
 for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
 float s=((x-a[0])*r-(y-a[1])*l)/det,t=((y-a[1])*u-(x-a[0])*p)/det;
 if(s>=-1e-5f&&t>=-1.e-5f&&s+t<1.00001f){
 float &d=depth[y*w+x];
 d=max(d,a[2]+s*(b[2]-a[2])+t*(c[2]-a[2]));}
 }
 }
}
