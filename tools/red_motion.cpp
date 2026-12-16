// Offline poses using the approved I02 B rig. The art and original rigs stay local.
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wreturn-type" // Original main is unused.
#define main listen_preview_main
#include "../local/待机实验/左右寻声-重制02-腰裙微调/src/rig.cpp"
#undef main
#pragma clang diagnostic pop
namespace curious {
#include "../local/第一阶段/01_待机/I01_v1.1_好奇歪头/src/tracks.h"
}
namespace hello {
#define timing wave_timing
#include "../local/第一阶段/02_点击/A02_v1.2_全身挥手/src/tracks.h"
#undef timing
}

double nod(double n) {
    return .14*s(4,44,n)+.86*s(34,57,n)-1.11*s(64,72,n)+.11*s(72,96,n);
}

// All deltas are relative to the actual I02 frame-zero pose, including
// its collar, fringe spring and lighting. Never reset just the face.
struct Motion : Pose {
    bool idle=false;
    double grin=0, giggle=0, curl=0, lagY=0, bowLag=0;
    double sway=0, trail=0, cloth=0, swing=0, arm=0, wrist=0;
    Motion(const string &key, int n) : Pose(0) {
        if (key=="A01" || key=="eyes") {
            idle=true;
            // Start and end at B's neutral socket. Keep both the position and
            // velocity continuous as the breath passes through the loop seam.
            double w=2*PI*n/120.;
            auto breath=[](double p){
                return .5*(1-cos(p))*(1+.20*sin(p)+.065*sin(2*p));
            };
            auto delay=[&](double d){
                return breath(w-d)-breath(-d);
            };
            double b=breath(w), drift=sin(w)*(.36+.64*b);
            double glance=stay(n,11,27,40,68)-.54*stay(n,62,81,89,112);
            sway=10*drift;
            socket.x+=sway;
            breathe(14.6*b+1.6*sin(2*w));
            spine+=rad(.82*drift);
            twist+=rad(1.25*drift);
            pitch+=rad(1.65*delay(.19)-.9*b);
            roll+=rad(1.58*drift-.35*sin(2*w)*b);
            double side=.094*stay(n,16,37,42,70)-.047*stay(n,67,86,92,116);
            dir+=side;
            turn+=rad(26.25)*side;
            gaze+=.88*glance;
            wake+=.34*glance-.13*b;
            smile+=.46*delay(.17);
            trail=-7.6*sin(w)*b+1.85*sin(2*w);
            curl=7.2*delay(.42);
            lagY=10*(delay(.38)-b);
            swing=5.7*delay(.24);
            cloth=-4.7*drift;
            bowLag=6.2*(delay(.31)-b);
            auto blink=[&](int at){return s(at-3,at,n)*(1-s(at+1,at+4,n));};
            close=key=="A01"?blink(75):blink(37)+blink(94);
        } else if (key=="I05") {
            // She notices something amusing, stifles two uneven chuckles,
            // holds the smile for a beat, then lets her sleeve fall.
            auto pulse=[](double f){
                return stay(f,23,30,30,37)+.72*stay(f,36,42,43,52);
            };
            double a=stay(n,8,25,53,75), bob=pulse(n);
            double h=stay(n,11,29,49,70);
            double sh=stay(n,6,19,52,75);
            double look=stay(n,0,9,12,21);
            double settle=stay(n,64,71,71,83);
            giggle=a;
            grin=stay(n,17,23,47,54);
            close=stay(n,11,19,48,61);
            wake+=.77*look-.27*h;
            gaze-=.95*look;
            smile+=2.7*stay(n,5,17,57,77);
            sway=-17*sh+6*settle;
            socket.x+=sway;
            breathe(13*look-12*h+21*bob-4*settle);
            spine+=rad(-2.1*sh+.9*bob);
            shrug+=rad(.45*sh+.7*bob);
            pitch+=rad(-7.1*h+3.5*pulse(n-1.7)+1.2*settle);
            roll+=rad(-5.2*h+.85*bob+1.25*settle);
            trail=15*(stay(n-3,6,19,52,75)-sh);
            curl=7*sh;
            lagY=13*(bob-pulse(n-3));
            swing=5*sh+6*pulse(n-2.5);
            cloth=6*sh-4*settle;
            bowLag=8*(bob-pulse(n-2));
        } else if (key=="I04") {
            double dip=nod(n);
            breathe(-14*nod(n-1));
            pitch-=rad(8.7*dip);
            roll+=rad(1.25*dip);
            shrug-=rad(.95*nod(n-1));
            trail=12*(nod(n-2.7)-dip);
            swing=2*dip;
            cloth=2*(nod(n-1.7)-dip);
            close=sat(.35*s(5,35,n)+.65*s(23,43,n)-.97*s(65,72,n)
                      +.105*s(72,83,n)-.135*s(83,113,n));
        } else if (key=="I01") {
            follow(curious::Tracks(n/24.));
        } else {
            follow(hello::Tracks(n/24.));
            double wave=s(7,19,n)*(1-s(31,46,n));
            double flick=stay(n,19,25,25,31);
            arm=rad(63*wave-8*flick);
            wrist=rad(61*wave-24*flick);
            smile+=.85*wave;
        }
    }
    void breathe(double dy){ resp+=dy; socket.y-=dy; }
    template<class T> void follow(const T &a) {
        sway=-45*a.body;
        socket.x+=sway;
        breathe(a.up);
        roll-=rad(a.angle);
        spine-=rad(3.3*a.body);
        close=a.lid;
        wake+=a.alert;
        gaze-=a.gaze/16.;
        smile+=a.smile;
        trail=20*(a.body-a.hair)+1.5*(a.angle-a.tip);
        swing=9*abs(a.body)+a.bob*.4;
        cloth=17*(a.body-a.cloth);
    }
    V fabric(double x,double y)const {
        V q=dress(x,y);
        double side=x-554;
        double skirt=s(814,1150,y);
        q.x+=skirt*(-sway*.72+cloth);
        q.y+=skirt*side*cloth*.001;
        q.x+=copysign(swing,side)*s(149,248,abs(side))*s(735,920,y)*s(1070,997,y);
        if (idle && y>1030) {
            static const Pose rest(0);
            V base=rest.dress(x,y);
            double f=s(1030,1120,y);
            q.x=mix(q.x,base.x,f);
            q.y=mix(q.y,base.y,f);
            q.z=mix(q.z,base.z,f);
        }
        return q;
    }
    V locks(double x,double y)const {
        V q=rear(x,y);
        double w=s(616,1061,y);
        q.x+=w*(trail-.32*sway+(x<554?-1:1)*swing*.62);
        q.y+=w*(trail*.34-lagY*(x<554?1.:.78));
        q.x+=w*(x<554?-curl:curl*.78);
        return q;
    }
};

