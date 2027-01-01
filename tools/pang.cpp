// Live plush rig for 胖糯糯. Logical positions centered in the 1179 x 1334 portrait space.
// Source and target are premultiplied RGBA, on the same contact line as A01.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <simd/simd.h>

namespace {
using namespace std;
using V = simd_float4;
using Pixel = simd_uchar4;
constexpr float PI = 3.14159265f, K = 705.f / 1334.f;
constexpr float INTRO = 0.80f, CHIP_DUR = 3.40f, OUTRO = 1.00f;
constexpr int W = 736, H = 800;
const V ink = {50, 32, 35, 255};

enum ActionId {
    ACT_A01 = 0,
    ACT_E03 = 1,
    ACT_E01 = 2,
    ACT_E02 = 3,
    ACT_I05 = 4,
    ACT_I02 = 5,
    ACT_I01 = 6,
    ACT_I04 = 7,
    ACT_A02 = 8,
    ACT_A06 = 9,
    ACT_A07 = 10,
    ACT_A08 = 11,
    ACT_A09 = 12,
    ACT_A10 = 13,
    ACT_A05 = 14,
    ACT_A11 = 15,
    ACT_A03A = 16,
    ACT_A03B = 17,
    ACT_A04 = 18,
    ACT_R01 = 19,
    ACT_R02 = 20,
};

inline float sat(float a) { return min(1.f, max(0.f, a)); }
inline float sq(float a) { return a * a; }
inline float S(float a, float b, float x) {
    float t = sat((x - a) / (b - a));
    return t * t * (3.f - 2.f * t);
}
template<typename T> inline T mix(T a, T b, float t) { return a + (b - a) * t; }
inline V rgb(float a, float b, float c) { return V{a, b, c, 255}; }
inline V light(V c, float l) { return c + V{l, l, l, 0}; }
inline V read(Pixel p) { return __builtin_convertvector(p, V); }
inline Pixel pack(V c) {
    return __builtin_convertvector(simd_clamp(c + 0.5f, (V){0, 0, 0, 0}, (V){255, 255, 255, 255}), Pixel);
}
inline V unpremul(V c) {
    if (c.w <= 1.f) return V{0, 0, 0, 0};
    float inv = 255.f / c.w;
    return V{c.x * inv, c.y * inv, c.z * inv, c.w};
}
inline V at(const Pixel* src, float x, float y) {
    float px = 55.5f + (x + .5f) * (623.f / 1179.f), py = 40.5f + (y + .5f) * K;
    px = clamp(px, 0.f, W - 1.01f);
    py = clamp(py, 0.f, H - 1.01f);
    int ix = int(px), iy = int(py);
    const Pixel* s = src + ix + iy * W;
    return mix(mix(read(s[0]), read(s[1]), px - ix),
               mix(read(s[W]), read(s[W + 1]), px - ix), py - iy);
}
inline V atArm(const Pixel* tex, int tw, int th, float u, float v) {
    if (u < 0.f || v < 0.f || u > float(tw - 1) || v > float(th - 1)) {
        return V{0, 0, 0, 0};
    }
    int ix = int(u), iy = int(v);
    float fx = u - float(ix), fy = v - float(iy);
    int ix1 = min(tw - 1, ix + 1), iy1 = min(th - 1, iy + 1);
    const Pixel* r0 = tex + iy * tw;
    const Pixel* r1 = tex + iy1 * tw;
    return mix(mix(read(r0[ix]), read(r0[ix1]), fx),
               mix(read(r1[ix]), read(r1[ix1]), fx), fy);
}
inline V sampleCrossMean(const Pixel* src, float x, float y, float d) {
    V sum = unpremul(at(src, x, y));
    sum += unpremul(at(src, x - d, y));
    sum += unpremul(at(src, x + d, y));
    sum += unpremul(at(src, x, y - d));
    sum += unpremul(at(src, x, y + d));
    sum *= 0.2f;
    sum.w = 255.f;
    return sum;
}
inline V sampleArmCrossMean(const Pixel* tex, int tw, int th) {
    float cx = tw * 0.5f, cy = th * 0.5f, d = th * 0.08f;
    V sum = unpremul(atArm(tex, tw, th, cx, cy));
    sum += unpremul(atArm(tex, tw, th, cx - d, cy));
    sum += unpremul(atArm(tex, tw, th, cx + d, cy));
    sum += unpremul(atArm(tex, tw, th, cx, cy - d));
    sum += unpremul(atArm(tex, tw, th, cx, cy + d));
    sum *= 0.2f;
    sum.w = 255.f;
    return sum;
}
// Color-key the neutral cool sage-grey bangs so bangs always stay in front of face effects.
inline float hairMaskOf(V orig) {
    return S(96.f, 128.f, orig.y)
         * S(12.f, 5.f, orig.x - orig.z)
         * S(11.f, 4.f, orig.z - orig.x)
         * S(13.f, 5.f, abs(orig.x - orig.y))
         * S(9.f, 2.f, orig.x - orig.y);
}
inline float envSmooth(float p, float in0, float in1, float out0, float out1) {
    return S(in0, in1, p) * S(out1, out0, p);
}
struct Point { float x, y; };
inline Point blend(Point a, Point b, float w) { return {mix(a.x, b.x, w), mix(a.y, b.y, w)}; }
inline Point rot(Point p, float a) {
    float cs = cosf(a), sn = sinf(a);
    return {p.x * cs - p.y * sn, p.x * sn + p.y * cs};
}

// Resting plush paw centers in logical 1179-centered coordinates (3D portrait C).
constexpr Point REST_PAW_L = {291.f, 869.f}, REST_PAW_R = {873.f, 871.f};

struct Pose {
    int actionId = ACT_A01;
    float t = -1.f, breath = 0.f, lift = 0.f, hair = 0.f;
    float dx = 0.f, dy = 0.f, tilt = 0.f;
    float hairSway = 0.f, bodyPivotY = 766.f, swing = 0.f, swingPivotY = 92.f;
    float jumpY = 0.f, squashX = 1.f, squashY = 1.f, footHide = 0.f;
    float eyeL = 0.f, eyeR = 0.f, joyL = 0.f, joyR = 0.f;
    float gazeX = 0.f, gazeY = 0.f, eyeOpen = 0.f, sparkle = 0.f;
    float browAmt = 0.f, browTilt = 0.f, browDrop = 0.f;
    float blushAmt = 0.f, blushLines = 0.f, veinAmt = 0.f;
    float open = 0.f, chew = 0.f, puff = 0.f;
    int mouthMode = 0; // 0=chip/default, 1=pout, 2='o', 3='Д', 4='D' smile, 5=munch open, 6=yawn
    float mouthAmt = 0.f;
    float hold = 0.f, bagAlpha = 0.f, bagScale = 0.f, leftActive = 0.f, rightActive = 0.f;
    float leftElbow = 0.f, rightElbow = 0.f;
    float leftPawScale = 1.f, rightPawScale = 1.f;
    bool leftFrontOfFace = false, rightFrontOfFace = false;
    float reach = 0.f, bring = 0.f, bite = 0.f, grip = 0.f, scoop = 0.f;
    float into = 0.f, emerge = 0.f, crumbsT = -1.f, bitten = 0.f;
    int chipIdx = 0, crumbKind = 0;
    Point bag = {838.f, 1228.f}, left = REST_PAW_L, right = REST_PAW_R, chip = {0.f, 0.f};
    Point restL = REST_PAW_L, restR = REST_PAW_R;
    Point leftShoulder = REST_PAW_L, rightShoulder = REST_PAW_R;
    float bagAngle = .22f, chipAngle = 0.f, chipSize = 0.f;

    // Extra props for E01 / E02
    float daifukuAlpha = 0.f, daifukuBite = 0.f, daifukuAngle = 0.f, daifukuScale = 1.f;
    Point daifuku = {420.f, 760.f};
    float dangoAlpha = 0.f, dangoBite = 0.f, dangoAngle = 0.f, dangoScale = 1.f;
    Point dango = {760.f, 760.f};
    float crumbOriginX = 585.f, crumbOriginY = 678.f;

    // Running state for R01 / R02
    int runMode = 0;
    float runPhase = 0.f, runYaw = 0.f, runDrive = 0.f, runSpeed = 0.f;

    // Cached source fur colors
    V skinLeft, skinRight, pawLeft, pawRight, pawLeftMean, pawRightMean, footCol;

    void initBase(const Pixel* src, float time, float blink) {
        float phase = 1.61f * time + .23f * sinf(.93f * time);
        auto wave = [&](float lag) { return .5f - .5f * cosf(phase - lag); };
        breath = wave(0.f) * (.93f + .07f * cosf(time * .87f));
        lift = wave(.19f);
        hair = wave(.54f);

        skinLeft = mix(unpremul(at(src, 272.f, 638.f)), unpremul(at(src, 476.f, 625.f)), .5f);
        skinLeft.w = 255.f;
        skinRight = mix(unpremul(at(src, 690.f, 625.f)), unpremul(at(src, 896.f, 635.f)), .5f);
        skinRight.w = 255.f;
        pawLeft = unpremul(at(src, REST_PAW_L.x, REST_PAW_L.y));
        pawLeft.w = 255.f;
        pawRight = unpremul(at(src, REST_PAW_R.x, REST_PAW_R.y));
        pawRight.w = 255.f;
        pawLeftMean = sampleCrossMean(src, REST_PAW_L.x + 6.f, REST_PAW_L.y - 12.f, 20.f);
        pawRightMean = sampleCrossMean(src, REST_PAW_R.x + 6.f, REST_PAW_R.y - 12.f, 20.f);
        footCol = mix(unpremul(at(src, 400.f, 1292.f)), unpremul(at(src, 770.f, 1292.f)), .5f);
        footCol.w = 255.f;

        dx = 0.f;
        dy = -16.f * lift;
        tilt = 0.f;
        eyeL = eyeR = blink;
        restL = REST_PAW_L;
        restR = REST_PAW_R;
        left = restL;
        right = restR;
        leftShoulder = restL;
        rightShoulder = restR;
    }

    // Legacy E03 / A01 constructor (100% compatible with render_plush).
    Pose(const Pixel* src, float time, float blink, float snack, int chipCount) : t(snack) {
        initBase(src, time, blink);
        actionId = (t >= 0.f) ? ACT_E03 : ACT_A01;
        applySnack(snack, chipCount);
    }

    // Full unified action constructor for render_plush_action.
    Pose(const Pixel* src, float time, float blink, int act, float progress,
         float yaw, float drive, float speed, int chipCount) : actionId(act), t(progress) {
        initBase(src, time, blink);
        float p = sat(progress);
        switch (act) {
        case ACT_A01:
            break;
        case ACT_E03:
            applySnack(progress, chipCount);
            break;
        case ACT_E01:
            applyE01(p);
            break;
        case ACT_E02:
            applyE02(p);
            break;
        case ACT_I05:
            applyI05(p);
            break;
        case ACT_I02:
            applyI02(p);
            break;
        case ACT_I01:
            applyI01(p);
            break;
        case ACT_I04:
            applyI04(p);
            break;
        case ACT_A02:
            applyA02(p);
            break;
        case ACT_A06:
            applyA06(p);
            break;
        case ACT_A07:
            applyA07(p);
            break;
        case ACT_A08:
            applyA08(p);
            break;
        case ACT_A09:
            applyA09(p);
            break;
        case ACT_A10:
            applyA10(p);
            break;
        case ACT_A05:
            applyA05(p);
            break;
        case ACT_A11:
            applyA11(p);
            break;
        case ACT_A03A:
            applyA03a(p);
            break;
        case ACT_A03B:
            applyA03b(progress - floorf(progress));
            break;
        case ACT_A04:
            applyA04(p, drive, yaw);
            break;
        case ACT_R01:
            applyRun(false, progress - floorf(progress), yaw, drive, speed);
            break;
        case ACT_R02:
            applyRun(true, progress - floorf(progress), yaw, drive, speed);
            break;
        default:
            break;
        }
    }

