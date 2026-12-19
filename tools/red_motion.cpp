// Offline poses using the approved I02 B rig. The art and original rigs stay local.
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wreturn-type" // Original main is unused.
#define main listen_preview_main
#include "../local/待机实验/左右寻声-重制02-腰裙微调/src/rig.cpp"
#undef main
#include <functional>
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
    double grin=0, curl=0, lagY=0, bowLag=0;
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

Img scaleAlpha(const Img &src, double alpha, int x0, int y0, int x1, int y1) {
    Img out(src.w, src.h);
    for (int y=y0; y<y1; y++)
        for (int x=x0; x<x1; x++)
            if (src(x,y).a) out(x,y) = times(src(x,y), alpha);
    return out;
}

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

// Unified whole-body choreography for I05 (84 frames, 24fps, exact rest at 0 and 83).
// One connected kinematic chain:
//   planted feet -> knees/thighs/hips (lean + soft vertical spring) -> thorax (twist, spine, shrug, resp)
//   -> neck/head (dir, turn, pitch, roll) + BOTH arms (left red sleeve + right white sleeve)
//   -> subtle secondary follow-through on rear hair, chest bow, skirt hem, and right wrist.
struct GigglePose : Pose {
    double grin=0, eyeLift=0, armL=0, armRelease=0;
    double chuckle=0, chuckleLag=0, antic=0, settleWave=0;
    double hipSpring=0;
    double rightArm=0, rightWrist=0;
    double shLiftL=0, shFwdL=0;
    double trail=0, curl=0, lagY=0, cloth=0, swing=0, bowLag=0;
    // Cached forearm segment for soft cloth ambient occlusion on torsoBoth
    double shadowEx=0, shadowEy=0, shadowHx=0, shadowHy=0, shadowWeight=0;

    static double chuckleCurve(double f) {
        // Two uneven, clearly readable chest-driven stifled chuckles (#25..#50).
        return stay(f, 25, 31, 31, 37) + 0.72 * stay(f, 36, 41, 42, 49);
    }

    GigglePose(int n) : Pose(0) {
        if (n <= 0 || n >= 83) return;

        // 1. Playful anticipation (#000..#015, peak #008):
        //    Spots something amusing, settles softly down-right as a readable whole-body wind-up.
        antic = stay(n, 0, 8, 8, 16);
        double look = stay(n, 0, 7, 10, 18);

        // 2. Tightly coupled engagement chain (1-2 frame organic lead/follow, NEVER decoupled!):
        //    Torso/weight & shoulder lead (#8..#23) -> Left arm sweeps up (#9..#24) -> Head meets hand (#10..#25).
        //    Release unwinds TOGETHER (#51..#75): shoulder, arm, head & torso exhale back; eyes open (#55..#65)
        //    just as hand begins peeling away from her smile.
        double eTorso = stay(n,  8, 23, 52, 75);
        double eArm   = stay(n,  9, 24, 51, 74);
        double eHead  = stay(n, 10, 25, 51, 74);
        double settle = stay(n, 67, 73, 73, 82);
        settleWave = settle;

        armL = eArm;
        armRelease = s(46.0, 54.0, (double)n);

        // 3. Chest-driven twin chuckles (#25..#49) + natural 1.3-frame & 2.4-frame secondary inertia
        chuckle = chuckleCurve(n);
        chuckleLag = chuckleCurve(n - 1.3);
        double cLag2 = chuckleCurve(n - 2.4);

        // 4. Unified 3D weight shift & torso chain (strictly relative to Pose(0) baseline
        //    so frames 00->01 and 82->83 have ZERO discontinuity!)
        double dLean   = 0.18 * antic - 0.38 * eTorso - 0.10 * chuckle + 0.05 * settle;
        double dTwist  = rad(-2.6 * antic + 6.2 * eTorso + 1.8 * chuckle - 0.7 * settle);
        double dSpine  = rad(1.5 * antic - 2.8 * eTorso - 1.4 * chuckle + 0.6 * settle);
        double dShrug  = rad(-1.1 * antic + 1.5 * eTorso + 2.8 * chuckle - 0.5 * settle);
        double dResp   = -6.5 * antic - 6.0 * eTorso + 15.5 * chuckle - 2.5 * settle;
        double dDir    = 0.04 * antic - 0.11 * eHead - 0.025 * chuckleLag + 0.018 * settle;

        lean  += dLean;
        twist += dTwist;
        spine += dSpine;
        shrug += dShrug;
        resp  += dResp;
        hipSpring = -2.2 * antic - 2.0 * eTorso + 5.5 * chuckle - 0.8 * settle;

        dir  += dDir;
        turn += dTwist + rad(16.0) * dDir;

        socket.x += 22.5 * dLean + 4.0 * dDir;
        socket.y -= dResp;

        pitch += dShrug + rad(2.2 * antic - 8.2 * eHead - 1.3 * chuckleLag + 1.1 * settle);
        roll  += dSpine + rad(2.0 * antic - 5.0 * eHead - 1.8 * chuckleLag + 0.9 * settle);

        shLiftL = -3.5 * antic + 11.5 * eTorso + 6.5 * chuckle;
        shFwdL  = -2.5 * antic + 6.0 * eTorso + 2.0 * chuckle;

        // 5. Sympathetic viewer-right arm (white sleeve) on the EXACT same body chain:
        double eRight    = stay(n, 9, 25, 52, 75);
        double eRightLag = stay(n - 1.8, 9, 25, 52, 75);
        rightArm   = rad(-5.5 * antic + 10.0 * eRight + 5.8 * chuckle - 1.6 * settle);
        rightWrist = rad(-3.0 * antic + 11.5 * eRightLag + 5.0 * chuckleLag - 1.8 * settle);

        // 6. Synchronized facial performance (deltas relative to Pose(0)):
        gaze   += -0.90 * look;
        wake   += 0.60 * look - 0.25 * eHead;
        close   = stay(n, 12, 21, 55, 66);
        smile  += 2.6 * stay(n, 5, 19, 58, 78);
        grin    = stay(n, 16, 24, 51, 62);
        eyeLift = grin * (1.0 + 0.18 * chuckle);

        // 7. Gentle secondary lag ONLY on hair, skirt hem, and chest bow
        double dLeanLag = 0.18 * stay(n - 2.5, 0, 8, 8, 16)
                        - 0.38 * stay(n - 2.5, 8, 23, 52, 75)
                        - 0.10 * cLag2
                        + 0.05 * stay(n - 2.5, 67, 73, 73, 82);
        double ddLean = dLeanLag - dLean;
        trail  = 25.0 * ddLean;
        curl   = 5.5 * eTorso + 4.0 * cLag2;
        lagY   = 11.0 * (chuckle - cLag2);
        swing  = 4.0 * eTorso + 6.5 * cLag2;
        cloth  = 15.0 * ddLean - 2.5 * settle;
        bowLag = 7.5 * (chuckle - chuckleLag);
    }

    V fabric(double x, double y, bool applyArmAO=false) const {
        V q = dress(x, y);
        double side = x - 554.0;
        double skirt = s(814.0, 1150.0, y);
        // Gentle hip/waist vertical spring so the whole torso & skirt share the chuckle bounce above planted shoes!
        double hipMask = s(754.0, 1080.0, y) * s(1185.0, 1020.0, y);
        q.y -= hipSpring * hipMask;
        // Soft cloth lag at skirt hem
        q.x += skirt * cloth;
        q.y += skirt * side * cloth * 0.0008;
        q.x += copysign(swing, side) * s(149.0, 248.0, abs(side)) * s(735.0, 920.0, y) * s(1070.0, 997.0, y);
        // Natural clavicle lift on left blouse shoulder as right arm lifts
        double shMask = s(495.0, 395.0, x) * s(845.0, 740.0, y);
        q.y -= shLiftL * 0.45 * shMask;
        q.x += shFwdL  * 0.35 * shMask;

        // Soft, grounded per-vertex ambient occlusion strictly inside the blouse/skirt where raised forearm overlaps!
        if (applyArmAO && shadowWeight > 0.001) {
            double vx = shadowHx - shadowEx, vy = shadowHy - shadowEy;
            double len2 = max(1.0, vx * vx + vy * vy);
            double px = q.x - (shadowEx + 6.0), py = q.y - (shadowEy + 10.0);
            double t = clamp((px * vx + py * vy) / len2, 0.0, 1.0);
            double dist = hypot(px - t * vx, py - t * vy);
            double ao = 1.0 - shadowWeight * 0.13 * s(64.0, 22.0, dist);
            q.z *= ao;
        }
        return q;
    }

    V locks(double x, double y) const {
        V q = rear(x, y);
        double w = s(616.0, 1061.0, y);
        q.x += w * (trail + (x < 554.0 ? -1.0 : 1.0) * swing * 0.58);
        q.y += w * (trail * 0.28 - lagY * (x < 554.0 ? 1.0 : 0.80));
        q.x += w * (x < 554.0 ? -curl : curl * 0.72);
        return q;
    }
};

struct DualSleeves {
    Img torsoBoth;
    Img leftFree, leftUpper, leftForeSleeve, leftForeHand;
    Img rightFree;

    static constexpr double SX = 408.0, SY = 768.0;
    static constexpr double EX = 352.0, EY = 876.0;
    static constexpr double HX = 276.0, HY = 986.0;
    static constexpr double AX = -0.63, AY = 0.777;

    static constexpr double RSX = 694.0, RSY = 788.0;
    static constexpr double RAX = 0.62, RAY = 0.785;

    DualSleeves(const Img &coat) : torsoBoth(coat) {
        // 1. Viewer-left arm (red sleeve) & left torso restoration
        auto lReg = mask("M224 937 L234 833 L373 712 L441 747 L427 820 Q413 849 409 866 Q390 894 392 950 L391 960 L346 1016 L312 1048 L211 1027 Z");
        for (int y=725; y<1050; y++) for (int x=207; x<445; x++) {
            if (y>967 && y<1019 && x>321 && x<393) {
                double edge = 390.0 - (y - 961.0) * 0.701;
                if (x >= edge) {
                    if (x < edge + 5) torsoBoth(x, y) = rgb(0x401712);
                    else if (x < edge + 16) torsoBoth(x, y) = coat(x + 13, y);
                    continue;
                }
            }
            if (!lReg(x, y).a) continue;
            C c = coat(x, y);
            leftFree(x, y)  = times(c, lReg(x, y).a / 255.0);
            torsoBoth(x, y) = times(c, 1.0 - lReg(x, y).a / 255.0);
        }
        {
            Art p(torsoBoth);
            p.path("M436 741 Q419 766 417 808 L407 858 Q382 900 393 962 L412 952 L430 853 L450 774 Z");
            p.fill(0xf7e4da);
            p.path("M430 741 Q409 772 407 865 Q382 904 391 962 L355 1005");
            p.stroke(0x351915, 5);
            p.path("M390 962 Q411 954 442 953"); p.stroke(0x521217, 5);
            p.path("M408 865 Q428 847 460 839"); p.stroke(0x481c18, 5);
        }
        {
            Art a(leftFree);
            a.path("M439 751 Q415 843 409 863 Q385 900 392 954 L351 1001");
            a.stroke(0x421b17, 5);
        }
        for (int y=958; y<=1008; y++) for (int x=328; x<=401; x++)
            if (x > 390.0 - (y - 961.0) * 0.72) leftFree(x, y) = {};

        // 2. Viewer-right arm (white sleeve) & right torso restoration
        auto rReg = mask("M666 746 L732 718 L868 842 L898 950 L875 1038 L782 1044 L746 1008 L715 958 Q721 912 703 866 Q692 820 666 746 Z");
        for (int y=720; y<1050; y++) for (int x=660; x<902; x++) {
            if (y > 958 && y < 1020 && x > 714 && x < 785) {
                double edge = 716.0 + (y - 958.0) * 0.70;
                if (x <= edge) {
                    if (x > edge - 5) torsoBoth(x, y) = rgb(0x401712);
                    else if (x > edge - 16) torsoBoth(x, y) = coat(x - 12, y);
                    continue;
                }
            }
            if (!rReg(x, y).a) continue;
            C c = coat(x, y);
            rightFree(x, y) = times(c, rReg(x, y).a / 255.0);
            torsoBoth(x, y) = times(c, 1.0 - rReg(x, y).a / 255.0);
        }
        {
            Art p(torsoBoth);
            p.path("M666 746 Q685 772 690 816 L703 868 Q724 906 713 960 L692 952 L676 854 L656 774 Z");
            p.fill(0xf7e4da);
            p.path("M674 745 Q694 776 702 866 Q724 906 714 960 L752 1006");
            p.stroke(0x351915, 5);
            p.path("M715 960 Q695 953 665 952"); p.stroke(0x521217, 5);
            p.path("M701 866 Q681 848 650 840"); p.stroke(0x481c18, 5);
        }
        {
            Art ra(rightFree);
            ra.path("M669 752 Q694 840 703 866 Q723 905 715 955 L750 1000");
            ra.stroke(0x421b17, 5);
        }
        for (int y=956; y<=1008; y++) for (int x=712; x<=778; x++)
            if (x < 716.0 + (y - 958.0) * 0.72) rightFree(x, y) = {};

        // 3. Split leftFree into I05 articulated sub-layers
        for (int y=725; y<1045; y++) for (int x=210; x<450; x++) {
            C c = leftFree(x, y);
            if (!c.a) continue;
            double dx = x - EX, dy = y - EY;
            double along  = dx * AX + dy * AY;
            double across = dx * (-AY) + dy * AX;

            double rU = hypot((along + 2.0) / 22.0, across / 64.0);
            double uKeep = (along < 0.0) ? 1.0 : s(1.02, 0.84, rU);
            if (uKeep > 0.001) leftUpper(x, y) = times(c, uKeep);

            double rF = hypot((along - 6.0) / 36.0, across / 52.0);
            double fKeep = (along >= 6.0) ? 1.0 : s(1.02, 0.86, rF);
            if (along < -2.0 && c.g > 110 && c.b > 110) fKeep = 0.0;
            if (fKeep <= 0.001) continue;

            double cuffAlong  = dx * (-0.483) + dy * 0.875;
            double cuffAcross = dx * (-0.875) + dy * (-0.483);
            if (cuffAlong > 82.0 && cuffAcross < -26.0) {
                double limit = mix(-66.0, -32.5, s(82.0, 117.0, cuffAlong));
                fKeep *= s(limit - 4.0, limit + 1.5, cuffAcross);
            }
            if (fKeep <= 0.001) continue;

            double rim = 120.5 - 0.0016 * sq(max(0.0, cuffAcross - 12.0));
            bool isSkin = (cuffAlong > 105.0) && (c.r > 180 && c.g > 140 && c.b > 130);
            bool outerHandStub = (cuffAcross > 38.0 && cuffAlong > rim - 8.0);
            double sleeveKeep = (isSkin || outerHandStub) ? 0.0
                              : ((cuffAlong < rim - 2.0) ? 1.0 : s(rim + 2.5, rim - 1.5, cuffAlong));
            double handKeep   = (cuffAlong > rim - 1.0 || isSkin) ? 1.0 : s(rim - 9.0, rim - 1.5, cuffAlong);

            if (sleeveKeep > 0.001) leftForeSleeve(x, y) = times(c, fKeep * sleeveKeep);
            if (handKeep > 0.001)   leftForeHand(x, y)   = times(c, fKeep * handKeep);
        }
    }

    // Solve left arm kinematics upfront so torsoBoth can compute grounded per-vertex AO before arm draws!
    struct LeftArmKin {
        V sh, shBase, el0, ha0;
        double angU0, lenU0, angF0, lenF0;
        double ex, ey, angF, foreLen, fEl, bendNorm, foreZBoost;
    };

    LeftArmKin solveLeftArm(const GigglePose &m) const {
        LeftArmKin k;
        double f = m.armL;
        k.shBase = m.fabric(SX, SY);
        k.sh = {k.shBase.x + m.shFwdL * 0.55, k.shBase.y - m.shLiftL * 0.55, k.shBase.z};
        k.el0 = m.fabric(EX, EY);
        k.ha0 = m.fabric(HX, HY);
        auto mouth = m.surface(0, 628);

        // Apply exact anticipation / settle wind-up rotation to the starting rest elbow & hand
        // so the transition from pure-anticipation leftFree (#009 -> #010) and release (#073 -> #074)
        // is mathematically C1-continuous with ZERO angle snap!
        auto piv = m.fabric(410.0, 804.0);
        double dIdle = rad(5.5 * m.antic - 1.6 * m.settleWave);
        double wIdle = rad(4.0 * m.antic - 1.2 * m.settleWave);
        auto rotIdle = [&](V pt) -> V {
            double u = pt.x - piv.x, h = pt.y - piv.y;
            double l = -0.63 * u + 0.777 * h;
            double bend = wIdle * s(40.0, 200.0, l);
            double ex = -0.63 * 107.0, ey = 0.777 * 107.0;
            double dx = u - ex, dy = h - ey;
            u = ex + dx * cos(bend) - dy * sin(bend);
            h = ey + dx * sin(bend) + dy * cos(bend);
            double bind = s(-10.0, 65.0, l + 20.0);
            return V{mix(pt.x, piv.x + u * cos(dIdle) - h * sin(dIdle), bind),
                     mix(pt.y, piv.y + u * sin(dIdle) + h * cos(dIdle), bind), pt.z};
        };
        V elStart = rotIdle(k.el0);
        V haStart = rotIdle(k.ha0);

        k.angU0 = atan2(k.el0.y - k.shBase.y, k.el0.x - k.shBase.x);
        k.lenU0 = hypot(k.el0.x - k.shBase.x, k.el0.y - k.shBase.y);
        k.angF0 = atan2(k.ha0.y - k.el0.y, k.ha0.x - k.el0.x);
        k.lenF0 = hypot(k.ha0.x - k.el0.x, k.ha0.y - k.el0.y);

        double startAngF = atan2(haStart.y - elStart.y, haStart.x - elStart.x);
        double startLenF = hypot(haStart.x - elStart.x, haStart.y - elStart.y);

        // Peak hand centered snugly over smiling mouth; elbow at CONSTANT forearm length (194px)
        // so hand stays 100% locked to mouth and sleeve NEVER stretches during chuckles!
        double peakHx = mouth.x - 4.0;
        double peakHy = mouth.y + 3.0;
        double nomEx = k.sh.x + 20.0;
        double nomEy = k.sh.y + 62.0;
        double dxM = peakHx - nomEx, dyM = peakHy - nomEy;
        double distM = max(1e-6, hypot(dxM, dyM));
        double peakForeLen = 194.0;
        double peakEx = peakHx - (dxM / distM) * peakForeLen;
        double peakEy = peakHy - (dyM / distM) * peakForeLen;
        double peakAngF = atan2(peakHy - peakEy, peakHx - peakEx);

        double rel = m.armRelease;

        // 1. Shoulder lifts elbow UP-AND-OUTWARD early on lift (so forearm clears high above bow!),
        //    and relaxes softly downward with gravity on release!
        k.fEl = mix(pow(f, 0.78), pow(f, 1.15), rel);
        k.ex = mix(elStart.x, peakEx, k.fEl) + mix(-24.0, -4.0, rel) * sin(PI * k.fEl);
        k.ey = mix(elStart.y, peakEy, k.fEl) + mix(-24.0, +14.0, rel) * sin(PI * k.fEl);

        // 2. Smooth monotonic forearm angle sweep (NO gimbal flip, C1 continuous from startAngF!)
        double dAngTotal = peakAngF - startAngF;
        while (dAngTotal > 0) dAngTotal -= 2.0 * PI;
        double fAng = clamp(f + mix(0.06, -0.05, rel) * sin(PI * f), 0.0, 1.0);
        k.angF = startAngF + dAngTotal * fAng;

        // 3. Smooth 3D foreshortening length that NEVER collapses below ~98px (always plump puffy red sleeve!)
        double dip = mix(0.24, 0.16, rel) * sin(PI * f);
        k.foreLen = max(98.0, mix(startLenF, peakForeLen, f) * (1.0 - dip));
        k.foreZBoost = 1.0 + 0.05 * sin(PI * f);

        k.bendNorm = sat(fabs(k.angF - startAngF) / rad(165.0));
        return k;
    }