// Free the entire red sleeve, cuff and hand as one articulated surface.
// The rear hair already spans the shoulder. Restore the side seam of the blouse.
struct Sleeve {
    Img freeArm, torso, upper;
    Sleeve(const Img &coat):torso(coat) {
        auto region=mask("M224 937 L234 833 L373 712 L441 747 L427 820 Q413 849 409 866 Q390 894 392 950 L391 960 L346 1016 L312 1048 L211 1027 Z");
        for(int y=725;y<1050;y++)for(int x=207;x<445;x++){
            if (y>967 && y<1019 && x>321 && x<393) {
                double edge=390-(y-961)*.701;
                if (x>=edge) {
                    if (x<edge+5)torso(x,y)=rgb(0x401712);
                    else if (x<edge+16)torso(x,y)=coat(x+13,y);
                    continue;
                }
            }
            if(!region(x,y).a) continue;
            C c=coat(x,y);
            freeArm(x,y)=times(c,region(x,y).a/255.);
            torso(x,y)=times(c,1-region(x,y).a/255.);
        }
        Art p(torso);
        p.path("M436 741 Q419 766 417 808 L407 858 Q382 900 393 962 L412 952 L430 853 L450 774 Z");
        p.fill(0xf7e4da);
        p.path("M430 741 Q409 772 407 865 Q382 904 391 962 L355 1005");
        p.stroke(0x351915,5);
        p.path("M390 962 Q411 954 442 953");p.stroke(0x521217,5);
        p.path("M408 865 Q428 847 460 839");p.stroke(0x481c18,5);
        Art a(freeArm);
        a.path("M439 751 Q415 843 409 863 Q385 900 392 954 L351 1001");
        a.stroke(0x421b17,5);
        for(int y=958;y<=1008;y++)for(int x=328;x<=401;x++)
            if(x>390-(y-961)*.72)freeArm(x,y)={};
        upper=freeArm;
        for(int y=817;y<1040;y++)for(int x=202;x<444;x++)
            if(y>896 && hypot(x-333.,y-889.)>56)upper(x,y)={};
    }
    // Flex toward the camera, then up to the mouth. Project the forearm
    // independently so its far edge never turns inside-out at the elbow.
    void cover(Raster &r, const Motion &m) const {
        double f=m.giggle;
        auto elbow=m.fabric(333,889);
        elbow.x+=55*f+13*(1-f);
        elbow.y-=64*f+4*(1-f);
        r.draw(upper,204,715,450,970,[&](double x,double y){
            V q=m.fabric(x,y);
            double w=s(747,885,y)*f;
            q.x+=55*w;
            q.y-=64*w;
            return q;
        },3);
        auto mouth=m.surface(0,628);
        double angle=mix(rad(128),atan2(mouth.y-elbow.y,mouth.x-elbow.x),f);
        double l=mix(75,hypot(mouth.y-elbow.y,mouth.x-elbow.x)-38,f)-40*sin(PI*f);
        Pose::Brush p(r);
        CGContextTranslateCTM(p.c,elbow.x,elbow.y);
        CGContextRotateCTM(p.c,angle);
        auto shape=[&](){
            p.M(l,-49);p.B(.67*l,-70,6,-89,-40,-48);
            p.B(-78,-19,-67,52,-13,64);p.Q(25,91,l,51);p.Z();
        };
        shape();p.repeat(0xd74750,0x481818,5.8);
        CGContextSaveGState(p.c);shape();CGContextClip(p.c);
        for (int i=1;i<=14;i++) {
            shape();
            p.stroke(0x70141d,3*i,.029);
        }
        p.M(-65,-27);p.Q(-10,-78,l,-46);p.Q(l*.63,-45,l*.42,-21);
        p.Q(l*.16,-36,-33,2);p.Z();p.fill(0xff8580,.34);
        p.M(-67,-31);p.Q(-26,7,l*.6,12);p.Q(3,13,-51,41);p.Z();p.fill(0xff6269,.37);
        p.M(-72,6);p.Q(-8,57,l,16);p.L(l,78);p.L(-62,74);p.Z();p.fill(0x971c2c,.43);
        p.M(l*.17,60);p.Q(l*.72,38,l*.82,-17);p.L(l+4,-41);p.L(l+4,65);p.Z();p.fill(0x8f1625,.35);
        CGContextRestoreGState(p.c);
        CGContextTranslateCTM(p.c,l,0);
        CGContextRotateCTM(p.c,.15*f);
        p.M(4,-41);p.B(61,-54,84,-15,64,4);p.B(74,30,50,52,6,44);
        p.Z();p.repeat(0xffebe3,0x321612,5.5);
        p.M(18,35);p.Q(56,41,64,9);p.Q(55,26,18,22);p.Z();p.fill(0xefbcad,.61);
        p.M(65,6);p.Q(60,1,53,1);p.stroke(0x492422,3.8);
        p.M(-10,-54);p.Q(-1,-61,12,-58);p.Q(26,-7,16,55);
        p.Q(5,60,-9,56);p.Q(0,4,-10,-54);p.Z();p.repeat(0xcc3343,0x551820,5.6);
        p.M(-6,-50);p.Q(6,-54,10,-50);p.L(14,-17);p.Q(7,-44,-6,-42);p.Z();p.fill(0xff817e,.73);
        p.M(-5,24);p.L(16,17);p.L(14,52);p.L(-5,53);p.Z();p.fill(0x921422,.48);
    }
    void paint(Raster &r,const Motion &m) const {
        auto pivot=m.fabric(410,804);
        r.draw(freeArm,200,715,450,1060,[&](double x,double y){
            auto v=m.fabric(x,y);
            double u=v.x-pivot.x, h=v.y-pivot.y;
            // Two linked segments. Distribute elbow rotation along the sleeve.
            double l=-.63*u+.777*h;
            double d=m.arm;
            double bend=m.wrist*s(40,210,l);
            double ex=-.63*107, ey=.777*107;
            double dx=u-ex,dy=h-ey;
            u=ex+dx*cos(bend)-dy*sin(bend);
            h=ey+dx*sin(bend)+dy*cos(bend);
            double bind=s(1,80,l+34);
            return V{mix(v.x,pivot.x+u*cos(d)-h*sin(d),bind),
                     mix(v.y,pivot.y+u*sin(d)+h*cos(d),bind),v.z};
        },3);
    }
};