    void applySnack(float snack, int chipCount) {
        int chips = chipCount > 0 ? chipCount : 4;
        float bodyLen = chips * CHIP_DUR;
        float total = INTRO + bodyLen + OUTRO;
        if (snack < 0.f || snack >= total) {
            return;
        }
        hold = S(.04f, .76f, snack) * S(total - .06f, total - .82f, snack);
        bagAlpha = S(.06f, .48f, snack) * S(total - .10f, total - .68f, snack);
        bagScale = mix(.82f, 1.f, hold);
        rightActive = (snack > .03f && snack < total - .04f) ? 1.f : 0.f;
        leftActive = (snack > INTRO - .14f && snack < INTRO + bodyLen + .70f) ? 1.f : 0.f;

        float ct = snack - INTRO;
        float look = 0.f, expect = 0.f, pull = 0.f;
        float varAng = 0.f, alt = 1.f, u = 0.f, chipScaleVar = 1.f;
        float shake = 0.f, deepDip = 0.f, bagTiltVar = 0.f;
        reach = bring = bite = grip = scoop = into = emerge = 0.f;
        chew = puff = open = 0.f;
        float joy = 0.f;

        if (ct >= 0.f && ct < bodyLen) {
            chipIdx = min(chips - 1, int(ct / CHIP_DUR));
            u = ct - chipIdx * CHIP_DUR;
            bool last = (chipIdx == chips - 1);
            alt = (chipIdx % 2 == 0) ? 1.f : -1.f;
            varAng = (chipIdx % 2 == 0 ? -.22f : .26f) + .08f * sinf(float(chipIdx) * 1.9f);
            if (chipIdx == 0) {
                chipScaleVar = 1.04f;
                bagTiltVar = -.03f;
            } else if (chipIdx == 1) {
                chipScaleVar = .96f;
                bagTiltVar = -.06f;
            } else if (chipIdx == 2) {
                float shEnv = S(.00f, .22f, u) * S(.88f, .62f, u);
                shake = shEnv * sinf(u * 13.5f);
                chipScaleVar = 1.08f;
                bagTiltVar = -.02f;
            } else {
                deepDip = last ? 14.f : 6.f;
                chipScaleVar = last ? 1.02f : .98f;
                bagTiltVar = last ? -.10f : -.04f;
            }
            float reachStart = (chipIdx == 2) ? .24f : .00f;
            reach = S(reachStart, reachStart + .56f, u) * S(reachStart + 1.02f, reachStart + .66f, u);
            pull = S(.52f, .84f, u) * S(1.26f, .90f, u);
            bring = S(.66f, 1.22f, u) * S(1.94f, 1.60f, u);
            into = S(1.16f, 1.56f, u) * S(1.88f, 1.68f, u);
            emerge = S(.48f, .84f, u);
            grip = S(.40f, .66f, u) * S(1.78f, 1.50f, u);
            bite = S(1.24f, 1.52f, u) * S(1.84f, 1.60f, u);
            open = S(1.04f, 1.32f, u) * S(1.62f, 1.42f, u);
            scoop = S(.24f, .58f, u) * S(.92f, .68f, u);
            look = S(.00f, .48f, u) * S(.96f, .62f, u);
            expect = S(.66f, 1.18f, u) * S(1.60f, 1.26f, u);
            bitten = S(1.36f, 1.58f, u);
            crumbsT = u - 1.44f;

            float chewEnd = last ? 3.28f : 3.08f;
            float chewFade = last ? 2.84f : 2.68f;
            float chewEnv = S(1.60f, 1.84f, u) * S(chewEnd, chewFade, u);
            chew = chewEnv * (.5f + .5f * cosf((u - 1.74f) * 9.0f));
            puff = chewEnv * (.52f + .48f * chew) + .14f * hold;
            float joyBoost = (chipIdx == 2 || last) ? 1.0f : .88f;
            joy = joyBoost * S(1.58f, 1.82f, u) * S(last ? 3.22f : 2.94f, last ? 2.74f : 2.48f, u);
        }
        float settleNod = S(INTRO + bodyLen, INTRO + bodyLen + .30f, snack)
                        * S(INTRO + bodyLen + .78f, INTRO + bodyLen + .38f, snack);
        eyeL = eyeR = max(eyeL, joy);
        joyL = joyR = joy;
        // Head & torso lean smoothly toward bag when reaching, and toward left paw when biting!
        dx = (26.f + 4.f * alt) * look - 24.f * expect - 18.f * bite + 6.f * alt * puff;
        dy = -14.f * lift + 22.f * look - 2.f * expect + 20.f * bite - 10.f * chew + 10.f * settleNod;
        tilt = (.055f * alt) * look - .065f * expect - .040f * bite + .026f * alt * puff;

        // Place foil packet closer to center-right of the plump belly so short paws hold & dip naturally.
        Point bagOff = {760.f, 1218.f};
        Point bagHold = {608.f + 10.f * shake, 984.f - 8.f * breath + 4.f * chew - 12.f * fabs(shake)};
        bag = blend(bagOff, bagHold, hold);
        bag.x += 6.f * scoop;
        bag.y += 10.f * scoop;
        bagScale = mix(.74f, .90f, hold);
        bagAngle = mix(.20f, -.12f + bagTiltVar, hold) + .04f * scoop - .04f * reach + .10f * shake;

        rightShoulder = restR;
        Point rightHold = {758.f + 6.f * scoop + 10.f * shake, 922.f - 7.f * breath + 4.f * chew - 12.f * fabs(shake)};
        right = blend(restR, rightHold, hold);
        rightElbow = 16.f * hold;

        Point mouth = {585.f + dx, 675.f + dy};
        Point bagLipLocal = {-22.f, -150.f};
        Point bagLipOffset = rot(bagLipLocal, bagAngle);
        Point lipCenter = {bag.x + bagLipOffset.x * bagScale, bag.y + bagLipOffset.y * bagScale};
        Point dipInside = {min(516.f, lipCenter.x + 2.f), min(866.f, lipCenter.y + 34.f + deepDip * .6f)};
        Point pullOut = {lipCenter.x - 24.f, lipCenter.y - 26.f};

        Point readyPos = {394.f - 8.f * alt, 838.f - 10.f * float(chipIdx % 2) - 8.f * lift};
        Point present = {442.f - 8.f * alt, 770.f - 8.f * lift};
        float sessionIn = S(INTRO - .14f, INTRO + .18f, snack);
        float sessionOut = S(INTRO + bodyLen + .04f, INTRO + bodyLen + .68f, snack);
        Point baseLeft = blend(restL, readyPos, sessionIn);
        baseLeft = blend(baseLeft, restL, sessionOut);
        left = blend(baseLeft, dipInside, reach);
        left = blend(left, pullOut, pull);
        left = blend(left, present, bring);
        left = blend(left, {494.f + dx * .35f, 732.f + dy * .35f}, into);
        leftShoulder = restL;
        leftElbow = -18.f * reach - 24.f * max(bring, into);
        leftPawScale = 1.f;

        Point chipInBag = {lipCenter.x + 8.f, lipCenter.y + 44.f + deepDip * .6f};
        Point chipRise = {lipCenter.x - 8.f, lipCenter.y - 56.f};
        Point chipShow = {496.f - 6.f * alt, 694.f - 6.f * lift};
        float uRise = S(.42f, .86f, u);
        float uCarry = S(.78f, 1.28f, u);
        chip = blend(chipInBag, chipRise, uRise);
        chip = blend(chip, chipShow, uCarry);
        chip.y -= 24.f * sinf(PI * uCarry);
        chip = blend(chip, mouth, into);
        chipAngle = mix(-.35f, .35f + varAng, uCarry) - .58f * into;
        chipSize = chipScaleVar * grip * (1.f - .46f * S(1.36f, 1.70f, u));
    }

    // E01: 偷吃大福 (6.50s) — sneak peek left/right, lift strawberry daifuku, sparkle, bite, happy chew, nod.
    void applyE01(float p) {
        float lookL = envSmooth(p, .02f, .10f, .17f, .24f);
        float lookR = envSmooth(p, .19f, .26f, .32f, .39f);
        float glance = lookR - lookL;
        float raise = envSmooth(p, .28f, .41f, .76f, .90f);
        float bringIn = envSmooth(p, .42f, .52f, .60f, .68f);
        float munchEnv = envSmooth(p, .58f, .64f, .80f, .89f);
        float chewWave = .5f + .5f * cosf((p - .62f) * 34.f);
        float biteEnv = envSmooth(p, .49f, .54f, .58f, .62f);
        float joy = envSmooth(p, .56f, .62f, .81f, .90f);
        float settleNod = envSmooth(p, .86f, .91f, .94f, .99f);

        dx = 22.f * glance - 26.f * bringIn + 5.f * munchEnv * sinf(p * 18.f);
        dy += -8.f * raise + 22.f * biteEnv - 9.f * munchEnv * chewWave + 14.f * settleNod;
        tilt = .050f * glance - .068f * raise + .028f * munchEnv * sinf(p * 18.f);
        hairSway = -12.f * glance + 8.f * munchEnv * sinf(p * 18.f);

        gazeX = 24.f * glance;
        gazeY = -4.f * (lookL + lookR) + 6.f * bringIn;
        eyeOpen = envSmooth(p, .34f, .40f, .48f, .56f);
        sparkle = envSmooth(p, .34f, .40f, .50f, .57f);
        eyeL = eyeR = max(eyeL, joy);
        joyL = joyR = joy;

        open = biteEnv * .85f;
        chew = munchEnv * chewWave;
        puff = munchEnv * (.65f + .35f * chewWave);
        blushAmt = max(.35f * (lookL + lookR), .72f * joy);

        leftActive = S(.26f, .33f, p) * S(.92f, .84f, p);
        rightActive = 0.f; // Unused right paw stays native round plush lump.
        Point lHold = {424.f + dx * .45f, 764.f + dy * .3f - 8.f * raise};
        Point lBite = {474.f + dx * .45f, 724.f + dy * .4f};
        left = blend(restL, lHold, raise);
        left = blend(left, lBite, bringIn);
        leftElbow = -18.f * raise;

        daifukuAlpha = S(.28f, .35f, p) * S(.88f, .76f, p);
        daifuku = {left.x + 42.f, left.y - 34.f};
        daifukuAngle = -.18f + .16f * bringIn;
        daifukuScale = mix(.82f, 1.04f, raise) * (1.f - .42f * S(.57f, .72f, p));
        daifukuBite = S(.53f, .59f, p);

        crumbKind = 1;
        crumbOriginX = 585.f + dx;
        crumbOriginY = 678.f + dy;
        crumbsT = (p - .54f) * 6.5f;
    }

    // E02: 大吃特吃 (7.25s) — both paws hold strawberry daifuku + tri-color dango, alternating bites & happy chews!
    void applyE02(float p) {
        float up = envSmooth(p, .02f, .14f, .86f, .98f);
        float bite1 = envSmooth(p, .16f, .24f, .30f, .36f);
        float chew1 = envSmooth(p, .30f, .35f, .44f, .50f);
        float bite2 = envSmooth(p, .48f, .55f, .62f, .68f);
        float chew2 = envSmooth(p, .62f, .67f, .79f, .86f);
        float bounce = envSmooth(p, .78f, .84f, .89f, .96f) * fabsf(sinf((p - .78f) * 28.f));
        float chewWave = .5f + .5f * cosf(p * 44.f);
        float joy = max(envSmooth(p, .28f, .34f, .47f, .52f), envSmooth(p, .60f, .66f, .89f, .95f));
        float munch = max(chew1, chew2);

        dx = -28.f * bite1 + 28.f * bite2 + 7.f * munch * sinf(p * 26.f);
        dy += -8.f * up + 22.f * (bite1 + bite2) - 10.f * munch * chewWave - 14.f * bounce;
        tilt = -.068f * bite1 + .068f * bite2 + .035f * munch * sinf(p * 26.f);
        hairSway = -12.f * bite1 + 12.f * bite2 + 10.f * munch * sinf(p * 26.f);

        eyeOpen = envSmooth(p, .06f, .12f, .20f, .28f) + envSmooth(p, .44f, .49f, .53f, .58f);
        eyeOpen = min(1.f, eyeOpen);
        sparkle = eyeOpen;
        gazeX = -18.f * bite1 + 18.f * bite2;
        eyeL = eyeR = max(eyeL, joy);
        joyL = joyR = joy;

        open = max(bite1, bite2) * .92f;
        chew = munch * chewWave;
        puff = munch * (.72f + .28f * chewWave);
        blushAmt = .68f * up;

        leftActive = S(.02f, .10f, p) * S(.98f, .90f, p);
        rightActive = S(.02f, .10f, p) * S(.98f, .90f, p);
        Point lHold = {408.f + dx * .35f, 764.f + dy * .3f - 8.f * bounce};
        Point lBite = {472.f + dx * .45f, 726.f + dy * .4f};
        Point rHold = {762.f + dx * .35f, 764.f + dy * .3f - 8.f * bounce};
        Point rBite = {700.f + dx * .45f, 726.f + dy * .4f};
        left = blend(blend(restL, lHold, up), lBite, bite1);
        right = blend(blend(restR, rHold, up), rBite, bite2);
        leftElbow = -16.f * up;
        rightElbow = 16.f * up;

        daifukuAlpha = S(.04f, .12f, p) * S(.88f, .76f, p);
        daifuku = {left.x + 42.f, left.y - 34.f};
        daifukuAngle = -.22f + .25f * bite1;
        daifukuScale = mix(.82f, .98f, up) * (1.f - .34f * S(.30f, .46f, p));
        daifukuBite = S(.25f, .32f, p);

        dangoAlpha = S(.04f, .12f, p) * S(.94f, .82f, p);
        dango = {right.x - 36.f, right.y - 52.f};
        dangoAngle = -.32f - .20f * bite2;
        dangoScale = mix(.84f, 1.04f, up);
        dangoBite = S(.56f, .64f, p);

        if (p >= .24f && p < .48f) {
            crumbKind = 1;
            crumbsT = (p - .25f) * 7.25f;
        } else if (p >= .55f && p < .82f) {
            crumbKind = 2;
            crumbsT = (p - .56f) * 7.25f;
        }
        crumbOriginX = 585.f + dx;
        crumbOriginY = 678.f + dy;
    }

    // I05: 掩嘴偷笑 (3.50s) — cohesive chest/shoulder/head/left-paw giggle chain!
    void applyI05(float p) {
        float antic = envSmooth(p, .00f, .09f, .13f, .20f);
        float raise = envSmooth(p, .07f, .26f, .76f, .96f);
        float laughEnv = envSmooth(p, .22f, .32f, .70f, .82f);
        float bob = sinf((p - .22f) * 24.f) * laughEnv;
        float bobSlow = sinf((p - .22f) * 12.f) * laughEnv;

        dx = -10.f * antic - 28.f * raise + 5.f * bobSlow;
        dy += 12.f * antic + 26.f * raise + 9.f * bob;
        tilt = -.072f * raise + .026f * bobSlow + .018f * bob;
        hairSway = -12.f * raise + 8.f * bobSlow;

        float joy = envSmooth(p, .16f, .28f, .74f, .88f);
        eyeL = eyeR = max(eyeL, joy);
        joyL = joyR = joy;
        blushAmt = .85f * joy;
        blushLines = .55f * laughEnv;

        leftActive = S(.05f, .14f, p) * S(.96f, .86f, p);
        rightActive = 0.f; // Right paw stays native round plush lump.
        Point lCover = {548.f + dx * .45f, 696.f + dy * .45f + 6.f * bob};
        left = blend(restL, lCover, raise);
        leftElbow = -22.f * raise;
        leftPawScale = 1.f;
        leftFrontOfFace = (raise > .05f);
    }

    // I02: 左右寻声 (4.50s) — look left, pause, look right, settle.
    void applyI02(float p) {
        float leftLook = envSmooth(p, .05f, .18f, .34f, .47f);
        float rightLook = envSmooth(p, .45f, .59f, .78f, .93f);
        float dir = rightLook - leftLook;
        float active = max(leftLook, rightLook);

        dx = 34.f * dir;
        dy += -8.f * active + 6.f * fabsf(dir);
        tilt = .062f * dir;
        hairSway = -20.f * dir;
        gazeX = 30.f * dir;
        gazeY = -4.f * active;
        sparkle = .38f * active;
        leftActive = rightActive = 0.f; // Native round paws follow body warp smoothly.
    }

    // I01: 好奇歪头 (3.00s) — cute tilted head + widened sparkling eyes + slight lean.
    void applyI01(float p) {
        float holdT = envSmooth(p, .06f, .28f, .70f, .94f);
        float micro = sinf(p * 2.f * PI) * holdT;
        dx = 22.f * holdT;
        dy += -10.f * holdT + 4.f * micro;
        tilt = .105f * holdT + .012f * micro;
        hairSway = -16.f * holdT;
        eyeOpen = .85f * holdT;
        sparkle = .92f * holdT;
        gazeX = 12.f * holdT;
        gazeY = -4.f * holdT;
        blushAmt = .28f * holdT;
        leftActive = S(.05f, .07f, p) * S(.95f, .93f, p);
        rightActive = 0.f;
        left = blend(restL, {348.f, 765.f}, holdT);
        leftElbow = -16.f * holdT;
    }

    // I04: 困到点头 (5.00s) — heavy drooping lids, two slow sleepy nods, tiny yawn, wake-up blink.
    void applyI04(float p) {
        float drowsy = envSmooth(p, .04f, .20f, .72f, .84f);
        float nod1 = envSmooth(p, .20f, .34f, .38f, .46f);
        float nod2 = envSmooth(p, .46f, .64f, .68f, .76f);
        float yawn = envSmooth(p, .26f, .34f, .40f, .48f);
        float startle = envSmooth(p, .74f, .78f, .84f, .92f);
        float wakeBlink = envSmooth(p, .86f, .89f, .92f, .96f);

        float nod = max(nod1, nod2 * 1.25f);
        dx = -10.f * nod1 + 12.f * nod2;
        dy += 28.f * nod - 20.f * startle;
        tilt = -.042f * nod1 + .058f * nod2;
        hairSway = 8.f * tilt * 10.f;

        float lidAmt = max(.58f * drowsy, .95f * nod);
        eyeL = eyeR = max(eyeL, max(lidAmt, wakeBlink));
        eyeL = eyeR = max(0.f, eyeL - .65f * startle);
        eyeOpen = .55f * startle;
        mouthMode = 6;
        mouthAmt = yawn * .75f;
        leftActive = rightActive = 0.f; // Native round paws follow sleepy nod.
    }