    void paintRightArm(Raster &r, const GigglePose &m) const {
        auto pivot = m.fabric(RSX, RSY);
        r.draw(rightFree, 660, 718, 902, 1052, [&](double x, double y) {
            V v = m.fabric(x, y);
            double u = v.x - pivot.x, h = v.y - pivot.y;
            double l = RAX * u + RAY * h;
            double d = m.rightArm;
            double bend = m.rightWrist * s(45.0, 210.0, l);
            double ex = RAX * 105.0, ey = RAY * 105.0;
            double dx = u - ex, dy = h - ey;
            u = ex + dx * cos(bend) - dy * sin(bend);
            h = ey + dx * sin(bend) + dy * cos(bend);
            double bind = s(-15.0, 58.0, l);
            return V{mix(v.x, pivot.x + u * cos(d) - h * sin(d), bind),
                     mix(v.y, pivot.y + u * sin(d) + h * cos(d), bind), v.z};
        }, 3);
    }

    void paintLeftArm(Raster &r, const GigglePose &m, const LeftArmKin &k) const {
        double f = m.armL;
        // Pure anticipation / final settle: seamless single-mesh leftFree matching rotIdle!
        if (f <= 1e-6) {
            auto pivot = m.fabric(410.0, 804.0);
            double d = rad(5.5 * m.antic - 1.6 * m.settleWave);
            double wBend = rad(4.0 * m.antic - 1.2 * m.settleWave);
            r.draw(leftFree, 200, 715, 450, 1055, [&](double x, double y) {
                V v = m.fabric(x, y);
                double u = v.x - pivot.x, h = v.y - pivot.y;
                double l = -0.63 * u + 0.777 * h;
                double bend = wBend * s(40.0, 200.0, l);
                double ex = -0.63 * 107.0, ey = 0.777 * 107.0;
                double dx = u - ex, dy = h - ey;
                u = ex + dx * cos(bend) - dy * sin(bend);
                h = ey + dx * sin(bend) + dy * cos(bend);
                double bind = s(-10.0, 65.0, l + 20.0);
                return V{mix(v.x, pivot.x + u * cos(d) - h * sin(d), bind),
                         mix(v.y, pivot.y + u * sin(d) + h * cos(d), bind), v.z};
            }, 3);
            return;
        }

        // 1. Upper Arm: smooth quadratic spine from lifted shoulder -> outer striped deltoid -> elbow
        double c0 = cos(k.angU0), s0 = sin(k.angU0);
        double p0x = k.sh.x, p0y = k.sh.y, p2x = k.ex, p2y = k.ey;
        double p1x = mix(0.5 * (k.shBase.x + k.el0.x), k.sh.x - 46.0, k.fEl);
        double p1y = mix(0.5 * (k.shBase.y + k.el0.y), k.sh.y + 44.0, k.fEl);
        auto evalSpine = [&](double t) -> array<double, 4> {
            double mt = 1.0 - t;
            double bx = mt*mt*p0x + 2*mt*t*p1x + t*t*p2x;
            double by = mt*mt*p0y + 2*mt*t*p1y + t*t*p2y;
            double tx = 2*mt*(p1x - p0x) + 2*t*(p2x - p1x);
            double ty = 2*mt*(p1y - p0y) + 2*t*(p2y - p1y);
            double tl = max(1e-6, hypot(tx, ty));
            return {bx, by, tx / tl, ty / tl};
        };
        auto startT = evalSpine(0.0);

        r.draw(leftUpper, 200, 720, 450, 960, [&](double x, double y) {
            V v = m.fabric(x, y);
            double dx = v.x - k.shBase.x, dy = v.y - k.shBase.y;
            double la = dx * c0 + dy * s0;
            double lp = -dx * s0 + dy * c0;
            double nx, ny;
            if (la <= 0.0) {
                double w = s(-26.0, 0.0, la);
                double tx = mix(c0, startT[2], w), ty = mix(s0, startT[3], w);
                double tl = hypot(tx, ty); tx /= tl; ty /= tl;
                double ox = mix(k.shBase.x, p0x, w), oy = mix(k.shBase.y, p0y, w);
                nx = ox + la * tx - lp * ty;
                ny = oy + la * ty + lp * tx;
            } else {
                double t = clamp(la / k.lenU0, 0.0, 1.15), tc = min(t, 1.0);
                auto sp = evalSpine(tc);
                double bx = sp[0] + max(0.0, t - 1.0) * k.lenU0 * sp[2] * (1.0 - k.fEl);
                double by = sp[1] + max(0.0, t - 1.0) * k.lenU0 * sp[3] * (1.0 - k.fEl);
                double lpS = lp * mix(1.0, 0.46, k.fEl * s(0.48, 1.0, tc));
                nx = bx - lpS * sp[3];
                ny = by + lpS * sp[2];
            }
            return V{nx, ny, v.z * (1.0 - 0.16 * k.bendNorm * s(52.0, 108.0, la))};
        }, 3);

        // 2. Forearm: plump puffy red sleeve + crisp cuff + smoothly pronating hand
        double cF0 = cos(k.angF0), sF0 = sin(k.angF0);
        double cF  = cos(k.angF),  sFsin = sin(k.angF);
        auto mapFore = [&](double la, double lp) -> pair<double, double> {
            double sleeveEnd = 90.0;
            double cuffLen = k.lenF0 - sleeveEnd;
            double cuffScale = mix(1.0, 0.96, f) * k.foreZBoost;
            double newCuff = cuffLen * cuffScale;
            double newSleeve = max(48.0, k.foreLen - newCuff);
            double laS;
            if (la <= 0.0) {
                laS = la * mix(1.0, 0.76, k.bendNorm);
            } else if (la <= sleeveEnd) {
                laS = la * (newSleeve / sleeveEnd);
            } else {
                laS = newSleeve + (la - sleeveEnd) * cuffScale;
            }
            double taper = mix(mix(1.0, 0.74, k.bendNorm), mix(1.0, 0.87, k.bendNorm) * k.foreZBoost, s(-16.0, 72.0, la));
            double lpS = lp * ((la > sleeveEnd) ? (mix(1.0, 0.94, f) * k.foreZBoost) : taper);
            return {k.ex + laS * cF - lpS * sFsin,
                    k.ey + laS * sFsin + lpS * cF};
        };
        auto mapUV = [&](double x, double y) -> V {
            V v = m.fabric(x, y);
            double dx = v.x - k.el0.x, dy = v.y - k.el0.y;
            double la = dx * cF0 + dy * sF0;
            double lp = -dx * sF0 + dy * cF0;
            auto [nx, ny] = mapFore(la, lp);
            double shade = 1.0 + k.bendNorm * clamp(-lp / 58.0, -1.0, 1.0) * 0.14 * s(110.0, 72.0, la);
            return V{nx, ny, v.z * shade};
        };

        double cupAlpha = s(0.46, 0.75, f);
        double openAlpha = 1.0 - cupAlpha;

        if (openAlpha > 0.999) {
            r.draw(leftForeHand, 225, 920, 365, 1045, mapUV, 3);
        } else if (openAlpha > 0.005) {
            Img faded = scaleAlpha(leftForeHand, openAlpha, 225, 920, 365, 1045);
            r.draw(faded, 225, 920, 365, 1045, mapUV, 3);
        }
        if (cupAlpha > 0.005) {
            auto [cx, cy] = mapFore(110.0, 2.0);
            auto [tx, ty] = mapFore(141.0, 2.0);
            Pose::Brush h(r);
            CGContextTranslateCTM(h.c, cx, cy);
            CGContextRotateCTM(h.c, atan2(ty - cy, tx - cx));
            double L = 52.0 * k.foreZBoost, W = 31.5 * k.foreZBoost;
            auto handShape = [&]() {
                h.M(-4, -W);
                h.B(L * 0.48, -W * 1.22, L * 1.04, -W * 0.72, L, 2);
                h.B(L * 0.96, W * 0.84, L * 0.52, W * 1.16, -4, W * 0.94);
                h.Z();
            };
            handShape(); h.fill(0xffebe3, cupAlpha);
            CGContextSaveGState(h.c); handShape(); CGContextClip(h.c);
            h.M(-4, W * 0.42); h.Q(L * 0.50, W * 0.78, L * 0.93, 2); h.L(L + 8, W + 12); h.L(-8, W + 10); h.Z();
            h.fill(0xf0c2b5, 0.48 * cupAlpha);
            h.M(-6, -W - 4); h.L(11, -W - 4); h.Q(14, 0, 9, W + 4); h.L(-6, W + 4); h.Z();
            h.fill(0xd99b91, 0.22 * cupAlpha);
            CGContextRestoreGState(h.c);
            handShape(); h.stroke(0x321612, 5.4, cupAlpha);
        }

        r.draw(leftForeSleeve, 210, 800, 440, 1030, mapUV, 3);

        // Smooth elbow-overlap contour tied directly to real fold angle (fades in smoothly as fold begins)
        double seamAlpha = s(0.18, 0.52, k.bendNorm);
        if (seamAlpha > 0.001) {
            Pose::Brush b(r);
            const int N = 28;
            for (int kpt = 0; kpt <= N; kpt++) {
                double th = mix(-0.10, PI + 0.16, kpt / (double)N);
                auto [px, py] = mapFore(5.0 - 31.5 * sin(th), -49.5 * cos(th));
                if (kpt == 0) b.M(px, py); else b.L(px, py);
            }
            b.stroke(0x3a1814, 5.2, seamAlpha * 0.94);
        }
    }

    // Paint both free arms for A05 (气鼓鼓抗议): shoulder-welded rotation + elbow wrist bend on torsoBoth.
    void paintPoutArms(Raster &r, double leftArm, double leftWrist,
                       double rightArm, double rightWrist,
                       const function<V(double, double)> &fabricFn) const {
        auto lPiv = fabricFn(410.0, 804.0);
        r.draw(leftFree, 200, 715, 450, 1055, [&](double x, double y) {
            V v = fabricFn(x, y);
            double u = v.x - lPiv.x, h = v.y - lPiv.y;
            double l = AX * u + AY * h;
            double bend = leftWrist * s(40.0, 205.0, l);
            double ex = AX * 107.0, ey = AY * 107.0;
            double dx = u - ex, dy = h - ey;
            u = ex + dx * cos(bend) - dy * sin(bend);
            h = ey + dx * sin(bend) + dy * cos(bend);
            double bind = s(-12.0, 62.0, l + 18.0);
            return V{mix(v.x, lPiv.x + u * cos(leftArm) - h * sin(leftArm), bind),
                     mix(v.y, lPiv.y + u * sin(leftArm) + h * cos(leftArm), bind), v.z};
        }, 3);
        auto rPiv = fabricFn(RSX, RSY);
        r.draw(rightFree, 660, 718, 902, 1052, [&](double x, double y) {
            V v = fabricFn(x, y);
            double u = v.x - rPiv.x, h = v.y - rPiv.y;
            double l = RAX * u + RAY * h;
            double bend = rightWrist * s(45.0, 210.0, l);
            double ex = RAX * 105.0, ey = RAY * 105.0;
            double dx = u - ex, dy = h - ey;
            u = ex + dx * cos(bend) - dy * sin(bend);
            h = ey + dx * sin(bend) + dy * cos(bend);
            double bind = s(-15.0, 58.0, l);
            return V{mix(v.x, rPiv.x + u * cos(rightArm) - h * sin(rightArm), bind),
                     mix(v.y, rPiv.y + u * sin(rightArm) + h * cos(rightArm), bind), v.z};
        }, 3);
    }
};

// Unified whole-body choreography for A05「气鼓鼓抗议」(54 frames, 24fps, exact rest at 0 and 53).
// One connected kinematic chain:
//   planted feet -> hips/waist spring -> puffed chest & shoulders -> furrowed/puffed head
//   + BOTH articulated sleeves (left red + right white) -> soft hair/bow/skirt secondary lag.
struct PoutPose : Pose {
    double antic=0, pout=0, puff=0, furrow=0;
    double jolt1=0, jolt2=0, settle=0;
    double hipSpring=0, shLiftL=0, shLiftR=0;
    double leftArm=0, leftWrist=0, rightArm=0, rightWrist=0;
    double trail=0, curl=0, lagY=0, cloth=0, swing=0, bowLag=0;

    static double joltCurve(double f, double c, double w) {
        return stay(f, c - w, c, c, c + w);
    }

    PoutPose(int n) : Pose(0) {
        if (n <= 0 || n >= 53) return;
        fx = 0.0;

        // 1. Quick breath-in anticipation (#1..#8)
        antic = stay(n, 0, 5, 5, 10);

        // 2. Main pout envelope & elastic cheek puff (#7..#49)
        pout   = stay(n, 7, 13, 39, 49);
        furrow = stay(n, 6.5, 12.5, 40, 49.5);
        settle = stay(n, 43, 47, 47, 52.5);

        // Two rhythmic indignant protest jolts (#16..#26 and #26..#36)
        jolt1 = joltCurve(n, 21.0, 5.0);
        jolt2 = joltCurve(n, 31.0, 5.0);
        double j1Lag = joltCurve(n - 1.3, 21.0, 5.0);
        double j2Lag = joltCurve(n - 1.3, 31.0, 5.0);
        double jLag2 = joltCurve(n - 2.3, 21.0, 5.0) - 0.85 * joltCurve(n - 2.3, 31.0, 5.0);
        double joltSum = jolt1 + 0.90 * jolt2;
        double joltAlt = jolt1 - 0.92 * jolt2;
        double joltAltLag = j1Lag - 0.92 * j2Lag;

        puff = clamp(pout + 0.11 * bell(n, 13.5, 2.8) * pout + 0.07 * joltSum, 0.0, 1.15);

        // 3. Whole-body weight & chest chain (compact cute proportions, planted feet)
        double dLean  = 0.10 * antic + 0.22 * joltAlt - 0.05 * settle;
        double dTwist = rad(-1.6 * antic + 4.4 * joltAlt - 0.8 * settle);
        double dSpine = rad(0.9 * antic + 3.0 * joltAlt - 0.6 * settle);
        double dShrug = rad(-0.8 * antic + 2.8 * pout + 2.2 * joltSum - 0.5 * settle);
        double dResp  = 4.5 * antic - 8.0 * pout - 4.5 * joltSum + 1.5 * settle;
        double dDir   = 0.055 * joltAltLag;

        lean  += dLean;
        twist += dTwist;
        spine += dSpine;
        shrug += dShrug;
        resp  += dResp;
        hipSpring = -1.6 * antic + 2.8 * pout + 3.2 * joltSum - 0.7 * settle;

        dir   += dDir;
        turn  += dTwist + rad(11.0) * dDir;
        socket.x += 16.0 * dLean + 3.0 * dDir;
        socket.y -= dResp;

        pitch += dShrug + rad(2.2 * antic - 3.6 * pout - 2.6 * joltSum + 0.7 * settle);
        roll  += dSpine + rad(4.4 * joltAltLag - 0.8 * settle);

        shLiftL = -1.8 * antic + 5.0 * pout + 3.5 * jolt1 + 2.0 * jolt2;
        shLiftR = -1.8 * antic + 5.0 * pout + 2.0 * jolt1 + 3.5 * jolt2;

        // 4. Both arms flare cleanly & lightly shake in unison on BOTH beats (no armpit over-extension)
        double armEnvL  = stay(n, 7.0, 13.0, 39.5, 49.5);
        double armEnvR  = stay(n - 0.7, 7.0, 13.0, 39.5, 49.5);
        double armLagL  = stay(n - 1.4, 7.0, 13.0, 39.5, 49.5);
        double armLagR  = stay(n - 2.0, 7.0, 13.0, 39.5, 49.5);

        leftArm    = rad(-4.5 * antic + 17.5 * armEnvL + 6.5 * jolt1 + 5.2 * jolt2 + 1.2 * settle);
        leftWrist  = rad(-3.0 * antic + 15.0 * armLagL + 7.5 * j1Lag + 5.8 * j2Lag + 1.0 * settle);

        rightArm   = rad( 4.2 * antic - 16.5 * armEnvR - 5.4 * jolt1 - 6.8 * jolt2 - 1.1 * settle);
        rightWrist = rad( 2.8 * antic - 14.2 * armLagR - 6.0 * j1Lag - 7.4 * j2Lag - 0.9 * settle);

        // 5. Crisp blinks on anticipation & recovery exhale, determined gaze on hold
        close = stay(n, 2.2, 4.6, 5.6, 8.6) + 0.92 * stay(n, 41.5, 44.0, 45.2, 48.2);
        wake  += 0.20 * antic - 0.12 * furrow;
        gaze  += 0.08 * joltAlt;
        smile = 0.0;

        // 6. Soft secondary lag ONLY on hair, bow, and skirt hem
        double ddLean = 0.24 * jLag2 - 0.24 * joltAlt;
        trail  = 22.0 * ddLean;
        curl   = 4.5 * pout + 5.5 * (j1Lag + j2Lag) * 0.5;
        lagY   = 10.5 * (joltSum - (j1Lag + 0.90 * j2Lag));
        swing  = 4.5 * pout + 6.5 * (j1Lag + j2Lag) * 0.5;
        cloth  = 11.0 * ddLean - 1.5 * settle;
        bowLag = 7.0 * (joltSum - (j1Lag + 0.90 * j2Lag));
    }

    V fabric(double x, double y) const {
        V q = dress(x, y);
        double side = x - 554.0;
        double skirt = s(820.0, 1130.0, y) * s(1192.0, 1135.0, y);
        double hipMask = s(754.0, 1050.0, y) * s(1188.0, 1040.0, y);
        q.y -= hipSpring * hipMask;
        q.x += skirt * cloth;
        q.x += copysign(swing, side) * s(149.0, 248.0, abs(side)) * s(735.0, 920.0, y) * s(1070.0, 997.0, y);
        // Couple both blouse shoulders softly with the raised sleeves
        double shMaskL = s(495.0, 395.0, x) * s(845.0, 740.0, y);
        double shMaskR = s(612.0, 712.0, x) * s(845.0, 740.0, y);
        q.y -= shLiftL * 0.42 * shMaskL + shLiftR * 0.42 * shMaskR;
        return q;
    }

    V locks(double x, double y) const {
        V q = rear(x, y);
        double w = s(616.0, 1061.0, y);
        q.x += w * (trail + (x < 554.0 ? -1.0 : 1.0) * swing * 0.56);
        q.y += w * (trail * 0.28 - lagY * (x < 554.0 ? 1.0 : 0.85));
        q.x += w * (x < 554.0 ? -curl : curl * 0.90);
        return q;
    }

    V fringeWarp(double x, double y) const {
        double side = x - 552.0;
        double cheekY = s(550.0, 645.0, y) * s(765.0, 680.0, y);
        double cheekX = s(120.0, 235.0, abs(side));
        double nx = x + copysign(15.0 * puff * cheekY * cheekX, side);
        return skull(nx, y, 1);
    }

