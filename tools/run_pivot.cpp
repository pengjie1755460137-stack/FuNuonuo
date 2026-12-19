// Offline only. Reproject the original red outfit on its articulated I02 rig.
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wreturn-type"
#define main original_preview_main
#include "../local/待机实验/左右寻声-重制02-腰裙微调/src/rig.cpp"
#undef main
#pragma clang diagnostic pop

// One continuous pivot through the front, with separate incoming and
// outgoing poses. No idle frame, horizontal reflection or cross-dissolve.
struct Pivot: Pose {
    double travel, weight, push, side;
    Pivot(int destination, double progress) : Pose(0), travel(destination) {
        double t = progress;
        double face = 2*s(-.07,.97,t)-1;
        double chestTurn = 2*s(.015,1.075,t)-1;
        double hips = 2*s(.12,1.12,t)-1;
        side = travel*(2*t-1);
        weight = sq(sin(PI*t));
        push = sin(PI*t);
        dir = 1.12*travel*face;
        lean = .68*travel*hips;
        fx = 0;
        gaze = travel*(.78*push+.24*face);
        wake = .36*weight;
        turn = rad(35.5)*travel*face;
        twist = rad(37.0)*travel*chestTurn;
        spine = rad(2.3*side-2.1*travel*weight);
        roll = rad(1.9*side-1.6*travel*weight);
        pitch = rad(-1.25-2.1*push);
        shrug = rad(-1.2*push);
        resp = -9 - 19*weight;
        socket = {554+22*side-14*travel*weight,710-resp,0};
    }
    V fabric(double x, double y) const {
        V v = dress(x,y);
        double cuff = s(145,244,abs(x-554))*s(743,903,y)*(1-s(1003,1100,y));
        double hem = s(922,1130,y);
        // Tuck the trailing hand next to the hip before the profile pose.
        // Shift the whole cuff, rather than pinching the wrist.
        double trailing = s(0,1,-side*(x<554 ? -1 : 1));
        v.x += cuff*side*(54*trailing-12) - hem*travel*push*20;
        v.y += -cuff*(12+24*weight) + hem*(8*push+(x-554)*.036*travel*push);
        return v;
    }
    V legs(double x,double y) const {
        double i=x<554 ? -1:1;
        double ankle=s(1140,1255,y);
        double swing=sq(sin(PI*s(.15,.92,progress())));
        double lift=(i==travel ? 27*swing : 0);
        double step=travel*(i==travel ? 24*swing : -16*weight);
        return {x-6*i*sq(side)-travel*weight*17*(1-ankle)+step*ankle,
                y+17*weight*(1-ankle)-lift*ankle,1};
    }
    double progress() const {return (.5+.5*side*travel);}
};

int main(int argc, char **argv) {
    if (argc!=2) return 1;
    Parts p; p.init();
    Raster r(4);
    for(int d: {-1,1}) for(int i=0;i<=10;++i){
        Pivot a(d,i/10.);
        p.features(0,a.gaze,a.wake,0,0);
        r.canvas.clear();
        a.undercap(r);
        r.draw(p.locks,91,516,1020,1115,[&](double x,double y){
            V v=a.rear(x,y);
            v.x-=d*36*a.push*s(632,1040,y);
            return v;
        });
        r.draw(p.legs,340,1080,770,1370,[&](double x,double y){return a.legs(x,y);});
        r.draw(p.coat,200,675,890,1200,[&](double x,double y){return a.fabric(x,y);});
        a.shoulders(r);
        r.draw(p.cast,410,762,702,1028,[&](double x,double y){return a.bow(x,y,true);});
        r.draw(p.knot,410,762,702,1028,[&](double x,double y){return a.bow(x,y);});
        a.jaw(r);
        r.draw(p.shadow,296,361,816,696,[&](double x,double y){return a.skull(x-2*a.dir,y+2,1);});
        r.draw(p.eye,294,410,810,670,[&](double x,double y){return a.skull(x,y,0);});
        r.draw(p.fringe,84,22,1024,766,[&](double x,double y){return a.skull(x,y,1);});
        r.draw(p.trim,292,311,822,611,[&](double x,double y){return a.skull(x,y,2);});
        char name[1024];
        snprintf(name,sizeof(name),"%s/%03d.png",argv[1],i+(d>0?11:0));
        r.half().save(name);
    }
}