    // A02: 挥手 (2.00s) — cheerful raised right paw waving 3 beats + happy smile.
    void applyA02(float p) {
        float up = envSmooth(p, .04f, .20f, .78f, .95f);
        float wave = sinf((p - .16f) * 20.f) * envSmooth(p, .14f, .24f, .74f, .84f);
        dx = -8.f * up + 9.f * wave;
        dy += -12.f * up + 7.f * fabsf(wave);
        tilt = -.048f * up + .030f * wave;
        hairSway = -12.f * wave;

        float joy = .65f * up;
        eyeOpen = .45f * up;
        sparkle = .85f * up;
        blushAmt = .65f * up;
        mouthMode = 4;
        mouthAmt = up * .88f;

        leftActive = 0.f; // Resting left paw stays native round lump.
        rightActive = S(.04f, .12f, p) * S(.96f, .88f, p);
        Point rWave = {965.f + 38.f * wave, 675.f - 12.f * up + 14.f * fabsf(wave)};
        right = blend(restR, rWave, up);
        rightElbow = 20.f * up;
        rightFrontOfFace = false;
        (void)joy;
    }

    // A06: 俏皮眨眼歪头 (2.00s) — right eye happy wink, left eye open sparkle, playful tilt & paw salute.
    void applyA06(float p) {
        float holdT = envSmooth(p, .06f, .22f, .74f, .94f);
        dx = 16.f * holdT;
        dy += -10.f * holdT;
        tilt = .088f * holdT;
        hairSway = -14.f * holdT;

        eyeR = max(eyeR, holdT);
        joyR = holdT;
        eyeOpen = .68f * holdT;
        sparkle = holdT;
        blushAmt = .72f * holdT;
        mouthMode = 4;
        mouthAmt = .72f * holdT;

        leftActive = S(.06f, .16f, p) * S(.94f, .84f, p);
        rightActive = 0.f;
        Point lPose = {346.f, 758.f};
        left = blend(restL, lPose, holdT);
        leftElbow = -18.f * holdT;
    }

    // A07: 双手开心轻晃 (2.25s) — both paws raised swaying happily + ^ ^ squint + big smile.
    void applyA07(float p) {
        float up = envSmooth(p, .04f, .18f, .80f, .95f);
        float sway = sinf((p - .12f) * 18.f) * envSmooth(p, .08f, .20f, .78f, .88f);
        dx = 18.f * sway;
        dy += -14.f * up + 10.f * fabsf(sway);
        tilt = .062f * sway;
        hairSway = -18.f * sway;

        eyeL = eyeR = max(eyeL, up);
        joyL = joyR = up;
        blushAmt = .85f * up;
        mouthMode = 4;
        mouthAmt = .95f * up;

        leftActive = rightActive = S(.04f, .12f, p) * S(.96f, .88f, p);
        Point lUp = {218.f + 30.f * sway, 686.f - 22.f * sway};
        Point rUp = {952.f + 30.f * sway, 686.f + 22.f * sway};
        left = blend(restL, lUp, up);
        right = blend(restR, rUp, up);
        leftElbow = -14.f * up;
        rightElbow = 14.f * up;
    }

    // A08: 小害羞低头脸红 (2.33s) — shy duck, deep pink blush + /// lines, averted eyes, tucked paws.
    void applyA08(float p) {
        float shy = envSmooth(p, .06f, .24f, .72f, .94f);
        float wiggle = sinf(p * 11.f) * shy;
        dx = 8.f * wiggle;
        dy += 26.f * shy;
        tilt = -.042f * shy + .018f * wiggle;
        hairSway = -8.f * wiggle;

        gazeX = -24.f * shy;
        gazeY = 12.f * shy;
        browAmt = shy;
        browTilt = -.68f;
        browDrop = 6.f * shy;
        blushAmt = shy;
        blushLines = shy;
        mouthMode = 1;
        mouthAmt = .48f * shy;

        leftActive = rightActive = S(.06f, .16f, p) * S(.94f, .84f, p);
        left = blend(restL, {425.f + dx * .35f, 795.f + dy * .25f}, shy);
        right = blend(restR, {745.f + dx * .35f, 795.f + dy * .25f}, shy);
        leftElbow = -14.f * shy;
        rightElbow = 14.f * shy;
    }

    // A09: 惊喜小跳眨眼 (1.92s) — crouch anticipation, cute hop up, wide starry eyes, 'o' mouth, soft land.
    void applyA09(float p) {
        float crouch = envSmooth(p, .00f, .09f, .14f, .22f);
        float air = envSmooth(p, .14f, .34f, .44f, .64f);
        float settle = envSmooth(p, .58f, .68f, .74f, .88f);
        float blinkEnd = envSmooth(p, .74f, .79f, .84f, .91f);
        float spread = envSmooth(p, .12f, .24f, .66f, .82f);

        jumpY = 28.f * sinf(PI * sat((p - .14f) / .48f)) * (p >= .14f && p <= .62f ? 1.f : 0.f);
        float sq = -.058f * crouch + .018f * air - .046f * settle;
        squashY = 1.f + sq;
        squashX = 1.f - sq * .75f;
        hairSway = 0.f;

        eyeOpen = envSmooth(p, .08f, .18f, .64f, .74f);
        sparkle = eyeOpen;
        eyeL = eyeR = max(eyeL, blinkEnd);
        blushAmt = .65f * spread;
        mouthMode = (p < .62f) ? 2 : 4;
        mouthAmt = (p < .62f) ? envSmooth(p, .10f, .20f, .52f, .62f) : envSmooth(p, .62f, .70f, .82f, .94f);

        leftActive = rightActive = S(.06f, .14f, p) * S(.92f, .82f, p);
        left = blend(restL, {200.f, 718.f}, spread);
        right = blend(restR, {970.f, 718.f}, spread);
        leftElbow = -12.f * spread;
        rightElbow = 12.f * spread;
    }

    // A10: 摸头眯眼享受 (2.50s) — cozy smiling eyes, head tilts upward into hand, gentle left/right nuzzle.
    void applyA10(float p) {
        float cozy = envSmooth(p, .05f, .20f, .78f, .95f);
        float nuzzle = sinf((p - .14f) * 14.f) * envSmooth(p, .12f, .24f, .76f, .88f);
        dx = 16.f * nuzzle;
        dy += -12.f * cozy + 8.f * fabsf(nuzzle);
        tilt = .068f * nuzzle;
        hairSway = -16.f * nuzzle;

        eyeL = eyeR = max(eyeL, cozy);
        joyL = joyR = cozy;
        blushAmt = .88f * cozy;
        mouthMode = 4;
        mouthAmt = .55f * cozy;
        squashY = 1.f - .025f * cozy;
        squashX = 1.f + .020f * cozy;

        leftActive = rightActive = S(.04f, .06f, p) * S(.96f, .94f, p);
        left = blend(restL, {365.f + dx * .3f, 808.f}, cozy);
        right = blend(restR, {805.f + dx * .3f, 808.f}, cozy);
    }

    // A05: 气鼓鼓抗议 (2.25s) — furrowed V-brows, puffed cheeks, pout mouth, indignant dual-paw shakes.
    void applyA05(float p) {
        float mad = envSmooth(p, .04f, .16f, .80f, .95f);
        float shake = sinf((p - .10f) * 32.f) * envSmooth(p, .10f, .18f, .76f, .88f);
        dx = 12.f * shake;
        dy += 10.f * mad + 7.f * fabsf(shake);
        tilt = .036f * shake;
        hairSway = -10.f * shake;

        browAmt = mad;
        browTilt = .85f;
        browDrop = 22.f * mad;
        puff = .95f * mad;
        blushAmt = .65f * mad;
        mouthMode = 1;
        mouthAmt = mad;

        leftActive = rightActive = S(.04f, .12f, p) * S(.96f, .88f, p);
        left = blend(restL, {215.f + 14.f * shake, 768.f + 16.f * fabsf(shake)}, mad);
        right = blend(restR, {955.f + 14.f * shake, 768.f + 16.f * fabsf(shake)}, mad);
        leftElbow = -14.f * mad;
        rightElbow = 14.f * mad;
    }

    // A11: 超生气抗议 (2.33s) — steep V-brows, big chibi 'Д' shout, bright blush, anger vein '#', rapid tantrum!
    void applyA11(float p) {
        float mad = envSmooth(p, .03f, .13f, .82f, .95f);
        float tantrum = sinf((p - .06f) * 44.f) * envSmooth(p, .06f, .14f, .78f, .90f);
        dx = 16.f * tantrum;
        dy += -8.f * mad + 12.f * fabsf(tantrum);
        tilt = .048f * tantrum;
        hairSway = -16.f * tantrum;

        browAmt = mad;
        browTilt = 1.25f;
        browDrop = 28.f * mad;
        puff = 1.0f * mad;
        blushAmt = 1.0f * mad;
        veinAmt = mad;
        mouthMode = 3;
        mouthAmt = mad;

        leftActive = rightActive = S(.03f, .10f, p) * S(.96f, .88f, p);
        left = blend(restL, {205.f + 16.f * tantrum, 706.f + 24.f * max(0.f, tantrum)}, mad);
        right = blend(restR, {965.f + 16.f * tantrum, 706.f + 24.f * max(0.f, -tantrum)}, mad);
        leftElbow = -14.f * mad;
        rightElbow = 14.f * mad;
    }

    // A03a: 提起 (0.50s) — stretch softly upward, paws dangle/spread slightly.
    void applyA03a(float p) {
        float u = S(0.f, 1.f, p);
        dy += -8.f * u;
        jumpY = 18.f * u;
        squashY = mix(1.f, 1.028f, u);
        squashX = mix(1.f, .972f, u);
        eyeOpen = .55f * u;
        sparkle = .65f * u;
        mouthMode = 2;
        mouthAmt = .48f * u;
        leftActive = rightActive = (u > .001f ? 1.f : 0.f);
        left = blend(restL, {218.f, 895.f}, u);
        right = blend(restR, {952.f, 895.f}, u);
    }

    // A03b: 悬空轻晃 (seamless 48f loop) — gentle pendulum swing hanging from top.
    void applyA03b(float p) {
        float w = 2.f * PI * p;
        jumpY = 18.f + 5.f * cosf(w);
        swing = .105f * sinf(w);
        swingPivotY = 92.f;
        hairSway = -24.f * cosf(w - .45f);
        squashY = 1.028f;
        squashX = .972f;
        eyeOpen = .40f;
        gazeX = 14.f * sinf(w);
        blushAmt = .32f;
        leftActive = rightActive = 1.f;
        left = {218.f - 18.f * sinf(w - .3f), 895.f};
        right = {952.f - 18.f * sinf(w - .3f), 895.f};
    }

    // A04: 轻轻落地 (1.00s) — recover from (liftAmt, swingAmt) down to exact y=739 with soft squash rebound.
    void applyA04(float p, float liftAmt, float swingAmt) {
        float down = 1.f - S(0.f, .38f, p);
        float impact = envSmooth(p, .28f, .44f, .52f, .76f);
        float rebound = envSmooth(p, .62f, .74f, .80f, .96f);
        jumpY = (18.f * max(0.f, liftAmt)) * down;
        swing = swingAmt * (1.f - S(0.f, .48f, p));
        swingPivotY = 92.f;
        squashY = 1.f + .028f * max(0.f, liftAmt) * down - .078f * impact + .028f * rebound;
        squashX = 1.f - .024f * max(0.f, liftAmt) * down + .062f * impact - .020f * rebound;
        hairSway = 18.f * impact;
        leftActive = rightActive = S(1.f, .62f, p);
        left = blend(restL, {218.f, 895.f}, down);
        right = blend(restR, {952.f, 895.f}, down);
    }