    // Puff both cheeks outward smoothly with rosy blush & soft highlight when puff > 0
    void jawPout(Raster &r) const {
        if (puff <= 1e-6) { jaw(r); return; }
        Brush p(r);
        auto point = [&](double x, double y, double z) { return bone(x, y - 710, z, 0, pitch, roll); };
        auto chin = point(80 * dir, 719 - 4 * sq(dir) + 3.0 * puff, 155);
        auto rim = [&](int i, double u, double y, double first, double second, double h, double z,
                       double puffX, double puffY) {
            double d = i * dir;
            return point(i * (u + first * d + second * d * d + puffX * puff),
                         y + h * d - 2 * sq(d) + puffY * puff, z - 64 * d);
        };
        auto face = [&]() {
            p.m(chin);
            auto l = [&](double u, double y, double a, double b, double k, double z, double px, double py) {
                return rim(-1, u, y, a, b, k, z, px, py);
            };
            auto f = [&](double u, double y, double a, double b, double k, double z, double px, double py) {
                return rim(1, u, y, a, b, k, z, px, py);
            };
            p.b(l(87, 719, 54, -4, 0, 141, 10, 4),
                l(196, 711, 16, -6, 6, 98, 22, 7),
                l(213, 661, 16, 2, 7, 77, 32, 3));
            p.b(l(229, 619, 19, 4, 12, 78, 30, -1),
                l(224, 564, 23, 12, 8, 104, 14, 0),
                l(235, 475, 22, 10, 3, 91, 0, 0));
            p.b(l(235, 226, 4, 0, 1, 30, 0, 0),
                f(232, 234, 4, 0, 1, 30, 0, 0),
                f(235, 475, 22, 10, 3, 91, 0, 0));
            p.b(f(224, 564, 23, 12, 8, 104, 14, 0),
                f(229, 619, 19, 4, 12, 78, 30, -1),
                f(213, 661, 16, 2, 7, 77, 32, 3));
            p.b(f(196, 711, 16, -6, 6, 98, 22, 7),
                f(87, 719, 54, -4, 0, 141, 10, 4), chin);
            p.Z();
        };
        face(); p.fill(0xffe9e1);
        CGContextSaveGState(p.c); face(); CGContextClip(p.c);
        for (int j = 1; j < 9; j++) { face(); p.stroke(0xeaa897, 6 + j * 6, 0.056); }
        for (int i : {-1, 1}) {
            auto b = surface(i * (158 + 14 * puff), 634 + 3 * puff);
            double k = 1.0 - 0.32 * i * dir;
            double grow = 1.0 + 0.38 * puff;
            for (int j = 1; j <= 6; j++)
                p.oval(b.x, b.y, (24 + 5 * j) * k * grow, (11 + 2 * j) * grow, 0xff7a80, 0.056 + 0.020 * puff);
            p.oval(b.x, b.y, 31 * k * grow, 14.5 * grow, 0xff9398, 0.38 + 0.14 * puff);
            // Tiny blush-puff sheen so the rounded cheek volume reads clearly at desktop scale
            p.oval(b.x + i * 24 * puff, b.y - 10 * puff, 12.5 * puff, 7 * puff, 0xfff8f5, 0.44 * puff);
            // Soft outer cheek fullness tint along puffed curve
            p.oval(b.x + i * 16 * puff, b.y + 8 * puff, 24 * puff, 14 * puff, 0xffb2b4, 0.22 * puff);
        }
        CGContextRestoreGState(p.c);
        face(); p.stroke(0x321e19, 5.8);
    }
};

// Expressive cute furrowed brows + slightly narrowed indignant eyes + puffed pout mouth for A05.
void poutFeatures(Parts &p, const PoutPose &a) {
    if (a.puff <= 1e-6 && a.furrow <= 1e-6) {
        p.features(a.close, a.gaze, a.wake, a.smile, a.fx * abs(a.dir));
        return;
    }
    p.eye.clear(); p.trim.clear();
    Art e(p.eye), t(p.trim);
    double m = sat(a.puff), fw = sat(a.furrow);
    // Smooth morph from neutral smile -> cute soft pout arc
    e.M(mix(530, 535, m), mix(626, 636, m));
    e.B(mix(539, 545, m), mix(641, 620, m),
      mix(565, 565, m), mix(648, 620, m),
      mix(580, 575, m), mix(625, 636, m));
    e.stroke(0x261614, mix(5.7, 6.2, m));
    // Subtle lower-lip cushion curve under the pout
    if (m > 0.15) {
        e.M(546, 643); e.Q(555, 649, 564, 643);
        e.stroke(0xdd8d86, 3.0, 0.48 * m);
    }
    // Delicate diagonal puff hash marks on both cheeks
    if (m > 0.1) {
        for (int sign : {-1, 1}) {
            double cx = 552 + sign * (162 + 12 * m);
            for (int j = -1; j <= 1; j++) {
                double x = cx + 15 * j;
                e.M(x - 3, 641); e.L(x + 3, 630);
                e.stroke(0xe85a62, 3.0, 0.50 * m);
            }
        }
    }
    // Match Parts::features eye geometry + gentle indignant brow/lid furrow
    for (int sign : {-1, 1}) {
        double x0 = sign < 0 ? 427.3 : 676.2;
        double k = sign < 0 ? 1 : -1;
        for (auto c : {e.c, t.c}) {
            CGContextSaveGState(c);
            CGContextTranslateCTM(c, x0, 0);
            CGContextScaleCTM(c, k, 1);
        }
        double b = sat(a.close), open = 1 - b, go = k * a.gaze * 8.3, high = a.wake * 10.0;
        double top = mix(511 - high + 7.0 * fw, 566, b);
        double bottom = mix(615 - 3.0 * fw, 566, b);
        double side = go + 1, rx = 48 * (1 - 0.075 * b), mid = (top + bottom) * 0.5;
        double tail = top + 17 - 26 * b - 5.0 * fw * open;
        double inner = top - 5 + 14.0 * fw * open;
        if (b < 0.998) {
            CGContextSaveGState(e.c);
            auto iris = [&]() {
                e.M(side - rx, top - 11);
                e.B(side - rx - 5, mid + 11 * open, side - 28, bottom, side, bottom);
                e.B(side + 31, bottom, side + rx + 5, mid + 12 * open, side + rx, top - 11);
                e.Z();
            };
            e.M(-85, tail); e.Q(-24, top - 3 + 9 * b + 3 * fw * open, 72, inner);
            e.L(86, 657); e.L(-85, 657); e.Z(); CGContextClip(e.c);
            iris(); e.fill(0xc2dbda);
            CGContextSaveGState(e.c); iris(); CGContextClip(e.c);
            double h = 551;
            e.M(-75, 437); e.L(-75, h + 34); e.Q(0, h - 21, 73, h + 32); e.L(80, 429); e.Z();
            e.fill(0xe8758b);
            e.M(-84, top); e.Q(0, top - 10, 74, top); e.L(74, top + 15); e.Q(0, top + 5, -84, top + 19); e.Z();
            e.fill(0x861c43, 0.1 * open);
            CGContextRestoreGState(e.c);
            iris(); e.stroke(0x261412, 6 * min(1.0, open * 3));
            CGContextRestoreGState(e.c);
        }
        double ax = mix(-80, -55, b), az = mix(69, 54, b), w = mix(27, 6, b);
        double ctrl = mix(top - 9 + 4 * fw, top + 15, b), end = mix(inner, top - 6, b);
        t.M(ax, tail); t.Q(-26, ctrl, az, end);
        t.L(az - 7, end - w * 0.74); t.Q(-22, ctrl - w * 1.36, ax - 9 * open, tail - w * 0.78); t.Z();
        t.fill(0x33201c); t.M(ax, tail); t.Q(-26, ctrl, az, end); t.stroke(0x211211, 4.2);
        if (open > 0.01) {
            t.M(ax - 9 * open, tail - w * 0.78); t.Q(-22, ctrl - w * 1.36, az - 7, end - w * 0.74);
            t.stroke(0x221411, 4.6, open);
            t.M(ax - 1, tail - w * 0.56); t.L(ax + 8 * open, tail + 11 * open); t.L(ax + 20 * open, tail - 6 * open);
            t.stroke(0x251411, 5, open);
            CGContextSaveGState(t.c);
            CGContextSetBlendMode(t.c, kCGBlendModeDestinationOut);
            t.M(ax - 5, tail - w * 0.72 + 3); t.Q(-53, ctrl - w * 0.66, -8, top - w + 3);
            t.L(-12, top - 5); t.Q(-53, top + 8, ax + 3, tail - 3); t.Z();
            t.fill(0x000000, open * 0.83);
            CGContextRestoreGState(t.c);
        }
        // Cute furrowed brow over the bangs (inner end down, outer end gently raised)
        double brow = 355 - high * 0.98 - 6.5 * a.gaze * k + 6 * b;
        t.M(-77, brow + 35 - 11.0 * fw);
        t.Q(-15, brow + 3 + 14.0 * fw, 54, brow + 45.0 * fw);
        t.stroke(0x2d1b17, mix(4.8, 6.3, fw));
        // Upper crease echoes the gentle frown
        double h = 466 - high * 0.75 + b * 5;
        t.M(-29, h + 9 - 4.0 * fw); t.Q(2, h - 2 + 5.0 * fw, 34, h + 13.0 * fw);
        t.stroke(0x321e1b, 5.2, 1 - b * 0.85);
        for (auto c : {e.c, t.c}) CGContextRestoreGState(c);
    }
}

// Shared expressive options for v0.0.30 interactive actions (A06–A11).
// Existing A01..A05 code paths remain 100% untouched.
struct ExprOpts {
    double closeL = 0, closeR = 0;
    double eyeLiftL = 0, eyeLiftR = 0;
    double sparkleL = 0, sparkleR = 0;
    double eyeWide = 0;
    double lidInner = 0, lidTail = 0;
    double browInner = 0, browOuter = 0, browWidth = 4.8;
    double smileAmt = 0;
    int mouthMode = 0;      // 0=smile, 1=surprised 'o', 2=shy tiny curve, 3=chibi shout 'Д'
    double mouthAmt = 0;
    double blushAmt = 0, blushShiftX = 0;
    bool blushHashes = true;
    int blushColor = 0xff666b;
    double puff = 0, blushBoost = 0, sheen = 0;
    bool neutral = false;
};

void interactiveFeatures(Parts &p, const Pose &a, const ExprOpts &o) {
    if (o.neutral) {
        p.features(a.close, a.gaze, a.wake, a.smile, a.fx * abs(a.dir));
        return;
    }
    p.eye.clear(); p.trim.clear();
    Art e(p.eye), t(p.trim);

    // 1. Mouth (smooth blend from/to neutral smile)
    double m = sat(o.mouthAmt);
    if (o.mouthMode == 1 && m > 0.02) {
        // Surprised cute small rounded 'o'
        if (m < 0.35) {
            double k = 1.0 - m / 0.35;
            e.M(mix(546, 530, k), mix(630, 626, k));
            e.B(mix(550, 539, k), mix(636, 641, k), mix(560, 565, k), mix(636, 648, k), mix(564, 580, k), mix(630, 625, k));
            e.stroke(0x261614, 5.7, k);
        }
        double r = sat((m - 0.12) / 0.88);
        if (r > 0.01) {
            double rx = 12.5 * r + 2.0, ry = 15.0 * r + 2.0;
            e.oval(555, 631, rx, ry, 0xe87b86, r);
            e.oval(555, 636, rx * 0.72, ry * 0.50, 0xf6a8b0, 0.85 * r);
            CGContextSetRGBStrokeColor(e.c, 0x26 / 255.0, 0x16 / 255.0, 0x14 / 255.0, r);
            CGContextSetLineWidth(e.c, 5.4);
            CGContextStrokeEllipseInRect(e.c, CGRectMake(555 - rx, 631 - ry, 2 * rx, 2 * ry));
        }
    } else if (o.mouthMode == 2 && m > 0.02) {
        // Tiny bashful shy curve
        e.M(mix(530, 543, m), mix(626, 629, m));
        e.B(mix(539, 549, m), mix(641, 637, m), mix(565, 561, m), mix(648, 637, m), mix(580, 567, m), mix(625, 629, m));
        e.stroke(0x261614, 5.5);
    } else if (o.mouthMode == 3 && m > 0.02) {
        // Cute chibi shouting protest arch 'Д'
        if (m < 0.30) {
            double k = 1.0 - m / 0.30;
            e.M(530, 626); e.B(539, 641, 565, 648, 580, 625); e.stroke(0x261614, 5.7, k);
        }
        double r = sat((m - 0.10) / 0.90);
        if (r > 0.01) {
            double hw = 28.0 * r + 6.0, hh = 25.0 * r + 5.0, cy = 636.0;
            auto shape = [&]() {
                e.M(555 - hw, cy + hh * 0.42);
                e.B(555 - hw * 0.85, cy - hh * 0.92, 555 + hw * 0.85, cy - hh * 0.92, 555 + hw, cy + hh * 0.42);
                e.Q(555, cy + hh * 0.72, 555 - hw, cy + hh * 0.42);
                e.Z();
            };
            shape(); e.fill(0xe47482, r);
            CGContextSaveGState(e.c); shape(); CGContextClip(e.c);
            e.oval(555, cy + hh * 0.48, hw * 0.65, hh * 0.46, 0xf6a4ac, r);
            CGContextRestoreGState(e.c);
            shape(); e.stroke(0x261614, 5.6, r);
        }
    } else {
        double soft = o.smileAmt;
        e.M(530 - 3.0 * soft, 626 - soft * 2.2);
        e.B(539, 641 + soft * 4.5, 565, 648 + soft * 2.5, 580 + 3.0 * soft, 625 - soft * 2.2);
        e.stroke(0x261614, 5.7);
    }

    // 2. Soft blush ovals + optional diagonal blush hash marks on p.eye
    if (o.blushAmt > 0.01) {
        for (int sign : {-1, 1}) {
            double cx = 552 + sign * (157 + o.blushShiftX);
            for (int i = 0; i < 5; i++)
                e.oval(cx, 629, 36 + 4 * i, 15 + 2.2 * i, o.blushColor, 0.068 * o.blushAmt);
            if (o.blushHashes) {
                for (int j = -1; j <= 1; j++) {
                    double x = cx + 15 * j;
                    e.M(x - 3, 639); e.L(x + 3, 628);
                    e.stroke(0xe85a62, 3.0, 0.52 * o.blushAmt);
                }
            }
        }
    }

    // 3. Independent left / right eyes, lashes, happy arcs, sparkles & brows
    for (int sign : {-1, 1}) {
        double x0 = sign < 0 ? 427.3 : 676.2;
        double k = sign < 0 ? 1 : -1;
        for (auto c : {e.c, t.c}) {
            CGContextSaveGState(c);
            CGContextTranslateCTM(c, x0, 0);
            CGContextScaleCTM(c, k, 1);
        }
        double b = sat(sign < 0 ? o.closeL : o.closeR);
        double happy = sat(sign < 0 ? o.eyeLiftL : o.eyeLiftR);
        double sp = sat(sign < 0 ? o.sparkleL : o.sparkleR);
        double open = 1 - b, go = k * a.gaze * 8.3;
        double high = a.wake * 10.0 + o.eyeWide * 14.0;
        double top = mix(511 - high, 566, b);
        double bottom = mix(615 + o.eyeWide * 6.0, 566, b);
        double side = go + 1, rx = (48 + o.eyeWide * 5.0) * (1 - 0.075 * b), mid = (top + bottom) * 0.5;
        double tail = top + 17 - 26 * b + o.lidTail * open;
        double inner = top - 5 + o.lidInner * open;

        if (b < 0.998) {
            CGContextSaveGState(e.c);
            auto iris = [&]() {
                e.M(side - rx, top - 11);
                e.B(side - rx - 5, mid + 11 * open, side - 28, bottom, side, bottom);
                e.B(side + 31, bottom, side + rx + 5, mid + 12 * open, side + rx, top - 11);
                e.Z();
            };
            e.M(-85, tail); e.Q(-24, top - 3 + 9 * b + o.lidInner * 0.25 * open, 72, inner);
            e.L(86, 657); e.L(-85, 657); e.Z(); CGContextClip(e.c);
            iris(); e.fill(0xc2dbda);
            CGContextSaveGState(e.c); iris(); CGContextClip(e.c);
            double h = 551;
            e.M(-75, 437); e.L(-75, h + 34); e.Q(0, h - 21, 73, h + 32); e.L(80, 429); e.Z();
            e.fill(0xe8758b);
            e.M(-84, top); e.Q(0, top - 10, 74, top); e.L(74, top + 15); e.Q(0, top + 5, -84, top + 19); e.Z();
            e.fill(0x861c43, 0.1 * open);
            if (sp > 0.02) {
                e.oval(side - 20, top + 40, 12.5 * sp, 13.5 * sp, 0xffffff, 0.92 * sp * open);
                e.oval(side + 20, bottom - 28, 7.0 * sp, 7.5 * sp, 0xffffff, 0.85 * sp * open);
            }
            CGContextRestoreGState(e.c);
            iris(); e.stroke(0x261412, 6 * min(1.0, open * 3));
            CGContextRestoreGState(e.c);
        }

        // Closed happy smile / wink arc vs normal lash ribbon
        if (happy > 0.55 && b > 0.65) {
            double hAmt = sat((happy - 0.55) / 0.45) * sat((b - 0.65) / 0.35);
            if (hAmt < 0.999) {
                double ax = mix(-80, -55, b), az = mix(69, 54, b), w = mix(27, 6, b);
                double ctrl = mix(top - 9, top + 15, b), end = mix(inner, top - 6, b);
                t.M(ax, tail); t.Q(-26, ctrl, az, end);
                t.L(az - 7, end - w * 0.74); t.Q(-22, ctrl - w * 1.36, ax - 9 * open, tail - w * 0.78); t.Z();
                t.fill(0x33201c, 1 - hAmt);
            }
            double arch = 30.0 * mix(0.65, 1.0, happy);
            t.M(-54, 571);
            t.Q(0, 571 - arch * 1.65, 50, 570);
            t.stroke(0x261412, 7.2, hAmt);
        } else {
            double ax = mix(-80, -55, b), az = mix(69, 54, b), w = mix(27, 6, b);
            double ctrl = mix(top - 9 + o.lidInner * 0.3, top + 15, b), end = mix(inner, top - 6, b);
            t.M(ax, tail); t.Q(-26, ctrl, az, end);
            t.L(az - 7, end - w * 0.74); t.Q(-22, ctrl - w * 1.36, ax - 9 * open, tail - w * 0.78); t.Z();
            t.fill(0x33201c); t.M(ax, tail); t.Q(-26, ctrl, az, end); t.stroke(0x211211, 4.2);
            if (open > 0.01) {
                t.M(ax - 9 * open, tail - w * 0.78); t.Q(-22, ctrl - w * 1.36, az - 7, end - w * 0.74);
                t.stroke(0x221411, 4.6, open);
                t.M(ax - 1, tail - w * 0.56); t.L(ax + 8 * open, tail + 11 * open); t.L(ax + 20 * open, tail - 6 * open);
                t.stroke(0x251411, 5, open);
                CGContextSaveGState(t.c);
                CGContextSetBlendMode(t.c, kCGBlendModeDestinationOut);
                t.M(ax - 5, tail - w * 0.72 + 3); t.Q(-53, ctrl - w * 0.66, -8, top - w + 3);
                t.L(-12, top - 5); t.Q(-53, top + 8, ax + 3, tail - 3); t.Z();
                t.fill(0x000000, open * 0.83);
                CGContextRestoreGState(t.c);
            }
        }

        // Expressive brow over bangs
        double brow = 355 - high * 0.98 - 6.5 * a.gaze * k + 6 * b;
        double bo = o.browOuter, bi = o.browInner;
        // Slightly lift winking brow playfully if asymmetric wink
        if (happy > 0.2 && (o.closeL < 0.2 || o.closeR < 0.2)) {
            bo += -6.0 * happy;
            bi += -4.0 * happy;
        }
        t.M(-77, brow + 35 + bo);
        t.Q(-15, brow + 3 + (bo + bi) * 0.35, 54, brow + bi);
        t.stroke(0x2d1b17, o.browWidth);

        double h = 466 - high * 0.75 + b * 5;
        t.M(-29, h + 9 + bo * 0.22); t.Q(2, h - 2 + (bo + bi) * 0.14, 34, h + bi * 0.28);
        t.stroke(0x321e1b, 5.2, 1 - b * 0.85);
        for (auto c : {e.c, t.c}) CGContextRestoreGState(c);
    }
}

