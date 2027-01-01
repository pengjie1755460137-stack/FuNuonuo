"""Validate the exact playable asset set. Never distribute whole production folders."""
import hashlib
import json
from pathlib import Path

from accessories import SPRITE_FILES as ACCESSORY_SPRITES, TRANSITION_COUNT
from actions import BLINK_FRAMES, CATALOG, COUNTS
from click_voice import NORMAL, PROTEST
from run_rig import LAYERS
from wardrobe import builtin_manifest


def bundle_path(name):
    """Map a path relative to work/ to a path under the bundle's Resources."""
    return 'work/' + name if name.startswith(('characters/', 'red/')) else name


def asset_files(root, *, packaged=False):
    """Return a work-relative name -> checked regular file map. No filesystem globs."""
    root = Path(root).resolve(strict=True)
    files = {}

    def add(name, digest=None):
        path = root / (bundle_path(name) if packaged else name)
        if path.resolve() != path or not path.is_file() or not path.stat().st_size:
            raise ValueError(f'运行资源缺少或指向链接 {name}')
        if digest is not None:
            with path.open('rb') as f:
                if hashlib.file_digest(f, 'sha256').hexdigest() != digest:
                    raise ValueError(f'运行资源内容不符 {name}')
        files[name] = path
        return path

    def read(name):
        return json.loads(add(name).read_text(encoding='utf-8'))

    def sequence(pattern, hashes, count):
        if not isinstance(hashes, list) or len(hashes) != count:
            raise ValueError(f'帧数不符 {pattern}')
        for i, digest in enumerate(hashes):
            frame(pattern.format(i), digest)

    def frame(name, digest):
        if not isinstance(digest, str):
            raise ValueError(f'无效摘要 {name}')
        add(name, digest)

    clips = read('actions/actions.json')
    counts = COUNTS | {'P_'+k: COUNTS[k] for k in CATALOG}
    if not isinstance(clips, dict) or clips.keys() != counts.keys():
        raise ValueError('动作清单与程序不一致')
    for key, count in counts.items():
        sequence('actions/'+key+'-{:03}.webp', clips[key], count)
    eyes = read('actions/eyes.json')
    if not isinstance(eyes, dict) or eyes.keys() != {str(i) for i in BLINK_FRAMES}:
        raise ValueError('眨眼清单与程序不一致')
    for i in BLINK_FRAMES:
        frame(f'actions/eye-{i:03}.webp', eyes[str(i)])
    idle = read('idle/manifest.json')
    if not isinstance(idle, dict) or idle != builtin_manifest(idle.get('sha256')):
        raise ValueError('待机清单与程序不一致')
    sequence('idle/{:03}.webp', idle.get('sha256'), 120)
    sequence('run/turn-{:02}.webp', read('run/turn.json'), 22)
    for side in ('left', 'right'):
        layers = read('run/'+side+'.json')
        if not isinstance(layers, dict) or layers.keys() != set(LAYERS):
            raise ValueError('跑步清单与程序不一致')
        for key in LAYERS:
            x, y, digest = layers[key]
            if not all(type(v) in (float, int) for v in (x, y)):
                raise ValueError('跑步图层原点无效')
            frame(f'run/{side}-{key}.png', digest)
    for key in NORMAL + PROTEST:
        add('voices/'+key+'.wav')
    add('red/正面.png')
    for suffix in ('', '_side', '_armless', '_arm'):
        add('characters/pang'+suffix+'.png')
    acc = read('accessories/manifest.json')
    if not isinstance(acc, dict) or not isinstance(acc.get('sprites'), dict) or not isinstance(acc.get('clips'), dict):
        raise ValueError('配饰清单与程序不一致')
    if acc['sprites'].keys() != set(ACCESSORY_SPRITES):
        raise ValueError('配饰贴图清单与程序不一致')
    for sprite_name in ACCESSORY_SPRITES:
        frame('accessories/' + sprite_name, acc['sprites'][sprite_name])
    frame('accessories/tracks.json', acc.get('tracks'))
    occ = acc.get('occlusions')
    if not isinstance(occ, dict):
        raise ValueError('配饰遮罩清单与程序不一致')
    frame('accessories/occlusions.png', occ.get('atlas'))
    frame('accessories/occlusions.json', occ.get('index'))
    if acc['clips'].keys() != {'X01', 'P_X01'}:
        raise ValueError('配饰过渡动画清单与程序不一致')
    for clip_key in ('X01', 'P_X01'):
        sequence('accessories/' + clip_key + '-{:03}.webp', acc['clips'][clip_key], TRANSITION_COUNT)
    return files


def datas(work):
    return [(str(path), str(Path(bundle_path(name)).parent))
            for name, path in asset_files(work).items()]