    // R01 / R02: Horizontal drag-run (cohesive whole-body forward lean + elongated arms + trot/whirlwind).
    void applyRun(bool whirlwind, float phase, float yaw, float drive, float speed) {
        runMode = whirlwind ? 2 : 1;
        runPhase = phase;
        runYaw = clamp(yaw, -1.f, 1.f);
        runDrive = sat(drive);
        runSpeed = sat(speed);
        float w = 2.f * PI * phase;
        float facing = runYaw;
        float mag = fabsf(runYaw);
        float d = runDrive;

        // Smoothly hide static feet as the animated feet / whirlwind wheel fade in.
        const float walkW = whirlwind ? 0.f : (1.f - S(0.f, .50f, runSpeed));
        const float paceK = mix(1.f, .42f, walkW);
        footHide = S(.02f, .22f, max(d, mag * .65f));
        float bounce = whirlwind ? 4.f * cosf(2.f * w) * d : mix(16.f, 7.f, walkW) * fabsf(sinf(w)) * d;
        jumpY = (whirlwind ? 26.f : mix(6.f, 1.5f, walkW)) * d + bounce;
        // Cohesive whole-body forward lean around the lower belly/wheel pivot (zero head-off-belly shear).
        swingPivotY = 1140.f;
        swing = facing * (whirlwind ? .115f : .068f * paceK) * max(d, mag * .55f);
        dx = facing * (whirlwind ? 14.f : 12.f * paceK) * d;
        tilt = facing * (whirlwind ? .036f : .032f * paceK) * d;
        hairSway = -facing * (18.f * paceK + (whirlwind ? 48.f : 28.f * paceK) * d) + (whirlwind ? 6.f * sinf(4.f * w) : 4.f * paceK * sinf(2.f * w));

        gazeX = facing * 22.f;
        gazeY = -2.f * d;
        eyeOpen = (whirlwind ? .24f : .18f * paceK) * d;
        sparkle = (whirlwind ? .65f : .35f * paceK) * d;
        blushAmt = .48f * d;
        if (whirlwind) {
            browAmt = .65f * d;
            browTilt = .52f;
            browDrop = 14.f * d;
            mouthMode = 4;
            mouthAmt = .72f * d;
        } else {
            mouthMode = 4;
            mouthAmt = mix(.42f, .08f, walkW) * d;
        }

        // Coordinated elongated one-piece sprint arms (gentle swing when strolling).
        leftActive = rightActive = d;
        if (whirlwind) {
            float trailX = -facing * 115.f * d;
            float pump = sinf(2.f * w) * 28.f * d;
            left = {restL.x + trailX + pump, 824.f - 28.f * d - fabsf(pump) * .22f};
            right = {restR.x + trailX - pump, 824.f - 28.f * d - fabsf(pump) * .22f};
            leftElbow = facing * 14.f * d;
            rightElbow = facing * 14.f * d;
        } else {
            float armSwing = sinf(w) * mix(86.f, 44.f, walkW) * d;
            left = {restL.x + armSwing, 852.f - mix(24.f, 10.f, walkW) * d - fabsf(armSwing) * .25f};
            right = {restR.x - armSwing, 852.f - mix(24.f, 10.f, walkW) * d - fabsf(armSwing) * .25f};
            leftElbow = -18.f * paceK * d;
            rightElbow = 18.f * paceK * d;
        }
    }
};

// Eyelid, happy squint, wink, gaze shift, wide eyes, and glossy star sparkle.
// Bangs (hairMaskOf) always stay strictly in front of every eye effect.
inline V renderEye(const Pixel* src, V c, float x, float y, const Pose& p) {
    if (y < 496.f || y > 676.f) return c;
    bool left = x < 588.f;
    float cx = left ? 380.f : 785.f;
    float u = (x - cx) / 76.f;
    if (abs(u) > 1.66f) return c;

    V orig = unpremul(c);
    float visible = 1.f - hairMaskOf(orig);
    if (visible <= .01f) return c;

    float closed = left ? p.eyeL : p.eyeR;
    float joy = left ? p.joyL : p.joyR;
    bool redrawIris = (fabsf(p.gazeX) > .5f || fabsf(p.gazeY) > .5f || p.eyeOpen > .02f || p.sparkle > .02f);

    float topFade = S(496.f, 504.f, y);
    float botFade = S(680.f, 664.f, y);
    float sideFade = S(1.64f, 1.42f, abs(u));
    float socket = topFade * botFade * sideFade;
    if (socket <= .005f) return c;

    float gx = sat((x - (left ? 272.f : 690.f)) / (left ? 204.f : 206.f));
    V baseSide = left ? mix(unpremul(at(src, 272.f, 638.f)), unpremul(at(src, 476.f, 625.f)), gx)
                      : mix(unpremul(at(src, 690.f, 625.f)), unpremul(at(src, 896.f, 635.f)), gx);
    V grainSample = unpremul(at(src, x, 682.f));
    float noise = (grainSample.y - baseSide.y) * .16f;
    float shade = -3.f * S(555.f, 505.f, y) + 1.f * S(615.f, 664.f, y) + noise;
    V skin = light(baseSide, shade);
    skin.w = 255.f;

    float luma = (orig.x + orig.y + orig.z) / 3.f;
    float colorDiff = abs(orig.x - baseSide.x) + abs(orig.y - baseSide.y) + abs(orig.z - baseSide.z);
    float isEye = max(S(182.f, 118.f, luma),
                      joy > .2f ? S(4.f, 16.f, colorDiff) : S(8.f, 24.f, colorDiff));

    // Step 1: If we need shifted gaze / wide open / sparkle (and not purely squinted), cleanly redraw plush iris.
    if (redrawIris && joy < .98f) {
        // Erase original eye cleanly.
        c = mix(c, skin, socket * isEye * visible * (1.f - joy));
        float cy = 590.f + p.gazeY * .5f - 4.f * p.eyeOpen;
        float rx = 78.f + 3.f * p.eyeOpen;
        float ry = 66.f + 8.f * p.eyeOpen;
        float ox = (x - (cx + p.gazeX)) / rx;
        float oy = (y - cy) / ry;
        float d = ox * ox + oy * oy;
        float flatTop = 536.f - 8.f * p.eyeOpen;
        float lidCut = flatTop - y;
        float border = max(d - 1.f, lidCut / 24.f);
        if (border < .14f) {
            float splitY = cy + 6.f - 2.f * p.eyeOpen;
            V pinkCol = left ? rgb(192, 114, 118) : rgb(228, 148, 148);
            V blueCol = left ? rgb(142, 158, 178) : rgb(175, 189, 206);
            V col = mix(pinkCol, blueCol, S(splitY - 3.f, splitY + 3.f, y));
            col = light(col, -12.f * S(flatTop + 26.f, flatTop + 2.f, y));
            if (p.sparkle > .02f) {
                float h1 = sq((x - (cx + p.gazeX - 20.f)) / 10.f) + sq((y - (cy - 8.f - 4.f * p.eyeOpen)) / 10.f);
                float h2 = sq((x - (cx + p.gazeX + 22.f)) / 6.f) + sq((y - (cy + 18.f)) / 6.f);
                float star = max(S(1.1f, .4f, h1), S(1.0f, .4f, h2) * .70f) * p.sparkle;
                col = mix(col, rgb(255, 250, 246), star * .90f);
            }
            col = mix(col, ink, S(-.13f, -.03f, d - 1.f));
            float cov = S(.08f, -.05f, border) * (1.f - S(.30f, .70f, joy)) * visible;
            c = mix(c, col, cov);
            float lashY = flatTop + 4.f * sq(ox) - 2.f;
            float lashW = (11.5f - 1.0f * p.eyeOpen) * S(1.18f, .92f, abs(ox));
            float lash = S(lashW + 2.2f, lashW - 1.5f, abs(y - lashY)) * S(1.16f, 1.00f, abs(ox));
            c = mix(c, ink, lash * (1.f - S(.25f, .60f, joy)) * visible);
        }
    }

    if (closed <= .005f && joy <= .005f) return c;

    float a = S(0.f, .24f, max(closed, joy));
    float meetY = 626.f - 10.f * sq(u);
    float blinkEdge = mix(522.f, meetY, closed);
    float lowEdge = mix(664.f, meetY + 2.f, S(.42f, 1.f, closed));
    float upperCover = S(blinkEdge + 8.f, blinkEdge - 3.f, y);
    float lowerCover = S(lowEdge - 10.f, lowEdge + 2.f, y) * S(.42f, .96f, closed);
    float fullyClosed = S(.84f, 1.f, closed);
    float blinkCover = max(max(upperCover, lowerCover), fullyClosed) * socket * (redrawIris ? 1.f : isEye);
    float joyFill = S(0.f, .34f, joy) * socket * (redrawIris ? 1.f : isEye);
    float cover = max(blinkCover, joyFill) * a * visible;
    c = mix(c, skin, cover);

    float joyArch = 576.f + 30.f * sq(u);
    float edge = mix(blinkEdge, joyArch, S(0.f, .45f, joy));
    float rim = (1.08f - .08f * closed) - abs(u);
    float width = mix(10.5f - 2.0f * closed, 8.6f, joy) * S(-.04f, .24f, rim);
    float lash = S(width + 2.0f, width - 1.2f, abs(y - edge)) * S(-.01f, .05f, rim);
    return mix(c, ink, lash * a * visible);
}

// Expressive tilted eyebrows (angry V-brows / shy worried brows).
// Uses local above/below brighter fur sampling so thin brows over bangs erase seamlessly.
inline V renderBrows(const Pixel* src, V c, float x, float y, const Pose& p) {
    if (p.browAmt <= .01f || y < 360.f || y > 518.f) return c;
    bool left = x < 588.f;
    float cx = left ? 380.f : 785.f;
    float side = left ? 1.f : -1.f;
    float dx = x - cx;
    if (fabsf(dx) > 120.f) return c;

    V orig = unpremul(c);
    float silAlpha = S(120.f, 220.f, orig.w);
    if (silAlpha <= .01f) return c;

    // Erase dark thin original brow & eyelid crease pixels using local vertical background.
    float luma = (orig.x + orig.y + orig.z) / 3.f;
    float eraseZone = S(368.f, 380.f, y) * S(514.f, 502.f, y) * S(118.f, 92.f, fabsf(dx));
    float isBrow = S(168.f, 102.f, luma);
    V upBg = unpremul(at(src, x, y - 16.f));
    V dnBg = unpremul(at(src, x, y + 16.f));
    float upLum = upBg.x + upBg.y + upBg.z;
    float dnLum = dnBg.x + dnBg.y + dnBg.z;
    V localBg = (upLum >= dnLum) ? upBg : dnBg;
    localBg.w = 255.f;
    c = mix(c, localBg, eraseZone * isBrow * p.browAmt * silAlpha);

    // Draw bold angled brow line: browTilt > 0 slopes inward downward (angry V), < 0 slopes outward (shy).
    float u = dx / 88.f;
    float slope = side * p.browTilt * 28.f;
    float by = 436.f + p.browDrop + slope * u;
    float w = 6.5f * S(1.08f, .70f, fabsf(u));
    float line = S(w + 2.2f, w - 1.2f, fabsf(y - by)) * S(1.06f, .90f, fabsf(u));
    return mix(c, ink, line * p.browAmt * silAlpha);
}

// Extra rosy blush & cute diagonal shy hash marks (///), respecting bangs!
inline V renderBlush(V c, float x, float y, const Pose& p) {
    if (p.blushAmt <= .01f || y < 628.f || y > 758.f) return c;
    bool left = x < 588.f;
    float cx = left ? 328.f : 850.f;
    float u = (x - cx) / 76.f;
    float v = (y - 692.f) / 42.f;
    float r2 = u * u + v * v;
    if (r2 > 1.4f) return c;
    V orig = unpremul(c);
    float visible = 1.f - hairMaskOf(orig);
    if (visible <= .01f) return c;
    float glow = S(1.3f, 0.f, r2) * p.blushAmt * visible;
    c = mix(c, rgb(246, 146, 142), glow * .46f);
    if (p.blushLines > .02f && r2 < .72f) {
        float stripe = 0.f;
        for (int k = -1; k <= 1; ++k) {
            float sx = x - (cx + k * 24.f) + (y - 692.f) * .45f;
            stripe = max(stripe, S(4.2f, 1.5f, fabsf(sx)) * S(18.f, 10.f, fabsf(y - 692.f)));
        }
        c = mix(c, rgb(228, 102, 106), stripe * p.blushLines * visible * .78f);
    }
    return c;
}

// Cute chibi red anger vein '#' on upper-right bangs area for A11.
inline V renderVein(V c, float x, float y, const Pose& p) {
    if (p.veinAmt <= .01f) return c;
    float ux = x - 860.f, uy = y - 310.f;
    if (fabsf(ux) > 78.f || fabsf(uy) > 78.f) return c;
    float cs = cosf(.22f), sn = sinf(.22f);
    float rx = ux * cs - uy * sn, ry = ux * sn + uy * cs;
    auto arc = [&](float cx, float cy) {
        float d = sqrtf(sq(rx - cx) + sq(ry - cy));
        return S(8.5f, 4.f, fabsf(d - 30.f)) * S(34.f, 24.f, fabsf(rx)) * S(34.f, 24.f, fabsf(ry));
    };
    float mark = max(max(arc(-40.f, -40.f), arc(40.f, -40.f)), max(arc(-40.f, 40.f), arc(40.f, 40.f)));
    float outline = S(.05f, .35f, mark);
    c = mix(c, rgb(255, 248, 245), outline * p.veinAmt * .92f);
    return mix(c, rgb(232, 48, 58), mark * p.veinAmt);
}

// Unified mouth renderer supporting original smile, chip munch, pout, 'o', 'Д', 'D', yawn.
inline V lips(const Pixel* src, V c, float x, float y, const Pose& p) {
    float u = (x - 585.f) / 44.f;
    if (abs(u) > 1.65f || y < 626.f || y > 744.f) return c;

    V mouthSkin = mix(unpremul(at(src, 526.f, 675.f)), unpremul(at(src, 644.f, 675.f)), sat((x - 526.f) / 118.f));
    mouthSkin.w = 255.f;

    if (p.mouthMode > 0 && p.mouthAmt > .01f) {
        float a = p.mouthAmt;
        // Erase original smile line cleanly before drawing new mouth.
        c = mix(c, mouthSkin, S(0.f, .35f, a) * S(36.f, 18.f, abs(y - 677.f)) * S(1.45f, 1.0f, abs(u)));
        if (p.mouthMode == 1) {
            // Pout / frown arch (A05, A08).
            float pout = 675.f + 16.f * u * u;
            float line = S(5.f, 1.4f, abs(y - pout)) * S(.92f, .72f, abs(u));
            return mix(c, ink, line * a);
        } else if (p.mouthMode == 2) {
            // Cute surprised 'o' mouth (A09, A03a).
            float v = (y - 679.f) / (18.f + 8.f * a);
            float d = sq(u * 1.45f) + sq(v);
            V inside = mix(rgb(112, 42, 44), rgb(232, 114, 110), S(.1f, .7f, v));
            return mix(c, mix(ink, inside, S(.90f, .52f, d)), S(1.08f, .86f, d) * a);
        } else if (p.mouthMode == 3) {
            // Chibi furious shout 'Д' (A11).
            float v = (y - 685.f) / (28.f + 10.f * a);
            float arch = sq(u * 1.05f) + sq(v + .25f) - 1.f;
            float cut = (669.f + 10.f * u * u) - y;
            float d = max(arch, cut / 16.f);
            V inside = mix(rgb(108, 36, 38), rgb(236, 102, 100), S(-.1f, .65f, v));
            return mix(c, mix(ink, inside, S(-.06f, -.26f, d)), S(.08f, -.06f, d) * a);
        } else if (p.mouthMode == 4) {
            // Happy open 'D' grin (A02, A06, A07, A10, R01, R02).
            float v = (y - 673.f) / (18.f + 8.f * a);
            float oval = sq(u * 1.14f) + sq(v - .08f) - 1.f;
            float top = (669.f + 3.f * u * u) - y;
            float d = max(oval, top / 10.f);
            V inside = mix(rgb(122, 46, 48), rgb(242, 126, 118), S(.0f, .75f, v));
            return mix(c, mix(ink, inside, S(-.08f, -.28f, d)), S(.08f, -.06f, d) * a);
        } else if (p.mouthMode == 6) {
            // Small sleepy yawn (I04).
            float v = (y - 683.f) / (12.f + 22.f * a);
            float d = sq(u * 1.35f) + sq(v);
            V inside = mix(rgb(112, 42, 44), rgb(228, 126, 120), S(-.1f, .6f, v));
            return mix(c, mix(ink, inside, S(.86f, .54f, d)), S(1.06f, .86f, d) * a);
        }
    }

    float a = max(p.open, p.puff);
    if (a <= .005f) return c;
    c = mix(c, mouthSkin, S(0.f, .42f, a) * S(30.f, 14.f, abs(y - 675.f)) * S(1.34f, .95f, abs(u)));
    float grin = 683.f - 17.f * u * u - 6.f * p.chew;
    float line = S(5.f, 1.f, abs(y - grin)) * S(1.f, .83f, abs(u));
    c = mix(c, ink, line * S(0.f, .5f, p.puff));
    float v = (y - 675.f) / (4.f + 34.f * p.open);
    float d = u * u * .78f + v * v;
    V inside = mix(rgb(86, 33, 34), rgb(232, 109, 104), S(.28f, .39f, v - .44f * u * u));
    return mix(c, mix(ink, inside, S(.95f, .65f, d)), S(1.08f, .92f, d) * S(0.f, .45f, p.open));
}

// Whole-body canvas -> source mapping with optional outer side-hair sway.
struct BodySample { float y, sx, sy, belly, r, curl; };
inline BodySample sampleBodyWarp(const Pose& p, float x, float wy, bool swayHair) {
    float y = wy + p.jumpY;
    if (fabsf(p.swing) > .0005f) {
        float cs = cosf(-p.swing), sn = sinf(-p.swing);
        float px = x - 588.f, py = y - p.swingPivotY;
        x = 588.f + px * cs - py * sn;
        y = p.swingPivotY + px * sn + py * cs;
    }
    if (fabsf(p.squashX - 1.f) > .0005f || fabsf(p.squashY - 1.f) > .0005f) {
        x = 588.f + (x - 588.f) / p.squashX;
        y = 1322.f + (y - 1322.f) / p.squashY;
    }
    float belly = S(754.f, 980.f, y) * S(1265.f, 1070.f, y);
    float follow = S(1085.f, 720.f, y);
    float hair = S(624.f, 1060.f, y) * S(1225.f, 1130.f, y);
    float expansion = (.076f * p.breath + .021f * p.chew) * belly;
    float face = S(790.f, 690.f, y) * S(550.f, 657.f, y);
    float bodyshift = follow * p.dx;
    float chin = S(1250.f, 790.f, y);
    float fall = chin * p.dy;
    float drop = (p.breath * 10.f + p.chew * 6.f) * S(1005.f, 1195.f, y) * S(1270.f, 1230.f, y);
    float d = x - 588.f, r = abs(d);
    // Keep curl strictly outside the 3D plush belly silhouette (max r ~ 420 at y=1045).
    float bellyEdge = 434.f - 62.f * sq((y - 1045.f) / 235.f);
    float curl = S(bellyEdge, bellyEdge + 68.f, r) * hair;
    float side = d > 0.f ? 1.f : -1.f;
    float bulge = expansion * (1.f - .93f * S(393.f, 550.f, r));
    float cheek = face * p.puff * S(54.f, 275.f, r) * S(448.f, 312.f, r);
    float angle = follow * p.tilt;
    float sx = x - bodyshift + angle * (y - p.bodyPivotY) - bulge * d - side * 15.f * cheek;
    float sy = y - fall - angle * d - drop - 11.f * cheek + curl * .55f * fall;
    if (swayHair) {
        sx -= side * 12.f * p.hair * curl + p.hairSway * curl;
        sy += curl * 7.f * p.hair;
    }
    return {y, sx, sy, belly, r, curl};
}

// Source -> canvas: invert the undistorted body warp so paw roots stay glued to the moving body.
inline Point bodyPointOnCanvas(const Pose& p, Point s) {
    Point c = s;
    for (int it = 0; it < 6; ++it) {
        BodySample w = sampleBodyWarp(p, c.x, c.y, false);
        c.x += s.x - w.sx;
        c.y += s.y - w.sy;
    }
    return c;
}

// Root sits glued on the resting plush paw; tip extends by pose offset rotated with whole-body swing.
inline void computeArmEndpoints(const Pose& p, bool left, Point& root, Point& tip) {
    root = bodyPointOnCanvas(p, left ? REST_PAW_L : REST_PAW_R);
    Point now = left ? p.left : p.right;
    Point rest = left ? p.restL : p.restR;
    Point delta = {now.x - rest.x, now.y - rest.y};
    if (fabsf(p.swing) > .0005f) {
        delta = rot(delta, p.swing);
    }
    tip = {root.x + delta.x, root.y + delta.y};
}

// Displacement-driven seamless trigger transition:
// armAlpha reaches 1.0 slightly BEFORE eraseW fades out the resting paw mound,
// eliminating both double-layer silhouettes and translucent chest gaps.
inline void computeArmTransition(const Pose& p, bool left, float& armAlpha, float& eraseW) {
    float active = left ? p.leftActive : p.rightActive;
    if (active <= .001f) {
        armAlpha = 0.f;
        eraseW = 0.f;
        return;
    }
    Point root, tip;
    computeArmEndpoints(p, left, root, tip);
    float len0 = sqrtf(sq(tip.x - root.x) + sq(tip.y - root.y));
    float gate = S(0.f, .02f, active);
    armAlpha = S(.5f, 8.f, len0) * gate;
    eraseW = S(2.5f, 12.f, len0) * gate;
}

struct Canvas {
    Pixel* dst;
    int w, h;
    float step, ox, oy;

