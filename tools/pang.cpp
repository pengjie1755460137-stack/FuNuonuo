// Live plush rig. Positions in the 1179 x 1334 portrait space.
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
struct Point { float x, y; };
inline Point blend(Point a, Point b, float w) { return {mix(a.x, b.x, w), mix(a.y, b.y, w)}; }
inline Point rot(Point p, float a) {
    float cs = cosf(a), sn = sinf(a);
    return {p.x * cs - p.y * sn, p.x * sn + p.y * cs};
}

struct Pose {
    float t, breath, lift, hair, dx, dy, tilt, eyes, joy, open, chew, puff;
    float hold, bagAlpha, bagScale, leftActive, rightActive;
    float reach, bring, bite, grip, scoop, into, emerge, crumbsT, bitten;
    int chipIdx;
    Point bag, left, right, chip;
    float bagAngle, chipAngle, chipSize;
    V skinLeft, skinRight, pawLeft, pawRight;

    Pose(const Pixel* src, float time, float blink, float snack, int chipCount)
        : t(snack), crumbsT(-1.f), bitten(0.f), chipIdx(0) {
        // The belly leads the head, and the tips of the hair settle last.
        float phase = 1.61f * time + .23f * sinf(.93f * time);
        auto wave = [&](float lag) { return .5f - .5f * cosf(phase - lag); };
        breath = wave(0.f) * (.93f + .07f * cosf(time * .87f));
        lift = wave(.19f);
        hair = wave(.54f);

        int chips = chipCount > 0 ? chipCount : 4;
        float bodyLen = chips * CHIP_DUR;
        float total = INTRO + bodyLen + OUTRO;

        // Sample actual plush face & paw lighting separately for left/right sides.
        skinLeft = mix(unpremul(at(src, 308.f, 595.f)), unpremul(at(src, 498.f, 595.f)), .5f);
        skinLeft.w = 255.f;
        skinRight = mix(unpremul(at(src, 686.f, 595.f)), unpremul(at(src, 882.f, 595.f)), .5f);
        skinRight.w = 255.f;
        pawLeft = unpremul(at(src, 306.f, 845.f));
        pawLeft.w = 255.f;
        pawRight = unpremul(at(src, 864.f, 845.f));
        pawRight.w = 255.f;

        if (t < 0.f || t >= total) {
            hold = bagAlpha = bagScale = 0.f;
            reach = bring = bite = grip = scoop = into = emerge = 0.f;
            leftActive = rightActive = 0.f;
            chew = puff = joy = open = 0.f;
            dx = 0.f;
            dy = -16.f * lift;
            tilt = 0.f;
            eyes = blink;
            bag = {838.f, 1228.f};
            bagAngle = .22f;
            left = {310.f - 8.f * breath, 854.f - 12.f * lift};
            right = {864.f + 7.f * breath, 849.f - 13.f * lift};
            chip = {0.f, 0.f};
            chipAngle = chipSize = 0.f;
            return;
        }

        hold = S(.04f, .76f, t) * S(total - .06f, total - .82f, t);
        bagAlpha = S(.06f, .48f, t) * S(total - .10f, total - .68f, t);
        bagScale = mix(.82f, 1.f, hold);
        rightActive = (t > .10f && t < total - .10f) ? 1.f : 0.f;
        leftActive = (t > INTRO - .14f && t < INTRO + bodyLen + .70f) ? 1.f : 0.f;

        float ct = t - INTRO;
        float look = 0.f, expect = 0.f, pull = 0.f;
        float varAng = 0.f, alt = 1.f, u = 0.f, chipScaleVar = 1.f;
        float shake = 0.f, deepDip = 0.f, bagTiltVar = 0.f;
        reach = bring = bite = grip = scoop = into = emerge = 0.f;
        chew = puff = joy = open = 0.f;

        if (ct >= 0.f && ct < bodyLen) {
            chipIdx = min(chips - 1, int(ct / CHIP_DUR));
            u = ct - chipIdx * CHIP_DUR;
            bool last = (chipIdx == chips - 1);
            alt = (chipIdx % 2 == 0) ? 1.f : -1.f;
            varAng = (chipIdx % 2 == 0 ? -.22f : .26f) + .08f * sinf(float(chipIdx) * 1.9f);

            // Distinct personality per chip so it feels continuous & organic, never copy-pasted.
            if (chipIdx == 0) {
                chipScaleVar = 1.04f;
                bagTiltVar = -.03f;
            } else if (chipIdx == 1) {
                chipScaleVar = .96f;
                bagTiltVar = -.06f;
            } else if (chipIdx == 2) {
                // Mid-bag playful shake to rustle up a big crisp!
                float shEnv = S(.00f, .22f, u) * S(.88f, .62f, u);
                shake = shEnv * sinf(u * 13.5f);
                chipScaleVar = 1.08f;
                bagTiltVar = -.02f;
            } else {
                // Final chip(s): reach a little deeper with a tilted bag.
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

        float settleNod = S(INTRO + bodyLen, INTRO + bodyLen + .30f, t)
                        * S(INTRO + bodyLen + .78f, INTRO + bodyLen + .38f, t);
        eyes = max(blink, joy);
        dx = (20.f + 5.f * alt) * look - 14.f * expect - 6.f * bite + 6.f * alt * puff;
        dy = -16.f * lift + 21.f * look - 8.f * expect + 12.f * bite - 12.f * chew + 10.f * settleNod;
        tilt = (.044f * alt) * look - .052f * expect - .022f * bite + .026f * alt * puff;

        // Smooth bag rise from lower-right belly; shakes gently on chip 3 and tilts on last chip.
        Point bagOff = {838.f, 1228.f};
        Point bagHold = {696.f + 12.f * shake, 1018.f - 9.f * breath + 5.f * chew - 14.f * fabs(shake)};
        bag = blend(bagOff, bagHold, hold);
        bag.x += 8.f * scoop;
        bag.y += 12.f * scoop;
        bagAngle = mix(.22f, -.14f + bagTiltVar, hold) + .05f * scoop - .04f * reach + .12f * shake;

        // Right paw hugs the right side of the bag throughout the session.
        Point rightRest = {864.f + 7.f * breath, 849.f - 13.f * lift};
        Point rightHold = {828.f + 6.f * scoop + 12.f * shake, 998.f - 8.f * breath + 5.f * chew - 14.f * fabs(shake)};
        right = blend(rightRest, rightHold, hold);

        Point mouth = {598.f + dx, 656.f + dy};
        Point bagLipLocal = {-24.f, -150.f};
        Point bagLipOffset = rot(bagLipLocal, bagAngle);
        Point lipCenter = {bag.x + bagLipOffset.x * bagScale, bag.y + bagLipOffset.y * bagScale};
        Point dipInside = {lipCenter.x + 8.f, lipCenter.y + 42.f + deepDip};
        Point pullOut = {lipCenter.x - 16.f, lipCenter.y - 36.f};

        // Keep left paw hovering warmly beside the bag between chips (varied height per chip).
        Point leftRest = {310.f - 8.f * breath, 854.f - 12.f * lift};
        Point readyPos = {398.f - 10.f * alt, 822.f - 14.f * float(chipIdx % 2) - 8.f * lift};
        Point present = {406.f - 12.f * alt, 748.f - 8.f * lift};

        float sessionIn = S(INTRO - .14f, INTRO + .18f, t);
        float sessionOut = S(INTRO + bodyLen + .04f, INTRO + bodyLen + .68f, t);
        Point baseLeft = blend(leftRest, readyPos, sessionIn);
        baseLeft = blend(baseLeft, leftRest, sessionOut);

        left = blend(baseLeft, dipInside, reach);
        left = blend(left, pullOut, pull);
        left = blend(left, present, bring);
        left = blend(left, {mouth.x - 102.f, mouth.y + 72.f}, into);

        // Crisp starts hidden inside the bag opening, rises cleanly through lip, arcs to mouth.
        Point chipInBag = {lipCenter.x + 12.f, lipCenter.y + 52.f + deepDip};
        Point chipRise = {lipCenter.x - 4.f, lipCenter.y - 68.f};
        Point chipShow = {468.f - 8.f * alt, 668.f - 8.f * lift};
        float uRise = S(.42f, .86f, u);
        float uCarry = S(.78f, 1.28f, u);
        chip = blend(chipInBag, chipRise, uRise);
        chip = blend(chip, chipShow, uCarry);
        chip.y -= 30.f * sinf(PI * uCarry);
        chip = blend(chip, mouth, into);

        chipAngle = mix(-.35f, .35f + varAng, uCarry) - .58f * into;
        chipSize = chipScaleVar * grip * (1.f - .46f * S(1.36f, 1.70f, u));
    }
};

// Reconstruct the two small patches normally hidden behind the resting paws.
inline V underArm(const Pixel* src, V c, float x, float y, float amount) {
    if (amount <= 0.f) return c;
    const bool left = x < 587.f;
    float cx = left ? 310.f : 864.f;
    float cy = left ? 854.f : 849.f;
    float r2 = sq((x - cx) / 106.f) + sq((y - cy) / 100.f);
    if (r2 > 1.48f) return c;
    // Stay strictly inside the torso belly contour; avoid smearing the wavy side hair horizontally.
    float bellyLimit = left ? 226.f : 948.f;
    float inside = left ? S(bellyLimit - 8.f, bellyLimit + 28.f, x)
                        : S(bellyLimit + 8.f, bellyLimit - 28.f, x);
    float alpha = S(1.45f, .78f, r2) * S(752.f, 788.f, y) * inside * amount;
    // Sample smooth plush belly texture vertically matched to left/right torso lighting.
    float sampleY = min(1090.f, y + 128.f);
    float sampleX = mix(x, 588.f, .28f);
    V cloth = at(src, sampleX, sampleY);
    cloth = light(cloth, -6.f * S(855.f, 772.f, y) - 10.f * (1.f - inside));
    return mix(c, cloth, alpha);
}

// Eyelid travels over the two-color iris while keeping the grey-cyan bangs strictly in front.
// Matches local left/right plush face lighting, covers the entire open eye + thick top lash
// (y=496..649, keeping the delicate crease at y=478..481), and uses color-difference gating so
// untouched cheek skin and blush never show any rectangular seam.
inline V lid(const Pixel* src, V c, float x, float y, float closed, float joy, V skinLeft, V skinRight) {
    if (y < 494.f || y > 650.f) return c;
    bool left = x < 588.f;
    float cx = left ? 401.f : 791.f;
    float u = (x - cx) / 76.f;
    if (abs(u) > 1.48f) return c;
    (void)skinLeft; (void)skinRight;

    // Color-key the neutral cool grey-cyan bangs so bangs always stay in front of eyelids & lashes.
    V orig = unpremul(c);
    float hairMask = S(136.f, 168.f, orig.y)
                   * S(11.f, 5.f, orig.x - orig.z)
                   * S(11.f, 4.f, orig.z - orig.x)
                   * S(13.f, 6.f, abs(orig.x - orig.y));
    float visible = 1.f - hairMask;
    if (visible <= .01f) return c;

    // Eye mask covering the entire thick upper lash (y=496..534, x=295..505 / 685..898)
    // and the rounded lower eye outline (y=646).
    float topFade = S(494.f, 498.f, y);
    float botFade = S(650.f, 643.f, y);
    float sideFade = S(1.46f, 1.32f, abs(u));
    float socket = topFade * botFade * sideFade;
    if (socket <= .005f) return c;

    // Match local plush face skin smoothly using surrounding cheek samples + delicate plush noise.
    float gx = sat((x - (left ? 308.f : 686.f)) / (left ? 190.f : 196.f));
    V baseSide = left ? mix(unpremul(at(src, 308.f, 595.f)), unpremul(at(src, 500.f, 595.f)), gx)
                      : mix(unpremul(at(src, 686.f, 595.f)), unpremul(at(src, 882.f, 595.f)), gx);
    V grainSample = unpremul(at(src, x, 668.f));
    float noise = (grainSample.y - 216.f) * .18f;
    float shade = (left ? 5.f : 3.f) - 2.f * S(545.f, 500.f, y) + 2.f * S(600.f, 645.f, y) + noise;
    V skin = light(baseSide, shade);
    skin.w = 255.f;

    // Only replace actual eye pixels (dark lash, pink iris, blue iris, dark lower outline) and
    // their immediate anti-aliased edge — leave genuine surrounding cheek skin untouched!
    float luma = (orig.x + orig.y + orig.z) / 3.f;
    float colorDiff = abs(orig.x - baseSide.x) + abs(orig.y - baseSide.y) + abs(orig.z - baseSide.z);
    float isEye = max(S(172.f, 115.f, luma), S(10.f, 28.f, colorDiff));
    float a = S(0.f, .24f, closed);

    // Regular blink: upper lid descends from y=498 while lower lid rises gently to meet it tightly.
    float meetY = 602.f + 10.f - 12.f * sq(u);
    float blinkEdge = mix(498.f, meetY, closed);
    float lowEdge = mix(652.f, meetY + 2.f, S(.42f, 1.f, closed));
    float upperCover = S(blinkEdge + 8.f, blinkEdge - 3.f, y);
    float lowerCover = S(lowEdge - 10.f, lowEdge + 2.f, y) * S(.42f, .96f, closed);
    float fullyClosed = S(.84f, 1.f, closed);
    float blinkCover = max(max(upperCover, lowerCover), fullyClosed) * socket * isEye;

    // Happy squint: completely erase open eye + thick top lash + blue lower iris, zero cheek patch.
    float joyFill = S(0.f, .34f, joy) * socket * isEye;
    float cover = max(blinkCover, joyFill) * a * visible;
    c = mix(c, skin, cover);

    // Draw lash curve (gentle downward rest curve for blink, cheerful upward arch for joy).
    float joyArch = 582.f - 22.f + 32.f * sq(u);
    float edge = mix(blinkEdge, joyArch, S(0.f, .45f, joy));
    float rim = (1.08f - .08f * closed) - abs(u);
    float width = mix(10.5f - 2.0f * closed, 8.2f, joy) * S(-.04f, .24f, rim);
    float lash = S(width + 2.0f, width - 1.2f, abs(y - edge)) * S(-.01f, .05f, rim);
    return mix(c, ink, lash * a * visible);
}

inline V lips(V c, float x, float y, const Pose& p) {
    float u = (x - 598.f) / 40.f;
    if (abs(u) > 1.4f || y < 610.f || y > 706.f) return c;
    float a = max(p.open, p.puff);
    V blushSkin = mix(mix(p.skinLeft, p.skinRight, .5f), rgb(248, 224, 210), .5f);
    blushSkin.w = 255.f;
    c = mix(c, blushSkin, S(0.f, .42f, a) * S(30.f, 14.f, abs(y - 656.f)) * S(1.34f, .95f, abs(u)));
    float grin = 664.f - 17.f * u * u - 6.f * p.chew;
    float line = S(5.f, 1.f, abs(y - grin)) * S(1.f, .83f, abs(u));
    c = mix(c, ink, line * S(0.f, .5f, p.puff));
    float v = (y - 656.f) / (4.f + 34.f * p.open);
    float d = u * u * .78f + v * v;
    V inside = mix(rgb(86, 33, 34), rgb(232, 109, 104), S(.28f, .39f, v - .44f * u * u));
    return mix(c, mix(ink, inside, S(.95f, .65f, d)), S(1.08f, .92f, d) * S(0.f, .45f, p.open));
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

    void body(const Pixel* src, const Pose& p) {
        for (int j = 0; j < h; ++j) {
            const float y = oy + j * step;
            Pixel* row = dst + j * w;
            float belly = S(754.f, 980.f, y) * S(1265.f, 1070.f, y);
            float follow = S(1085.f, 720.f, y);
            float hair = S(624.f, 1060.f, y) * S(1225.f, 1130.f, y);
            float expansion = (.076f * p.breath + .021f * p.chew) * belly;
            float face = S(790.f, 690.f, y) * S(550.f, 657.f, y);
            float bodyshift = follow * p.dx;
            float chin = S(1250.f, 790.f, y);
            float fall = chin * p.dy;
            float drop = (p.breath * 10.f + p.chew * 6.f) * S(1005.f, 1195.f, y) * S(1270.f, 1230.f, y);

            for (int i = 0; i < w; ++i) {
                float x = ox + i * step, d = x - 588.f, r = abs(d);
                float curl = S(340.f, 480.f, r) * hair;
                float side = d > 0.f ? 1.f : -1.f;
                float bulge = expansion * (1.f - .93f * S(393.f, 550.f, r));
                float cheek = face * p.puff * S(54.f, 275.f, r) * S(448.f, 312.f, r);
                float angle = follow * p.tilt;
                float sx = x - bodyshift + angle * (y - 766.f) - bulge * d - side * (12.f * p.hair * curl + 15.f * cheek);
                float sy = y - fall - angle * d - drop - 11.f * cheek + curl * (7.f * p.hair + .55f * fall);
                V c = at(src, sx, sy);
                if (p.eyes > 0.f && sy > 494.f && sy < 650.f) c = lid(src, c, sx, sy, p.eyes, p.joy, p.skinLeft, p.skinRight);
                if ((p.open + p.puff) > 0.f) c = lips(c, sx, sy, p);
                if ((p.leftActive > 0.f || p.rightActive > 0.f) && sy > 748.f && sy < 995.f) {
                    c = underArm(src, c, sx, sy, sx < 588.f ? p.leftActive : p.rightActive);
                }
                if (y > 765.f && y < 1265.f) {
                    float luminous = S(403.f, 104.f, r) * belly;
                    c = light(c, (7.f * luminous - 3.f * belly) * p.breath * c.w / 255.f);
                }
                row[i] = pack(c);
            }
        }
    }

    // Back layer of the foil packet: dark inner mouth cavity and rear gold rim.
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

    // Front layer of the foil packet: hides the lower chip & paw dipping inside the mouth.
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

            // Soft contact shadow on the plush belly.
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
            if (abs(v - lip - 24.f) < 3.f || abs(v - 127.f) < 3.f) {
                foil = rgb(255, 240, 158);
            }
            // Bright front rim highlight at the opened lip.
            if (v < lip + 7.f) foil = mix(rgb(255, 232, 136), foil, S(lip + 1.f, lip + 7.f, v));

            // Potato emblem.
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
            // Subtle warm border outline so the bag pops cleanly against cream fur.
            float rimShade = S(-2.5f * aa, 0.f, border);
            foil = mix(foil, light(foil, -46.f), rimShade * .55f);
            float cov = p.bagAlpha * S(aa, -aa, border);
            return mix(base, foil, cov);
        });
    }

    // Curved ridged potato crisp; front edge breaks away at the bite.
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

    // Unified single-piece short plush arm SDF (smooth teardrop capsule, zero detached ball or dark ring).
    void plushArm(const Pixel* src, const Pose& p, bool left) {
        float active = left ? p.leftActive : p.rightActive;
        if (active <= 0.f) return;
        Point shoulder = {left ? (298.f + p.dx * .55f) : (878.f + p.dx * .35f),
                          846.f - 12.f * p.lift + (left ? p.dy * .20f : 0.f)};
        Point tip = left ? p.left : p.right;
        float vx = tip.x - shoulder.x, vy = tip.y - shoulder.y;
        float len2 = vx * vx + vy * vy;
        float invLen2 = len2 > 1.f ? 1.f / len2 : 0.f;

        float midX = .5f * (shoulder.x + tip.x);
        float midY = .5f * (shoulder.y + tip.y);
        float rx = .5f * abs(vx) + 126.f;
        float ry = .5f * abs(vy) + 126.f;

        box(midX, midY, rx, ry, [&](V base, float mx, float my) {
            float px = mx + midX, py = my + midY;
            float rx0 = px - shoulder.x, ry0 = py - shoulder.y;
            float u = sat((rx0 * vx + ry0 * vy) * invLen2);
            float cx = shoulder.x + vx * u;
            float cy = shoulder.y + vy * u;
            float dx = px - cx, dy = py - cy;

            // Smooth plump taper: slightly narrower at shoulder seam, cute round paw at tip.
            float r = mix(72.f, 92.f + 4.f * p.bite * (left ? 1.f : 0.f), S(0.f, 1.f, u));
            float qx = dx / r, qy = dy / (r * .93f);
            float d2 = qx * qx + qy * qy;
            if (d2 > 1.68f) return base;

            // Soft contact shadow on the body/bag below the paw only (never a ring on the arm itself).
            float shadow = S(1.62f, .96f, d2) * S(-.15f, .85f, qy) * active;
            base = light(base, -18.f * shadow * base.w / 255.f);

            float aa = step / r;
            float dist = sqrtf(d2);
            if (dist > 1.f + aa) return base;

            // Rounded plush pillow lighting matching the original left/right illumination.
            float z = sqrtf(max(0.f, 1.f - min(1.f, d2)));
            float shade = 12.f * z - 14.f * qy - 6.f * qx - 18.f * sq(1.f - z) - 6.f * (1.f - u);

            V nap = at(src, 588.f + dx * .75f, 1030.f + dy * .75f);
            V pawBase = left ? p.pawLeft : p.pawRight;
            pawBase = pawBase + V{1, 1, 1, 0} * (nap.x - 230.f) * .85f;
            V col = light(pawBase, shade);

            // Soft warm-taupe plush edge crease matching original doll paws.
            float rim = S(.82f, 1.f, dist);
            col = mix(col, light(pawBase, -36.f), rim * .55f);

            float cov = active * S(1.f + aa, 1.f - aa, dist);
            return mix(base, col, cov);
        });
    }

    // Soft small rounded golden potato-chip crumbs fluttering down after each bite.
    void crumbs(const Pose& p) {
        if (p.crumbsT < -.02f || p.crumbsT > 1.04f) return;
        for (int i = 0; i < 5; ++i) {
            float t = (p.crumbsT - .052f * i) / .78f;
            if (t <= 0.f || t >= 1.f) continue;
            float side = ((i + p.chipIdx) % 2 ? 1.f : -1.f);
            float x = 597.f + p.dx + side * (28.f + (64.f + 15.f * i) * t);
            float y = 662.f + p.dy - (96.f + 18.f * i) * t + 320.f * t * t;
            float r = (6.f + 1.4f * (i % 3)) * (1.f - S(.48f, 1.f, t));
            float alpha = S(0.f, .12f, t) * S(1.f, .52f, t);
            box(x, y, 16.f, 16.f, [&](V d, float u, float v) {
                float wobble = 1.f + .16f * sinf(float(i + p.chipIdx) * 2.1f + atan2f(v, u) * 3.f);
                float dist = sqrtf(sq(u * .95f) + sq(v * 1.15f)) / max(.5f, r * wobble);
                float aa = step / max(1.f, r);
                if (dist > 1.f + aa) return d;
                V fleck = mix(rgb(252, 206, 86), rgb(206, 128, 36), S(-.3f, .7f, v / max(1.f, r)));
                return mix(d, fleck, alpha * S(1.f + aa, 1.f - aa, dist));
            });
        }
    }
};

} // namespace

extern "C" void render_plush(const Pixel* source, Pixel* output, int scale,
                             double seconds, double blink, double snack, int chips) {
    Pose p(source, float(seconds), float(blink), float(snack), chips);
    Canvas frame(output, scale);
    frame.body(source, p);
    if (p.bagAlpha > .005f || p.leftActive > 0.f || p.rightActive > 0.f) {
        frame.packetBack(p);
        // Layer 1 (inside bag): draw chip and left paw behind packetFront until they clear the lip.
        if (p.emerge < .92f) {
            frame.crisp(p.chip, p.chipAngle, p.chipSize, p.bitten);
            frame.plushArm(source, p, true);
        }
        frame.packetFront(p);
        // Layer 2 (above bag): chip and left paw clear the opening and move smoothly to the mouth.
        if (p.emerge >= .92f) {
            frame.crisp(p.chip, p.chipAngle, p.chipSize, p.bitten);
            frame.plushArm(source, p, true);
        }
        frame.plushArm(source, p, false);
        frame.crumbs(p);
    }
}
