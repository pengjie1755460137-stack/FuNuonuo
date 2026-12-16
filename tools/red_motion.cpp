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
    double sway=0, trail=0, cloth=0, swing=0, arm=0, wrist=0;
    Motion(const string &key, int n) : Pose(0) {
        if (key=="A01") {
            idle=true;
            double b=(1-cos(2*PI*n/120.))*.5;
            double lag=sin(2*PI*n/120.)*b;
            breathe(8*b+1.6*lag);
            socket.x+=2.7*lag;
            pitch+=rad(.43*b);
            roll+=rad(.42*lag);
            trail=3.9*lag;
            swing=b*1.8;
            cloth=-1.6*lag;
            close=s(72,75,n)*(1-s(76,79,n));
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
        }
        return q;
    }
    V locks(double x,double y)const {
        V q=rear(x,y);
        double w=s(616,1061,y);
        q.x+=w*(trail-.32*sway+(x<554?-1:1)*swing*.62);
        q.y+=w*trail*.34;
        return q;
    }
};

// Free the entire red sleeve, cuff and hand as one articulated surface.
// The rear hair already spans the shoulder. Restore the side seam of the blouse.
struct Sleeve {
    Img freeArm, torso;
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
        r.canvas.clear();
        a.undercap(r);
        r.draw(p.locks,91,516,1020,1115,[&](double x,double y){return a.locks(x,y);});
        r.draw(p.legs,340,1080,770,1370,[&](double x,double y){return V{x+8*a.lean*s(1220,1108,y),y,1};});
        r.draw(a.arm?sleeve.torso:p.coat,200,675,890,1200,[&](double x,double y){return a.fabric(x,y);});

        a.shoulders(r);
        auto bow=[&](double x,double y,bool shadow){
            V q=a.bow(x,y,shadow);
            q.x+=a.cloth*s(830,1000,y)*.37;
            q.y+=a.swing*s(848,1000,y)*.24;
            return q;
        };
        r.draw(p.cast,410,762,702,1028,[&](double x,double y){return bow(x,y,true);});
        r.draw(p.knot,410,762,702,1028,[&](double x,double y){return bow(x,y,false);});
        a.jaw(r);
        r.draw(p.shadow,296,361,816,696,[&](double x,double y){return a.skull(x-2*a.dir,y+2,1);});
        r.draw(p.eye,294,410,810,670,[&](double x,double y){return a.skull(x,y,0);});
        r.draw(p.fringe,84,22,1024,766,[&](double x,double y){return a.skull(x,y,1);});
        r.draw(p.trim,292,311,822,611,[&](double x,double y){return a.skull(x,y,2);});
        if(a.arm)sleeve.paint(r,a);
        char name[4096];
        snprintf(name,sizeof(name),"%s/%03d.png",argv[4],n);
        r.half().save(name);
    }
}