    Canvas(Pixel* out, int scale)
        : dst(out), w(W / scale), h(H / scale),
          step(scale / K), ox((.5f * scale - 56.f) / K - .5f), oy((.5f * scale - 41.f) / K - .5f) {}

    template<class F> void box(float x, float y, float rx, float ry, F fn) {
        int left = max(0, int((x - rx - ox) / step));
        int right = min(w, int((x + rx - ox) / step + 2));
        int top = max(0, int((y - ry - oy) / step));
        int bottom = min(h, int((y + ry - oy) / step + 2));
        for (int j = top; j < bottom; ++j) {
            for (int i = left; i < right; ++i) {
                Pixel& d = dst[j * w + i];
                d = pack(fn(read(d), ox + i * step - x, oy + j * step - y));
            }
        }
    }

    void body(const Pixel* src, const Pixel* armlessSrc, const Pose& p, float eraseL, float eraseR) {
        const bool hasEyes = (p.eyeL + p.eyeR + p.joyL + p.joyR + p.eyeOpen + p.sparkle + fabsf(p.gazeX) + fabsf(p.gazeY)) > .001f;
        const bool hasMouth = (p.open + p.puff + p.mouthAmt) > .005f;
        const bool hasBrows = p.browAmt > .01f;
        const bool hasBlush = p.blushAmt > .01f;
        const bool hasVein = p.veinAmt > .01f;
        const bool doHairSway = (fabsf(p.hairSway) > .5f || p.hair > .01f);
        const bool doArmless = (armlessSrc != nullptr && (eraseL > .005f || eraseR > .005f));

        for (int j = 0; j < h; ++j) {
            const float wy = oy + j * step;
            Pixel* row = dst + j * w;
            for (int i = 0; i < w; ++i) {
                const float wx = ox + i * step;
                BodySample wp = sampleBodyWarp(p, wx, wy, doHairSway);
                float y = wp.y, sx = wp.sx, sy = wp.sy, belly = wp.belly, r = wp.r;
                V c = at(src, sx, sy);

                // Smoothly swap in the aligned armless plush chest patch only under lifted paw(s),
                // protecting foreground cool sage-grey bangs so hair stays crisp and motionless.
                if (doArmless && sy > 735.f && sy < 1035.f) {
                    float swapW = 0.f;
                    if (eraseL > .005f) {
                        float dl = sqrtf(sq((sx - 296.f) / 148.f) + sq((sy - 882.f) / 126.f));
                        swapW = max(swapW, S(1.06f, .72f, dl) * eraseL);
                    }
                    if (eraseR > .005f) {
                        float dr = sqrtf(sq((sx - 864.f) / 142.f) + sq((sy - 882.f) / 124.f));
                        swapW = max(swapW, S(1.06f, .72f, dr) * eraseR);
                    }
                    if (swapW > .005f) {
                        if (sy < 808.f) {
                            swapW *= (1.f - hairMaskOf(unpremul(c)));
                        }
                        if (swapW > .005f) {
                            c = mix(c, at(armlessSrc, sx, sy), swapW);
                        }
                    }
                }

                // Smoothly fade out static feet during running (R01/R02) while preserving the round belly contour!
                if (p.footHide > .005f && sy > 1180.f) {
                    float bellyRim = 1286.f - 62.f * sq(clamp((sx - 588.f) / 300.f, -1.3f, 1.3f));
                    float mask = 1.f - p.footHide * S(bellyRim - 14.f, bellyRim + 14.f, sy) * S(395.f, 325.f, fabsf(sx - 588.f));
                    // Also add gentle taupe belly-bottom outline as the feet disappear.
                    if (sy > bellyRim - 12.f && sy < bellyRim + 12.f && fabsf(sx - 588.f) < 320.f) {
                        float rim = S(10.f, 2.f, fabsf(sy - bellyRim)) * p.footHide;
                        c = mix(c, light(rgb(154, 124, 112), -18.f), rim * .32f);
                    }
                    c *= mask;
                }

                if (hasBrows && sy > 360.f && sy < 518.f) c = renderBrows(src, c, sx, sy, p);
                if (hasEyes && sy > 496.f && sy < 680.f) c = renderEye(src, c, sx, sy, p);
                if (hasBlush && sy > 628.f && sy < 758.f) c = renderBlush(c, sx, sy, p);
                if (hasMouth && sy > 626.f && sy < 744.f) c = lips(src, c, sx, sy, p);
                if (hasVein && sy > 225.f && sy < 395.f) c = renderVein(c, sx, sy, p);
                if (y > 765.f && y < 1265.f) {
                    float luminous = S(403.f, 104.f, r) * belly;
                    c = light(c, (7.f * luminous - 3.f * belly) * p.breath * c.w / 255.f);
                }
                // Composite over existing background (so animated run feet / whirlwind wheel show underneath!).
                if (p.runMode > 0) {
                    V dstBg = read(row[i]);
                    float a = c.w / 255.f;
                    row[i] = pack(c + dstBg * (1.f - a));
                } else {
                    row[i] = pack(c);
                }
            }
        }
    }

    // Back layer of the foil packet (E03).
    void packetBack(const Pose& p) {
        if (p.bagAlpha <= .005f || p.bagScale <= .05f) return;
        float a = p.bagAngle, cs = cosf(a), sn = sinf(a), size = p.bagScale;
        box(p.bag.x, p.bag.y, 240.f, 240.f, [&](V base, float x, float y) {
            float v = (-sn * x + cs * y) / size;
            float u = (cs * x + sn * y) / size;
            float side = abs(u);
            float backLip = -170.f + 16.f * sq(u / 155.f);
            float frontLip = -140.f + 22.f * sq(u / 155.f);
            float edge = 138.f + 12.f * cosf(v * .018f) + 22.f * S(92.f, 155.f, abs(v)) - 6.f * p.chew;
            float border = max(side - edge, max(backLip - v, v - (frontLip + 18.f)));
            float aa = step / size;
            if (border > aa) return base;
            V inner = mix(rgb(112, 48, 22), rgb(62, 24, 14), S(backLip, frontLip + 12.f, v));
            if (v < backLip + 10.f) inner = mix(rgb(255, 222, 118), inner, S(backLip + 3.f, backLip + 10.f, v));
            float cov = p.bagAlpha * S(aa, -aa, border);
            return mix(base, inner, cov);
        });
    }

    // Front layer of the foil packet (E03).
    void packetFront(const Pose& p) {
        if (p.bagAlpha <= .005f || p.bagScale <= .05f) return;
        float a = p.bagAngle, cs = cosf(a), sn = sinf(a), size = p.bagScale;
        box(p.bag.x, p.bag.y, 250.f, 250.f, [&](V base, float x, float y) {
            float v = (-sn * x + cs * y) / size;
            float u = (cs * x + sn * y) / size;
            float side = abs(u), end = abs(v);
            float lip = -140.f + 22.f * sq(u / 155.f);
            float crimp = 2.6f * (0.5f + 0.5f * cosf(u * .24f));
            float edge = 138.f + 12.f * cosf(v * .018f) + 22.f * S(92.f, 155.f, end) - 6.f * p.chew;
            float bottom = v - (155.f - crimp);
            float border = max(side - edge, max(lip - v, bottom));
            float aa = step / size;
            float shadow = S(30.f, 0.f, border) * S(-145.f, 40.f, v) * p.bagAlpha;
            base = light(base, -26.f * shadow * base.w / 255.f);
            if (border > aa) return base;
            float reflect = 18.f * cosf((u + 26.f) * .017f)
                          + 12.f * sinf(u * .065f) * S(54.f, 145.f, side)
                          + 14.f * sinf((u + .12f * v) * .12f) * S(42.f, 155.f, end);
            V foil = mix(rgb(228, 56, 40), rgb(162, 24, 46), S(-80.f, 152.f, v));
            float band = v - 22.f * cosf(u * .018f);
            if (band > 62.f) foil = mix(foil, rgb(251, 134, 34), S(62.f, 76.f, band));
            if (v > 128.f || v < lip + 26.f) {
                foil = mix(rgb(255, 192, 56), rgb(248, 168, 42), S(128.f, 154.f, v));
                reflect += 12.f * cosf(u * .24f);
            }
            if (abs(v - lip - 24.f) < 3.f || abs(v - 127.f) < 3.f) foil = rgb(255, 240, 158);
            if (v < lip + 7.f) foil = mix(rgb(255, 232, 136), foil, S(lip + 1.f, lip + 7.f, v));
            float medal = sq((u + 2.f) / 102.f) + sq((v + 4.f) / 80.f);
            foil = mix(foil, rgb(255, 214, 96), S(1.08f, .96f, medal));
            if (medal < .88f) foil = rgb(255, 247, 204);
            for (int i = 0; i < 2; ++i) {
                float r = i ? -.52f : .44f;
                float xx = u + (i ? -20.f : 34.f), yy = v + (i ? -14.f : 12.f);
                float g = (xx + r * yy) / 62.f, h = (yy - r * xx) / 42.f;
                float f = g * g + h * h;
                if (f < 1.15f) {
                    V chipCol = light(rgb(255, 190, 46), 20.f * cosf(15.f * g) + 18.f * h);
                    foil = mix(chipCol, rgb(176, 82, 22), S(.88f, 1.02f, f));
                }
            }
            foil = light(foil, reflect - 20.f * S(122.f, 156.f, side));
            float rimShade = S(-2.5f * aa, 0.f, border);
            foil = mix(foil, light(foil, -46.f), rimShade * .55f);
            float cov = p.bagAlpha * S(aa, -aa, border);
            return mix(base, foil, cov);
        });
    }

    // Curved ridged potato crisp (E03).
    void crisp(Point center, float angle, float size, float bitten) {
        if (size < .03f) return;
        float sn = sinf(angle), cs = cosf(angle);
        box(center.x, center.y, 132.f * size + 6.f, 132.f * size + 6.f, [&](V base, float dx, float dy) {
            float x = (dx * cs + dy * sn) / (108.f * size);
            float y = (dy * cs - dx * sn) / (88.f * size);
            float grain = sinf(x * 114.f + y * 69.f) * sinf(x * 32.f - y * 158.f);
            float z = y - .27f * sq(x) + .10f;
            float d = x * x + z * z - 1.f + .040f * sinf(x * 13.f + y * 5.f) + .022f * cosf(18.f * y);
            float aa = step / (74.f * size);
            if (bitten > 0.f) {
                d = max(d, .34f * bitten - (sq(x - .84f) + sq(y + .26f)) + .042f * cosf(y * 26.f));
            }
            base = light(base, -22.f * S(.42f, 0.f, d) * S(-.3f, .8f, y) * base.w / 255.f);
            if (d > aa) return base;
            float wave = cosf(24.f * x + 3.f * z * z);
            float key = -20.f * z + 13.f * x + 22.f * wave + 3.5f * grain;
            V gold = mix(rgb(252, 186, 44), rgb(255, 226, 114), S(-.5f, .90f, -z));
            gold = light(gold, key);
            gold = mix(gold, rgb(174, 86, 20), S(-.18f, -.03f, d));
            if (y < -.36f) gold = mix(gold, rgb(255, 232, 130), S(-.13f, -.03f, d));
            if (grain > .96f) gold = light(gold, -38.f);
            return mix(base, gold, S(aa, -aa, d));
        });
    }