// Unified whole-body interactive pose base for A06–A11 (exact rest at endpoints, planted feet).
struct InteractivePose : Pose {
    ExprOpts expr;
    double hipSpring = 0, shLiftL = 0, shLiftR = 0;
    double leftArm = 0, leftWrist = 0, rightArm = 0, rightWrist = 0;
    double trail = 0, curl = 0, lagY = 0, cloth = 0, swing = 0, bowLag = 0;

    InteractivePose(const string &key, int n, int count) : Pose(0) {
        if (n <= 0 || n >= count - 1) { expr.neutral = true; return; }
        fx = 0.0;
        if (key == "A06") initWink(n);
        else if (key == "A07") initHappySway(n);
        else if (key == "A08") initShy(n);
        else if (key == "A09") initSurprise(n);
        else if (key == "A10") initHeadPet(n);
        else if (key == "A11") initFurious(n);
    }

    void applyBody(double dLean, double dTwist, double dSpine, double dShrug,
                   double dResp, double dDir, double dPitch, double dRoll,
                   double hSpring, double sL, double sR) {
        lean += dLean; twist += dTwist; spine += dSpine; shrug += dShrug; resp += dResp;
        dir += dDir; turn += dTwist + rad(12.0) * dDir;
        socket.x += 17.0 * dLean + 3.2 * dDir;
        socket.y -= dResp;
        pitch += dShrug + dPitch;
        roll += dSpine + dRoll;
        hipSpring = hSpring; shLiftL = sL; shLiftR = sR;
    }

    // A06: 俏皮眨眼歪头 (48f) — single-eye Wink + bright sparkle + playful tilt + cheerful red-sleeve salute
    void initWink(int n) {
        double antic = stay(n, 0, 5, 5, 9);
        double env = stay(n, 6, 12, 33, 44);
        double envLag = stay(n - 1.5, 6, 12, 33, 44);
        double bob = stay(n, 16, 22, 22, 29);
        double bobLag = stay(n - 1.5, 16, 22, 22, 29);
        double settle = stay(n, 38, 42, 42, 47);

        applyBody(
            0.09 * antic - 0.34 * env - 0.08 * bob + 0.04 * settle,
            rad(-1.5 * antic + 6.5 * env + 1.2 * bob - 0.6 * settle),
            rad(1.0 * antic - 4.2 * env - 0.8 * bob + 0.5 * settle),
            rad(-0.8 * antic + 2.2 * env + 1.0 * bob),
            3.5 * antic - 6.5 * env - 3.5 * bob + 1.2 * settle,
            -0.12 * envLag,
            rad(1.8 * antic - 2.5 * env - 1.5 * bob),
            rad(1.6 * antic - 8.5 * envLag - 2.2 * bobLag + 0.8 * settle),
            -1.2 * antic + 3.2 * env + 2.0 * bob,
            -1.5 * antic + 6.0 * env + 2.5 * bob,
            -1.0 * antic + 2.5 * env
        );
        leftArm    = rad(-4.0 * antic + 23.0 * env + 5.5 * bob + 1.0 * settle);
        leftWrist  = rad(-2.5 * antic + 26.0 * envLag + 9.5 * bobLag + 1.0 * settle);
        rightArm   = rad( 3.0 * antic - 13.5 * env - 2.5 * bob - 0.8 * settle);
        rightWrist = rad( 2.0 * antic - 11.0 * envLag - 3.5 * bobLag);

        double wink = stay(n, 7.5, 13.0, 31.5, 38.5);
        expr.closeR = wink;
        expr.eyeLiftR = wink;
        expr.closeL = 0.0;
        expr.sparkleL = stay(n, 7.5, 13.5, 32.0, 39.0);
        expr.smileAmt = 1.65 * env;
        expr.browOuter = -5.0 * env;
        expr.browInner = -3.0 * env;
        expr.blushAmt = 0.80 * env;
        expr.blushBoost = 0.45 * env;
        expr.blushColor = 0xff7c86;
        wake += 0.35 * env;
        gaze += -0.35 * env;

        double ddLean = -0.34 * (envLag - env);
        trail = 22.0 * ddLean; curl = 4.5 * env; lagY = 9.0 * (bob - bobLag);
        swing = 5.0 * env + 4.0 * bobLag; cloth = 11.0 * ddLean; bowLag = 6.5 * (bob - bobLag);
    }

    // A07: 双手开心轻晃 (54f) — joyful ^^ eyes + wide smile + dual arms cheerful rhythm sway
    void initHappySway(int n) {
        double antic = stay(n, 0, 5, 5, 9);
        double env = stay(n, 6, 12, 40, 50);
        double envLag = stay(n - 1.5, 6, 12, 40, 50);
        double sway1 = stay(n, 10, 16, 16, 22);
        double sway2 = stay(n, 20, 26, 26, 32);
        double sway3 = stay(n, 30, 36, 36, 42);
        double sway = sway1 - 1.05 * sway2 + 0.82 * sway3;
        double swayLag = stay(n - 1.4, 10, 16, 16, 22) - 1.05 * stay(n - 1.4, 20, 26, 26, 32) + 0.82 * stay(n - 1.4, 30, 36, 36, 42);
        double bounce = sway1 + sway2 + 0.82 * sway3;
        double bounceLag = stay(n - 1.4, 10, 16, 16, 22) + stay(n - 1.4, 20, 26, 26, 32) + 0.82 * stay(n - 1.4, 30, 36, 36, 42);

        applyBody(
            0.08 * antic + 0.28 * sway,
            rad(-1.2 * antic + 5.2 * sway),
            rad(0.8 * antic + 3.8 * sway),
            rad(-0.8 * antic + 2.4 * env + 1.4 * bounce),
            4.0 * antic - 6.5 * env - 4.2 * bounce,
            0.09 * swayLag,
            rad(1.6 * antic - 2.6 * env - 1.4 * bounce),
            rad(1.2 * antic + 6.4 * swayLag),
            -1.4 * antic + 3.0 * env + 3.4 * bounce,
            -1.5 * antic + 5.0 * env + 2.5 * bounce,
            -1.5 * antic + 5.0 * env + 2.5 * bounce
        );
        leftArm    = rad(-3.5 * antic + 20.5 * env + 5.5 * sway + 2.0 * bounce);
        leftWrist  = rad(-2.5 * antic + 18.0 * envLag + 7.5 * swayLag + 2.0 * bounceLag);
        rightArm   = rad( 3.5 * antic - 20.5 * env + 5.5 * sway - 2.0 * bounce);
        rightWrist = rad( 2.5 * antic - 18.0 * envLag + 7.5 * swayLag - 2.0 * bounceLag);

        double happy = stay(n, 6.5, 12.0, 39.0, 46.5);
        expr.closeL = expr.closeR = happy;
        expr.eyeLiftL = expr.eyeLiftR = happy;
        expr.smileAmt = 2.35 * env;
        expr.browOuter = -7.0 * env;
        expr.browInner = -6.0 * env;
        expr.blushAmt = 0.92 * env;
        expr.blushBoost = 0.55 * env;
        expr.blushColor = 0xff7582;

        double ddLean = 0.28 * (swayLag - sway);
        trail = 24.0 * ddLean; curl = 5.5 * env + 3.5 * bounceLag;
        lagY = 9.5 * (bounce - bounceLag); swing = 5.5 * env + 4.5 * bounceLag;
        cloth = 12.0 * ddLean; bowLag = 7.0 * (bounce - bounceLag);
    }

    // A08: 小害羞低头脸红 (56f) — head ducks down, averted gaze, upturned shy brows, deep blush, inward arms
    void initShy(int n) {
        double antic = stay(n, 0, 5, 5, 9);
        double env = stay(n, 6, 14, 41, 52);
        double envLag = stay(n - 1.6, 6, 14, 41, 52);
        double fig1 = stay(n, 16, 22, 22, 28);
        double fig2 = stay(n, 28, 34, 34, 40);
        double fidget = fig1 - 0.85 * fig2;
        double fidgetLag = stay(n - 1.5, 16, 22, 22, 28) - 0.85 * stay(n - 1.5, 28, 34, 34, 40);

        applyBody(
            -0.06 * antic + 0.16 * env + 0.12 * fidget,
            rad(-1.2 * antic + 4.5 * env + 2.2 * fidget),
            rad(-0.8 * antic - 2.6 * env + 1.4 * fidget),
            rad(0.6 * antic - 1.8 * env),
            3.0 * antic + 3.2 * env,
            0.16 * envLag + 0.04 * fidgetLag,
            rad(-1.5 * antic - 7.8 * env - 1.0 * (fig1 + fig2)),
            rad(-1.0 * antic - 5.2 * envLag + 2.2 * fidgetLag),
            -1.0 * antic - 1.2 * env,
            -0.8 * antic + 1.5 * env,
            -0.8 * antic + 1.5 * env
        );
        // Negative leftArm / positive rightArm gently pull both hands INWARD shyly
        leftArm    = rad(-2.0 * antic - 9.0 * env + 3.6 * fidget);
        leftWrist  = rad(-1.5 * antic - 7.5 * envLag + 4.2 * fidgetLag);
        rightArm   = rad( 2.0 * antic + 8.8 * env + 3.4 * fidget);
        rightWrist = rad( 1.5 * antic + 7.2 * envLag + 4.0 * fidgetLag);

        double blink = stay(n, 2.0, 4.5, 5.5, 8.2) + 0.90 * stay(n, 43.0, 45.8, 46.8, 49.5);
        expr.closeL = expr.closeR = blink;
        expr.browInner = -16.0 * env;
        expr.browOuter = +10.0 * env;
        expr.mouthMode = 2;
        expr.mouthAmt = env;
        expr.blushAmt = 1.05 * env;
        expr.blushBoost = 1.00 * env;
        expr.blushColor = 0xff5f70;
        gaze += -0.95 * env;
        wake += -0.22 * env;

        double ddLean = 0.12 * (fidgetLag - fidget);
        trail = 16.0 * ddLean; curl = 2.8 * env; lagY = 4.0 * (fidget - fidgetLag);
        swing = 2.8 * env + 2.5 * fabs(fidgetLag); cloth = 8.0 * ddLean; bowLag = 3.5 * (fidget - fidgetLag);
    }

    // A09: 惊喜小跳眨眼 (46f) — crisp pop up, lifted brows, wide sparkling eyes, rounded 'o' -> smile
    void initSurprise(int n) {
        double dip = stay(n, 0, 3, 3, 6);
        double pop = stay(n, 3, 8, 17, 29);
        double popLag = stay(n - 1.3, 3, 8, 17, 29);
        double happy = stay(n, 20, 27, 34, 44);
        double happyLag = stay(n - 1.2, 20, 27, 34, 44);

        applyBody(
            0.05 * dip - 0.12 * pop + 0.10 * happy,
            rad(-1.5 * dip + 2.5 * pop - 2.2 * happy),
            rad(-1.2 * pop + 2.2 * happy),
            rad(-1.6 * dip + 3.8 * pop),
            5.0 * dip - 10.5 * pop - 3.0 * happy,
            -0.05 * pop + 0.05 * happy,
            rad(2.0 * dip + 3.8 * pop - 1.8 * happy),
            rad(-2.8 * popLag + 3.5 * happyLag),
            -2.0 * dip + 4.8 * pop + 1.8 * happy,
            -2.0 * dip + 5.8 * pop + 2.5 * happy,
            -2.0 * dip + 5.8 * pop + 2.5 * happy
        );
        leftArm    = rad(-4.0 * dip + 22.5 * pop + 12.0 * happy);
        leftWrist  = rad(-3.0 * dip + 19.0 * popLag + 10.0 * happyLag);
        rightArm   = rad( 4.0 * dip - 22.5 * pop - 12.0 * happy);
        rightWrist = rad( 3.0 * dip - 19.0 * popLag - 10.0 * happyLag);

        double blink = stay(n, 20.5, 22.8, 23.8, 26.8);
        expr.closeL = expr.closeR = blink;
        expr.eyeWide = 1.38 * pop;
        expr.sparkleL = expr.sparkleR = sat(pop + 0.75 * happy);
        expr.browInner = -20.0 * pop - 5.0 * happy;
        expr.browOuter = -15.0 * pop - 4.0 * happy;
        if (n < 22) {
            expr.mouthMode = 1;
            expr.mouthAmt = pop;
        } else {
            expr.mouthMode = 0;
            expr.smileAmt = 1.65 * happy;
        }
        expr.blushAmt = 0.72 * sat(pop + happy);
        expr.blushBoost = 0.40 * sat(pop + happy);
        expr.blushColor = 0xff7c88;

        double ddResp = (popLag - pop);
        trail = 18.0 * ddResp; curl = 5.0 * pop + 2.5 * happy;
        lagY = 12.0 * (pop - popLag); swing = 6.0 * popLag + 2.5 * happy;
        cloth = 8.0 * ddResp; bowLag = 8.5 * (pop - popLag);
    }

    // A10: 摸头眯眼享受 (60f) — cozy closed smiling eyes, gentle head tilt up + right/left nuzzle sway
    void initHeadPet(int n) {
        double env = stay(n, 0, 10, 46, 58);
        double envLag = stay(n - 2.0, 0, 10, 46, 58);
        double nuzR = stay(n, 10, 20, 22, 33);
        double nuzL = stay(n, 28, 38, 40, 51);
        double nuz = nuzR - 0.96 * nuzL;
        double nuzLag = stay(n - 2.0, 10, 20, 22, 33) - 0.96 * stay(n - 2.0, 28, 38, 40, 51);
        double pulse = nuzR + nuzL;

        applyBody(
            0.22 * nuz,
            rad(4.2 * nuz),
            rad(2.6 * nuz),
            rad(1.4 * env + 0.8 * pulse),
            -4.2 * env - 2.2 * pulse,
            0.11 * nuzLag,
            rad(5.2 * env + 1.5 * pulse),
            rad(6.2 * nuzLag),
            1.6 * env + 1.2 * pulse,
            2.2 * env,
            2.2 * env
        );
        leftArm    = rad( 6.5 * env + 5.0 * nuz);
        leftWrist  = rad( 6.0 * envLag + 4.5 * nuzLag);
        rightArm   = rad(-6.5 * env + 5.0 * nuz);
        rightWrist = rad(-6.0 * envLag + 4.5 * nuzLag);

        double closeEnv = stay(n, 2, 9, 47, 56);
        expr.closeL = expr.closeR = closeEnv;
        expr.eyeLiftL = expr.eyeLiftR = 0.82 * closeEnv;
        expr.smileAmt = 1.65 * env;
        expr.browInner = -7.0 * env;
        expr.browOuter = +4.0 * env;
        expr.blushAmt = 0.88 * env;
        expr.blushBoost = 0.68 * env;
        expr.blushColor = 0xff8a88;

        double ddLean = 0.22 * (nuzLag - nuz);
        trail = 20.0 * ddLean; curl = 3.2 * env; lagY = 6.0 * (pulse - stay(n - 2.0, 10, 20, 22, 33) - stay(n - 2.0, 28, 38, 40, 51));
        swing = 3.5 * env + 2.5 * fabs(nuzLag); cloth = 10.0 * ddLean; bowLag = 4.5 * (nuz - nuzLag);
    }

    // A11: 超生气抗议 (56f) — 4 rapid alternating tantrum shakes, steep V-brows, extra puff, chibi shout 'Д'
    void initFurious(int n) {
        double antic = stay(n, 0, 4, 4, 8);
        double env = stay(n, 5, 10, 41, 51);
        double s1 = stay(n, 7, 11, 11, 15);
        double s2 = stay(n, 15, 19, 19, 23);
        double s3 = stay(n, 23, 27, 27, 31);
        double s4 = stay(n, 31, 35, 35, 39);
        double alt = s1 - s2 + 0.95 * s3 - 0.90 * s4;
        double sum = s1 + s2 + 0.95 * s3 + 0.90 * s4;
        auto altAt = [](double f) {
            return stay(f, 7, 11, 11, 15) - stay(f, 15, 19, 19, 23)
                 + 0.95 * stay(f, 23, 27, 27, 31) - 0.90 * stay(f, 31, 35, 35, 39);
        };
        auto sumAt = [](double f) {
            return stay(f, 7, 11, 11, 15) + stay(f, 15, 19, 19, 23)
                 + 0.95 * stay(f, 23, 27, 27, 31) + 0.90 * stay(f, 31, 35, 35, 39);
        };
        double altLag = altAt(n - 1.2), sumLag = sumAt(n - 1.2);
        double settle = stay(n, 45, 49, 49, 55);

        applyBody(
            0.12 * antic + 0.30 * alt - 0.05 * settle,
            rad(-2.0 * antic + 5.8 * alt),
            rad(1.2 * antic + 3.8 * alt),
            rad(-1.2 * antic + 3.4 * env + 2.2 * sum),
            5.0 * antic - 8.5 * env - 5.2 * sum + 1.5 * settle,
            0.09 * altLag,
            rad(2.4 * antic - 4.0 * env - 2.4 * sum),
            rad(5.6 * altLag),
            -2.0 * antic + 3.5 * env + 3.6 * sum,
            -2.0 * antic + 5.2 * env + 3.2 * sum,
            -2.0 * antic + 5.2 * env + 3.2 * sum
        );
        // Energetic alternating dual-arm pump/flail (kept inside safe shoulder rotation range)
        leftArm    = rad(-4.5 * antic + 17.5 * env + 7.5 * alt);
        leftWrist  = rad(-3.0 * antic + 16.0 * env + 9.0 * altLag);
        rightArm   = rad( 4.5 * antic - 17.5 * env + 7.5 * alt);
        rightWrist = rad( 3.0 * antic - 16.0 * env + 9.0 * altLag);

        double blink = stay(n, 1.8, 4.0, 4.8, 7.2) + 0.90 * stay(n, 43.0, 45.6, 46.8, 49.8);
        expr.closeL = expr.closeR = blink;
        expr.browInner = +52.0 * env;
        expr.browOuter = -16.0 * env;
        expr.browWidth = mix(4.8, 6.8, env);
        expr.lidInner = +18.0 * env;
        expr.lidTail = -7.0 * env;
        expr.mouthMode = 3;
        expr.mouthAmt = env;
        expr.puff = clamp(1.18 * env + 0.14 * sum, 0.0, 1.32);
        expr.blushAmt = 1.05 * env;
        expr.blushBoost = 1.15 * env;
        expr.blushColor = 0xff626c;
        expr.blushShiftX = 12.0 * env;
        expr.sheen = 0.45 * env;

        double ddLean = 0.30 * (altLag - alt);
        trail = 28.0 * ddLean; curl = 5.5 * env + 4.5 * sumLag;
        lagY = 12.0 * (sum - sumLag); swing = 5.5 * env + 5.5 * sumLag;
        cloth = 13.0 * ddLean; bowLag = 8.5 * (sum - sumLag);
    }

