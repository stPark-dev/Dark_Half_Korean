#!/usr/bin/env python3
"""뱅크 05 대사 (0x05bd3e ~ 0x05c083) — 습격 대사 24줄 + 용사 편 여는 독백.

대사 추출기는 0x040c00~0x050000 만 훑어서 이 블록이 통째로 빠져 있었다.

    0x05bd25  <F2>초상화 <E9>？ + 16비트 포인터 목록 (끝 0xFFFF)  — 무작위로 한 줄
    0x05bd3e  루큐가 사람을 덮칠 때 하는 말 8줄
    0x05bdde  남자 · 0x05be15 노인 · 0x05be54 아이
    0x05be8b  여자 · 0x05bec2 노파 · 0x05beff 숭배자   (각 3줄)
    0x05bf2c  독백. 대사 #227 의 본문이 <F0><C5> 0xbf2c 로 이것을 끼운다

렌더러는 대사 렌더러다 — 원문이 <F2>·「·F5 이스케이프를 쓰고, 독백은 실제로
띄워 확인했다.

참조가 전부 시작 주소라 **시작 주소만 지키면 된다.** 남는 칸은 0xFF 로 먼저
끝내고 그 뒤를 공백으로 채운다. 종료된 뒤라 아무것도 그려지지 않는다.

독백은 가운데맞춤을 공백으로 한다. 공백이 16px, <F9><士> 가 8px 이고 왼쪽
여백이 8px 이므로 n 글자 줄은 반 칸 (15-n)개를 앞에 둔다.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

_RUKYU = "<F2><士><15><1C><06>"
_END = "<E9>力<魔>"
_HALF = "<F9><士>"


def _center(text, n):
    """n 글자짜리 줄을 화면 가운데에 놓는 앞 공백 + text."""
    half = 15 - n
    return (_HALF if half % 2 else "") + " " * (half // 2) + text


_c = _center
MONOLOGUE = (
    "<E9>！者<F2><士><06><1C><06><E9><09>輪<ED> \\n"
    "   ‥‥<EB><04><E8>"
    + " <EB><04> 들리나요？<F1>\\n" + _c("이 소리가", 5) + "<E6>"
    + _c("심판의 날이", 6) + "<F1><F1>" + _c("다가오고 있습니다", 9) + "<E6>"
    + _c("<EB><魔>는 인간을", 7) + "<F1>\\n" + _c("멸하려 하고 있습니다", 11) + "<E6>"
    + _c("<EB>気 다시 한번", 9) + "<F1>\\n" + _c("살아서‥‥", 5) + "<E6>"
    + _c("앞에 기다리는", 7) + "<F1><F1>" + _c("미래를", 3) + "<E6><F1>"
    + _c("그 손으로 바꿔야 합니다", 13) + "<E6>"
    + _c("<EB>界에게", 4) + "<F1><F1>" + _c("남은 시간은 ７일‥‥", 11) + "<E8>"
    + _c("당신이 갈 길", 7) + "<F1><F1>" + _c("길고 험하겠지요", 8) + "<E8>"
    + _c("<EB><14>이 무엇을 바라고", 10) + "<F1>\\n" + _c("무엇을 이룰지‥‥", 9) + "<E8>"
    + _c("이제야말로", 5) + "<F1><F1>" + _c("그것을 보일 때입니다", 11) + "<E6>"
    + _c("자", 1) + "<F1>\\n" + _c("빛을 그 거울에‥", 9) + "<E8>"
    + _c("‥‥미래를", 5) + "<F1>\\n" + _c("‥‥그<EB><1E>손에", 9)
    + "<E9>！<1E>")

# (주소, 원문, 한국어)
LINES = [
    (0x05bd3e, "「闇に滅せよ‥‥", "「어둠에 멸하라" + _RUKYU),
    (0x05bd4e, "「われの元へかえるのだ", "「내게로 돌아오라" + _RUKYU),
    (0x05bd61, "「おまえにこの世でいちばん\\n確かなものをあたえん",
     "「네게 이 세상에서 가장\\n확실한 것을 주마" + _RUKYU),
    (0x05bd82, "「叫ぶがよい‥‥", "「비명을 질러라‥" + _RUKYU),
    (0x05bd93, "「死すがよい‥‥", "「죽어라‥‥" + _RUKYU),
    (0x05bda2, "「闇にとけるのだ", "「어둠에 녹아라" + _RUKYU),
    (0x05bdb2, "「わめくがよい‥‥", "「울부짖어라‥‥" + _RUKYU),
    (0x05bdc2, "「消えろ‥‥", "「사라져라‥" + _RUKYU),
    (0x05bdde, "「な なに‥‥？！", "「이 이게‥‥？！" + _END),
    (0x05bdeb, "「ま 魔王‥‥？！", "「마 <EB><15>‥‥？！" + _END),
    (0x05bdf8, "「うわぁあーーっ！！", "「으아아아아！！" + _END),
    (0x05be15, "「な なんじゃ‥‥？！", "「뭐 뭔가‥‥？！" + _END),
    (0x05be25, "「なんということじゃ‥‥！", "「이 무슨 일인가‥‥！" + _END),
    (0x05be37, "「ぎょえーーっ！！", "「끄아아아！！" + _END),
    (0x05be54, "「おじさん だあれ？", "「아저씨 누구야？" + _END),
    (0x05be64, "「こ こわいよぉ", "「무 무서워" + _END),
    (0x05be70, "「うぇえーーん！", "「으아아앙！" + _END),
    (0x05be8b, "「あ あなたは‥‥？！", "「다 <EB>気‥‥？！" + _END),
    (0x05be98, "「や やめて‥‥！", "「그 그만‥‥！" + _END),
    (0x05bea5, "「ひぃぃぃーーっ！！", "「아아아악！！" + _END),
    (0x05bec2, "「お おぬしは‥‥？！", "「그 그대는‥‥？！" + _END),
    (0x05bed1, "「お お願いです！", "「부 부탁이오！" + _END),
    (0x05bee0, "「ひょおえぇぃーーっ！！", "「히이이이익！！" + _END),
    (0x05beff, "「ああ やっとむくわれる‥‥", "「아아 이제야 보답을‥‥" + _END),
    (0x05bf11, "「おお 魔王さま！", "「오오 <EB><15>님！" + _END),
    (0x05bf1e, "「うるわしの闇よ！", "「고운 어둠이여" + _END),
    (0x05bf2c, "(독백)", MONOLOGUE),
]


def cap(rom, addr):
    """종료자를 뺀 원본 길이."""
    return rom.index(b"\xff", addr) - addr


def pairs(rom):
    return [(cap(rom, a), kr) for a, _, kr in LINES]


def texts():
    return [kr for _, _, kr in LINES]


def _fit(b, n):
    """n+1 바이트 칸(끝은 원래 종료자)에 맞춘다."""
    return b + b"\xff" if len(b) == n else b + b"\xff" + b"\x20" * (n - len(b) - 1) + b"\xff"


def apply(rom, codes, tbl):
    """(새 롬, 초과 목록). 칸은 삽입 전 롬에서 센다."""
    import krcodec
    out, over = bytearray(rom), []
    for a, _, kr in LINES:
        n, b = cap(rom, a), krcodec.encode(kr, codes, tbl)
        if len(b) > n: over.append((a, kr, len(b), n)); continue
        out[a:a+n+1] = _fit(b, n)
    return bytes(out), over


def verify(new, orig, codes, tbl):
    import krcodec
    bad = []
    for a, _, kr in LINES:
        n = cap(orig, a)
        if bytes(new[a:a+n+1]) != _fit(krcodec.encode(kr, codes, tbl), n):
            bad.append((hex(a), kr[:16]))
    return bad


def written_range(orig):
    return [(a, a + cap(orig, a) + 1) for a, _, _ in LINES]
