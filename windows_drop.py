"""Enable native Windows Explorer folder drops on a Tk window."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from pathlib import Path
from typing import Callable


class WindowsFolderDrop:
    """Install and later restore the Windows file-drop window procedure."""

    WM_DROPFILES = 0x0233
    GWLP_WNDPROC = -4
    GA_ROOT = 2

    def __init__(self, hwnd: int, callback: Callable[[Path], None]) -> None:
        self.callback = callback
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        self.user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        self.user32.GetAncestor.restype = wintypes.HWND
        self.hwnd = self.user32.GetAncestor(hwnd, self.GA_ROOT) or hwnd

        self._window_proc_type = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t,
            wintypes.HWND,
            wintypes.UINT,
            ctypes.c_size_t,
            ctypes.c_ssize_t,
        )
        self._set_window_proc = (
            self.user32.SetWindowLongPtrW if ctypes.sizeof(ctypes.c_void_p) == 8
            else self.user32.SetWindowLongW
        )
        self._set_window_proc.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        self._set_window_proc.restype = ctypes.c_void_p
        self.user32.CallWindowProcW.argtypes = [
            ctypes.c_void_p,
            wintypes.HWND,
            wintypes.UINT,
            ctypes.c_size_t,
            ctypes.c_ssize_t,
        ]
        self.user32.CallWindowProcW.restype = ctypes.c_ssize_t
        self.shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
        self.shell32.DragAcceptFiles.restype = None
        self.shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
        self.shell32.DragQueryFileW.restype = wintypes.UINT
        self.shell32.DragFinish.argtypes = [wintypes.HANDLE]
        self.shell32.DragFinish.restype = None

        self._wndproc = self._window_proc_type(self._handle_message)
        previous = self._set_window_proc(
            self.hwnd, self.GWLP_WNDPROC, ctypes.cast(self._wndproc, ctypes.c_void_p)
        )
        if not previous:
            raise ctypes.WinError(ctypes.get_last_error())
        self._previous_proc = previous
        self.shell32.DragAcceptFiles(self.hwnd, True)

    def _handle_message(self, hwnd, message, wparam, lparam):
        if message == self.WM_DROPFILES:
            drop_handle = wintypes.HANDLE(wparam)
            try:
                count = self.shell32.DragQueryFileW(drop_handle, 0xFFFFFFFF, None, 0)
                for index in range(count):
                    length = self.shell32.DragQueryFileW(drop_handle, index, None, 0)
                    buffer = ctypes.create_unicode_buffer(length + 1)
                    self.shell32.DragQueryFileW(drop_handle, index, buffer, length + 1)
                    dropped_path = Path(buffer.value)
                    if dropped_path.is_dir():
                        self.callback(dropped_path)
                        break
            finally:
                self.shell32.DragFinish(drop_handle)
            return 0
        return self.user32.CallWindowProcW(
            self._previous_proc, hwnd, message, wparam, lparam
        )

    def close(self) -> None:
        self.shell32.DragAcceptFiles(self.hwnd, False)
        self._set_window_proc(self.hwnd, self.GWLP_WNDPROC, self._previous_proc)


def enable_folder_drop(window, callback: Callable[[Path], None]) -> WindowsFolderDrop | None:
    if os.name != "nt":
        return None
    return WindowsFolderDrop(window.winfo_id(), lambda folder: window.after_idle(callback, folder))
