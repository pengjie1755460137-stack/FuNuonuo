// A04. Shared offline + live sampler for the 4x B portrait.
#include <cmath>
#include <algorithm>
#include <cstring>
using namespace std;
constexpr int W=736,H=800;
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
extern "C" void draw_red_b(const P* src,P* dst,const double* v){
 constexpr double kPose=H/1305.;
 double head=round(v[0]*kPose),shoulder=v[1]*kPose,hair=v[2]*kPose,
        hem=v[3]*kPose,arm=v[4]*kPose,foot=v[5]*kPose,
        hang=v[6],swing=v[7]*kPose,skirt=v[8]*kPose,curl=v[9]*kPose,bend=v[10];
 for(int j=0;j<H;j++){
 double y=j-head;
 if(y<0||y>=H)continue;
 if(y<392){memcpy(dst+j*W,src+int(y)*W,W*sizeof(P));continue;}
 for(int i=72;i<664;i++){
 double x=i-368,d=abs(x),side=x<0?-1:1;
 double a=s(392,503,y), b=s(510,643,y);
 double h=s(170,211,d)*s(388,514,y)*s(638,574,y);
 double sleeve=s(54,117,d)*s(208,164,d)*s(418,548,y)*s(631,584,y);
 double u=i-skirt*b, z=j-mix(mix(head,shoulder,a),hem,b);
 u+=side*sleeve*hang*12.8;
 z-=sleeve*(arm-shoulder)*a;
 u=mix(u,i-curl*s(389,592,y),h);
 z=mix(z,j-hair,h);
 if(y>603){
  double k=s(613,710,y),l=s(641,720,y);
  double dx=swing*k-side*5.5*hang*k+side*7.4*bend*k;
  double toe=(x-side*55-dx)*side;
  u+=skirt*b*k-dx;
  z=mix(z,j-foot,l)-l*hang*(1.84+.105*toe)-bend*3*s(603,671,y)*(1-l);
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
