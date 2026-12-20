#import <AVFoundation/AVFoundation.h>
#import <dispatch/dispatch.h>
#import <stdatomic.h>
#import <unistd.h>

// All AVAudioPlayer state is owned exclusively by audioQueue so main-thread
// clicks never block on CoreAudio hardware wake-up or buffer round-trips.
static dispatch_queue_t audioQueue;
static NSMutableDictionary<NSString *, AVAudioPlayer *> *players;
static AVAudioPlayer *voice;
static uint64_t voiceGen;
static _Atomic uint64_t generation = 0;
static _Atomic int isActive = 0;

@interface FNNVoiceDelegate : NSObject <AVAudioPlayerDelegate>
@end

static FNNVoiceDelegate *delegate;

static void ensureState(void) {
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        audioQueue = dispatch_queue_create("local.funuonuo.voice.audio", DISPATCH_QUEUE_SERIAL);
        players = [[NSMutableDictionary alloc] init];
        delegate = [[FNNVoiceDelegate alloc] init];
    });
}

@implementation FNNVoiceDelegate
- (void)audioPlayerDidFinishPlaying:(AVAudioPlayer *)player successfully:(BOOL)flag {
    (void)flag;
    dispatch_async(audioQueue, ^{
        if (player == voice && voiceGen == atomic_load(&generation)) {
            voice = nil;
            atomic_store(&isActive, 0);
        }
    });
}

- (void)audioPlayerDecodeErrorDidOccur:(AVAudioPlayer *)player error:(NSError *)error {
    (void)error;
    dispatch_async(audioQueue, ^{
        if (player == voice && voiceGen == atomic_load(&generation)) {
            voice = nil;
            atomic_store(&isActive, 0);
        }
    });
}
@end

static AVAudioPlayer *loadCached(NSString *key) {
    AVAudioPlayer *p = players[key];
    if (p) return p;
    NSURL *url = [NSURL fileURLWithPath:key];
    NSData *data = [NSData dataWithContentsOfURL:url];
    if (!data) return nil;
    p = [[AVAudioPlayer alloc] initWithData:data error:nil];
    if (!p) return nil;
    p.delegate = delegate;
    [p prepareToPlay];
    players[key] = p;
    return p;
}

int voicePlaying(void) {
    return atomic_load(&isActive);
}

void stopVoice(void) {
    ensureState();
    atomic_fetch_add(&generation, 1);
    atomic_store(&isActive, 0);
    dispatch_async(audioQueue, ^{
        if (voice) {
            [voice stop];
            voice.currentTime = 0;
            voice = nil;
        }
    });
}

void warmVoice(const char *path, float volume) {
    if (!path || access(path, R_OK) != 0) return;
    @autoreleasepool {
        ensureState();
        NSString *key = [NSString stringWithUTF8String:path];
        if (!key) return;
        dispatch_async(audioQueue, ^{
            @autoreleasepool {
                AVAudioPlayer *p = players[key];
                if (!p) {
                    p = loadCached(key);
                    if (p) p.volume = volume;
                }
            }
        });
    }
}

int playVoice(const char *path, float volume) {
    if (!path || access(path, R_OK) != 0) return 0;
    @autoreleasepool {
        ensureState();
        NSString *key = [NSString stringWithUTF8String:path];
        if (!key) return 0;
        uint64_t gen = atomic_fetch_add(&generation, 1) + 1;
        atomic_store(&isActive, 1);
        dispatch_async(audioQueue, ^{
            @autoreleasepool {
                // Skip superseded clicks immediately during rapid combos.
                if (gen != atomic_load(&generation)) return;
                AVAudioPlayer *p = loadCached(key);
                if (!p) {
                    if (gen == atomic_load(&generation)) {
                        atomic_store(&isActive, 0);
                    }
                    return;
                }
                if (voice && voice != p) {
                    [voice stop];
                    voice.currentTime = 0;
                }
                p.volume = volume;
                p.currentTime = 0;
                voice = p;
                voiceGen = gen;
                if (![p play]) {
                    voice = nil;
                    if (gen == atomic_load(&generation)) {
                        atomic_store(&isActive, 0);
                    }
                }
            }
        });
        return 1;
    }
}
