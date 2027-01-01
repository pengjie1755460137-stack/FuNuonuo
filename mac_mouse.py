"""Small AppKit bridge for per-window mouse passthrough. No global event taps."""
import ctypes as c

lib = c.CDLL('/usr/lib/libobjc.A.dylib')
ptr = c.c_void_p
lib.sel_registerName.argtypes = [c.c_char_p]
lib.sel_registerName.restype = ptr
lib.objc_getClass.argtypes = [c.c_char_p]
lib.objc_getClass.restype = ptr


def message(name, result, *args):
    method = c.CFUNCTYPE(result, ptr, ptr, *args)(('objc_msgSend', lib))
    selector = lib.sel_registerName(name.encode())
    return lambda receiver, *values: method(receiver, selector, *values)


window = message('window', ptr)
ignore = message('setIgnoresMouseEvents:', None, c.c_bool)
ignored = message('ignoresMouseEvents', c.c_bool)


class MacMouse:
    def set_ignore(self, widget, value):
        ignore(window(int(widget.winId())), value)

    def is_ignored(self, widget):
        return ignored(window(int(widget.winId())))

    def set_top(self, widget, enabled):
        set_level(window(int(widget.winId())), 3 if enabled else 0)


set_level = message('setLevel:', None, c.c_long)
get_level = message('level', c.c_long)
_shared_app = message('sharedApplication', ptr)
_activate_app = message('activateIgnoringOtherApps:', None, c.c_bool)


def activate_app():
    cls = lib.objc_getClass(b'NSApplication')
    if cls:
        app = _shared_app(cls)
        if app:
            _activate_app(app, True)


class RightPress:
    def __init__(self, widget):
        from pathlib import Path
        import sys
        root = Path(__file__).resolve().parent
        if not getattr(sys, 'frozen', False):
            root /= 'work'
        self.lib = c.CDLL(str(root/'glass.dylib'))
        self.lib.watchRightPress.argtypes = [ptr, c.c_int]
        self.lib.takeRightPress.argtypes = [ptr, c.POINTER(c.c_double), c.POINTER(c.c_double)]
        self.widget = widget
        self.registered = bool(self.lib.watchRightPress(int(widget.winId()), 1))

    def take(self):
        x, y = c.c_double(), c.c_double()
        if self.lib.takeRightPress(int(self.widget.winId()), c.byref(x), c.byref(y)):
            return x.value, y.value

    def stop(self):
        self.lib.watchRightPress(int(self.widget.winId()), 0)
