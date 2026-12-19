"""
Vendored from AnkiPop (https://github.com/shhschen/AnkiPop), MIT.

An Anki add-on has to ship as one self-contained folder, so the modules
that have nothing to do with the user interface are copied in rather
than imported. Keep edits here in step with the original; see SYNC.md.
"""

"""Thin ctypes bindings for the Win32 calls AnkiPop needs.

Deliberately no third-party dependencies: everything here is either in the
Python standard library or part of Windows itself. That keeps the install
story for a casual user down to "have Python, run the .pyw".

Three jobs live in here:

  1. A low-level mouse hook (WH_MOUSE_LL) that notices double-clicks
     anywhere on the desktop.
  2. Clipboard read/write, plus the clipboard *sequence number*, which is
     the only reliable way to tell whether a copy actually produced
     anything new.
  3. Synthesising a Ctrl+C keystroke, because Windows has no equivalent of
     X11's PRIMARY selection -- a double-click selects a word but does not
     put it anywhere we can read.
"""

import ctypes
import threading
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# ULONG_PTR: 8 bytes on x64, 4 on x86. wintypes.WPARAM already tracks that.
ULONG_PTR = wintypes.WPARAM

# Stamped into every keystroke we synthesise so we could recognise our own
# input later (and so other tools that check dwExtraInfo can ignore it).
INJECT_TAG = 0x414E4B49  # 'ANKI'


# --------------------------------------------------------------- clipboard --
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = wintypes.LPVOID
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL


class _Clipboard:
    """Context manager that retries OpenClipboard.

    Only one process may hold the clipboard at a time, and plenty of
    applications grab it for a few milliseconds after a copy. Failing on the
    first try would make word capture flaky, so retry briefly.
    """

    def __init__(self, tries=12, pause=0.02):
        self.tries = tries
        self.pause = pause

    def __enter__(self):
        import time
        for _ in range(self.tries):
            if user32.OpenClipboard(None):
                return self
            time.sleep(self.pause)
        raise OSError("could not open the clipboard")

    def __exit__(self, *exc):
        user32.CloseClipboard()
        return False


def clipboard_sequence():
    """A counter Windows bumps on every clipboard change.

    Comparing text before/after a copy is not enough: copying the same word
    twice leaves the text identical. The sequence number always moves.
    """
    return user32.GetClipboardSequenceNumber()


def get_clipboard_text():
    """Unicode text on the clipboard, or None when it holds something else."""
    try:
        with _Clipboard():
            handle = user32.GetClipboardData(CF_UNICODETEXT)
            if not handle:
                return None
            ptr = kernel32.GlobalLock(handle)
            if not ptr:
                return None
            try:
                return ctypes.wstring_at(ptr)
            finally:
                kernel32.GlobalUnlock(handle)
    except OSError:
        return None


def set_clipboard_text(text):
    """Replace the clipboard with `text`. Pass None to leave it empty."""
    try:
        with _Clipboard():
            user32.EmptyClipboard()
            if text is None:
                return True
            buf = ctypes.create_unicode_buffer(text)
            size = ctypes.sizeof(buf)
            handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, size)
            if not handle:
                return False
            ptr = kernel32.GlobalLock(handle)
            ctypes.memmove(ptr, buf, size)
            kernel32.GlobalUnlock(handle)
            # Ownership of `handle` passes to the clipboard: do not free it.
            user32.SetClipboardData(CF_UNICODETEXT, handle)
            return True
    except OSError:
        return False


# ----------------------------------------------------------- synthetic keys --
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
VK_CONTROL = 0x11
VK_SHIFT = 0x10
VK_MENU = 0x12          # Alt
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_C = 0x43


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD),
                ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short


def _key(vk, up=False):
    item = INPUT()
    item.type = INPUT_KEYBOARD
    item.u.ki = KEYBDINPUT(wVk=vk, wScan=0,
                           dwFlags=KEYEVENTF_KEYUP if up else 0,
                           time=0, dwExtraInfo=INJECT_TAG)
    return item


def _is_down(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def send_ctrl_c():
    """Send Ctrl+C to whatever window has focus.

    Any modifier the user happens to be holding is released first and
    restored afterwards, otherwise a held Shift would turn this into
    Ctrl+Shift+C (devtools in every browser) and a held Alt into something
    worse.
    """
    held = [vk for vk in (VK_SHIFT, VK_MENU, VK_LWIN, VK_RWIN) if _is_down(vk)]
    seq = [_key(vk, up=True) for vk in held]
    seq += [_key(VK_CONTROL), _key(VK_C), _key(VK_C, up=True),
            _key(VK_CONTROL, up=True)]
    seq += [_key(vk) for vk in held]

    arr = (INPUT * len(seq))(*seq)
    sent = user32.SendInput(len(seq), arr, ctypes.sizeof(INPUT))
    return sent == len(seq)


# ------------------------------------------------------------- mouse hook ---
WH_MOUSE_LL = 14
WM_LBUTTONDOWN = 0x0201
WM_QUIT = 0x0012
SM_CXDOUBLECLK = 36
SM_CYDOUBLECLK = 37


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD),
                ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


