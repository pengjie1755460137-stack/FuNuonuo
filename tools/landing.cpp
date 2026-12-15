// A04. Coordinates refer to centres of pixels in the archived frontal portrait.
#include <cmath>
#include <algorithm>
#include <cstring>
using namespace std;
constexpr int W=1205,H=1305;
struct P { unsigned char r,g,b,a; };
struct C { double r,g,b;
 C operator+(C v)const{return {r+v.r,g+v.g,b+v.b};}
 C operator*(double f)const{return {r*f,g*f,b*f};}
};
C color(P p){return {double(p.r),double(p.g),double(p.b)};}
double sat(double x){return clamp(x,0.,1.);}
double s(double a,double b,double x){double f=sat((x-a)/(b-a));return f*f*(3-2*f);}
double mix(double a,double b,double k){return a+(b-a)*k;}
unsigned char quant(double x){return (unsigned char)clamp(int(x+0.5),0,255);}
P pixel(C c,double a){return {quant(c.r),quant(c.g),quant(c.b),quant(a)};}
// Inverse skinning. Face and crown travel on integral pixels. Independent
// chain weights for the outer curls, sleeves, hem, knees and shoe tips.
extern "C" void draw(const P* src,P* dst,const double* v){
 double head=v[0],shoulder=v[1],hair=v[2],hem=v[3],arm=v[4],foot=v[5],
        hang=v[6],swing=v[7],skirt=v[8],curl=v[9],bend=v[10];
 for(int j=0;j<H;j++){
 double y=j-head;
 if(y<0||y>=H)continue;
 if(y<635){memcpy(dst+j*W,src+int(y)*W,W*sizeof(P));continue;}
 for(int i=145;i<1060;i++){
 double x=i-602,d=abs(x),side=x<0?-1:1;
 double a=s(650,822,y), b=s(832,1050,y);
 double h=s(275,344,d)*s(622,838,y)*s(1040,938,y);
 double sleeve=s(87,190,d)*s(342,275,d)*s(688,896,y)*s(1030,957,y);
 double u=i-skirt*b, z=j-mix(mix(head,shoulder,a),hem,b);
 u+=side*sleeve*hang*21;
 z-=sleeve*(arm-shoulder)*a;
 u=mix(u,i-curl*s(610,967,y),h);
 z=mix(z,j-hair,h);
 if(y>984){
  double k=s(1000,1158,y),l=s(1046,1174,y);
  double dx=swing*k-side*9*hang*k+side*12*bend*k;
  double toe=(i-602-side*89-dx)*side;
  u+=skirt*b*k-dx;
  z=mix(z,j-foot,l)-l*hang*(3+.105*toe)-bend*5*s(984,1094,y)*(1-l);
 }
 int X=floor(u),Y=floor(z);
 if(X<0||X>=W-1||Y<0||Y>=H-1)continue;
 double f=u-X,g=z-Y;
 P p[4]={src[Y*W+X],src[Y*W+X+1],src[(Y+1)*W+X],src[(Y+1)*W+X+1]};
 double w[4]={(1-f)*(1-g),f*(1-g),(1-f)*g,f*g};
 C c={};double alpha=0;
 for(int n=0;n<4;n++){double q=w[n]*p[n].a;alpha+=q;c=c+color(p[n])*q;}
 if(alpha>=.5)dst[j*W+i]=pixel(c*(1/alpha),alpha);
 }
 }
}