    V fabric(double x, double y) const {
        V q = dress(x, y);
        double side = x - 554.0;
        double skirt = s(820.0, 1130.0, y) * s(1192.0, 1135.0, y);
        double hipMask = s(754.0, 1050.0, y) * s(1188.0, 1040.0, y);
        q.y -= hipSpring * hipMask;
        q.x += skirt * cloth;
        q.x += copysign(swing, side) * s(149.0, 248.0, abs(side)) * s(735.0, 920.0, y) * s(1070.0, 997.0, y);
        double shMaskL = s(495.0, 395.0, x) * s(845.0, 740.0, y);
        double shMaskR = s(612.0, 712.0, x) * s(845.0, 740.0, y);
        q.y -= shLiftL * 0.42 * shMaskL + shLiftR * 0.42 * shMaskR;
        return q;
    }

    V locks(double x, double y) const {
        V q = rear(x, y);
        double w = s(616.0, 1061.0, y);
        q.x += w * (trail + (x < 554.0 ? -1.0 : 1.0) * swing * 0.56);
        q.y += w * (trail * 0.28 - lagY * (x < 554.0 ? 1.0 : 0.85));
        q.x += w * (x < 554.0 ? -curl : curl * 0.90);
        return q;
    }

    V fringeWarp(double x, double y) const {
        if (expr.puff <= 1e-6) return skull(x, y, 1);
        double side = x - 552.0;
        double cheekY = s(550.0, 645.0, y) * s(765.0, 680.0, y);
        double cheekX = s(120.0, 235.0, abs(side));
        double nx = x + copysign(15.0 * expr.puff * cheekY * cheekX, side);
        return skull(nx, y, 1);
    }

    void jawCustom(Raster &r) const {
        double pf = expr.puff, bb = expr.blushBoost;
        if (pf <= 1e-6 && bb <= 1e-6) { jaw(r); return; }
        Brush p(r);
        auto point = [&](double x, double y, double z) { return bone(x, y - 710, z, 0, pitch, roll); };
        auto chin = point(80 * dir, 719 - 4 * sq(dir) + 3.0 * pf, 155);
        auto rim = [&](int i, double u, double y, double first, double second, double h, double z,
                       double puffX, double puffY) {
            double d = i * dir;
            return point(i * (u + first * d + second * d * d + puffX * pf),
                         y + h * d - 2 * sq(d) + puffY * pf, z - 64 * d);
        };
        auto face = [&]() {
            p.m(chin);
            auto l = [&](double u, double y, double a, double b, double k, double z, double px, double py) {
                return rim(-1, u, y, a, b, k, z, px, py);
            };
            auto f = [&](double u, double y, double a, double b, double k, double z, double px, double py) {
                return rim(1, u, y, a, b, k, z, px, py);
            };
            p.b(l(87, 719, 54, -4, 0, 141, 10, 4),
                l(196, 711, 16, -6, 6, 98, 22, 7),
                l(213, 661, 16, 2, 7, 77, 32, 3));
            p.b(l(229, 619, 19, 4, 12, 78, 30, -1),
                l(224, 564, 23, 12, 8, 104, 14, 0),
                l(235, 475, 22, 10, 3, 91, 0, 0));
            p.b(l(235, 226, 4, 0, 1, 30, 0, 0),
                f(232, 234, 4, 0, 1, 30, 0, 0),
                f(235, 475, 22, 10, 3, 91, 0, 0));
            p.b(f(224, 564, 23, 12, 8, 104, 14, 0),
                f(229, 619, 19, 4, 12, 78, 30, -1),
                f(213, 661, 16, 2, 7, 77, 32, 3));
            p.b(f(196, 711, 16, -6, 6, 98, 22, 7),
                f(87, 719, 54, -4, 0, 141, 10, 4), chin);
            p.Z();
        };
        face(); p.fill(0xffe9e1);
        CGContextSaveGState(p.c); face(); CGContextClip(p.c);
        for (int j = 1; j < 9; j++) { face(); p.stroke(0xeaa897, 6 + j * 6, 0.056); }
        for (int i : {-1, 1}) {
            auto b = surface(i * (158 + 14 * pf), 632 + 3 * pf);
            double k = 1.0 - 0.32 * i * dir;
            double grow = 1.0 + 0.36 * max(pf, bb * 0.85);
            for (int j = 1; j <= 6; j++)
                p.oval(b.x, b.y, (24 + 5 * j) * k * grow, (11 + 2 * j) * grow, expr.blushColor, 0.052 + 0.022 * bb);
            p.oval(b.x, b.y, 30 * k * grow, 13.5 * grow, expr.blushColor, 0.25 + 0.22 * bb);
            if (expr.sheen > 0.01) {
                p.oval(b.x + i * 24 * pf, b.y - 10 * pf, 12.5 * pf, 7 * pf, 0xfff8f5, expr.sheen);
            }
        }
        CGContextRestoreGState(p.c);
        face(); p.stroke(0x321e19, 5.8);
    }
};

// Vector food props drawn in 4x supersampled rig coordinates via Pose::Brush.
void drawDaifuku(Raster &r, double x, double y, double ang, double scale, double alpha) {
    if (alpha <= 0.01 || scale <= 0.05) return;
    Pose::Brush b(r);
    CGContextSaveGState(b.c);
    CGContextTranslateCTM(b.c, x, y);
    CGContextRotateCTM(b.c, ang);
    CGContextScaleCTM(b.c, scale, scale);
    // Soft plump snowy-white mochi body
    auto mochi = [&]() {
        b.M(-38, 12);
        b.B(-44, -22, -22, -38, 0, -34);
        b.B(24, -38, 44, -22, 38, 12);
        b.B(30, 32, -30, 32, -38, 12);
        b.Z();
    };
    mochi(); b.fill(0xfffaf6, alpha);
    CGContextSaveGState(b.c); mochi(); CGContextClip(b.c);
    b.oval(0, 26, 46, 20, 0xebd0c8, 0.52 * alpha);
    b.oval(-14, -14, 14, 8, 0xffffff, 0.65 * alpha);
    CGContextRestoreGState(b.c);
    mochi(); b.stroke(0x3a1e1a, 4.6, alpha);
    // Cute red strawberry peeking out the top of the daifuku
    auto berry = [&]() {
        b.M(-16, -24);
        b.B(-20, -48, 0, -64, 16, -42);
        b.B(20, -30, 14, -18, 0, -18);
        b.B(-10, -18, -14, -20, -16, -24);
        b.Z();
    };
    berry(); b.fill(0xea4959, alpha);
    CGContextSaveGState(b.c); berry(); CGContextClip(b.c);
    b.oval(6, -24, 18, 12, 0xb82436, 0.35 * alpha);
    b.oval(-6, -42, 6, 4, 0xffb2bc, 0.72 * alpha);
    CGContextRestoreGState(b.c);
    berry(); b.stroke(0x3a1e1a, 4.2, alpha);
    // Tiny pale strawberry seeds
    for (auto [sx, sy] : initializer_list<pair<double, double>>{{-5, -31}, {5, -35}, {0, -46}, {9, -26}})
        b.oval(sx, sy, 2.0, 2.6, 0xffe4b8, 0.90 * alpha);
    // Two fresh green leaves at the crown
    b.M(0, -54); b.Q(-16, -66, -20, -50); b.Q(-8, -48, 0, -54); b.Z();
    b.fill(0x5fa664, alpha); b.stroke(0x2f4d30, 2.6, alpha);
    b.M(0, -54); b.Q(16, -66, 20, -50); b.Q(8, -48, 0, -54); b.Z();
    b.fill(0x6db870, alpha); b.stroke(0x2f4d30, 2.6, alpha);
    CGContextRestoreGState(b.c);
}

void drawDango(Raster &r, double x, double y, double ang, double scale, double alpha, int balls) {
    if (alpha <= 0.01 || scale <= 0.05 || balls <= 0) return;
    Pose::Brush b(r);
    CGContextSaveGState(b.c);
    CGContextTranslateCTM(b.c, x, y);
    CGContextRotateCTM(b.c, ang);
    CGContextScaleCTM(b.c, scale, scale);
    // Bamboo skewer
    b.M(0, 48); b.L(0, -96);
    b.stroke(0x4a2c1c, 9.0, alpha);
    b.M(0, 48); b.L(0, -96);
    b.stroke(0xd8a872, 4.6, alpha);
    // Top-down colors: sakura pink, snowy white, matcha green (bottom stays on stick)
    const int colors[3] = {0x9ad08d, 0xfffaf4, 0xf8a5b8};
    const int shades[3] = {0x74aa69, 0xe8d4cc, 0xd87c94};
    for (int i = 0; i < min(3, balls); i++) {
        // Draw bottom green first, then white, then pink at tip (indices 0,1,2 -> y=10, -24, -58)
        double cy = 10.0 - i * 33.0;
        double rx = 21.0, ry = 19.0;
        b.oval(0, cy, rx, ry, colors[i], alpha);
        b.oval(2, cy + 7, rx * 0.72, ry * 0.45, shades[i], 0.42 * alpha);
        b.oval(-7, cy - 6, 6.5, 4.5, 0xffffff, 0.72 * alpha);
        CGContextSetRGBStrokeColor(b.c, 0x3a / 255.0, 0x1e / 255.0, 0x1a / 255.0, alpha);
        CGContextSetLineWidth(b.c, 4.2);
        CGContextStrokeEllipseInRect(b.c, CGRectMake(-rx, cy - ry, 2 * rx, 2 * ry));
    }
    CGContextRestoreGState(b.c);
}

// Red-orange foil chip packet & golden ridged crisps matching the plush look's snack style.
void drawChipBagBack(Raster &r, double x, double y, double ang, double scale, double alpha) {
    if (alpha <= 0.01 || scale <= 0.05) return;
    Pose::Brush b(r);
    CGContextSaveGState(b.c);
    CGContextTranslateCTM(b.c, x, y);
    CGContextRotateCTM(b.c, ang);
    CGContextScaleCTM(b.c, scale, scale);
    // Dark inner pouch mouth cavity & gold rear rim.
    b.M(-68, -76);
    b.Q(0, -90, 68, -76);
    b.L(72, -32);
    b.Q(0, -24, -72, -32);
    b.Z();
    b.fill(0x522112, alpha);
    b.M(-68, -76);
    b.Q(0, -90, 68, -76);
    b.stroke(0xffdf7c, 7.5, alpha);
    b.M(-69, -79);
    b.Q(0, -93, 69, -79);
    b.stroke(0x3a1e1a, 4.2, alpha);
    CGContextRestoreGState(b.c);
}

void drawChipBagFront(Raster &r, double x, double y, double ang, double scale, double alpha) {
    if (alpha <= 0.01 || scale <= 0.05) return;
    Pose::Brush b(r);
    CGContextSaveGState(b.c);
    CGContextTranslateCTM(b.c, x, y);
    CGContextRotateCTM(b.c, ang);
    CGContextScaleCTM(b.c, scale, scale);
    auto bagShape = [&]() {
        b.M(-66, -62);
        b.Q(0, -48, 66, -62);
        b.B(76, -12, 74, 34, 70, 74);
        b.L(-70, 74);
        b.B(-74, 34, -76, -12, -66, -62);
        b.Z();
    };
    bagShape(); b.fill(0xdd3628, alpha);
    CGContextSaveGState(b.c); bagShape(); CGContextClip(b.c);
    // Warm crimson bottom gradient & orange lower band.
    b.M(-84, 18); b.Q(0, 32, 84, 18); b.L(84, 82); b.L(-84, 82); b.Z();
    b.fill(0xf78624, alpha);
    b.M(-84, 52); b.L(84, 52); b.L(84, 84); b.L(-84, 84); b.Z();
    b.fill(0xfdc03a, alpha);
    // Gold front lip highlight stripe.
    b.M(-80, -64); b.Q(0, -48, 80, -64); b.L(80, -46); b.Q(0, -32, -80, -46); b.Z();
    b.fill(0xffcf50, alpha);
    b.M(-78, -45); b.Q(0, -31, 78, -45); b.stroke(0xfff1a4, 3.0, alpha);
    b.M(-78, 52); b.L(78, 52); b.stroke(0xfff1a4, 3.0, alpha);
    // Glossy foil highlight bands.
    b.M(-48, -48); b.B(-32, -4, -36, 22, -44, 54); b.stroke(0xffffff, 8.0, 0.16 * alpha);
    b.M(42, -42); b.B(34, 0, 36, 26, 44, 54); b.stroke(0x7c1524, 9.0, 0.16 * alpha);
    // Center cream emblem with two golden chips.
    b.oval(0, -4, 48, 36, 0xffd760, alpha);
    b.oval(0, -4, 42, 31, 0xfff7cc, alpha);
    for (int i = 0; i < 2; i++) {
        CGContextSaveGState(b.c);
        CGContextTranslateCTM(b.c, i ? 14 : -14, i ? 2 : -8);
        CGContextRotateCTM(b.c, i ? -0.45 : 0.42);
        b.oval(0, 0, 22, 15, 0xffbe2f, alpha);
        b.M(-14, -7); b.L(-14, 7); b.M(-4, -12); b.L(-4, 12);
        b.M(6, -12); b.L(6, 12); b.M(14, -6); b.L(14, 6);
        b.stroke(0xd87b16, 2.5, 0.65 * alpha);
        CGContextSetRGBStrokeColor(b.c, 0xa8 / 255.0, 0x4b / 255.0, 0x14 / 255.0, alpha);
        CGContextSetLineWidth(b.c, 2.8);
        CGContextStrokeEllipseInRect(b.c, CGRectMake(-22, -15, 44, 30));
        CGContextRestoreGState(b.c);
    }
    CGContextRestoreGState(b.c);
    bagShape(); b.stroke(0x3a1e1a, 4.8, alpha);
    // Soft bottom crimp teeth ticks.
    for (int k = -6; k <= 6; k++) {
        b.M(k * 10, 62); b.L(k * 10, 72); b.stroke(0xd68416, 2.2, 0.72 * alpha);
    }
    CGContextRestoreGState(b.c);
}

void drawCrisp(Raster &r, double x, double y, double ang, double scale, double alpha, double bitten) {
    if (alpha <= 0.01 || scale <= 0.05) return;
    Pose::Brush b(r);
    CGContextSaveGState(b.c);
    CGContextTranslateCTM(b.c, x, y);
    CGContextRotateCTM(b.c, ang);
    CGContextScaleCTM(b.c, scale, scale);
    auto shape = [&]() {
        if (bitten < 0.15) {
            b.M(-34, -4);
            b.B(-32, -26, 28, -28, 34, -4);
            b.B(36, 20, -28, 24, -34, -4);
            b.Z();
        } else {
            // Bite notch carved from upper-right edge.
            b.M(-34, -4);
            b.B(-30, -26, 4, -28, 12, -14);
            b.B(8, -2, 16, 8, 28, 4);
            b.B(24, 22, -28, 24, -34, -4);
            b.Z();
        }
    };
    shape(); b.fill(0xffc940, alpha);
    CGContextSaveGState(b.c); shape(); CGContextClip(b.c);
    b.oval(-6, 12, 34, 16, 0xee9620, 0.45 * alpha);
    for (int i = -2; i <= 2; i++) {
        double rx = i * 12;
        b.M(rx - 3, -24); b.Q(rx + 2, 0, rx - 3, 24);
        b.stroke(0xda7e1a, 3.0, 0.50 * alpha);
        b.M(rx + 2, -24); b.Q(rx + 7, 0, rx + 2, 24);
        b.stroke(0xffe88c, 2.4, 0.52 * alpha);
    }
    CGContextRestoreGState(b.c);
    shape(); b.stroke(0x6e3510, 4.2, alpha);
    CGContextRestoreGState(b.c);
}

void drawChipCrumbs(Raster &r, double mx, double my, double t, int chipIdx) {
    if (t < 0.0 || t > 1.0) return;
    Pose::Brush b(r);
    for (int i = 0; i < 5; i++) {
        double u = (t - 0.05 * i) / 0.72;
        if (u <= 0.0 || u >= 1.0) continue;
        double side = ((i + chipIdx) % 2) ? 1.0 : -1.0;
        double x = mx + side * (16.0 + (42.0 + 10.0 * i) * u);
        double y = my - (24.0 + 8.0 * i) * u + 128.0 * u * u;
        double rad = (4.2 + 0.9 * (i % 3)) * (1.0 - s(0.45, 1.0, u));
        double alpha = s(0.0, 0.14, u) * s(1.0, 0.55, u);
        b.oval(x, y, rad, rad * 0.85, (i % 2) ? 0xfcc84a : 0xd47d20, alpha);
    }
}

// Single-mesh continuous Bezier-spine arm painter for E01/E02/E03.
// Keeps DualSleeves::leftFree and rightFree 100% uncut (zero upper/forearm seam, zero elbow line).
struct FoodSleeves {
    const DualSleeves &ds;
    struct ArmPt { double x, y; };
    struct SpineSample { double x, y, tx, ty, nx, ny, kappa; };

    FoodSleeves(const DualSleeves &base) : ds(base) {}