int main(int argc,char **argv) {
    assert(argc==5);
    Parts p;p.init();
    Sleeve sleeve(p.coat);
    Raster r(4);
    string key=argv[1];
    for(int n=atoi(argv[2]);n<atoi(argv[3]);n++) {
        Motion a(key,n);
        p.features(a.close,a.gaze,a.wake,a.smile,a.fx*abs(a.dir));
        if(a.grin>0) {
            Art blush(p.eye);
            for(int sign:{-1,1}) {
                for(int i=0;i<5;i++)blush.oval(552+sign*157,628,35+4*i,15+2*i,0xff666b,.068*a.grin);
                for(int j=-1;j<=1;j++){
                    double x=552+sign*157+14*j;
                    blush.M(x-3,635);blush.L(x+3,624);blush.stroke(0xe95b63,3,.52*a.grin);
                }
            }
        }
        r.canvas.clear();
        a.undercap(r);
        r.draw(p.locks,91,516,1020,1115,[&](double x,double y){return a.locks(x,y);});
        r.draw(p.legs,340,1080,770,1370,[&](double x,double y){return V{x+8*a.lean*s(1220,1108,y),y,1};});
        r.draw((a.arm || a.giggle)?sleeve.torso:p.coat,200,675,890,1200,[&](double x,double y){return a.fabric(x,y);});

        a.shoulders(r);
        auto bow=[&](double x,double y,bool shadow){
            V q=a.bow(x,y,shadow);
            q.x+=a.cloth*s(830,1000,y)*.37;
            q.y+=a.swing*s(848,1000,y)*.24+a.bowLag*s(792,995,y);
            return q;
        };
        r.draw(p.cast,410,762,702,1028,[&](double x,double y){return bow(x,y,true);});
        r.draw(p.knot,410,762,702,1028,[&](double x,double y){return bow(x,y,false);});
        a.jaw(r);
        r.draw(p.shadow,296,361,816,696,[&](double x,double y){return a.skull(x-2*a.dir,y+2,1);});
        r.draw(p.eye,294,410,810,670,[&](double x,double y){return a.skull(x,y,0);});
        r.draw(p.fringe,84,22,1024,766,[&](double x,double y){return a.skull(x,y,1);});
        r.draw(p.trim,292,311,822,611,[&](double x,double y){double d=(x-(x<552?427:676))/56;
            if(y>520)y-=a.grin*(23*(1-sq(clamp(d,-1.,1.)))-5)*s(520,551,y);
            return a.skull(x,y,2);});
        if(a.arm)sleeve.paint(r,a);
        if(a.giggle)sleeve.cover(r,a);
        char name[4096];
        snprintf(name,sizeof(name),"%s/%03d.png",argv[4],n);
        r.half().save(name);
    }
}
