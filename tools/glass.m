// Put material behind the Qt surface. Leave its parent and responder chain intact.
#import <AppKit/AppKit.h>
#import <QuartzCore/QuartzCore.h>
#import <objc/runtime.h>

static char backingKey;

int installGlass(void *nativeView, double radius) {
    NSView *view = (__bridge NSView *)nativeView;
    NSWindow *window = view.window;
    NSView *host = view.superview;
    if (!window || !host || !NSThread.isMainThread) return 0;
    // Keep the accessible window name and native controls, omit the duplicate caption.
    if (window.styleMask & NSWindowStyleMaskTitled) window.titleVisibility = NSWindowTitleHidden;
    NSVisualEffectView *effect = objc_getAssociatedObject(view, &backingKey);
    if (effect && effect.superview != host) {
        [effect removeFromSuperview];
        effect = nil;
    }
    if (NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceTransparency) {
        [effect removeFromSuperview];
        objc_setAssociatedObject(view, &backingKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        return 0;
    }
    if (!effect) {
        effect = [[NSVisualEffectView alloc] initWithFrame:view.frame];
        effect.material = NSVisualEffectMaterialPopover;
        effect.appearance = [NSAppearance appearanceNamed:NSAppearanceNameAqua];
        effect.blendingMode = NSVisualEffectBlendingModeBehindWindow;
        effect.state = NSVisualEffectStateActive;
        effect.wantsLayer = YES;
        effect.layer.cornerRadius = radius;
        effect.layer.masksToBounds = YES;
        effect.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
#if __MAC_OS_X_VERSION_MAX_ALLOWED >= 260000
        if (@available(macOS 26.0, *)) {
            NSGlassEffectView *glass = [[NSGlassEffectView alloc] initWithFrame:effect.bounds];
            glass.cornerRadius = radius;
            glass.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
            [effect addSubview:glass];
        }
#endif
        window.opaque = NO;
        window.backgroundColor = NSColor.clearColor;
        [host addSubview:effect positioned:NSWindowBelow relativeTo:view];
        objc_setAssociatedObject(view, &backingKey, effect, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    effect.frame = view.frame;
    return effect.subviews.count ? 2 : 1;
}
