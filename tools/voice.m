#import <AVFoundation/AVFoundation.h>

// Main-thread only. Retain one short clip while it plays.
static AVAudioPlayer *voice;

int voicePlaying(void) {
    return voice.isPlaying;
}

void stopVoice(void) {
    [voice stop];
    voice = nil;
}

int playVoice(const char *path, float volume) {
    @autoreleasepool {
        NSURL *url = [NSURL fileURLWithPath:[NSString stringWithUTF8String:path]];
        if ([voice.url isEqual:url]) {
            voice.currentTime = 0;
            return [voice play];
        }
        stopVoice();
        AVAudioPlayer *next = [[AVAudioPlayer alloc] initWithContentsOfURL:url error:nil];
        if (!next) return 0;
        next.volume = volume;
        voice = next;
        return [voice play];
    }
}
