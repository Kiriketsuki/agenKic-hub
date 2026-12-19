"""Lock a dedicated lock file, including an empty one."""

import os

if os.name == "nt":
    import ctypes
    import msvcrt
    from ctypes import wintypes

    class _Overlapped(ctypes.Structure):
        _fields_ = [
            ("Internal", ctypes.c_size_t),
            ("InternalHigh", ctypes.c_size_t),
            ("Offset", wintypes.DWORD),
            ("OffsetHigh", wintypes.DWORD),
            ("hEvent", wintypes.HANDLE),
        ]

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _lock = _kernel.LockFileEx
    _unlock = _kernel.UnlockFileEx
    _tail = [wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(_Overlapped)]
    _lock.argtypes = [wintypes.HANDLE, wintypes.DWORD, *_tail]
    _unlock.argtypes = [wintypes.HANDLE, *_tail]
    _lock.restype = _unlock.restype = wintypes.BOOL
    LOCKFILE_FAIL_IMMEDIATELY = 1
    LOCKFILE_EXCLUSIVE_LOCK = 2
    ERROR_LOCK_VIOLATION = 33

    def lock_fd(fd: int, *, exclusive: bool, blocking: bool) -> None:
        flags = LOCKFILE_EXCLUSIVE_LOCK if exclusive else 0
        if not blocking:
            flags |= LOCKFILE_FAIL_IMMEDIATELY
        # Byte zero can lie beyond EOF. The file position never matters.
        if not _lock(msvcrt.get_osfhandle(fd), flags, 0, 1, 0, ctypes.byref(_Overlapped())):
            code = ctypes.get_last_error()
            if code == ERROR_LOCK_VIOLATION:
                raise BlockingIOError(code, ctypes.FormatError(code))
            raise ctypes.WinError(code)

    def unlock_fd(fd: int) -> None:
        if not _unlock(msvcrt.get_osfhandle(fd), 0, 1, 0, ctypes.byref(_Overlapped())):
            raise ctypes.WinError(ctypes.get_last_error())

else:
    import fcntl

    def lock_fd(fd: int, *, exclusive: bool, blocking: bool) -> None:
        mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
        fcntl.flock(fd, mode if blocking else mode | fcntl.LOCK_NB)

    def unlock_fd(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)