    // Soft plush strawberry daifuku (E01 / E02).
    void daifuku(Point center, float angle, float size, float alpha, float bitten) {
        if (alpha <= .01f || size < .05f) return;
        float cs = cosf(angle), sn = sinf(angle);
        box(center.x, center.y, 130.f * size, 120.f * size, [&](V base, float dx, float dy) {
            float x = (dx * cs + dy * sn) / (94.f * size);
            float y = (dy * cs - dx * sn) / (76.f * size);
            // Plump mochi dome (slightly flatter bottom).
            float dome = sq(x) + sq(y * (y > 0.f ? 1.15f : .92f)) - 1.f;
            float d = dome;
            if (bitten > .01f) {
                float bx = x - .66f, by = y + .42f;
                d = max(d, .52f * bitten - (sq(bx * 1.1f) + sq(by * 1.1f)) + .04f * cosf(atan2f(by, bx) * 6.f));
            }
            float aa = step / (68.f * size);
            base = light(base, -20.f * S(.35f, 0.f, d) * S(-.2f, .8f, y) * alpha * base.w / 255.f);
            if (d > aa) return base;
            // Cream-pink mochi skin with inner strawberry peek where bitten!
            V col = mix(rgb(255, 246, 240), rgb(246, 212, 218), S(-.5f, .9f, y));
            float berry = sq(x) + sq(y + .08f);
            col = mix(col, rgb(248, 178, 186), S(.55f, .10f, berry) * .35f);
            if (bitten > .1f && x > .22f && y < .08f) {
                float inside = S(.20f, .42f, x) * S(.14f, -.10f, y);
                col = mix(col, rgb(232, 76, 86), inside * .92f);
            }
            // Cute tiny green leaf crown at top-left.
            float leaf = sq((x + .12f) / .28f) + sq((y + .96f) / .22f);
            if (leaf < 1.f && bitten < .5f) {
                col = mix(col, rgb(126, 178, 86), S(1.f, .6f, leaf));
            }
            // Soft warm outline
            float rim = S(-.16f, -.02f, d);
            col = mix(col, rgb(186, 134, 132), rim * .75f);
            return mix(base, col, alpha * S(aa, -aa, d));
        });
    }

    // Tri-color hanami dango skewer (E02).
    void dango(Point center, float angle, float size, float alpha, float bitten) {
        if (alpha <= .01f || size < .05f) return;
        float cs = cosf(angle), sn = sinf(angle);
        box(center.x, center.y, 130.f * size, 175.f * size, [&](V base, float dx, float dy) {
            float x = (dx * cs + dy * sn) / size;
            float y = (dy * cs - dx * sn) / size;
            float aa = step / size;
            // Bamboo stick
            float stickD = max(fabsf(x) - 6.5f, max(-126.f - y, y - 148.f));
            if (stickD <= aa) {
                V stick = mix(rgb(228, 194, 136), rgb(174, 132, 78), S(-6.f, 6.f, x));
                base = mix(base, stick, alpha * S(aa, -aa, stickD));
            }
            // Three glossy plump balls: pink (top), cream (mid), matcha green (bottom).
            const float ys[3] = {-92.f, -22.f, 48.f};
            const V cols[3] = {rgb(248, 166, 182), rgb(252, 246, 232), rgb(164, 206, 132)};
            const V rims[3] = {rgb(188, 108, 122), rgb(192, 174, 152), rgb(96, 134, 72)};
            for (int k = 2; k >= 0; --k) {
                float u = x / 42.f, v = (y - ys[k]) / 38.f;
                float d = sq(u) + sq(v) - 1.f;
                if (k == 0 && bitten > .01f) {
                    d = max(d, .62f * bitten - (sq(u + .45f) + sq(v + .38f)));
                }
                if (d > aa / 40.f) continue;
                float z = sqrtf(max(0.f, 1.f - min(1.f, d + 1.f)));
                V c = light(cols[k], 18.f * z - 12.f * v - 8.f * u);
                // Glossy highlight dot
                float hi = sq(u + .32f) + sq(v + .34f);
                c = mix(c, rgb(255, 255, 252), S(.18f, .02f, hi) * .72f);
                c = mix(c, rims[k], S(-.18f, -.03f, d));
                base = mix(base, c, alpha * S(aa / 36.f, -aa / 36.f, d));
            }
            return base;
        });
    }

    // True 3D plush 9-Slice Bezier-skinned capsule arm (replaces procedural SDF plushArm when textured asset is available).
    void plushArmTex(const Pixel* armTex, int armW, int armH, const Pose& p, bool left, float armAlpha) {
        if (armAlpha <= .005f) return;
        Point root, tip;
        computeArmEndpoints(p, left, root, tip);
        float vx0 = tip.x - root.x, vy0 = tip.y - root.y;
        float len0 = sqrtf(vx0 * vx0 + vy0 * vy0);
        float invLen = 1.f / max(1.f, len0);
        float dirX = vx0 * invLen, dirY = vy0 * invLen;
        float elbow = (left ? p.leftElbow : p.rightElbow) * armAlpha;
        Point mid = blend(root, tip, .5f);
        Point ctrl = {mid.x + (-dirY) * elbow, mid.y + dirX * elbow};

        // Match constant resting round plush paw radius.
        const float rWorld = left ? 91.f : 87.f;
        const float pad = rWorld * 1.48f;
        float minX = min({root.x, ctrl.x, tip.x}) - pad;
        float maxX = max({root.x, ctrl.x, tip.x}) + pad;
        float minY = min({root.y, ctrl.y, tip.y}) - pad;
        float maxY = max({root.y, ctrl.y, tip.y}) + pad;

        // Precompute Bezier polyline spine, cumulative arc length, and smooth unit vertex tangents outside pixel loop.
        constexpr int MAX_N = 8;
        const int N = (fabsf(elbow) < 1.f || len0 < 10.f) ? 1 : MAX_N;
        Point Q[MAX_N + 1], VT[MAX_N + 1];
        float SArc[MAX_N + 1];
        SArc[0] = 0.f;
        if (N == 1) {
            Q[0] = root;
            Q[1] = tip;
            SArc[1] = len0;
            Point tDef = (len0 > .5f) ? Point{dirX, dirY} : Point{1.f, 0.f};
            VT[0] = VT[1] = tDef;
        } else {
            for (int k = 0; k <= N; ++k) {
                float u = float(k) / float(N), iu = 1.f - u;
                Q[k] = {iu * iu * root.x + 2.f * iu * u * ctrl.x + u * u * tip.x,
                        iu * iu * root.y + 2.f * iu * u * ctrl.y + u * u * tip.y};
                if (k > 0) {
                    SArc[k] = SArc[k - 1] + sqrtf(sq(Q[k].x - Q[k - 1].x) + sq(Q[k].y - Q[k - 1].y));
                }
                float tx = 2.f * iu * (ctrl.x - root.x) + 2.f * u * (tip.x - ctrl.x);
                float ty = 2.f * iu * (ctrl.y - root.y) + 2.f * u * (tip.y - ctrl.y);
                float tl = sqrtf(tx * tx + ty * ty);
                VT[k] = (tl > 1e-4f) ? Point{tx / tl, ty / tl} : Point{dirX, dirY};
            }
        }
        const float LTotal = SArc[N];
        const float armCy = float(armH) * 0.5f;
        const float armR = float(armH) * (80.f / 256.f);
        const float armX0 = float(armW) * (148.f / 512.f);
        const float armX1 = float(armW) * (364.f / 512.f);
        const float scaleTex = armR / rWorld;
        const float LTex = armX1 - armX0;
        const float LNeed = LTotal * scaleTex;
        const float effScale = min(1.f, LTex / max(1.f, LNeed));
        const bool singleSample = (LNeed >= LTex);
        const float maxDist2 = sq(rWorld * 1.42f);

        // Soft per-side lighting color gain calibrated from resting paw mean vs arm center mean.
        V pawMean = left ? p.pawLeftMean : p.pawRightMean;
        V armMean = sampleArmCrossMean(armTex, armW, armH);
        V gain = {
            clamp(pawMean.x / max(1.f, armMean.x), .86f, 1.14f),
            clamp(pawMean.y / max(1.f, armMean.y), .86f, 1.14f),
            clamp(pawMean.z / max(1.f, armMean.z), .86f, 1.14f),
            1.f
        };

        const float boxCx = .5f * (minX + maxX);
        const float boxCy = .5f * (minY + maxY);
        box(boxCx, boxCy, .5f * (maxX - minX), .5f * (maxY - minY),
            [&](V base, float mx, float my) {
                float px = mx + boxCx, py = my + boxCy;
                float bestD2 = 1e20f, bestSegT = 0.f;
                int bestSeg = 0;
                Point bestC = Q[0];
                for (int k = 0; k < N; ++k) {
                    float sx = Q[k + 1].x - Q[k].x, sy = Q[k + 1].y - Q[k].y;
                    float segLen2 = sx * sx + sy * sy;
                    float t = (segLen2 > 1e-4f) ? sat(((px - Q[k].x) * sx + (py - Q[k].y) * sy) / segLen2) : 0.f;
                    float cx = Q[k].x + sx * t, cy = Q[k].y + sy * t;
                    float d2 = sq(px - cx) + sq(py - cy);
                    if (d2 < bestD2) {
                        bestD2 = d2;
                        bestSeg = k;
                        bestSegT = t;
                        bestC = {cx, cy};
                    }
                }
                if (bestD2 > maxDist2) return base;

                float dx = px - bestC.x, dy = py - bestC.y;
                // Cast soft warm peach-brown shadow strictly onto body pixels underneath the arm (upper-right light).
                if (base.w > 1.f) {
                    float sd2 = sq((dx + 10.f) / rWorld) + sq((dy - 16.f) / rWorld);
                    float shadow = S(1.48f, .86f, sd2) * S(-.18f, .78f, dy / rWorld) * armAlpha;
                    base += V{-14.f, -18.f, -20.f, 0.f} * shadow * (base.w / 255.f);
                }

                float sArc = mix(SArc[bestSeg], SArc[bestSeg + 1], bestSegT);
                Point T = blend(VT[bestSeg], VT[bestSeg + 1], bestSegT);
                float tLen = sqrtf(T.x * T.x + T.y * T.y);
                if (tLen > 1e-4f) { T.x /= tLen; T.y /= tLen; }
                float dTang = dx * T.x + dy * T.y;
                float dPerp = -dx * T.y + dy * T.x;

                float vTex = armCy + dPerp * scaleTex;
                float u1 = armX0 + sArc * scaleTex * effScale + dTang * scaleTex;
                V cArm;
                if (singleSample) {
                    cArm = atArm(armTex, armW, armH, u1, vTex);
                } else {
                    float u2 = armX1 - (LTotal - sArc) * scaleTex * effScale + dTang * scaleTex;
                    float baseW = S(-0.35f * rWorld, 0.35f * rWorld, (sArc - 0.5f * LTotal) + dTang);
                    float distNorm = sqrtf(bestD2) / rWorld;
                    float capLock = S(.55f, .82f, distNorm) * S(.02f, .25f, fabsf(dTang) / rWorld);
                    float w = mix(baseW, (dTang >= 0.f ? 1.f : 0.f), capLock);
                    if (w <= .002f) {
                        cArm = atArm(armTex, armW, armH, u1, vTex);
                    } else if (w >= .998f) {
                        cArm = atArm(armTex, armW, armH, u2, vTex);
                    } else {
                        V c1 = atArm(armTex, armW, armH, u1, vTex);
                        V c2 = atArm(armTex, armW, armH, u2, vTex);
                        cArm = mix(c1, c2, w);
                    }
                }
                if (cArm.w <= 1.f) return base;

                // Apply calibrated L/R lighting gain and world-space upper-right studio spherical shading in straight RGB.
                V rgbCol = unpremul(cArm);
                rgbCol.x *= gain.x;
                rgbCol.y *= gain.y;
                rgbCol.z *= gain.z;
                float rn = min(1.f, sqrtf(bestD2) / rWorld);
                float z = sqrtf(max(0.f, 1.f - rn * rn));
                float ndotl = clamp((dx / rWorld) * .48f - (dy / rWorld) * .62f + z * .62f, -1.f, 1.f);
                if (ndotl > .62f) {
                    float hi = (ndotl - .62f) / .38f;
                    rgbCol += V{11.f, 10.f, 9.f, 0.f} * hi;
                } else {
                    float sh = sat((.62f - ndotl) / 1.15f);
                    rgbCol -= V{28.f, 35.f, 38.f, 0.f} * sh;
                }
                rgbCol.x = clamp(rgbCol.x, 0.f, 255.f);
                rgbCol.y = clamp(rgbCol.y, 0.f, 255.f);
                rgbCol.z = clamp(rgbCol.z, 0.f, 255.f);
                float effA = (cArm.w / 255.f) * armAlpha;
                V premulArm = {rgbCol.x * effA, rgbCol.y * effA, rgbCol.z * effA, 255.f * effA};
                return premulArm + base * (1.f - effA);
            });
    }

