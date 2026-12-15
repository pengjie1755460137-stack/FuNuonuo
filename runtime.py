"""Local diagnostics and per-profile process ownership."""
import logging
from logging.handlers import RotatingFileHandler
import platform
import sys
import traceback
from PySide6.QtCore import QTimer, QLockFile


def begin_log(folder, version):
    logger = logging.getLogger("pet")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        folder.mkdir(exist_ok=True, parents=True)
        handler = RotatingFileHandler(folder/"pet.log", maxBytes=256*1024,
                                      backupCount=3, encoding="utf-8")
    except OSError:
        return False
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.info("启动 v%s %s %s %s", version, platform.system(),
                platform.mac_ver()[0] or platform.release(), platform.machine())

    def uncaught(kind, error, tb):
        # Record locations, never exception payloads, local variables or user paths.
        frames = traceback.extract_tb(tb)[-12:]
        logger.error("异常 %s %s", kind.__name__,
                     " > ".join(f"{f.name}:{f.lineno}" for f in frames))
    sys.excepthook = uncaught
    return True


class Instance:
    def __init__(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        self.lock = QLockFile(str(folder/"running.lock"))
        self.lock.setStaleLockTime(0)
        self.signal = folder/"show.request"
        self.poll = QTimer()

    def acquire(self, show):
        if self.lock.tryLock(0):
            self.poll.timeout.connect(lambda: self.consume(show))
            self.poll.start(750)
            return True
        if self.lock.error() != QLockFile.LockError.LockFailedError:
            raise OSError("lock")
        self.signal.write_bytes(b"show")
        return False

    def consume(self, show):
        if not self.signal.exists():
            return
        try:
            self.signal.unlink()
        except FileNotFoundError:
            return
        except OSError:
            self.poll.stop()
            logging.getLogger("pet").warning("无法处理显示请求")
            return
        show()


class LoginPreference:
    """Use a per-user login file only for builds unavailable to SMAppService."""
    label = 'local.funuonuo.pet.login'

    def __init__(self, system, directory, bundle):
        self.system = system
        self.bundle = bundle
        self.path = directory / (self.label + '.plist')

    def item(self):
        import plistlib
        try:
            data = plistlib.loads(self.path.read_bytes())
            if isinstance(data, dict) and data.get('Label') == self.label:
                args = data.get('ProgramArguments')
                if isinstance(args, list) and len(args) == 2 and args[0] == '/usr/bin/open':
                    return args[1]
        except (ValueError, OSError, plistlib.InvalidFileException):
            pass
        return None

    def status(self):
        old = self.item()
        if old:
            return 4 if old == str(self.bundle) else 5
        if self.path.exists() or self.path.is_symlink():
            return 3
        value = self.system.status()
        return value if value != 3 else 6

    def set_enabled(self, enabled):
        import plistlib
        status = self.status()
        try:
            if status in (4, 5):
                if not enabled:
                    self.path.unlink()
                return True
            if status == 6 and enabled:
                self.path.parent.mkdir(exist_ok=True, parents=True)
                data = plistlib.dumps(dict(Label=self.label, RunAtLoad=True,
                                           ProgramArguments=['/usr/bin/open', str(self.bundle)]))
                with self.path.open('xb') as stream:
                    stream.write(data)
                return self.status() == 4
            if status in (0, 1, 2):
                return self.system.set_enabled(enabled)
        except OSError:
            logging.getLogger('pet').warning("登录项写入失败")
        return False


def track_session(app, folder):
    marker = folder / 'session.active'
    logger = logging.getLogger('pet')
    try:
        if marker.exists():
            logger.warning('上次运行未记录正常退出')
        marker.write_bytes(b'active')
    except OSError:
        logger.warning('无法记录运行状态')
        return

    def clear():
        try:
            marker.unlink(missing_ok=True)
        except OSError:
            logger.warning('无法清除运行状态')

    app.aboutToQuit.connect(clear)