    void paintUnifiedArm(Raster &r, int side, const function<V(double, double)> &fabricFn,
                         double activeBlend, double handX, double handY,
                         double elbowX, double elbowY, double shBias,
                         const function<void(double, double, double)> &drawProp,
                         bool drawThumbPinch = false) const {
        bool isRight = (side > 0);
        const Img &freeImg = isRight ? ds.rightFree : ds.leftFree;
        int bx0 = isRight ? 660 : 200, bx1 = isRight ? 902 : 450;
        double sx0 = isRight ? 696.0 : 412.0, sy0 = 774.0;
        double hx0 = isRight ? 834.0 : 276.0, hy0 = 986.0;

        V sV = fabricFn(sx0, sy0);
        V hV = fabricFn(hx0, hy0);
        double vx0 = hV.x - sV.x, vy0 = hV.y - sV.y;
        double L0 = max(1e-3, hypot(vx0, vy0));
        double ax0 = vx0 / L0, ay0 = vy0 / L0;
        double nx0 = -ay0, ny0 = ax0;

        double b = clamp(activeBlend, 0.0, 1.0);
        if (b <= 1e-6) {
            drawProp(hV.x + 14.0 * ax0, hV.y + 14.0 * ay0, atan2(ay0, ax0));
            r.draw(freeImg, bx0, 715, bx1, 1055, [&](double x, double y) {
                return fabricFn(x, y);
            }, 3);
            return;
        }

        // Smooth C-infinity cubic Bezier spine: shoulder -> upper arc -> plump elbow -> hand.
        ArmPt p0 = {sV.x, sV.y};
        ArmPt p3 = {mix(hV.x, handX, b), mix(hV.y, handY, b)};
        ArmPt p1Rest = {p0.x + ax0 * (0.34 * L0), p0.y + ay0 * (0.34 * L0)};
        ArmPt p2Rest = {p0.x + ax0 * (0.68 * L0), p0.y + ay0 * (0.68 * L0)};
        double sb = clamp(shBias, 0.0, 0.6);
        ArmPt p1 = {mix(p1Rest.x, mix(p1Rest.x, elbowX, sb), b),
                    mix(p1Rest.y, mix(p1Rest.y, elbowY, sb), b)};
        ArmPt p2 = {mix(p2Rest.x, elbowX, b),
                    mix(p2Rest.y, elbowY, b)};

        // Pre-sample 64 segments into an equal-arc-length lookup table.
        constexpr int NS = 64;
        array<ArmPt, NS + 1> raw;
        array<double, NS + 1> arc;
        arc[0] = 0.0;
        for (int i = 0; i <= NS; i++) {
            double t = i / (double)NS, mt = 1.0 - t;
            raw[i].x = mt*mt*mt*p0.x + 3*mt*mt*t*p1.x + 3*mt*t*t*p2.x + t*t*t*p3.x;
            raw[i].y = mt*mt*mt*p0.y + 3*mt*mt*t*p1.y + 3*mt*t*t*p2.y + t*t*t*p3.y;
            if (i > 0) arc[i] = arc[i - 1] + hypot(raw[i].x - raw[i - 1].x, raw[i].y - raw[i - 1].y);
        }
        double totalLen = max(1.0, arc[NS]);
        array<SpineSample, NS + 1> lut;
        for (int i = 0; i <= NS; i++) {
            double sTarget = totalLen * (i / (double)NS);
            int k = 0;
            while (k < NS - 1 && arc[k + 1] < sTarget) k++;
            double seg = max(1e-6, arc[k + 1] - arc[k]);
            double f = clamp((sTarget - arc[k]) / seg, 0.0, 1.0);
            lut[i].x = mix(raw[k].x, raw[k + 1].x, f);
            lut[i].y = mix(raw[k].y, raw[k + 1].y, f);
        }
        double dsLen = totalLen / (double)NS;
        for (int i = 0; i <= NS; i++) {
            int i0 = max(0, i - 1), i1 = min(NS, i + 1);
            double dx = lut[i1].x - lut[i0].x, dy = lut[i1].y - lut[i0].y;
            double l = max(1e-6, hypot(dx, dy));
            lut[i].tx = dx / l; lut[i].ty = dy / l;
            lut[i].nx = -lut[i].ty; lut[i].ny = lut[i].tx;
        }
        for (int i = 0; i <= NS; i++) {
            int i0 = max(0, i - 1), i1 = min(NS, i + 1);
            double span = max(1e-6, (i1 - i0) * dsLen);
            double dtx = lut[i1].tx - lut[i0].tx, dty = lut[i1].ty - lut[i0].ty;
            lut[i].kappa = (dtx * lut[i].nx + dty * lut[i].ny) / span;
        }
        auto spineAt = [&](double u) -> SpineSample {
            double uu = clamp(u, 0.0, 1.0) * NS;
            int idx = min(NS - 1, max(0, (int)uu));
            double f = uu - idx;
            const auto &a = lut[idx], &c = lut[idx + 1];
            double tx = mix(a.tx, c.tx, f), ty = mix(a.ty, c.ty, f);
            double tl = max(1e-6, hypot(tx, ty)); tx /= tl; ty /= tl;
            return {mix(a.x, c.x, f), mix(a.y, c.y, f), tx, ty, -ty, tx, mix(a.kappa, c.kappa, f)};
        };

        // Draw prop strictly locked to hand fingertip behind the uncut sleeve & hand.
        SpineSample tip = lut[NS];
        double tipX = tip.x + 15.0 * tip.tx;
        double tipY = tip.y + 15.0 * tip.ty;
        drawProp(tipX, tipY, atan2(tip.ty, tip.tx));

        // Warp the entire uncut sleeve mesh smoothly along the equal-arc-length spine.
        double t0x = lut[0].tx, t0y = lut[0].ty;
        r.draw(freeImg, bx0, 715, bx1, 1055, [&](double x, double y) {
            V v = fabricFn(x, y);
            double rx = v.x - sV.x, ry = v.y - sV.y;
            double la = rx * ax0 + ry * ay0;
            double lp = rx * nx0 + ry * ny0;
            if (la <= 0.0) {
                double w = s(-34.0, 0.0, la);
                double tx = mix(ax0, t0x, w), ty = mix(ay0, t0y, w);
                double tl = max(1e-6, hypot(tx, ty)); tx /= tl; ty /= tl;
                double nx = -ty, ny = tx;
                return V{sV.x + la * tx + lp * nx, sV.y + la * ty + lp * ny, v.z};
            }
            if (la >= L0) {
                double ext = la - L0;
                return V{tip.x + ext * tip.tx + lp * tip.nx,
                         tip.y + ext * tip.ty + lp * tip.ny, v.z};
            }
            SpineSample sp = spineAt(la / L0);
            double kLp = sp.kappa * lp;
            double lpEff = lp;
            double shade = 1.0;
            if (kLp > 0.0) {
                // Soft inner-bend compression guarantees |kappa * lpEff| < 0.72 (zero fold/inversion).
                double comp = kLp / (1.0 + kLp / 0.72);
                lpEff = (fabs(sp.kappa) > 1e-6) ? (comp / sp.kappa) : lp;
                shade = 1.0 - 0.10 * sat(kLp * 0.85);
            } else if (kLp < 0.0) {
                lpEff = lp / (1.0 + (-kLp) * 0.14);
            }
            return V{sp.x + lpEff * sp.nx, sp.y + lpEff * sp.ny, v.z * shade};
        }, 3);

        // Optional soft warm-skin thumb pad pinching the lower corner of a held crisp.
        if (drawThumbPinch) {
            Pose::Brush h(r);
            CGContextSaveGState(h.c);
            CGContextTranslateCTM(h.c, tipX - 5.0 * tip.tx + 2.0 * tip.nx, tipY - 5.0 * tip.ty + 2.0 * tip.ny);
            CGContextRotateCTM(h.c, atan2(tip.ty, tip.tx));
            h.oval(0, 0, 10.5, 8.2, 0xffebe3, 0.96);
            CGContextSetRGBStrokeColor(h.c, 0x3a / 255.0, 0x1a / 255.0, 0x16 / 255.0, 0.88);
            CGContextSetLineWidth(h.c, 3.8);
            CGContextStrokeEllipseInRect(h.c, CGRectMake(-10.5, -8.2, 21.0, 16.4));
            CGContextRestoreGState(h.c);
        }
    }
};

// Monotone cubic Hermite (Fritsch-Carlson) keyframe evaluator — smooth, zero overshoot.
inline double evalK(double t, initializer_list<pair<double, double>> keys) {
    int m = (int)keys.size();
    if (m <= 0) return 0.0;
    const auto *k = keys.begin();
    if (t <= k[0].first) return k[0].second;
    if (t >= k[m - 1].first) return k[m - 1].second;
    if (m == 2) {
        double u = (t - k[0].first) / max(1e-6, k[1].first - k[0].first);
        return mix(k[0].second, k[1].second, s(0.0, 1.0, u));
    }
    int i = 0;
    while (i < m - 2 && t > k[i + 1].first) i++;
    double h = max(1e-6, k[i + 1].first - k[i].first);
    double d0 = (k[i + 1].second - k[i].second) / h;
    auto slopeAt = [&](int idx) -> double {
        if (idx <= 0) {
            return (k[1].second - k[0].second) / max(1e-6, k[1].first - k[0].first);
        }
        if (idx >= m - 1) {
            return (k[m - 1].second - k[m - 2].second) / max(1e-6, k[m - 1].first - k[m - 2].first);
        }
        double hL = max(1e-6, k[idx].first - k[idx - 1].first);
        double hR = max(1e-6, k[idx + 1].first - k[idx].first);
        double sL = (k[idx].second - k[idx - 1].second) / hL;
        double sR = (k[idx + 1].second - k[idx].second) / hR;
        if (sL * sR <= 0.0) return 0.0;
        double w1 = 2.0 * hR + hL, w2 = hR + 2.0 * hL;
        return (w1 + w2) / (w1 / sL + w2 / sR);
    };
    double m0 = slopeAt(i), m1 = slopeAt(i + 1);
    if (fabs(d0) < 1e-9) { m0 = 0.0; m1 = 0.0; }
    else {
        double a = m0 / d0, b = m1 / d0;
        double sqSum = a * a + b * b;
        if (sqSum > 9.0) {
            double tau = 3.0 / sqrt(sqSum);
            m0 = tau * a * d0;
            m1 = tau * b * d0;
        }
    }
    double u = (t - k[i].first) / h, u2 = u * u, u3 = u2 * u;
    return (2*u3 - 3*u2 + 1) * k[i].second + (u3 - 2*u2 + u) * h * m0
         + (-2*u3 + 3*u2) * k[i + 1].second + (u3 - u2) * h * m1;
}

// Unified frame counts for E01/E02/E03 eating clips (24fps, exact rest at 0 and count-1).
inline int foodCount(const string &key) {
    if (key == "E01") return 156;
    if (key == "E02") return 174;
    return 432; // E03 (18.00s continuous 4-chip narrative)
}

// Unified whole-body choreography for E01「偷吃大福」(156f), E02「大吃特吃」(174f), E03「吃薯片」(432f).
struct FoodPose : Pose {
    double closeL = 0, closeR = 0, eyeLiftL = 0, eyeLiftR = 0;
    double starEyes = 0, browInner = 0, browOuter = 0;
    int mouthMode = 0; // 0=smile, 4=wide eating 'aah!', 5=munching chew curve
    double mouthAmt = 0, smileAmt = 0;
    double puff = 0, blushAmt = 0, blushBoost = 0, crumbs = 0;
    double hipSpring = 0, shLiftL = 0, shLiftR = 0;
    double leftLift = 0, leftTx = 0, leftTy = 0, leftEx = 348.0, leftEy = 882.0, leftShBias = 0.28, leftIdle = 0, leftWrist = 0;
    double rightLift = 0, rightTx = 0, rightTy = 0, rightEx = 762.0, rightEy = 882.0, rightShBias = 0.28, rightIdle = 0, rightWrist = 0;
    double daifukuAlpha = 0, daifukuScale = 1.0, daifukuXOff = 0, daifukuYOff = 0;
    double dangoAlpha = 0, dangoScale = 1.0; int dangoBalls = 3;
    double chipBagAlpha = 0, chipBagScale = 1.0, chipBagX = 612.0, chipBagY = 918.0, chipBagAng = -0.14;
    double crispAlpha = 0, crispScale = 1.0, crispBitten = 0.0, crispX = 0, crispY = 0, crispAng = 0;
    bool thumbPinch = false;
    double chipCrumbT = -1.0;
    int chipIdx = 0;
    double trail = 0, curl = 0, lagY = 0, cloth = 0, swing = 0, bowLag = 0;
    bool neutral = false;

    FoodPose(const string &key, int n) : Pose(0) {
        int end = foodCount(key) - 1;
        if (n <= 0 || n >= end) { neutral = true; return; }
        fx = 0.0;
        if (key == "E01") initSneak(n);
        else if (key == "E03") initChips(n);
        else initFeast(n);
    }

    // E03: 吃薯片 (432f = 18.00s, 24fps) — continuous, varied 4-chip narrative with zero mechanical looping!
    // Constant 3-layer occlusion: bagBack -> leftUnifiedArm (+ locked crisp) -> bagFront -> rightUnifiedArm -> crumbs.
    void initChips(int n) {
        double env = evalK(n, {{0,0}, {16,0.55}, {32,1.0}, {396,1.0}, {416,0.45}, {431,0}});
        double fn = (double)n;

        // Bag stays gently alive: rises, settles, shakes before chip 3, tilts toward left hand for chip 4!
        chipBagAlpha = evalK(fn, {{0,0}, {6,0.45}, {18,1.0}, {404,1.0}, {420,0.35}, {431,0}});
        chipBagScale = mix(0.84, 1.08, env);
        chipBagX = evalK(fn, {
            {0,656}, {22,618}, {46,612}, {132,614}, {152,610},
            {208,612}, {214,620}, {220,602}, {226,614}, {268,612},
            {304,606}, {330,612}, {394,616}, {431,656}
        });
        chipBagY = evalK(fn, {
            {0,1040}, {22,934}, {36,920}, {56,928}, {86,918},
            {112,922}, {144,928}, {170,918}, {208,920},
            {213,908}, {219,928}, {225,914}, {240,928}, {268,918},
            {304,922}, {320,930}, {354,918}, {394,926}, {431,1040}
        });
        chipBagAng = evalK(fn, {
            {0,0.22}, {24,-0.12}, {56,-0.17}, {94,-0.12}, {146,-0.16},
            {208,-0.12}, {213,-0.25}, {219,-0.02}, {225,-0.19}, {242,-0.16},
            {300,-0.14}, {318,-0.24}, {350,-0.16}, {394,-0.10}, {431,0.22}
        });

        // Continuous keyframed LEFT hand (viewer-left red sleeve):
        // Waits right beside left edge of bag (492..504, 868..884) between chips — NEVER drops back to hip mid-snack!
        leftLift = evalK(fn, {
            {0,0}, {16,0.58}, {32,1.0}, {394,1.0}, {414,0.48}, {431,0}
        });
        leftTx = evalK(fn, {
            {0,276}, {22,428}, {36,488},
            // Chip 1: over lip -> dip inside -> draw up -> mouth -> wait beside bag
            {46,536}, {56,596}, {66,574}, {76,554}, {84,548}, {94,548},
            {108,504}, {122,494},
            // Chip 2: overlap directly from beside bag -> dip -> arc opposite -> mouth -> wait higher
            {134,538}, {146,604}, {158,576}, {166,556}, {172,548}, {180,548},
            {194,506}, {208,500},
            // Chip 3: wait while right hand shakes bag -> deeper pick -> star lift -> mouth -> wait
            {222,506}, {232,542}, {242,606}, {254,578}, {262,554}, {268,546}, {276,546},
            {290,502}, {302,496},
            // Chip 4: final tilted-bag scoop -> unhurried lift -> mouth -> settle to waist
            {312,534}, {324,598}, {336,576}, {346,554}, {352,548}, {360,548},
            {382,452}, {404,358}, {431,276}
        });
        leftTy = evalK(fn, {
            {0,986}, {22,922}, {36,876},
            // Chip 1
            {46,818}, {56,892}, {66,808}, {76,726}, {84,672}, {94,674},
            {108,822}, {122,876},
            // Chip 2
            {134,820}, {146,888}, {158,808}, {166,728}, {172,676}, {180,678},
            {194,818}, {208,868},
            // Chip 3 (pause gently watching bag shake at 208..224)
            {222,856}, {232,812}, {242,894}, {254,804}, {262,720}, {268,668}, {276,670},
            {290,822}, {302,874},
            // Chip 4
            {312,816}, {324,892}, {336,806}, {346,726}, {352,674}, {360,676},
            {382,846}, {404,926}, {431,986}
        });
        // Plump outward elbow arc follows hand smoothly with zero pinch!
        leftEx = evalK(fn, {
            {0,322}, {36,368},
            {56,392}, {84,368}, {122,368},
            {146,394}, {172,366}, {208,370},
            {242,396}, {268,366}, {302,368},
            {324,394}, {352,368}, {396,350}, {431,322}
        });
        leftEy = evalK(fn, {
            {0,910}, {36,888},
            {56,884}, {84,818}, {122,886},
            {146,882}, {172,822}, {208,882},
            {242,884}, {268,816}, {302,884},
            {324,884}, {352,820}, {396,896}, {431,910}
        });
        leftShBias = 0.24;

        // Right white-ribbon arm smoothly cradles right side of bag and shakes gently on Beat 3!
        rightLift = evalK(fn, {
            {0,0}, {16,0.55}, {32,1.0}, {394,1.0}, {414,0.45}, {431,0}
        });
        rightTx = chipBagX + 74.0;
        rightTy = chipBagY + 28.0;
        rightEx = evalK(fn, {
            {0,788}, {30,758}, {208,756}, {214,768}, {220,746}, {226,758}, {394,758}, {431,788}
        });
        rightEy = evalK(fn, {
            {0,910}, {30,896}, {213,886}, {219,906}, {225,892}, {394,896}, {431,910}
        });
        rightShBias = 0.26;

        // Varied per-chip crisp lifecycle (alpha, scale, angle, bite notch) & soft crumbs
        auto crispBeat = [&](int idx, double f0, double fRise, double fBite, double fEnd, double sc, double aEnd) {
            if (fn < f0 || fn > fEnd) return;
            chipIdx = idx;
            crispAlpha = stay(fn, f0, f0 + 5.0, fEnd - 4.0, fEnd);
            double p = s(fRise, fBite - 4.0, fn);
            crispAng = mix(-0.18, aEnd, p);
            crispBitten = s(fBite - 1.5, fBite + 3.0, fn);
            crispScale = sc * mix(1.0, 0.56, s(fBite, fEnd - 1.0, fn));
        };
        crispBeat(0,  58,  66,  84,  95, 1.18, -0.22);
        crispBeat(1, 148, 156, 173, 183, 1.08,  0.24);
        crispBeat(2, 244, 252, 268, 279, 1.24, -0.26);
        crispBeat(3, 326, 334, 352, 363, 1.14,  0.18);
        thumbPinch = (crispAlpha > 0.25 && leftLift > 0.5);

        auto crumbBeat = [&](int idx, double fStart, double fLen) {
            if (fn >= fStart && fn <= fStart + fLen) {
                chipIdx = idx;
                chipCrumbT = (fn - fStart) / fLen;
            }
        };
        crumbBeat(0,  84, 28);
        crumbBeat(1, 173, 26);
        crumbBeat(2, 268, 28);
        crumbBeat(3, 352, 30);

        // Varied, overlapping whole-body acting (head tilts opposite across chips, warm continuous smile!)
        double look = evalK(fn, {
            {0,0}, {24,0.35}, {46,0.72}, {58,0.68}, {82,-0.15}, {122,0.10},
            {138,0.52}, {150,0.50}, {172,-0.25}, {206,0.05},
            {218,0.92}, {242,0.88}, {268,-0.22}, {300,0.08},
            {316,0.64}, {328,0.60}, {352,-0.18}, {392,0}, {431,0}
        });
        double sideAlt = evalK(fn, {
            {0,0}, {50,-0.45}, {92,0.35}, {116,-0.22}, {132,0.10},
            {148,0.40}, {178,-0.55}, {204,0.28},
            {218,-0.32}, {244,-0.52}, {276,0.55}, {298,-0.34},
            {320,0.42}, {358,-0.48}, {384,0.32}, {410,0}, {431,0}
        });
        double chew1 = stay(fn, 92, 99, 122, 134);
        double chew2 = stay(fn, 180, 186, 206, 214);
        double chew3 = stay(fn, 276, 282, 300, 310);
        double chew4 = stay(fn, 360, 366, 392, 404);
        double chewEnv = sat(chew1 + chew2 + chew3 + chew4);

        // Relaxed organic chewing bounces (approx 0.55s per soft chew)
        double bounce = chew1 * (0.5 + 0.5 * cos((fn - 98.0) * 0.46))
                      + chew2 * (0.5 + 0.5 * cos((fn - 186.0) * 0.44))
                      + chew3 * (0.5 + 0.5 * cos((fn - 282.0) * 0.48))
                      + chew4 * (0.5 + 0.5 * cos((fn - 366.0) * 0.42));
        double openAah = sat(stay(fn, 74, 80, 86, 92) + stay(fn, 163, 169, 175, 181)
                           + stay(fn, 258, 264, 270, 276) + stay(fn, 342, 348, 354, 360));
        double nod = stay(fn, 394, 404, 407, 418);
        double introStar = stay(fn, 10, 18, 26, 36);
        double bigChipStar = stay(fn, 248, 254, 260, 266);
        double happyEyes = sat(stay(fn, 92, 99, 120, 130)
                             + 0.90 * stay(fn, 180, 187, 203, 211)
                             + stay(fn, 276, 283, 298, 307)
                             + stay(fn, 360, 367, 390, 400));
        double endBlink = stay(fn, 410, 415, 417, 423);

        double dLean = -0.18 * look + 0.20 * sideAlt;
        double dTwist = rad(4.4 * look + 3.4 * sideAlt);
        double dSpine = rad(-2.0 * look + 2.6 * sideAlt);
        double dShrug = rad(2.0 * env + 1.4 * openAah + 1.4 * bounce);
        double dResp = -5.0 * env - 3.2 * bounce + 3.4 * nod;
        double dDir = -0.09 * look + 0.06 * sideAlt;

        lean += dLean; twist += dTwist; spine += dSpine; shrug += dShrug; resp += dResp;
        dir += dDir; turn += dTwist + rad(11.0) * dDir;
        socket.x += 16.0 * dLean + 3.0 * dDir; socket.y -= dResp;
        pitch += dShrug + rad(-3.2 * look - 2.4 * openAah + 1.8 * bounce - 4.4 * nod);
        roll += dSpine + rad(-4.2 * look + 4.4 * sideAlt);
        hipSpring = 2.4 * env + 2.0 * bounce;
        shLiftL = 3.2 * env + 2.0 * openAah;
        shLiftR = 2.6 * env;

        gaze += 0.58 * look;
        starEyes = sat(introStar + bigChipStar);
        closeL = closeR = sat(happyEyes + endBlink);
        eyeLiftL = eyeLiftR = happyEyes;
        browInner = -8.0 * starEyes - 5.0 * happyEyes;
        browOuter = -6.0 * starEyes - 5.0 * happyEyes;
        if (openAah > 0.18) {
            mouthMode = 4; mouthAmt = sat(openAah);
        } else if (chewEnv > 0.15) {
            mouthMode = 5; mouthAmt = chewEnv;
        } else {
            mouthMode = 0; smileAmt = 1.6 * env + 0.9 * nod;
        }
        // Keep warm cozy cheeks across the entire snack session (no reset to cold face between chips!)
        puff = clamp(0.18 * env + 0.72 * chewEnv + 0.24 * bounce, 0.0, 1.18);
        blushAmt = 0.88 * env;
        blushBoost = 0.30 * env + 0.52 * chewEnv;

        trail = 14.0 * dLean + 6.0 * sideAlt;
        curl = 3.8 * env + 2.6 * bounce;
        lagY = 7.0 * (bounce - 0.4 * env);
        swing = 4.0 * env + 3.6 * bounce;
        cloth = 8.0 * dLean;
        bowLag = 5.0 * bounce;
    }