    // Seamless one-piece uniform round-ball width plush arm SDF (fallback when texture assets are omitted):
    // At rest (len0 <= 5), renders nothing so the original round plush lump remains untouched.
    // When moving, extends at the EXACT same plump round-ball width from root to tip (zero pinch, zero stripes).
    void plushArm(const Pixel* src, const Pose& p, bool left) {
        float active = left ? p.leftActive : p.rightActive;
        if (active <= .005f) return;
        Point root, tip;
        computeArmEndpoints(p, left, root, tip);
        float vx0 = tip.x - root.x, vy0 = tip.y - root.y;
        float len0 = sqrtf(vx0 * vx0 + vy0 * vy0);
        float stretch = S(5.f, 38.f, len0) * active;
        if (stretch <= .005f) return;

        float invLen = 1.f / max(1.f, len0);
        float dirX = vx0 * invLen, dirY = vy0 * invLen;
        float elbow = (left ? p.leftElbow : p.rightElbow) * stretch;
        Point mid = blend(root, tip, .5f);
        Point ctrl = {mid.x + (-dirY) * elbow, mid.y + dirX * elbow};

        // Constant plump width identical to the resting round plush ball.
        const float r = left ? 91.f : 87.f;
        const float pad = r + 38.f;

        float minX = min({root.x, ctrl.x, tip.x}) - pad;
        float maxX = max({root.x, ctrl.x, tip.x}) + pad;
        float minY = min({root.y, ctrl.y, tip.y}) - pad;
        float maxY = max({root.y, ctrl.y, tip.y}) + pad;

        V pawBase0 = left ? p.pawLeft : p.pawRight;

        box(.5f * (minX + maxX), .5f * (minY + maxY), .5f * (maxX - minX), .5f * (maxY - minY),
            [&](V base, float mx, float my) {
                float px = mx + .5f * (minX + maxX), py = my + .5f * (minY + maxY);
                float bestU = 0.f, bestD2 = 1e20f, bestCx = root.x, bestCy = root.y;
                if (fabsf(elbow) < 1.f) {
                    float len2 = vx0 * vx0 + vy0 * vy0;
                    bestU = sat(((px - root.x) * vx0 + (py - root.y) * vy0) / max(1.f, len2));
                    bestCx = root.x + vx0 * bestU;
                    bestCy = root.y + vy0 * bestU;
                } else {
                    for (int k = 0; k <= 8; ++k) {
                        float u = k * .125f, iu = 1.f - u;
                        float cx = iu * iu * root.x + 2.f * iu * u * ctrl.x + u * u * tip.x;
                        float cy = iu * iu * root.y + 2.f * iu * u * ctrl.y + u * u * tip.y;
                        float d2 = sq(px - cx) + sq(py - cy);
                        if (d2 < bestD2) { bestD2 = d2; bestU = u; bestCx = cx; bestCy = cy; }
                    }
                    for (int s = -1; s <= 1; s += 2) {
                        float u = sat(bestU + s * .05f), iu = 1.f - u;
                        float cx = iu * iu * root.x + 2.f * iu * u * ctrl.x + u * u * tip.x;
                        float cy = iu * iu * root.y + 2.f * iu * u * ctrl.y + u * u * tip.y;
                        float d2 = sq(px - cx) + sq(py - cy);
                        if (d2 < bestD2) { bestD2 = d2; bestU = u; bestCx = cx; bestCy = cy; }
                    }
                }
                float dx = px - bestCx, dy = py - bestCy;
                float qx = dx / r, qy = dy / r;
                float d2 = qx * qx + qy * qy;
                if (d2 > 1.66f) return base;

                float backProj = ((px - root.x) * dirX + (py - root.y) * dirY) / r;
                // Cast soft shadow onto torso/face strictly under the extended forearm & tip.
                float shadowGate = S(.26f, .70f, bestU);
                float shadow = S(1.56f, .96f, d2) * S(-.12f, .88f, qy) * stretch * shadowGate;
                base = light(base, -13.f * shadow * base.w / 255.f);
                float aa = step / r;
                float dist = sqrtf(d2);
                if (dist > 1.f + aa) return base;

                // True 2D plush fur nap sampled in canvas coordinates (eliminates parallel stripes).
                float z = sqrtf(max(0.f, 1.f - min(1.f, d2)));
                float rootSoft = S(.12f, .52f, bestU);
                float shade = (8.f * z - 14.f * qy + 6.f * qx - 16.f * sq(1.f - z)) * mix(.52f, 1.f, rootSoft);
                V nap = at(src, 588.f + clamp((px - root.x) * .55f, -180.f, 180.f),
                           1040.f + clamp((py - root.y) * .55f, -150.f, 150.f));
                V pawBase = pawBase0 + V{1, 1, 1, 0} * (nap.x - 226.f) * .58f;
                V col = light(pawBase, shade);
                float rimMask = S(.20f, .58f, bestU) * S(-.02f, .40f, backProj);
                float rim = S(.82f, 1.f, dist) * rimMask;
                col = mix(col, light(pawBase, -30.f), rim * .44f);

                // Seamless blend directly over the native round resting paw mound.
                float rootMelt = mix(1.f, S(-.45f, .25f, backProj), S(.35f, .02f, bestU));
                float cov = stretch * S(1.f + aa, 1.f - aa, dist) * rootMelt;
                return mix(base, col, cov);
            });
    }

    // Animated stubby plush feet for normal trot (R01).
    void runFeet(const Pose& p) {
        if (p.runMode != 1) return;
        float facing = p.runYaw;
        float w = 2.f * PI * p.runPhase;
        float d = p.runDrive;
        for (int pass = 0; pass < 2; ++pass) {
            bool far = (pass == 0);
            float ph = w + (far ? PI : 0.f);
            float strideX = 128.f * sinf(ph) * d;
            float liftY = max(0.f, cosf(ph)) * 56.f * d;
            float fx = 588.f + (far ? -facing * 42.f : facing * 42.f) + strideX + facing * 18.f * d;
            float fy = 1280.f - p.jumpY - liftY;
            float angle = -cosf(ph) * .35f * d * (facing >= 0.f ? 1.f : -1.f);
            float cs = cosf(angle), sn = sinf(angle);
            box(fx, fy, 122.f, 94.f, [&](V base, float dx, float dy) {
                float u = (dx * cs + dy * sn) / 100.f;
                float v = (dy * cs - dx * sn) / 64.f;
                float dist = sqrtf(sq(u) + sq(v));
                float aa = step / 62.f;
                if (dist > 1.f + aa) return base;
                V col = light(p.footCol, (far ? -26.f : 6.f) + 12.f * (1.f - dist) - 10.f * v);
                col = mix(col, light(p.footCol, -64.f), S(.80f, 1.f, dist) * .78f);
                float cov = S(1.f + aa, 1.f - aa, dist);
                return mix(base, col, cov);
            });
        }
    }

    // Smooth circular cartoon whirlwind wheel behind & around the bottom of 胖糯糯 (R02).
    void whirlwindWheel(const Pose& p, bool frontLayer) {
        if (p.runMode != 2 || p.runDrive <= .02f) return;
        float facing = p.runYaw;
        float dirSign = (facing >= 0.f) ? 1.f : -1.f;
        float a0 = 6.f * PI * p.runPhase * dirSign;
        float a1 = 4.f * PI * p.runPhase * dirSign;
        float a2 = 8.f * PI * p.runPhase * dirSign;
        float cx = 588.f - facing * 12.f + 8.f * sinf(a1);
        float cy = 1226.f - p.jumpY * .25f + 4.f * cosf(a1);
        float sc = .72f + .28f * S(0.f, .55f, p.runDrive);
        float wobble = .032f * sinf(a1 + .6f);
        float rx = 310.f * sc * (1.f + wobble);
        float ry = 182.f * sc * (1.f - wobble);
        float opacity = S(.02f, .42f, p.runDrive);
        float tilt = -facing * .10f;
        float cs = cosf(tilt), sn = sinf(tilt);

        auto ribbon = [&](float ang, float thick, float start, float sweep) {
            float dtheta = ang - start;
            while (dtheta < 0.f) dtheta += 2.f * PI;
            while (dtheta > 2.f * PI) dtheta -= 2.f * PI;
            if (dtheta > sweep) return 0.f;
            float s = dtheta / sweep;
            float width = thick * sinf(PI * s) * (.35f + .65f * s);
            return width;
        };

        box(cx, cy, rx * 1.28f, ry * 1.28f, [&](V base, float mx, float my) {
            float lx = (mx * cs + my * sn) / rx;
            float ly = (my * cs - mx * sn) / ry;
            float r = sqrtf(lx * lx + ly * ly);
            if (r > 1.24f) return base;
            float theta = atan2f(ly, lx);

            if (!frontLayer) {
                V wash = mix(rgb(248, 228, 216), rgb(218, 184, 168), S(.28f, .78f, r));
                wash = mix(wash, rgb(152, 118, 106), S(.72f, .96f, r) * .52f);
                float washA = S(1.04f, .80f, r) * (.38f + .44f * S(.20f, .76f, r));
                base = mix(base, wash, washA * opacity);

                float aa = .032f;
                float t0 = theta + a0;
                auto drawArc = [&](float f, float w, float start, float sweep, V col, float ca) {
                    float band = ribbon(t0, w, start, sweep);
                    if (band > 0.f) {
                        float cov = S(band + aa, band - aa, fabsf(r - f)) * ca * opacity;
                        base = mix(base, col, cov);
                    }
                };
                drawArc(.48f, .18f, 0.1f, 2.3f, rgb(248, 228, 216), .78f);
                drawArc(.56f, .15f, 3.3f, 2.1f, rgb(218, 184, 168), .80f);
                drawArc(.72f, .16f, 0.0f, 2.4f, rgb(255, 250, 244), .92f);
                drawArc(.77f, .13f, 3.2f, 2.1f, rgb(255, 246, 238), .88f);
                drawArc(.89f, .12f, 0.2f, 2.1f, rgb(152, 118, 106), .80f);
                drawArc(.92f, .10f, 3.4f, 1.9f, rgb(128, 96, 86), .72f);
                drawArc(.97f, .055f, 0.4f, 2.0f, rgb(255, 252, 248), .72f);
                return base;
            } else {
                if (ly < -.16f) return base;
                float aa = .032f;
                float t2 = theta + a2;
                float b1 = ribbon(t2, .052f, 0.4f, 1.45f);
                float b2 = ribbon(t2, .038f, 3.5f, 1.25f);
                float b3 = ribbon(t2, .030f, 2.2f, 1.15f);
                if (b1 > 0.f) base = mix(base, rgb(255, 252, 248), S(b1 + aa, b1 - aa, fabsf(r - 1.04f)) * .84f * opacity);
                if (b2 > 0.f) base = mix(base, rgb(255, 252, 248), S(b2 + aa, b2 - aa, fabsf(r - 1.11f)) * .72f * opacity);
                if (b3 > 0.f) base = mix(base, rgb(176, 142, 130), S(b3 + aa, b3 - aa, fabsf(r - 1.00f)) * .46f * opacity);
                return base;
            }
        });
    }

    // Soft small rounded crumbs fluttering down after each bite (potato chip / daifuku / dango).
    void crumbs(const Pose& p) {
        if (p.crumbsT < -.02f || p.crumbsT > 1.04f) return;
        for (int i = 0; i < 5; ++i) {
            float t = (p.crumbsT - .052f * i) / .78f;
            if (t <= 0.f || t >= 1.f) continue;
            float side = ((i + p.chipIdx) % 2 ? 1.f : -1.f);
            float x = p.crumbOriginX + p.dx * (p.crumbKind == 0 ? 1.f : 0.f) + side * (28.f + (64.f + 15.f * i) * t);
            float y = p.crumbOriginY + p.dy * (p.crumbKind == 0 ? 1.f : 0.f) - (96.f + 18.f * i) * t + 320.f * t * t;
            float r = (6.f + 1.4f * (i % 3)) * (1.f - S(.48f, 1.f, t));
            float alpha = S(0.f, .12f, t) * S(1.f, .52f, t);
            box(x, y, 16.f, 16.f, [&](V d, float u, float v) {
                float wobble = 1.f + .16f * sinf(float(i + p.chipIdx) * 2.1f + atan2f(v, u) * 3.f);
                float dist = sqrtf(sq(u * .95f) + sq(v * 1.15f)) / max(.5f, r * wobble);
                float aa = step / max(1.f, r);
                if (dist > 1.f + aa) return d;
                V fleck;
                if (p.crumbKind == 1) {
                    fleck = (i % 2) ? rgb(252, 232, 236) : rgb(246, 152, 162);
                } else if (p.crumbKind == 2) {
                    fleck = (i % 3 == 0) ? rgb(248, 166, 182) : (i % 3 == 1 ? rgb(252, 246, 232) : rgb(164, 206, 132));
                } else {
                    fleck = mix(rgb(252, 206, 86), rgb(206, 128, 36), S(-.3f, .7f, v / max(1.f, r)));
                }
                return mix(d, fleck, alpha * S(1.f + aa, 1.f - aa, dist));
            });
        }
    }

    // Side-profile 3/4 plush sprite renderer for R01 / R02 (flips cleanly for left-facing runs).
    void bodySide(const Pixel* sideSrc, const Pose& p) {
        const bool flipX = (p.runYaw < 0.f);
        const bool whirlwind = (p.runMode == 2);
        const float d = p.runDrive;
        const float omega = 2.f * PI * p.runPhase;
        const float walkW = whirlwind ? 0.f : (1.f - S(0.f, .50f, p.runSpeed));
        const float bounce = whirlwind ? 6.f * cosf(2.f * omega) * d : mix(22.f, 9.f, walkW) * fabsf(sinf(omega)) * d;
        const float jumpY = (whirlwind ? 22.f : mix(6.f, 1.f, walkW)) * d + bounce;
        // Straighten pang_side's forward running lean into an upright stroll during slow walk & side hold.
        const float basePitch = whirlwind ? (0.055f * d) : mix(0.032f * d, -0.078f * max(d, 0.55f), walkW);
        const float pitch = basePitch * (flipX ? -1.f : 1.f);
        const float cs = cosf(-pitch), sn = sinf(-pitch);
        const float pivotX = flipX ? (1176.f - 660.f) : 660.f;
        const float pivotY = 1090.f;
        const float hideAmt = S(.02f, .20f, max(d, fabsf(p.runYaw) * .7f));
        const float flutterAmp = (whirlwind ? 18.f : mix(10.f, 3.5f, walkW)) * d;

        for (int j = 0; j < h; ++j) {
            const float wy = oy + j * step;
            Pixel* row = dst + j * w;
            for (int i = 0; i < w; ++i) {
                float x = ox + i * step;
                float y = wy + jumpY;

                // Subtle whole-body agile sprint pitch around mid-belly.
                float px = x - pivotX, py = y - pivotY;
                float rx = pivotX + px * cs - py * sn;
                float ry = pivotY + px * sn + py * cs;

                // Map to right-facing side sprite space.
                float sx = flipX ? (1176.f - rx) : rx;
                float sy = ry;

                // Dynamic wind flutter strictly on trailing back hair (x < 420, y = 460..1040).
                if (flutterAmp > .1f && sx < 430.f && sy > 450.f && sy < 1060.f) {
                    float hm = S(425.f, 220.f, sx) * S(460.f, 610.f, sy) * S(1060.f, 940.f, sy);
                    sy += sinf(omega * (whirlwind ? 2.f : 1.f) + sx * .014f) * flutterAmp * hm;
                    sx += cosf(omega * (whirlwind ? 2.f : 1.f) + sy * .012f) * (flutterAmp * .45f) * hm;
                }

                V c = at(sideSrc, sx, sy);

                // Cleanly hide static feet below the rounded side-profile belly arc during R02 (and R01 walk/trot).
                if (hideAmt > .005f && sy > 1020.f) {
                    float u = clamp((sx - 665.f) / 295.f, -1.35f, 1.35f);
                    float bellyRim = (whirlwind ? 1172.f : 1192.f) - 46.f * u * u;
                    // Back foot protrudes below the rounded hip (sx=390..465, sy=1025..1095).
                    float bellyLeft = 416.f + (sy - 1020.f) * 0.72f;
                    float backFoot = S(bellyLeft + 10.f, bellyLeft - 14.f, sx) * S(1022.f, 1055.f, sy);
                    float frontCut = S(bellyRim - 14.f, bellyRim + 14.f, sy);
                    float hide = max(frontCut, backFoot) * hideAmt;
                    if (sy > bellyRim - 12.f && sy < bellyRim + 12.f && sx > 440.f && sx < 940.f && whirlwind) {
                        float rim = S(10.f, 2.f, fabsf(sy - bellyRim)) * hideAmt;
                        c = mix(c, light(rgb(154, 124, 112), -18.f), rim * .28f);
                    }
                    c *= (1.f - hide);
                }

                V dstBg = read(row[i]);
                float a = c.w / 255.f;
                row[i] = pack(c + dstBg * (1.f - a));
            }
        }
    }

