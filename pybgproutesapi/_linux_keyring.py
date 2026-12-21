"""Use Linux's per-UID persistent kernel keyring without a desktop or a daemon."""

import ctypes
import errno
import os

from .utils.errors import OAuthError

# From <keyutils.h>. Attach to this process only, leaving the login session alone.
_PROCESS_KEYRING = -2
_OWNER_ONLY = 0x003F0000  # KEY_USR_ALL, no permissions for other possessors or groups
_MAX_PAYLOAD = 32767  # Linux "user" key payload limit


def _checked(result, _function, _args):
    if result == -1:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))
    return result


class LinuxKeyring:
    """The same service name is accessible across SSH sessions for one OS user."""

    def __init__(self):
        from ctypes import c_char_p, c_int32, c_long, c_size_t, c_uint, c_void_p

        lib = ctypes.CDLL("libkeyutils.so.1", use_errno=True)
        # Use the typed libkeyutils functions, not architecture-specific syscall numbers.
        signatures = {
            "keyctl_get_persistent": (c_long, c_uint, c_int32),
            "keyctl_search": (c_long, c_int32, c_char_p, c_char_p, c_int32),
            "keyctl_read": (c_long, c_int32, c_void_p, c_size_t),
            "keyctl_setperm": (c_long, c_int32, c_uint),
            "keyctl_unlink": (c_long, c_int32, c_int32),
            "add_key": (c_int32, c_char_p, c_char_p, c_char_p, c_size_t, c_int32),
        }
        for name, (result, *arguments) in signatures.items():
            function = getattr(lib, name)
            function.restype = result
            function.argtypes = arguments
            function.errcheck = _checked
        self._lib = lib
        self._ring = lib.keyctl_get_persistent(os.getuid(), _PROCESS_KEYRING)

    @staticmethod
    def _name(service, user):
        return f"{service}:{user}".encode("ascii")

    def _find(self, service, user):
        try:
            return self._lib.keyctl_search(self._ring, b"user", self._name(service, user), 0)
        except OSError as exc:
            if exc.errno not in (errno.ENOKEY, errno.EKEYEXPIRED, errno.EKEYREVOKED):
                raise
            return None

    def get_password(self, service, user):
        key = self._find(service, user)
        if key is None:
            return None
        buf = ctypes.create_string_buffer(_MAX_PAYLOAD)
        size = self._lib.keyctl_read(key, buf, len(buf))
        if size > len(buf):
            raise OAuthError("Invalid kernel keyring entry.")
        return buf.raw[:size].decode()

    def set_password(self, service, user, value):
        payload = value.encode()
        key = self._lib.add_key(
            b"user", self._name(service, user), payload, len(payload), self._ring
        )
        try:
            self._lib.keyctl_setperm(key, _OWNER_ONLY)
        except OSError:
            self._lib.keyctl_unlink(key, self._ring)
            raise

    def delete_password(self, service, user):
        key = self._find(service, user)
        if key is not None:
            self._lib.keyctl_unlink(key, self._ring)
