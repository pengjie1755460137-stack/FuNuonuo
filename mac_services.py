"""Optional macOS integrations. Never enable login automatically."""
import ctypes as c
import logging
from mac_mouse import lib, ptr, message

lib.objc_getClass.argtypes = [c.c_char_p]
lib.objc_getClass.restype = ptr
log = logging.getLogger("pet")


class Login:
    def __init__(self):
        self.framework = c.CDLL('/System/Library/Frameworks/ServiceManagement.framework/ServiceManagement')
        cls = lib.objc_getClass(b'SMAppService')
        self.service = message('mainAppService', ptr)(cls) if cls else None

    def status(self):
        return message('status', c.c_long)(self.service) if self.service else 3

    def set_enabled(self, enabled):
        if not self.service:
            return False
        name = 'registerAndReturnError:' if enabled else 'unregisterAndReturnError:'
        error = ptr()
        ok = message(name, c.c_bool, c.POINTER(ptr))(self.service, c.byref(error))
        if not ok:
            log.warning("登录项操作失败 code=%d", message('code', c.c_long)(error))
        return ok


def on_reopen(show):
    """Handle a second Finder launch, which may never create a second process."""
    from PySide6.QtCore import QTimer
    app = message("sharedApplication", ptr)(lib.objc_getClass(b"NSApplication"))
    delegate = message("delegate", ptr)(app)
    if not delegate:
        return None
    lib.object_getClass.argtypes = [ptr]
    lib.object_getClass.restype = ptr
    cls = lib.object_getClass(delegate)
    sel = lib.sel_registerName(b'applicationShouldHandleReopen:hasVisibleWindows:')
    impl = c.CFUNCTYPE(c.c_bool, ptr, ptr, ptr, c.c_bool)

    @impl
    def reopen(obj, cmd, application, visible):
        QTimer.singleShot(0, show)
        return False

    lib.class_replaceMethod.argtypes = [ptr, ptr, ptr, c.c_char_p]
    lib.class_replaceMethod.restype = ptr
    lib.class_replaceMethod(cls, sel, reopen, b'B@:@B')
    return reopen