    // Animated stubby plush feet for side-profile walk/trot (R01).
    void runFeetSide(const Pose& p) {
        if (p.runMode != 1) return;
        const bool flipX = (p.runYaw < 0.f);
        const float dir = flipX ? -1.f : 1.f;
        const float w = 2.f * PI * p.runPhase;
        const float d = p.runDrive;
        const float walkW = 1.f - S(0.f, .50f, p.runSpeed);
        const float cxBase = flipX ? (1176.f - 665.f) : 665.f;
        const float jumpY = mix(6.f, 1.f, walkW) * d + mix(22.f, 9.f, walkW) * fabsf(sinf(w)) * d;
        for (int pass = 0; pass < 2; ++pass) {
            bool far = (pass == 0);
            float ph = w + (far ? PI : 0.f);
            float strideX = mix(128.f, 68.f, walkW) * sinf(ph) * d * dir;
            float liftY = max(0.f, cosf(ph)) * mix(38.f, 18.f, walkW) * d;
            float fx = cxBase + (far ? -26.f * dir : 26.f * dir) + strideX;
            float fy = 1184.f - jumpY - liftY;
            float angle = -cosf(ph) * mix(.36f, .18f, walkW) * d * dir;
            float cs = cosf(angle), sn = sinf(angle);
            box(fx, fy, 128.f, 96.f, [&](V base, float dx, float dy) {
                float u = (dx * cs + dy * sn) / 106.f;
                float v = (dy * cs - dx * sn) / 68.f;
                float dist = sqrtf(sq(u) + sq(v));
                float aa = step / 66.f;
                if (dist > 1.f + aa) return base;
                V col = light(p.footCol, (far ? -24.f : 8.f) + 12.f * (1.f - dist) - 10.f * v);
                col = mix(col, light(p.footCol, -48.f), S(.84f, 1.f, dist) * .56f);
                return mix(base, col, S(1.f + aa, 1.f - aa, dist));
            });
        }
    }

    // Crisp circular spinning whirlwind blur disc styled after original FuNuonuo under the side-profile belly.
    void whirlwindWheelSide(const Pose& p, bool frontLayer) {
        if (p.runMode != 2 || p.runDrive <= .02f) return;
        const bool flipX = (p.runYaw < 0.f);
        const float dirSign = flipX ? -1.f : 1.f;
        const float w = 2.f * PI * p.runPhase;
        const float a0 = 6.f * PI * p.runPhase * dirSign;
        const float a1 = 4.f * PI * p.runPhase * dirSign;
        const float a2 = 8.f * PI * p.runPhase * dirSign;
        const float jumpY = 22.f * p.runDrive + 6.f * cosf(2.f * w) * p.runDrive;
        const float cx = (flipX ? (1176.f - 658.f) : 658.f) + 6.f * sinf(a1);
        const float cy = 1142.f - jumpY * .55f + 4.f * cosf(a1);
        const float sc = .76f + .24f * S(0.f, .50f, p.runDrive);
        const float wobble = .028f * sinf(a1 + .5f);
        const float rx = 286.f * sc * (1.f + wobble);
        const float ry = 196.f * sc * (1.f - wobble);
        const float opacity = S(.02f, .38f, p.runDrive);
        const float tilt = -dirSign * .08f;
        const float cs = cosf(tilt), sn = sinf(tilt);

        auto ribbon = [&](float ang, float thick, float start, float sweep) {
            float dtheta = ang - start;
            while (dtheta < 0.f) dtheta += 2.f * PI;
            while (dtheta > 2.f * PI) dtheta -= 2.f * PI;
            if (dtheta > sweep) return 0.f;
            float s = dtheta / sweep;
            return thick * sinf(PI * s) * (.32f + .68f * s);
        };

        box(cx, cy, rx * 1.32f, ry * 1.32f, [&](V base, float mx, float my) {
            float lx = (mx * cs + my * sn) / rx;
            float ly = (my * cs - mx * sn) / ry;
            float r = sqrtf(lx * lx + ly * ly);
            if (r > 1.28f) return base;
            float theta = atan2f(ly, lx);

            if (!frontLayer) {
                // Bright creamy center fading through warm beige into rich velvety cocoa outer rim.
                V wash = mix(rgb(254, 248, 242), rgb(228, 198, 182), S(.32f, .76f, r));
                wash = mix(wash, rgb(124, 90, 78), S(.76f, .96f, r) * .72f);
                float washA = S(1.03f, .86f, r) * (.58f + .36f * S(.18f, .76f, r));
                base = mix(base, wash, washA * opacity);

                float aa = .024f;
                float t0 = theta + a0;
                auto drawArc = [&](float f, float width, float start, float sweep, V col, float ca) {
                    float band = ribbon(t0, width, start, sweep);
                    if (band > 0.f) {
                        base = mix(base, col, S(band + aa, band - aa, fabsf(r - f)) * ca * opacity);
                    }
                };
                drawArc(.44f, .16f, 0.2f, 2.3f, rgb(252, 232, 220), .82f);
                drawArc(.58f, .15f, 3.2f, 2.2f, rgb(232, 200, 182), .82f);
                drawArc(.72f, .14f, 0.0f, 2.5f, rgb(255, 252, 248), .95f);
                drawArc(.76f, .12f, 3.3f, 2.2f, rgb(255, 246, 240), .90f);
                drawArc(.89f, .11f, 0.3f, 2.2f, rgb(118, 84, 72), .85f);
                drawArc(.92f, .09f, 3.5f, 1.9f, rgb(92, 64, 56), .78f);
                drawArc(.97f, .042f, 0.4f, 2.1f, rgb(255, 252, 248), .80f);
                return base;
            } else {
                // Crisp subtle outer wind speed-arcs orbiting around the bottom/sides (matching original FuNuonuo).
                if (ly < -.32f) return base;
                float aa = .022f;
                float t2 = theta + a2;
                float b1 = ribbon(t2, .036f, 0.3f, 1.50f);
                float b2 = ribbon(t2, .028f, 3.4f, 1.30f);
                float b3 = ribbon(t2, .022f, 2.1f, 1.25f);
                if (b1 > 0.f) base = mix(base, rgb(104, 74, 64), S(b1 + aa, b1 - aa, fabsf(r - 1.07f)) * .58f * opacity);
                if (b2 > 0.f) base = mix(base, rgb(255, 252, 248), S(b2 + aa, b2 - aa, fabsf(r - 1.13f)) * .80f * opacity);
                if (b3 > 0.f) base = mix(base, rgb(96, 68, 58), S(b3 + aa, b3 - aa, fabsf(r - 1.18f)) * .45f * opacity);
                return base;
            }
        });
    }

    void paintPose(const Pixel* src, const Pixel* sideSrc,
                   const Pixel* armlessSrc, const Pixel* armTex, int armW, int armH,
                   const Pose& p) {
        if (p.runMode > 0 && sideSrc != nullptr && fabsf(p.runYaw) >= .25f) {
            memset(dst, 0, size_t(w) * size_t(h) * sizeof(Pixel));
            if (p.runMode == 1) runFeetSide(p);
            else whirlwindWheelSide(p, false);
            bodySide(sideSrc, p);
            if (p.runMode == 2) whirlwindWheelSide(p, true);
            return;
        }
        const bool useTexArm = (armlessSrc != nullptr && armTex != nullptr && armW >= 64 && armH >= 32);
        float armAlphaL = 0.f, eraseL = 0.f, armAlphaR = 0.f, eraseR = 0.f;
        if (useTexArm) {
            computeArmTransition(p, true, armAlphaL, eraseL);
            computeArmTransition(p, false, armAlphaR, eraseR);
        }
        auto drawArm = [&](bool left) {
            if (useTexArm) {
                plushArmTex(armTex, armW, armH, p, left, left ? armAlphaL : armAlphaR);
            } else {
                plushArm(src, p, left);
            }
        };

        if (p.runMode > 0) {
            memset(dst, 0, size_t(w) * size_t(h) * sizeof(Pixel));
            if (p.runMode == 1) runFeet(p);
            else whirlwindWheel(p, false);
        }
        body(src, useTexArm ? armlessSrc : nullptr, p, eraseL, eraseR);
        if (p.runMode == 2) {
            whirlwindWheel(p, true);
        }

        if (p.actionId == ACT_E03) {
            if (p.bagAlpha > .005f || p.leftActive > 0.f || p.rightActive > 0.f) {
                packetBack(p);
                if (p.emerge < .92f) {
                    crisp(p.chip, p.chipAngle, p.chipSize, p.bitten);
                    drawArm(true);
                }
                packetFront(p);
                if (p.emerge >= .92f) {
                    crisp(p.chip, p.chipAngle, p.chipSize, p.bitten);
                    drawArm(true);
                }
                drawArm(false);
                crumbs(p);
            }
            return;
        }

        if (p.leftActive > .005f) {
            drawArm(true);
        }
        if (p.rightActive > .005f) {
            drawArm(false);
        }
        if (p.daifukuAlpha > .01f) {
            Point rootL, tipL;
            computeArmEndpoints(p, true, rootL, tipL);
            daifuku({tipL.x + 42.f, tipL.y - 34.f}, p.daifukuAngle, p.daifukuScale, p.daifukuAlpha, p.daifukuBite);
        }
        if (p.dangoAlpha > .01f) {
            Point rootR, tipR;
            computeArmEndpoints(p, false, rootR, tipR);
            dango({tipR.x - 36.f, tipR.y - 52.f}, p.dangoAngle, p.dangoScale, p.dangoAlpha, p.dangoBite);
        }
        if (p.crumbsT >= -.02f && p.crumbsT <= 1.04f) {
            crumbs(p);
        }
    }
};

} // namespace

extern "C" void render_plush(const Pixel* source, Pixel* output, int scale,
                             double seconds, double blink, double snack, int chips) {
    Pose p(source, float(seconds), float(blink), float(snack), chips);
    Canvas frame(output, scale);
    frame.paintPose(source, nullptr, nullptr, nullptr, 0, 0, p);
}

extern "C" void render_plush_action_v3(const Pixel* source, const Pixel* sideSource,
                                       const Pixel* armlessSource, const Pixel* armTex,
                                       int armW, int armH,
                                       Pixel* output, int scale,
                                       double seconds, double blink,
                                       int actionId, double progress,
                                       double yaw, double drive, double speed, int chips) {
    Pose p(source, float(seconds), float(blink), actionId, float(progress),
           float(yaw), float(drive), float(speed), chips);
    Canvas frame(output, scale);
    frame.paintPose(source, sideSource, armlessSource, armTex, armW, armH, p);
}

extern "C" void render_plush_action_v2(const Pixel* source, const Pixel* sideSource,
                                       Pixel* output, int scale,
                                       double seconds, double blink,
                                       int actionId, double progress,
                                       double yaw, double drive, double speed, int chips) {
    render_plush_action_v3(source, sideSource, nullptr, nullptr, 0, 0,
                           output, scale, seconds, blink,
                           actionId, progress, yaw, drive, speed, chips);
}

extern "C" void render_plush_action(const Pixel* source, Pixel* output, int scale,
                                    double seconds, double blink,
                                    int actionId, double progress,
                                    double yaw, double drive, double speed, int chips) {
    render_plush_action_v3(source, nullptr, nullptr, nullptr, 0, 0,
                           output, scale, seconds, blink,
                           actionId, progress, yaw, drive, speed, chips);
}

// Idle-only sampling in the 368 x 400 display coordinate system.
// Keep the upper lash, fringe and cheek outside the moving embroidery.
extern "C" void idle_gaze(const Pixel* src, Pixel* dst, int width, int plush, float dx, float dy) {
    const int k = width / 368;
    for (float cx : {plush ? 128.f : 148.f, plush ? 235.f : 218.f}) {
        float cy = plush ? 179.f : 156.f;
        float radius = plush ? 22.f : 14.f;
        for (int j = int(cy-20)*k; j < int(cy+28)*k; ++j) {
            float y = (j+.5f)/k - cy;
            float vertical = S(-15.f,-6.f,y)*S(28.f,18.f,y);
            if (!vertical) continue;
            for (int i = int(cx-radius-10)*k; i < int(cx+radius+10)*k; ++i) {
                float x = (i+.5f)/k - cx;
                float w = vertical * S(radius+9.f,radius-1.f,fabsf(x));
                if (!w) continue;
                dst[j*width+i] = pack(atArm(src,width,400*k,
                    i-k*w*dx*(plush ? 5.8f : 4.f), j-k*w*dy*3.4f));
            }
        }
    }
}

// Inverse projection of a shallow rounded face. The nose travels farther
// than the fringe and silhouette; fade the neck rotation before the torso.
extern "C" void idle_turn(const Pixel* src, Pixel* dst, int width, int plush,
                          float dx, float dy, float yaw, float pitch) {
    const int k = width / 368;
    const float rx = plush ? 153.f : 108.f, ry = plush ? 135.f : 101.f;
    const float eyeY = plush ? 179.f : 156.f;
    const float radius = plush ? 22.f : 14.f;
    const float turn = yaw * (plush ? 11.f : 8.5f);
    const float nod = pitch * (plush ? 6.f : 4.5f);
    for (int j=0; j<(plush ? 270 : 224)*k; ++j) {
        float y = (j+.5f)/k;
        float neck = plush ? S(270.f,204.f,y) : S(224.f,175.f,y);
        float v = (y-eyeY+24.f)/ry;
        for (int i=0; i<width; ++i) {
            float x = (i+.5f)/k;
            float u = (x-184.f)/rx;
            float depth = neck*S(1.24f,.03f,u*u+v*v);
            float sx = x - turn*depth - neck*yaw*(eyeY-y)*.025f;
            float sy = y - nod*depth + neck*yaw*(184.f-x)*.017f;
            float ey = sy-eyeY;
            if (ey > -16.f && ey < 32.f) {
                float cx = plush ? (sx < 182 ? 128.f : 235.f) : (sx < 182 ? 148.f : 218.f);
                float ex = fabsf(sx-cx);
                float w = S(-16.f,-5.f,ey)*S(32.f,17.f,ey)*S(radius+13.f,radius-2.f,ex);
                sx -= w*dx*(plush ? 7.8f : 5.5f);
                sy -= w*dy*4.6f;
            }
            dst[j*width+i] = pack(atArm(src,width,400*k,sx*k-.5f,sy*k-.5f));
        }
    }
}