HOOKPROC = ctypes.WINFUNCTYPE(wintypes.LPARAM, ctypes.c_int,
                              wintypes.WPARAM, wintypes.LPARAM)

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC,
                                     wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int,
                                  wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = wintypes.LPARAM
user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                               wintypes.UINT, wintypes.UINT]
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT,
                                      wintypes.WPARAM, wintypes.LPARAM]
user32.GetDoubleClickTime.restype = wintypes.UINT
user32.GetSystemMetrics.argtypes = [ctypes.c_int]


class DoubleClickHook:
    """Calls `on_double_click(x, y)` for every double-click on the desktop.

    The hook itself runs on a dedicated thread with its own message loop,
    which is a Windows requirement: WH_MOUSE_LL callbacks are delivered
    through the installing thread's message queue, so that thread has to be
    pumping messages.

    The callback must return fast. Windows silently removes a low-level
    hook whose callback overruns LowLevelHooksTimeout (300 ms by default),
    and a removed hook gives no warning -- it just stops working. So the
    callback here does nothing but a time/distance comparison and a
    non-blocking handoff; all real work belongs on another thread.
    """

    def __init__(self, on_double_click):
        self._on_double_click = on_double_click
        self._thread = None
        self._thread_id = None
        self._hook = None
        self._proc = None          # keep a reference or it gets collected
        self._ready = threading.Event()
        self._last_time = 0
        self._last_pos = (0, 0)
        self._interval = user32.GetDoubleClickTime()
        # The system metric is in virtualised pixels but the hook reports
        # physical ones, so allow headroom for display scaling rather than
        # dropping a genuine double-click on a 150% display.
        self._slop_x = max(6, user32.GetSystemMetrics(SM_CXDOUBLECLK) * 2)
        self._slop_y = max(6, user32.GetSystemMetrics(SM_CYDOUBLECLK) * 2)

    # -- the hook callback ---------------------------------------------------
    def _callback(self, code, wparam, lparam):
        if code == 0 and wparam == WM_LBUTTONDOWN:
            info = ctypes.cast(lparam,
                               ctypes.POINTER(MSLLHOOKSTRUCT)).contents
            x, y = info.pt.x, info.pt.y
            now = info.time
            # A low-level hook never sees WM_LBUTTONDBLCLK -- Windows
            # synthesises that later, further up the chain -- so pair the
            # clicks ourselves using the user's own double-click settings.
            gap = now - self._last_time
            near = (abs(x - self._last_pos[0]) <= self._slop_x and
                    abs(y - self._last_pos[1]) <= self._slop_y)
            if 0 <= gap <= self._interval and near:
                self._last_time = 0          # don't let a triple-click re-fire
                try:
                    self._on_double_click(x, y)
                except Exception:
                    pass
            else:
                self._last_time = now
                self._last_pos = (x, y)
        return user32.CallNextHookEx(None, code, wparam, lparam)

    # -- lifecycle -----------------------------------------------------------
    def _run(self):
        self._thread_id = kernel32.GetCurrentThreadId()
        self._proc = HOOKPROC(self._callback)
        self._hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._proc, None, 0)
        self._ready.set()
        if not self._hook:
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        user32.UnhookWindowsHookEx(self._hook)
        self._hook = None

    def start(self):
        if self._thread and self._thread.is_alive():
            return True
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="ankipop-hook",
                                        daemon=True)
        self._thread.start()
        self._ready.wait(timeout=5)
        return bool(self._hook)

    def stop(self):
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread:
            self._thread.join(timeout=2)
        self._thread = None
        self._thread_id = None


# ------------------------------------------------------------ misc window ---
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND,
                                            ctypes.POINTER(wintypes.DWORD)]


def foreground_process_id():
    """PID owning the focused window, so we can skip our own double-clicks."""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(),
                                    ctypes.byref(pid))
    return pid.value


def foreground_title():
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(user32.GetForegroundWindow(), buf, 512)
    return buf.value


user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]


def get_cursor_pos():
    """Cursor position in the same coordinates Tk uses.

    This is NOT interchangeable with MSLLHOOKSTRUCT.pt. A low-level mouse
    hook sits below Windows' DPI virtualisation and reports raw physical
    pixels, while Tk -- and GetCursorPos, in a process that has not declared
    itself DPI-aware -- work in the virtualised space. On a display at 125%
    the two differ by a quarter, which is enough to put a popup visibly away
    from the word that was clicked. Ask for the position here instead.
    """
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y