    // E01: 偷吃大福 (156f = 6.50s, 24fps) — look left & right sneakily -> sneak strawberry daifuku to mouth -> puffy happy chew
    void initSneak(int n) {
        double lookL = stay(n, 4, 15, 22, 33);
        double lookR = stay(n, 27, 38, 44, 54);
        double look = lookL - 1.05 * lookR;
        double lookLag = stay(n - 2.4, 4, 15, 22, 33) - 1.05 * stay(n - 2.4, 27, 38, 44, 54);

        double lift = stay(n, 43, 57, 67, 83);
        double popIn = stay(n, 53, 62, 66, 75);
        double chewEnv = stay(n, 70, 79, 124, 138);
        double c1 = stay(n, 75, 83, 84, 93);
        double c2 = stay(n, 92, 100, 101, 110);
        double c3 = stay(n, 109, 117, 118, 127);
        double chew = c1 + 0.92 * c2 + 0.85 * c3;
        double chewLag = stay(n - 2.0, 75, 83, 84, 93) + 0.92 * stay(n - 2.0, 92, 100, 101, 110) + 0.85 * stay(n - 2.0, 109, 117, 118, 127);
        double chewAlt = c1 - 0.95 * c2 + 0.85 * c3;
        double chewAltLag = stay(n - 2.0, 75, 83, 84, 93) - 0.95 * stay(n - 2.0, 92, 100, 101, 110) + 0.85 * stay(n - 2.0, 109, 117, 118, 127);
        double nod = stay(n, 129, 138, 139, 150);

        double dLean = -0.34 * look + 0.16 * lift + 0.22 * chewAlt;
        double dTwist = rad(6.5 * look + 2.5 * lift + 3.5 * chewAlt);
        double dSpine = rad(-2.6 * look + 2.4 * chewAlt);
        double dShrug = rad(-1.2 * (lookL + lookR) + 2.4 * lift + 2.0 * chew);
        double dResp = 4.5 * (lookL + lookR) - 6.0 * lift - 4.0 * chew + 3.0 * nod;
        double dDir = -0.18 * lookLag + 0.05 * chewAltLag;

        lean += dLean; twist += dTwist; spine += dSpine; shrug += dShrug; resp += dResp;
        dir += dDir; turn += dTwist + rad(14.0) * dDir;
        socket.x += 18.0 * dLean + 3.5 * dDir; socket.y -= dResp;
        pitch += dShrug + rad(-3.0 * (lookL + lookR) - 3.0 * lift + 2.2 * chew - 4.5 * nod);
        roll += dSpine + rad(-4.8 * lookLag - 3.0 * lift + 4.8 * chewAltLag);
        hipSpring = -1.5 * (lookL + lookR) + 2.6 * lift + 3.2 * chew;
        shLiftL = 7.0 * lift + 2.0 * chew;
        shLiftR = 2.0 * chew;

        // Viewer-left red arm holds strawberry daifuku quietly then lifts right to mouth
        double showD = stay(n, 30, 42, 66, 72);
        daifukuAlpha = showD;
        daifukuScale = mix(1.38, 0.25, s(61.0, 71.0, (double)n));
        daifukuYOff = -36.0;
        leftLift = lift;
        auto m = surface(0, 628);
        leftTx = m.x - 18.0;
        leftTy = m.y + 42.0;
        leftIdle = rad(8.0 * stay(n, 26, 40, 40, 86));
        leftWrist = rad(10.0 * stay(n, 26, 40, 40, 86));
        rightIdle = rad(-6.0 * stay(n, 40, 56, 80, 128));
        rightWrist = rad(-5.0 * stay(n, 40, 56, 80, 128));

        // Sneaky gaze -> sparkle -> wide 'aah!' -> happy puffy chewing -> innocent blink
        gaze += -0.95 * lookL + 0.95 * lookR;
        starEyes = stay(n, 44, 52, 62, 71);
        double happyBlink = stay(n, 71, 80, 122, 135);
        double endBlink = stay(n, 138, 143, 144, 150);
        closeL = closeR = sat(happyBlink + endBlink);
        eyeLiftL = eyeLiftR = happyBlink;
        browInner = -8.0 * (lookL + lookR) - 10.0 * starEyes - 6.0 * chewEnv;
        browOuter = -4.0 * (lookL + lookR) - 8.0 * starEyes - 6.0 * chewEnv;
        if (popIn > 0.15) {
            mouthMode = 4; mouthAmt = popIn;
        } else if (chewEnv > 0.15) {
            mouthMode = 5; mouthAmt = chewEnv;
        } else {
            mouthMode = 0; smileAmt = 1.0 * lift + 0.8 * nod;
        }
        puff = clamp(0.95 * chewEnv + 0.25 * chew, 0.0, 1.25);
        blushAmt = 0.85 * sat(0.5 * lift + chewEnv);
        blushBoost = 0.72 * chewEnv;

        trail = 20.0 * (dDir - (-0.18 * look));
        curl = 4.5 * chewLag; lagY = 9.0 * (chew - chewLag);
        swing = 4.5 * lift + 5.5 * chewLag; cloth = 10.0 * (dDir - (-0.18 * look));
        bowLag = 6.5 * (chew - chewLag);
    }

    // E02: 大吃特吃 (174f = 7.25s, 24fps) — BOTH hands raised: left strawberry daifuku + right tri-color dango skewer!
    void initFeast(int n) {
        double env = stay(n, 4, 18, 150, 168);
        double b1 = stay(n, 28, 39, 46, 58);   // bite 1: left daifuku
        double b2 = stay(n, 58, 69, 76, 88);   // bite 2: right dango (pink)
        double b3 = stay(n, 88, 99, 106, 118); // bite 3: left finishes daifuku
        double b4 = stay(n, 116, 127, 134, 146); // bite 4: right finishes dango
        double eatAlt = (b1 + b3) - (b2 + b4);
        double eatSum = b1 + b2 + b3 + b4;
        auto sumAt = [](double f) {
            return stay(f, 28, 39, 46, 58) + stay(f, 58, 69, 76, 88)
                 + stay(f, 88, 99, 106, 118) + stay(f, 116, 127, 134, 146);
        };
        double sumLag = sumAt(n - 2.2);
        double chewBounce = stay(n, 45, 53, 54, 62) + stay(n, 75, 83, 84, 92)
                          + stay(n, 105, 113, 114, 122) + stay(n, 133, 141, 142, 150);
        double chewAlt = (stay(n, 45, 53, 54, 62) + stay(n, 105, 113, 114, 122))
                       - (stay(n, 75, 83, 84, 92) + stay(n, 133, 141, 142, 150));

        double dLean = -0.24 * eatAlt + 0.16 * chewAlt;
        double dTwist = rad(4.8 * eatAlt);
        double dSpine = rad(-2.4 * eatAlt + 2.5 * chewAlt);
        double dShrug = rad(2.8 * env + 2.0 * eatSum);
        double dResp = -7.5 * env - 5.5 * eatSum - 3.5 * chewBounce;
        double dDir = -0.09 * eatAlt;

        lean += dLean; twist += dTwist; spine += dSpine; shrug += dShrug; resp += dResp;
        dir += dDir; turn += dTwist + rad(12.0) * dDir;
        socket.x += 17.0 * dLean + 3.0 * dDir; socket.y -= dResp;
        pitch += dShrug + rad(-3.2 * eatSum + 2.4 * chewBounce);
        roll += dSpine + rad(-4.6 * eatAlt + 3.5 * chewAlt);
        hipSpring = 3.2 * env + 3.8 * eatSum + 2.8 * chewBounce;
        shLiftL = 7.0 * (b1 + b3) + 3.0 * env;
        shLiftR = 7.0 * (b2 + b4) + 3.0 * env;

        // Dual raised eating arms alternating smoothly between visible side-show & mouth-bite
        auto m = surface(0, 628);
        double baseL = stay(n, 5, 20, 110, 124);
        double baseR = stay(n, 5, 20, 136, 152);
        leftLift  = clamp(max(0.72 * baseL, b1 + b3), 0.0, 1.0);
        rightLift = clamp(max(0.72 * baseR, b2 + b4), 0.0, 1.0);
        leftTx  = mix(m.x - 168.0, m.x - 18.0, sat(b1 + b3));
        leftTy  = mix(m.y + 112.0, m.y + 42.0, sat(b1 + b3));
        rightTx = mix(m.x + 168.0, m.x + 20.0, sat(b2 + b4));
        rightTy = mix(m.y + 112.0, m.y + 46.0, sat(b2 + b4));
        leftIdle = rad(14.0 * stay(n, 2, 14, 146, 168));
        rightIdle = rad(-14.0 * stay(n, 2, 14, 146, 168));

        // Left strawberry daifuku (halves on bite 1, finishes on bite 3)
        daifukuAlpha = stay(n, 6, 16, 104, 113);
        daifukuScale = (n < 48) ? 1.40 : mix(1.40, 0.96, s(41.0, 51.0, (double)n)) * mix(1.0, 0.18, s(98.0, 110.0, (double)n));
        daifukuYOff = -36.0;

        // Right tri-color dango skewer (3 -> 2 -> 0 balls)
        dangoAlpha = stay(n, 6, 16, 134, 144);
        dangoScale = (n < 128) ? 1.32 : mix(1.32, 0.25, s(128.0, 141.0, (double)n));
        dangoBalls = (n < 76) ? 3 : (n < 131) ? 2 : 1;

        // Starry excited eyes on reveal -> happy ^^ chomp eyes -> bliss blink at end
        starEyes = stay(n, 8, 17, 25, 36);
        double chompHappy = sat(eatSum + 0.85 * chewBounce);
        double endBlink = stay(n, 152, 157, 159, 166);
        closeL = closeR = sat(0.92 * chompHappy + endBlink);
        eyeLiftL = eyeLiftR = chompHappy;
        browInner = -12.0 * starEyes - 6.0 * chompHappy;
        browOuter = -10.0 * starEyes - 6.0 * chompHappy;

        double openAah = stay(n, 32, 39, 43, 50) + stay(n, 62, 69, 73, 80)
                       + stay(n, 92, 99, 103, 110) + stay(n, 120, 127, 131, 138);
        if (openAah > 0.20) {
            mouthMode = 4; mouthAmt = sat(openAah);
        } else if (chewBounce > 0.15) {
            mouthMode = 5; mouthAmt = chewBounce;
        } else {
            mouthMode = 0; smileAmt = 2.0 * env;
        }
        puff = clamp(0.75 * chewBounce + 0.35 * eatSum, 0.0, 1.22);
        blushAmt = 0.95 * env;
        blushBoost = 0.72 * sat(eatSum + chewBounce);
        crumbs = sat(chewBounce);

        trail = 24.0 * (sumLag - eatSum) * 0.4;
        curl = 5.0 * env + 4.0 * sumLag;
        lagY = 10.5 * (eatSum - sumLag);
        swing = 5.0 * env + 5.5 * sumLag;
        cloth = 11.0 * dLean * 0.5;
        bowLag = 7.5 * (eatSum - sumLag);
    }

    V fabric(double x, double y) const {
        V q = dress(x, y);
        double side = x - 554.0;
        double skirt = s(820.0, 1130.0, y) * s(1192.0, 1135.0, y);
        double hipMask = s(754.0, 1050.0, y) * s(1188.0, 1040.0, y);
        q.y -= hipSpring * hipMask;
        q.x += skirt * cloth;
        q.x += copysign(swing, side) * s(149.0, 248.0, abs(side)) * s(735.0, 920.0, y) * s(1070.0, 997.0, y);
        double shMaskL = s(495.0, 395.0, x) * s(845.0, 740.0, y);
        double shMaskR = s(612.0, 712.0, x) * s(845.0, 740.0, y);
        q.y -= shLiftL * 0.42 * shMaskL + shLiftR * 0.42 * shMaskR;
        return q;
    }

    V locks(double x, double y) const {
        V q = rear(x, y);
        double w = s(616.0, 1061.0, y);
        q.x += w * (trail + (x < 554.0 ? -1.0 : 1.0) * swing * 0.56);
        q.y += w * (trail * 0.28 - lagY * (x < 554.0 ? 1.0 : 0.85));
        q.x += w * (x < 554.0 ? -curl : curl * 0.90);
        return q;
    }

    V fringeWarp(double x, double y) const {
        if (puff <= 1e-6) return skull(x, y, 1);
        double side = x - 552.0;
        double cheekY = s(550.0, 645.0, y) * s(765.0, 680.0, y);
        double cheekX = s(120.0, 235.0, abs(side));
        double nx = x + copysign(14.0 * puff * cheekY * cheekX, side);
        return skull(nx, y, 1);
    }

    void jawFood(Raster &r) const {
        if (puff <= 1e-6 && blushBoost <= 1e-6) { jaw(r); return; }
        Brush p(r);
        auto point = [&](double x, double y, double z) { return bone(x, y - 710, z, 0, pitch, roll); };
        auto chin = point(80 * dir, 719 - 4 * sq(dir) + 3.0 * puff, 155);
        auto rim = [&](int i, double u, double y, double first, double second, double h, double z,
                       double puffX, double puffY) {
            double d = i * dir;
            return point(i * (u + first * d + second * d * d + puffX * puff),
                         y + h * d - 2 * sq(d) + puffY * puff, z - 64 * d);
        };
        auto face = [&]() {
            p.m(chin);
            auto l = [&](double u, double y, double a, double b, double k, double z, double px, double py) {
                return rim(-1, u, y, a, b, k, z, px, py);
            };
            auto f = [&](double u, double y, double a, double b, double k, double z, double px, double py) {
                return rim(1, u, y, a, b, k, z, px, py);
            };
            p.b(l(87, 719, 54, -4, 0, 141, 10, 4),
                l(196, 711, 16, -6, 6, 98, 22, 7),
                l(213, 661, 16, 2, 7, 77, 32, 3));
            p.b(l(229, 619, 19, 4, 12, 78, 30, -1),
                l(224, 564, 23, 12, 8, 104, 14, 0),
                l(235, 475, 22, 10, 3, 91, 0, 0));
            p.b(l(235, 226, 4, 0, 1, 30, 0, 0),
                f(232, 234, 4, 0, 1, 30, 0, 0),
                f(235, 475, 22, 10, 3, 91, 0, 0));
            p.b(f(224, 564, 23, 12, 8, 104, 14, 0),
                f(229, 619, 19, 4, 12, 78, 30, -1),
                f(213, 661, 16, 2, 7, 77, 32, 3));
            p.b(f(196, 711, 16, -6, 6, 98, 22, 7),
                f(87, 719, 54, -4, 0, 141, 10, 4), chin);
            p.Z();
        };
        face(); p.fill(0xffe9e1);
        CGContextSaveGState(p.c); face(); CGContextClip(p.c);
        for (int j = 1; j < 9; j++) { face(); p.stroke(0xeaa897, 6 + j * 6, 0.056); }
        for (int i : {-1, 1}) {
            auto b = surface(i * (158 + 12 * puff), 632 + 3 * puff);
            double k = 1.0 - 0.32 * i * dir;
            double grow = 1.0 + 0.34 * max(puff, blushBoost * 0.85);
            for (int j = 1; j <= 6; j++)
                p.oval(b.x, b.y, (24 + 5 * j) * k * grow, (11 + 2 * j) * grow, 0xff7884, 0.055 + 0.020 * blushBoost);
            p.oval(b.x, b.y, 30 * k * grow, 13.5 * grow, 0xff929a, 0.28 + 0.20 * blushBoost);
            if (puff > 0.15) {
                p.oval(b.x + i * 22 * puff, b.y - 10 * puff, 11.5 * puff, 6.5 * puff, 0xfff8f5, 0.40 * puff);
            }
        }
        CGContextRestoreGState(p.c);
        face(); p.stroke(0x321e19, 5.8);
    }
};

