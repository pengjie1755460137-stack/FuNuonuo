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

// A pass-through NSWindow never receives rightMouseDown. Keep only the last
// right press inside this view while the user explicitly enables pass-through.
@interface FNNRightPress : NSObject
@property(nonatomic,weak) NSView *view;
@property(nonatomic,strong) id localMonitor, globalMonitor;
@property(nonatomic) NSPoint pending;
@property(nonatomic) BOOL ready;
@end

@implementation FNNRightPress
- (void)observe:(NSEvent *)event {
    NSView *view = self.view;
    NSWindow *window = view.window;
    if (!window.visible || !window.ignoresMouseEvents) return;
    NSPoint screen = event.window ? [event.window convertPointToScreen:event.locationInWindow]
                                  : [NSEvent mouseLocation];
    NSPoint p = [view convertPoint:[window convertPointFromScreen:screen] fromView:nil];
    if (!NSPointInRect(p, view.bounds)) return;
    if (!view.flipped) p.y = NSHeight(view.bounds) - p.y;
    self.pending = p;
    self.ready = YES;
}
- (void)dealloc {
    if (_localMonitor) [NSEvent removeMonitor:_localMonitor];
    if (_globalMonitor) [NSEvent removeMonitor:_globalMonitor];
}
@end

static char rightKey;
int watchRightPress(void *nativeView, int enabled) {
    if (!nativeView || !NSThread.isMainThread) return 0;
    NSView *view = (__bridge NSView *)nativeView;
    FNNRightPress *watch = objc_getAssociatedObject(view, &rightKey);
    if (!enabled) {
        objc_setAssociatedObject(view, &rightKey, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        return 0;
    }
    if (!watch) {
        watch = [FNNRightPress new];
        watch.view = view;
        __weak FNNRightPress *weak = watch;
        watch.localMonitor = [NSEvent addLocalMonitorForEventsMatchingMask:NSEventMaskRightMouseDown
            handler:^NSEvent *(NSEvent *e) { [weak observe:e]; return e; }];
        watch.globalMonitor = [NSEvent addGlobalMonitorForEventsMatchingMask:NSEventMaskRightMouseDown
            handler:^(NSEvent *e) { [weak observe:e]; }];
        objc_setAssociatedObject(view, &rightKey, watch, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    return watch.localMonitor && watch.globalMonitor;
}

int takeRightPress(void *nativeView, double *x, double *y) {
    if (!nativeView || !x || !y || !NSThread.isMainThread) return 0;
    FNNRightPress *watch = objc_getAssociatedObject((__bridge NSView *)nativeView, &rightKey);
    if (!watch || !watch.ready) return 0;
    watch.ready = NO;
    *x = watch.pending.x;
    *y = watch.pending.y;
    return 1;
}
