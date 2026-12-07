"""Activates an existing desktop window in the same Windows session."""

import ctypes
from ctypes import wintypes
import hashlib
import os
import threading

_ALREADY_EXISTS = 183
_WAIT_TIMEOUT = 258


def activation_name(data_dir, port):
    profile = os.path.normcase(os.path.realpath(data_dir))
    digest = hashlib.sha256(os.fsencode(f"{profile}|{port}")).hexdigest()
    return f"Local\\Pulse.Desktop.Activation.{digest}"


class ActivationEvent:
    def __init__(self, data_dir, port):
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        create = self.kernel.CreateEventW
        create.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
        create.restype = wintypes.HANDLE
        for function in (self.kernel.SetEvent, self.kernel.CloseHandle):
            function.argtypes = (wintypes.HANDLE,)
            function.restype = wintypes.BOOL
        self.kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        self.kernel.WaitForSingleObject.restype = wintypes.DWORD

        self.handle = create(None, False, False, activation_name(data_dir, port))
        error = ctypes.get_last_error()
        if not self.handle:
            raise ctypes.WinError(error)
        self.already_running = error == _ALREADY_EXISTS

    def request(self):
        if not self.kernel.SetEvent(self.handle):
            raise ctypes.WinError(ctypes.get_last_error())

    def watch(self, stopping, ready, callback):
        def wait():
            while not stopping.is_set():
                if not ready.wait(0.2) or stopping.is_set():
                    continue
                result = self.kernel.WaitForSingleObject(self.handle, 200)
                if result == 0:
                    if not stopping.is_set():
                        callback()
                elif result != _WAIT_TIMEOUT:
                    return

        thread = threading.Thread(target=wait, name="PulseActivation", daemon=True)
        thread.start()
        return thread

    def close(self):
        self.kernel.CloseHandle(self.handle)