void foodFeatures(Parts &p, const FoodPose &a) {
    if (a.neutral) {
        p.features(a.close, a.gaze, a.wake, a.smile, a.fx * abs(a.dir));
        return;
    }
    p.eye.clear(); p.trim.clear();
    Art e(p.eye), t(p.trim);
    double m = sat(a.mouthAmt);
    if (a.mouthMode == 4 && m > 0.02) {
        // Wide cute "aah!" open eating mouth
        double rx = 18.0 * m + 6.0, ry = 19.0 * m + 4.0, cy = 635.0;
        e.oval(555, cy, rx, ry, 0xe46f7f, m);
        e.oval(555, cy + ry * 0.40, rx * 0.68, ry * 0.44, 0xf6a4ad, 0.90 * m);
        CGContextSetRGBStrokeColor(e.c, 0x26 / 255.0, 0x16 / 255.0, 0x14 / 255.0, m);
        CGContextSetLineWidth(e.c, 5.6);
        CGContextStrokeEllipseInRect(e.c, CGRectMake(555 - rx, cy - ry, 2 * rx, 2 * ry));
    } else if (a.mouthMode == 5 && m > 0.02) {
        // Cute happy munching cheek-full curve
        e.M(534, 634); e.Q(546, 623, 555, 634); e.Q(564, 643, 576, 630);
        e.stroke(0x261614, 5.8);
    } else {
        double soft = a.smileAmt;
        e.M(530 - 3.0 * soft, 626 - soft * 2.2);
        e.B(539, 641 + soft * 4.5, 565, 648 + soft * 2.5, 580 + 3.0 * soft, 625 - soft * 2.2);
        e.stroke(0x261614, 5.7);
    }
    if (a.blushAmt > 0.01) {
        for (int sign : {-1, 1}) {
            double cx = 552 + sign * 158;
            for (int i = 0; i < 5; i++)
                e.oval(cx, 629, 36 + 4 * i, 15 + 2.2 * i, 0xff7884, 0.068 * a.blushAmt);
            for (int j = -1; j <= 1; j++) {
                double x = cx + 15 * j;
                e.M(x - 3, 639); e.L(x + 3, 628);
                e.stroke(0xe85a62, 3.0, 0.48 * a.blushAmt);
            }
        }
    }
    if (a.crumbs > 0.1) {
        // Tiny cute white/pink mochi crumbs by her cheeks while munching
        e.oval(596, 640, 4.2, 3.8, 0xfff8f2, 0.95 * a.crumbs);
        e.stroke(0x3a1e1a, 2.0, 0.70 * a.crumbs);
        e.oval(516, 644, 3.6, 3.2, 0xf8b0be, 0.92 * a.crumbs);
    }
    for (int sign : {-1, 1}) {
        double x0 = sign < 0 ? 427.3 : 676.2;
        double k = sign < 0 ? 1 : -1;
        for (auto c : {e.c, t.c}) {
            CGContextSaveGState(c);
            CGContextTranslateCTM(c, x0, 0);
            CGContextScaleCTM(c, k, 1);
        }
        double b = sat(sign < 0 ? a.closeL : a.closeR);
        double happy = sat(sign < 0 ? a.eyeLiftL : a.eyeLiftR);
        double open = 1 - b, go = k * a.gaze * 8.3, high = a.wake * 10.0 + a.starEyes * 10.0;
        double top = mix(511 - high, 566, b), bottom = mix(615 + a.starEyes * 4.0, 566, b);
        double side = go + 1, rx = 48 * (1 - 0.075 * b), mid = (top + bottom) * 0.5;
        double tail = top + 17 - 26 * b, inner = top - 5;
        if (b < 0.998) {
            CGContextSaveGState(e.c);
            auto iris = [&]() {
                e.M(side - rx, top - 11);
                e.B(side - rx - 5, mid + 11 * open, side - 28, bottom, side, bottom);
                e.B(side + 31, bottom, side + rx + 5, mid + 12 * open, side + rx, top - 11);
                e.Z();
            };
            e.M(-85, tail); e.Q(-24, top - 3 + 9 * b, 72, inner); e.L(86, 657); e.L(-85, 657); e.Z();
            CGContextClip(e.c);
            iris(); e.fill(0xc2dbda);
            CGContextSaveGState(e.c); iris(); CGContextClip(e.c);
            double h = 551;
            e.M(-75, 437); e.L(-75, h + 34); e.Q(0, h - 21, 73, h + 32); e.L(80, 429); e.Z();
            e.fill(0xe8758b);
            e.M(-84, top); e.Q(0, top - 10, 74, top); e.L(74, top + 15); e.Q(0, top + 5, -84, top + 19); e.Z();
            e.fill(0x861c43, 0.1 * open);
            if (a.starEyes > 0.05) {
                double sx = side, sy = (top + bottom) * 0.5 + 2.0, sr = 24.0 * a.starEyes;
                e.M(sx, sy - sr);
                e.Q(sx + sr * 0.22, sy - sr * 0.22, sx + sr, sy);
                e.Q(sx + sr * 0.22, sy + sr * 0.22, sx, sy + sr);
                e.Q(sx - sr * 0.22, sy + sr * 0.22, sx - sr, sy);
                e.Q(sx - sr * 0.22, sy - sr * 0.22, sx, sy - sr);
                e.Z(); e.fill(0xffffff, 0.94 * a.starEyes * open);
            }
            CGContextRestoreGState(e.c);
            iris(); e.stroke(0x261412, 6 * min(1.0, open * 3));
            CGContextRestoreGState(e.c);
        }
        if (happy > 0.55 && b > 0.65) {
            double hAmt = sat((happy - 0.55) / 0.45) * sat((b - 0.65) / 0.35);
            double arch = 30.0 * mix(0.65, 1.0, happy);
            t.M(-54, 571); t.Q(0, 571 - arch * 1.65, 50, 570);
            t.stroke(0x261412, 7.2, hAmt);
        } else {
            double ax = mix(-80, -55, b), az = mix(69, 54, b), w = mix(27, 6, b);
            double ctrl = mix(top - 9, top + 15, b), end = mix(inner, top - 6, b);
            t.M(ax, tail); t.Q(-26, ctrl, az, end);
            t.L(az - 7, end - w * 0.74); t.Q(-22, ctrl - w * 1.36, ax - 9 * open, tail - w * 0.78); t.Z();
            t.fill(0x33201c); t.M(ax, tail); t.Q(-26, ctrl, az, end); t.stroke(0x211211, 4.2);
            if (open > 0.01) {
                t.M(ax - 9 * open, tail - w * 0.78); t.Q(-22, ctrl - w * 1.36, az - 7, end - w * 0.74);
                t.stroke(0x221411, 4.6, open);
                t.M(ax - 1, tail - w * 0.56); t.L(ax + 8 * open, tail + 11 * open); t.L(ax + 20 * open, tail - 6 * open);
                t.stroke(0x251411, 5, open);
                CGContextSaveGState(t.c);
                CGContextSetBlendMode(t.c, kCGBlendModeDestinationOut);
                t.M(ax - 5, tail - w * 0.72 + 3); t.Q(-53, ctrl - w * 0.66, -8, top - w + 3);
                t.L(-12, top - 5); t.Q(-53, top + 8, ax + 3, tail - 3); t.Z();
                t.fill(0x000000, open * 0.83);
                CGContextRestoreGState(t.c);
            }
        }
        double brow = 355 - high * 0.98 - 6.5 * a.gaze * k + 6 * b;
        t.M(-77, brow + 35 + a.browOuter);
        t.Q(-15, brow + 3 + (a.browOuter + a.browInner) * 0.35, 54, brow + a.browInner);
        t.stroke(0x2d1b17, 4.8);
        double h = 466 - high * 0.75 + b * 5;
        t.M(-29, h + 9); t.Q(2, h - 2, 34, h);
        t.stroke(0x321e1b, 5.2, 1 - b * 0.85);
        for (auto c : {e.c, t.c}) CGContextRestoreGState(c);
    }
}

int main(int argc,char **argv) {
    assert(argc==5);
    Parts p;p.init();
    Raster r(4);
    string key=argv[1];
    int start=atoi(argv[2]), end=atoi(argv[3]);
    if (key == "E01" || key == "E02" || key == "E03") {
        DualSleeves sleeves(p.coat);
        FoodSleeves fs(sleeves);
        int endFrame = foodCount(key) - 1;
        for (int n = start; n < end; n++) {
            FoodPose a(key, n);
            bool active = (n > 0 && n < endFrame);
            foodFeatures(p, a);
            r.canvas.clear();
            a.undercap(r);
            r.draw(p.locks, 91, 516, 1020, 1115, [&](double x, double y) { return a.locks(x, y); });
            r.draw(p.legs, 340, 1080, 770, 1370, [&](double x, double y) {
                return V{x + 8.0 * a.lean * s(1220.0, 1108.0, y), y, 1.0};
            });
            r.draw(active ? sleeves.torsoBoth : p.coat, 200, 675, 890, 1200,
                   [&](double x, double y) { return a.fabric(x, y); });
            if (active && a.rightLift <= 1e-6) {
                fs.paintUnifiedArm(r, +1, [&](double x, double y) { return a.fabric(x, y); },
                                   0.0, a.rightTx, a.rightTy, a.rightEx, a.rightEy, a.rightShBias,
                                   [&](double hx, double hy, double ang) {
                                       if (a.dangoAlpha > 0.01) drawDango(r, hx, hy - 16.0, ang, a.dangoScale, a.dangoAlpha, a.dangoBalls);
                                   });
            }
            a.shoulders(r);
            auto bow = [&](double x, double y, bool shadow) {
                V q = a.bow(x, y, shadow);
                q.x += a.cloth * s(830.0, 1000.0, y) * 0.30;
                q.y += a.swing * s(848.0, 1000.0, y) * 0.18 + a.bowLag * s(792.0, 995.0, y)
                       - a.hipSpring * 0.35;
                return q;
            };
            r.draw(p.cast, 410, 762, 702, 1028, [&](double x, double y) { return bow(x, y, true); });
            r.draw(p.knot, 410, 762, 702, 1028, [&](double x, double y) { return bow(x, y, false); });
            a.jawFood(r);
            r.draw(p.shadow, 296, 361, 816, 696, [&](double x, double y) { return a.skull(x - 2 * a.dir, y + 2, 1); });
            r.draw(p.eye, 294, 410, 810, 670, [&](double x, double y) { return a.skull(x, y, 0); });
            r.draw(p.fringe, 84, 22, 1024, 766, [&](double x, double y) { return a.fringeWarp(x, y); });
            r.draw(p.trim, 292, 311, 822, 611, [&](double x, double y) { return a.skull(x, y, 2); });
            if (key == "E03") {
                if (active) {
                    // Constant physical 3-layer occlusion: ZERO boolean flipping!
                    // bagBack -> unified uncut left arm (+ locked crisp) -> bagFront -> unified uncut right arm -> crumbs.
                    auto drawHeldCrisp = [&](double hx, double hy, double ang) {
                        if (a.crispAlpha > 0.01) {
                            drawCrisp(r, hx + 4.0, hy - 18.0, a.crispAng, a.crispScale, a.crispAlpha, a.crispBitten);
                        }
                    };
                    drawChipBagBack(r, a.chipBagX, a.chipBagY, a.chipBagAng, a.chipBagScale, a.chipBagAlpha);
                    fs.paintUnifiedArm(r, -1, [&](double x, double y) { return a.fabric(x, y); },
                                       a.leftLift, a.leftTx, a.leftTy, a.leftEx, a.leftEy, a.leftShBias,
                                       drawHeldCrisp, a.thumbPinch);
                    drawChipBagFront(r, a.chipBagX, a.chipBagY, a.chipBagAng, a.chipBagScale, a.chipBagAlpha);
                    if (a.rightLift > 1e-6) {
                        fs.paintUnifiedArm(r, +1, [&](double x, double y) { return a.fabric(x, y); },
                                           a.rightLift, a.rightTx, a.rightTy, a.rightEx, a.rightEy, a.rightShBias,
                                           [&](double, double, double) {});
                    }
                    if (a.chipCrumbT >= 0.0) {
                        auto mc = a.skull(555, 636, 0);
                        drawChipCrumbs(r, mc.x, mc.y, a.chipCrumbT, a.chipIdx);
                    }
                }
            } else {
                if (active && a.rightLift > 1e-6) {
                    fs.paintUnifiedArm(r, +1, [&](double x, double y) { return a.fabric(x, y); },
                                       a.rightLift, a.rightTx, a.rightTy, a.rightEx, a.rightEy, a.rightShBias,
                                       [&](double hx, double hy, double ang) {
                                           if (a.dangoAlpha > 0.01) drawDango(r, hx, hy - 32.0, ang, a.dangoScale, a.dangoAlpha, a.dangoBalls);
                                       });
                }
                if (active) {
                    fs.paintUnifiedArm(r, -1, [&](double x, double y) { return a.fabric(x, y); },
                                       a.leftLift, a.leftTx, a.leftTy, a.leftEx, a.leftEy, a.leftShBias,
                                       [&](double hx, double hy, double ang) {
                                           if (a.daifukuAlpha > 0.01) drawDaifuku(r, hx, hy + a.daifukuYOff, ang, a.daifukuScale, a.daifukuAlpha);
                                       });
                }
            }

            char name[4096];
            snprintf(name, sizeof(name), "%s/%03d.png", argv[4], n);
            r.half().save(name);
        }
        return 0;
    }
    if (key == "A06" || key == "A07" || key == "A08" || key == "A09" || key == "A10" || key == "A11") {
        int count = (key == "A06") ? 48 : (key == "A07") ? 54 : (key == "A08") ? 56
                  : (key == "A09") ? 46 : (key == "A10") ? 60 : 56;
        DualSleeves sleeves(p.coat);
        for (int n = start; n < end; n++) {
            InteractivePose a(key, n, count);
            bool active = (n > 0 && n < count - 1);
            interactiveFeatures(p, a, a.expr);
            r.canvas.clear();
            a.undercap(r);
            r.draw(p.locks, 91, 516, 1020, 1115, [&](double x, double y) { return a.locks(x, y); });
            r.draw(p.legs, 340, 1080, 770, 1370, [&](double x, double y) {
                return V{x + 8.0 * a.lean * s(1220.0, 1108.0, y), y, 1.0};
            });
            r.draw(active ? sleeves.torsoBoth : p.coat, 200, 675, 890, 1200,
                   [&](double x, double y) { return a.fabric(x, y); });
            if (active) {
                sleeves.paintPoutArms(r, a.leftArm, a.leftWrist, a.rightArm, a.rightWrist,
                                      [&](double x, double y) { return a.fabric(x, y); });
            }
            a.shoulders(r);
            auto bow = [&](double x, double y, bool shadow) {
                V q = a.bow(x, y, shadow);
                q.x += a.cloth * s(830.0, 1000.0, y) * 0.30;
                q.y += a.swing * s(848.0, 1000.0, y) * 0.18 + a.bowLag * s(792.0, 995.0, y)
                       - a.hipSpring * 0.35;
                return q;
            };
            r.draw(p.cast, 410, 762, 702, 1028, [&](double x, double y) { return bow(x, y, true); });
            r.draw(p.knot, 410, 762, 702, 1028, [&](double x, double y) { return bow(x, y, false); });
            a.jawCustom(r);
            r.draw(p.shadow, 296, 361, 816, 696, [&](double x, double y) { return a.skull(x - 2 * a.dir, y + 2, 1); });
            r.draw(p.eye, 294, 410, 810, 670, [&](double x, double y) { return a.skull(x, y, 0); });
            r.draw(p.fringe, 84, 22, 1024, 766, [&](double x, double y) { return a.fringeWarp(x, y); });
            r.draw(p.trim, 292, 311, 822, 611, [&](double x, double y) { return a.skull(x, y, 2); });

            char name[4096];
            snprintf(name, sizeof(name), "%s/%03d.png", argv[4], n);
            r.half().save(name);
        }
        return 0;
    }
    if (key == "A05") {
        DualSleeves sleeves(p.coat);
        for (int n = start; n < end; n++) {
            PoutPose a(n);
            bool active = (n > 0 && n < 53);
            poutFeatures(p, a);
            r.canvas.clear();
            a.undercap(r);
            r.draw(p.locks, 91, 516, 1020, 1115, [&](double x, double y) { return a.locks(x, y); });
            r.draw(p.legs, 340, 1080, 770, 1370, [&](double x, double y) {
                return V{x + 8.0 * a.lean * s(1220.0, 1108.0, y), y, 1.0};
            });
            r.draw(active ? sleeves.torsoBoth : p.coat, 200, 675, 890, 1200,
                   [&](double x, double y) { return a.fabric(x, y); });
            if (active) {
                sleeves.paintPoutArms(r, a.leftArm, a.leftWrist, a.rightArm, a.rightWrist,
                                      [&](double x, double y) { return a.fabric(x, y); });
            }
            a.shoulders(r);
            auto bow = [&](double x, double y, bool shadow) {
                V q = a.bow(x, y, shadow);
                q.x += a.cloth * s(830.0, 1000.0, y) * 0.30;
                q.y += a.swing * s(848.0, 1000.0, y) * 0.18 + a.bowLag * s(792.0, 995.0, y)
                       - a.hipSpring * 0.35;
                return q;
            };
            r.draw(p.cast, 410, 762, 702, 1028, [&](double x, double y) { return bow(x, y, true); });
            r.draw(p.knot, 410, 762, 702, 1028, [&](double x, double y) { return bow(x, y, false); });
            a.jawPout(r);
            r.draw(p.shadow, 296, 361, 816, 696, [&](double x, double y) { return a.skull(x - 2 * a.dir, y + 2, 1); });
            r.draw(p.eye, 294, 410, 810, 670, [&](double x, double y) { return a.skull(x, y, 0); });
            r.draw(p.fringe, 84, 22, 1024, 766, [&](double x, double y) { return a.fringeWarp(x, y); });
            r.draw(p.trim, 292, 311, 822, 611, [&](double x, double y) { return a.skull(x, y, 2); });

            char name[4096];
            snprintf(name, sizeof(name), "%s/%03d.png", argv[4], n);
            r.half().save(name);
        }
        return 0;
    }
    if (key == "I05") {
        DualSleeves sleeves(p.coat);
        for (int n = start; n < end; n++) {
            GigglePose a(n);
            bool active = (n > 0 && n < 83);
            DualSleeves::LeftArmKin armKin;
            if (active && a.armL > 1e-6) {
                armKin = sleeves.solveLeftArm(a);
                a.shadowEx = armKin.ex;
                a.shadowEy = armKin.ey;
                a.shadowHx = armKin.ex + armKin.foreLen * cos(armKin.angF);
                a.shadowHy = armKin.ey + armKin.foreLen * sin(armKin.angF);
                a.shadowWeight = s(0.25, 0.85, a.armL);
            }

            p.features(a.close, a.gaze, a.wake, a.smile, a.fx * abs(a.dir));
            if (a.grin > 0) {
                Art blush(p.eye);
                for (int sign : {-1, 1}) {
                    for (int i = 0; i < 5; i++) blush.oval(552 + sign * 157, 628, 35 + 4 * i, 15 + 2 * i, 0xff666b, 0.068 * a.grin);
                    for (int j = -1; j <= 1; j++) {
                        double x = 552 + sign * 157 + 14 * j;
                        blush.M(x - 3, 635); blush.L(x + 3, 624); blush.stroke(0xe95b63, 3, 0.52 * a.grin);
                    }
                }
            }
            r.canvas.clear();
            a.undercap(r);
            r.draw(p.locks, 91, 516, 1020, 1115, [&](double x, double y) { return a.locks(x, y); });
            r.draw(p.legs, 340, 1080, 770, 1370, [&](double x, double y) {
                return V{x + 8.0 * a.lean * s(1220.0, 1108.0, y), y, 1.0};
            });
            r.draw(active ? sleeves.torsoBoth : p.coat, 200, 675, 890, 1200,
                   [&](double x, double y) { return a.fabric(x, y, active); });
            if (active) sleeves.paintRightArm(r, a);
            a.shoulders(r);
            auto bow = [&](double x, double y, bool shadow) {
                V q = a.bow(x, y, shadow);
                q.x += a.cloth * s(830.0, 1000.0, y) * 0.30;
                q.y += a.swing * s(848.0, 1000.0, y) * 0.18 + a.bowLag * s(792.0, 995.0, y)
                       - a.hipSpring * 0.35;
                return q;
            };
            r.draw(p.cast, 410, 762, 702, 1028, [&](double x, double y) { return bow(x, y, true); });
            r.draw(p.knot, 410, 762, 702, 1028, [&](double x, double y) { return bow(x, y, false); });
            a.jaw(r);
            r.draw(p.shadow, 296, 361, 816, 696, [&](double x, double y) { return a.skull(x - 2 * a.dir, y + 2, 1); });
            r.draw(p.eye, 294, 410, 810, 670, [&](double x, double y) { return a.skull(x, y, 0); });
            r.draw(p.fringe, 84, 22, 1024, 766, [&](double x, double y) { return a.skull(x, y, 1); });
            r.draw(p.trim, 292, 311, 822, 611, [&](double x, double y) {
                double d = (x - (x < 552 ? 427 : 676)) / 56.0;
                if (y > 520) y -= a.eyeLift * (23.0 * (1.0 - sq(clamp(d, -1.0, 1.0))) - 5.0) * s(520.0, 551.0, y);
                return a.skull(x, y, 2);
            });
            if (active) sleeves.paintLeftArm(r, a, armKin);

            char name[4096];
            snprintf(name, sizeof(name), "%s/%03d.png", argv[4], n);
            r.half().save(name);
        }
        return 0;
    }
    Sleeve sleeve(p.coat);
    for(int n=start;n<end;n++) {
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
        r.draw(a.arm?sleeve.torso:p.coat,200,675,890,1200,[&](double x,double y){return a.fabric(x,y);});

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
        char name[4096];
        snprintf(name,sizeof(name),"%s/%03d.png",argv[4],n);
        r.half().save(name);
    }
}
