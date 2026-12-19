"""Cut and backfill the two independent 04 poses once, outside the player."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QPainter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from run_rig import C, F, LAYERS, brush, grad, img, painter, path
from prepare_idle import MASTER, display, save_frame

SOURCE = ROOT / 'work/run-source/04.png'


# Masks are drawn in rig coordinates. Right artwork has its own shirt, sleeves,
# fist, skirt pleats and shading. It is not a reflected copy of the left pose.


def extract(art, mask):
    r = mask.boundingRect().toAlignedRect().adjusted(-1, -1, 1, 1)
    a = img(r.width(), r.height())
    p = painter(a)
    p.translate(-r.x(), -r.y())
    p.setClipPath(mask)
    p.drawImage(0, 0, art)
    p.end()
    return F(r.x(), r.y()), a


class Parts:
    def __init__(self, right=False):
        self.right = right
        raw = QImage(str(SOURCE))
        if raw.size() != QSize(2688, 1512) or not raw.hasAlphaChannel():
            raise ValueError('04 左右原画应为透明的 2688 × 1512 PNG')
        a = raw.copy(1344 if right else 0, 0, 1344, 1512)
        if right:
            a=a.flipped(Qt.Horizontal)
        a = a.convertToFormat(QImage.Format_ARGB32_Premultiplied)
        self.head = extract(a, path((210, 38), (1250, 38), (1250, 606), (1168, 633),
            (1076, 618), (984, 622), (964, 652, 915, 648, 874, 622), (897, 698, 831, 764), (832, 737), (804, 770, 766, 784, 739, 792),
            (744, 773), (711, 795, 676, 800), (691, 772),
            (606, 777, 548, 771, 505, 758), (518, 802), (497, 798, 471, 773), (478, 796),
            (451, 791, 426, 771, 413, 755), (404, 787), (313, 753), (203, 719)))
        # Hair below the shoulders. Rebuild only those areas occluded by
        # the arms and hem in 04, so a swinging wrist cannot leave a ghost.
        back = img(1344, 1230)
        p = painter(back)
        border = path((817, 607), (956, 609), (1019, 598), (1070, 609), (1086, 641), (1107, 650), (1188, 661), (1314, 735),
             (1286, 1140), (1070, 1162), (922, 1142), (596, 1150), (479, 1114),
             (485, 1002), (530, 936), (536, 829), (480, 821), (504, 716), (674, 536))
        p.setClipPath(border)
        p.drawImage(0, 0, a)
        p.setClipping(False)
        p.setCompositionMode(QPainter.CompositionMode_Clear)
        cut = path((419, 584), (840, 661), (1069, 804), (1111, 928), (1105, 1012), (1034, 1026),
                (1037, 1080), (1003, 1149), (977, 1180), (445, 1212), (380, 1027), (402, 801))
        p.fillPath(cut, C('black'))
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        # Hair mass behind the torso. The rear edge fits inside the outer curl.
        brush(p, grad(472, 846, 1140, 837, (0, '#abbebd'), (.14, '#768989'), (.32, '#404f54'),
                     (.67, '#424f53'), (.81, '#637578'), (.95, '#93a6a6'), (1, '#9eafaf')))
        p.drawPath(path((512, 775), (537, 731, 565, 595, 729, 569), (895, 596), (932, 656, 1051, 752, 1091, 829),
                (1116, 871, 1100, 892, 1137, 936), (1168, 1002, 1098, 1016, 1065, 1056),
                (1057, 1086, 1042, 1112, 1008, 1112), (738, 1107), (578, 1118), (548, 1066),
                (548, 1016, 545, 958, 557, 894), (556, 819, 480, 841, 512, 775)))
        # Narrow overlap behind the crest keeps the moving lock tucked in.
        brush(p, grad(847, 597, 987, 689, (0, '#344448'), (1, '#46585b')))
        p.drawPath(path((765, 553), (946, 613), (978, 685), (880, 698), (668, 650)))
        brush(p, '#58696d')
        p.drawPath(path((932, 762), (1020, 822, 1068, 866, 1030, 935), (999, 985, 1042, 1020, 1013, 1080),
                        (1002, 1019, 942, 1020, 954, 919), (966, 872, 943, 814, 932, 762)))
        # Return curl and shadow beneath the rear hand.
        brush(p, grad(488, 734, 624, 764, (0, '#c2d0cf'), (.42, '#96aaa9'), (1, '#445458')), 6, '#282125')
        p.drawPath(path((611, 675), (518, 718, 478, 755, 503, 816), (531, 882, 493, 872, 482, 921),
                         (473, 960, 514, 984, 504, 1003), (493, 1032, 469, 1030, 458, 1024),
                         (478, 1072, 512, 1067, 528, 1053), (530, 1088, 558, 1112, 592, 1100),
                         (566, 1077, 589, 1041, 610, 999), (671, 929, 634, 820, 636, 703)))
        brush(p, '#b6c9c5')
        p.drawPath(path((523, 880), (510, 915, 482, 926, 499, 957), (514, 999, 556, 997, 525, 1041),
                    (576, 1020, 548, 995, 535, 968), (507, 925, 536, 923, 523, 880)))
        brush(p, '#718487')
        p.drawPath(path((1033, 844), (1063, 875, 1028, 935, 1086, 982), (1110, 1000, 1071, 1056, 1056, 1071),
                         (1120, 1025, 1112, 983, 1095, 954), (1061, 915, 1107, 886, 1033, 844)))
        p.end()
        self.back = (F(0, 0), back)
        self.skirt = extract(a, path((556, 1163), (594, 1019), (679, 1015), (795, 991), (897, 959),
           (904, 959), (1039, 1076), (1010, 1121, 1004, 1130, 964, 1157), (967, 1164),
           (934, 1192, 875, 1216, 850, 1219), (842, 1223), (777, 1246, 743, 1249),
           (739, 1242), (675, 1246, 620, 1215, 596, 1207), (590, 1217), (558, 1217), (548, 1205), (535, 1200)))
        self.shirt = extract(a, path((586, 875), (621, 770), (740, 759), (789, 777), (805, 840),
                            (819, 876), (868, 910), (899, 939), (894, 959),
                            (810, 1014, 706, 1035, 590, 1035), (574, 985)))
        self.bow = extract(a, path((563, 942), (550, 922, 570, 871, 593, 875),
                     (621, 885, 630, 917, 634, 942), (647, 910, 659, 863, 690, 861),
                     (713, 858, 733, 883, 731, 907), (729, 921, 705, 935, 686, 944),
                     (731, 923, 758, 946, 749, 964), (746, 1004, 722, 1011, 711, 1005),
                     (749, 1027), (744, 1039, 703, 1068, 685, 1061), (653, 984),
                     (624, 1066), (616, 1083, 575, 1063, 573, 1047), (590, 1012),
                     (568, 1025, 551, 981, 563, 962), (573, 954), (563, 942)))
        # Arm on the far side is tucked in and passes behind the chest.
        self.far = extract(a, path((340, 794), (424, 796), (459, 818), (463, 841), (512, 837), (523, 856),
                  (569, 810), (612, 793), (615, 853), (579, 903), (565, 938), (576, 951),
                  (559, 980, 557, 986), (536, 1011, 441, 993, 394, 957), (330, 909)))
        self.palm = extract(a, path((1004, 979), (1035, 959), (1066, 916), (1105, 938, 1099, 964, 1075, 993),
                               (1067, 1008, 1050, 1011, 1040, 1003), (1025, 1005, 1012, 994, 1004, 979)))
        self.boot = extract(a, path((480, 1289), (543, 1286), (597, 1288, 632, 1303, 675, 1348), (679, 1450), (464, 1450)))
        self.sleeve = extract(a, path((894, 912), (863, 861, 881, 801, 935, 798), (992, 821, 1024, 829, 1036, 846), (1048, 861, 1050, 877, 1049, 886),
                    (1072, 902), (1054, 943, 1031, 972, 1000, 985), (981, 970), (927, 986, 922, 950, 894, 912)))



def build():
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != 'e44a87a0e66154d69c5837e9a638b37d0dd8d99618e3e21780ac08454182a572':
        raise ValueError('请核对第四版侧跑原稿')
    folder = ROOT / 'work/run'
    folder.mkdir(exist_ok=True)
    for side in ('left', 'right'):
        parts = Parts(side == 'right')
        origins = {}
        for key in LAYERS:
            origin, image = getattr(parts, key)
            image = image.scaled((image.width()+1)//2, (image.height()+1)//2,
                                 Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            name = folder / f'{side}-{key}.png'
            if image.isNull() or not image.save(str(name)):
                raise OSError(name)
            origins[key] = [origin.x(), origin.y(), hashlib.sha256(name.read_bytes()).hexdigest()]
        (folder / f'{side}.json').write_text(json.dumps(origins))
    print('04 left/right', len(LAYERS)*2, 'layers')
    # Keep the high-resolution renders and executable outside the application.
    stage = ROOT / 'work/run-pivot'
    stage.mkdir(exist_ok=True)
    exe = stage / 'render'
    subprocess.run(['clang++', '-std=c++17', '-O3', ROOT/'tools/run_pivot.cpp',
                    '-framework', 'CoreGraphics', '-framework', 'CoreFoundation',
                    '-framework', 'ImageIO', '-o', exe], check=True)
    subprocess.run([exe, stage], cwd=MASTER, check=True)
    hashes = [save_frame(folder/f'turn-{i:02}.webp', i, display(stage/f'{i:03}.png'))
              for i in range(22)]
    (folder/'turn.json').write_text(json.dumps(hashes))


if __name__ == '__main__':
    build()
