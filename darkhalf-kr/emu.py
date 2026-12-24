#!/usr/bin/env python3
"""무인 슈퍼패미컴 — libretro(Snes9x) 코어를 ctypes 로 돌린다.

코어는 저장소에 넣지 않는다. 경로를 환경변수로 받는다.

    export DH_SNES9X_CORE=/path/to/snes9x_libretro.so

libretro 코어는 전역 상태를 쓰므로 **프로세스 하나에 Emu 하나**만 만든다.
롬은 load() 로 바꿔 끼울 수 있다. 세이브스테이트에는 롬이 들어 있지 않아서
같은 상태를 두고 롬만 바꿔 끼우는 비교가 된다.
"""
import ctypes as C
import os
import tempfile

BUTTONS = {"b": 0, "y": 1, "select": 2, "start": 3, "up": 4, "down": 5,
           "left": 6, "right": 7, "a": 8, "x": 9, "l": 10, "r": 11}
SRAM, WRAM, VRAM = 0, 2, 3

_ENV = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
_VIDEO = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
_AUDIO = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
_BATCH = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
_POLL = C.CFUNCTYPE(None)
_STATE = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)


class _GameInfo(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p),
                ("size", C.c_size_t), ("meta", C.c_char_p)]


def core_path():
    p = os.environ.get("DH_SNES9X_CORE", "")
    return p if p and os.path.exists(p) else None


class Emu:
    def __init__(self, core=None):
        core = core or core_path()
        if not core:
            raise SystemExit("!! DH_SNES9X_CORE 에 snes9x_libretro.so 경로를 주십시오")
        self.c = C.CDLL(os.path.abspath(core))
        for name, res in (("retro_get_memory_data", C.c_void_p),
                          ("retro_get_memory_size", C.c_size_t),
                          ("retro_serialize_size", C.c_size_t),
                          ("retro_serialize", C.c_bool),
                          ("retro_unserialize", C.c_bool),
                          ("retro_load_game", C.c_bool)):
            getattr(self.c, name).restype = res
        self.pad, self.fmt, self.raw, self.loaded = 0, 0, None, False
        self._dir = C.c_char_p(tempfile.gettempdir().encode())
        self._cb = (_ENV(self._env), _VIDEO(self._video),
                    _AUDIO(lambda l, r: None), _BATCH(lambda d, n: n),
                    _POLL(lambda: None), _STATE(self._input))
        for name, cb in zip(("environment", "video_refresh", "audio_sample",
                             "audio_sample_batch", "input_poll", "input_state"), self._cb):
            getattr(self.c, "retro_set_" + name)(cb)
        self.c.retro_init()

    def _env(self, cmd, data):
        if cmd == 10:                                   # SET_PIXEL_FORMAT
            self.fmt = C.cast(data, C.POINTER(C.c_int))[0]
            return True
        if cmd in (9, 31):                              # SYSTEM / SAVE 디렉터리
            C.cast(data, C.POINTER(C.c_char_p))[0] = self._dir
            return True
        if cmd == 3:                                    # GET_CAN_DUPE
            C.cast(data, C.POINTER(C.c_bool))[0] = True
            return True
        return False

    def _video(self, data, w, h, pitch):
        if data:
            self.raw = (C.string_at(data, pitch * h), w, h, pitch)

    def _input(self, port, dev, index, i):
        return (self.pad >> i) & 1 if port == 0 else 0

    def load(self, rom):
        if self.loaded:
            self.c.retro_unload_game()
        self._buf = C.create_string_buffer(bytes(rom), len(rom))
        info = _GameInfo(b"dh.sfc", C.cast(self._buf, C.c_void_p), len(rom), None)
        if not self.c.retro_load_game(C.byref(info)):
            raise RuntimeError("retro_load_game 실패")
        self.loaded = True

    def step(self, n=1, *buttons):
        self.pad = sum(1 << BUTTONS[b] for b in buttons)
        for _ in range(n):
            self.c.retro_run()

    def tap(self, button, hold=3, after=8):
        self.step(hold, button)
        self.step(after)

    def mem(self, kind=WRAM, off=0, n=None):
        p = self.c.retro_get_memory_data(kind)
        n = self.c.retro_get_memory_size(kind) - off if n is None else n
        return C.string_at(p + off, n)

    def poke(self, off, data, kind=WRAM):
        C.memmove(self.c.retro_get_memory_data(kind) + off, bytes(data), len(data))

    def save(self):
        n = self.c.retro_serialize_size()
        buf = C.create_string_buffer(n)
        if not self.c.retro_serialize(buf, n):
            raise RuntimeError("retro_serialize 실패")
        return buf.raw

    def restore(self, blob):
        if not self.c.retro_unserialize(blob, len(blob)):
            raise RuntimeError("retro_unserialize 실패")

    def image(self):
        from PIL import Image
        buf, w, h, pitch = self.raw
        mode, raw = {1: ("RGBX", "BGRX"), 2: ("RGB", "BGR;16")}.get(self.fmt, ("RGB", "BGR;15"))
        return Image.frombuffer(mode, (w, h), buf, "raw", raw, pitch, 1).convert("RGB").copy()
