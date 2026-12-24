#!/usr/bin/env python3
"""제어 명령의 **인자**가 원문과 같은가.

제어 코드 개수만 세면 못 잡는 사고가 있다. `<ED>` 는 뒤의 1바이트를 글자
속성으로 먹는데 원문 `<ED> に` 의 공백이 그 인자다. 번역이 `<ED>로` 로 붙여
쓰자 「로」가 속성이 되어 그 뒤 글자가 전부 깨졌다 (#26, playtest.py 로 확인).

인자 길이는 엔진 핸들러 표($C0:821A, $C0:8266)에서 읽었다.
"""
ARGS = {0xE0: 2, 0xE2: 4, 0xEB: 1, 0xED: 1, 0xEE: 2, 0xEF: 4, 0xF0: 3, 0xF2: 4,
        0xF3: 4, 0xF9: 1, 0xFA: 1, 0xFC: 2, 0xFD: 2, 0xFE: 1}
ARGS_E9 = {0x02: 6, 0x05: 3, 0x08: 1, 0x09: 1, 0x1F: 3, 0x21: 1, 0x28: 3, 0x2D: 3,
           0x34: 2, 0x40: 2, 0x44: 7, 0x45: 3, 0x50: 3, 0x12: 6, 0x0E: 4}
PREFIX = {0xF4, 0xF5, 0xF6, 0xF7}
FREE = {0xE3, 0xEB}          # 줄바꿈과 단어 삽입은 번역이 옮기거나 뺄 수 있다


def ops(raw, kr=False):
    """[(명령, 인자)] — 글자는 건너뛴다. kr 이면 새 프리픽스 5D/D5 도 안다."""
    pre = PREFIX | ({0x5D, 0xD5} if kr else set())
    out, i = [], 0
    while i < len(raw):
        b = raw[i]
        if b in pre: i += 2; continue
        if b < 0xE0: i += 1; continue
        n = 1 + ARGS_E9.get(raw[i+1] if i + 1 < len(raw) else -1, 0) if b == 0xE9 \
            else ARGS.get(b, 0)
        if b not in FREE: out.append((b, bytes(raw[i+1:i+1+n])))
        i += 1 + n
    return out


def check(rows, codes, tbl):
    """[(세그먼트 번호, 원문 명령, 번역 명령)] — 처음 어긋난 자리."""
    import krcodec
    bad = []
    for c in rows:
        if len(c) < 9 or not c[8].strip(): continue
        a = ops(bytes.fromhex(c[5]))
        b = ops(krcodec.encode(c[8], codes, tbl), kr=True)
        if a == b: continue
        i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        show = lambda s: " ".join(f"{o:02x}:{r.hex()}" for o, r in s[i:i+3])
        bad.append((c[0], show(a), show(b)))
    return bad
