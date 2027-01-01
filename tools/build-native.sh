set -eu
cd "$(dirname "$0")/.."
mkdir -p work
clang++ -std=c++17 -O3 -dynamiclib tools/landing.cpp -o work/landing.dylib
clang++ -std=c++17 -O3 -dynamiclib tools/pang.cpp -o work/pang.dylib
clang -O2 -dynamiclib -fobjc-arc -framework AppKit -framework QuartzCore tools/glass.m -o work/glass.dylib
clang -O2 -dynamiclib -fobjc-arc -framework AVFoundation -framework Foundation tools/voice.m -o work/voice.dylib
