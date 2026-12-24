#!/usr/bin/env python3
"""<EE> 꼬리 점프 재지정 — 번역된 세그먼트의 **중간**으로 뛰는 점프.

## 무엇이 깨졌나

`<EE> lo hi` 는 같은 뱅크 안의 `hi lo` 로 뛰는 꼬리 점프다. 원본은 이것으로
꼬리를 나눠 쓴다.

    #60 루큐 전투 명령   소울 사용 … 상대 안해 <EE>→0x0411f9
    #59 용사 전투 명령   공격하기 … 모두 도망 [0x0411f9: <ED>界 … 中物]  ← 창 닫기

삽입은 세그먼트 **시작**만 지킨다. #59 가 2바이트 짧아지자 창 닫기 꼬리가
0x0411f7 로 당겨졌고, 점프는 그대로 0x0411f9 — `<ED>界` 를 건너뛴 자리 —
에 착지했다. 루큐 전투에서 명령 창이 왼쪽으로 밀리고 테두리가 사라진
원인이다 (실기 확인). 같은 부류가 예/아니오 프롬프트, 아이템 메뉴, 능력치
상승 문구 등 대사 뱅크 전체에 있었다.

## 고치는 법

포인터는 출처 쪽 2바이트다. 번역된 대상 세그먼트 안에서 **원래 착지점에
해당하는 자리**를 찾아 포인터만 고쳐 쓴다.

- 착지점이 제어 코드면 자동이다. 번역은 제어 골격을 그대로 옮기므로 끝에서
  몇 번째 제어 코드인지로 대응점을 찾는다.
- 착지점이 문장 한가운데면 사람이 정한다 (TEXT_SPLIT). 한국어에서 꼬리가
  시작할 글자를 적고, 출처 쪽 번역은 그 꼬리와 이어 읽히게 쓴다.

정하지 않은 점프가 하나라도 있으면 빌드가 멈춘다.
"""
import bisect, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import krcodec
from dump import DAKU, CTRL

# 이름표·목록 구간은 각자의 모듈(nametbl·montbl)이 <EE> 를 정본으로 다룬다.
ITEMS = (0x04f137, 0x04f3d3)       # 아이템·장비 이름 (TSV 가 정본)
OWNED = [(0x04f137, 0x04f470), (0x04f672, 0x04f8f9)]

# 앞 명령의 **인자**로 들어간 0xEE. 점프로 보면 착지점이 문맥에 안 맞는다.
NOT_JUMP = {
    0x04a830: "#732 <ED><EE> — <ED> 의 인자",
    0x04ed43: "#1166 <EF>Ｉ<00><1D><EE> — 착지점이 #364 문장 한가운데(무관한 대사)",
    0x04eda4: "#1166 <E9>輪<08><EE> — <E9> 의 인자",
}

# 원본 착지점 -> 한국어에서 꼬리가 시작하는 글자 (대상 세그먼트 번역에 한 번만
# 나와야 한다). 출처 번역은 이 꼬리와 이어 읽히게 쓴다.
TEXT_SPLIT = {
    0x040c90: "못 씁니다！",          # #7 여기서|못 씁니다      <- #101 몬스터에게는
    0x040cc5: "수 없습니다！",        # #9 가질 |수 없습니다      <- #73 개봉할
    0x040de7: "합니다<F1> 괜찮습니까？",  # #26 개봉|합니다     <- #28 봉석
    0x040eae: "가<F1> 되었습니다",    # #37 N |가 되었습니다      <- #38 N개
    0x041147: " 그만",                # #56 메뉴 끝 「그만」      <- #42
    0x041161: "절 <F3>",              # #57 강림|절 N일 (컷신과 같은 표기) <- #58 부활
    0x0413e7: "에서 해제할까요？",    # #71 종|에서 해제          <- #71 <동료>
    0x0418d0: " 의미가 없다",         # #140 써도| 의미가 없다    <- #141 외워도
    0x0418f8: "가 부족합니다！",      # #142 <소울파워>|가 부족   <- #62
    0x041918: "\\n골라 주세요",       # #143 만들지|\n골라 주세요 <- #70 #144 #146
    0x0419b0: "Ｐ）이<F1>",           # #149 （Ｈ|Ｐ）이          <- #150 #151 #153 （Ａ（Ｄ（Ｍ
    0x0419b1: "）이<F1>",             # #149 （ＨＰ|）이          <- #152 （ＤＸ
    0x041c95: "얻었다！",             # #170 …을\n|얻었다         <- #171
    0x0430a2: " 그 검을",             # #253 질문 반복 루프       <- #254
    0x04365e: "←石<03>",              # #273 승낙 뒤 경로         <- #273
    0x0444e6: " <EB><19> ５개",       # #337 …밑에서| <아이템> 5개 <- #998 침대 밑에서
    0x0474d6: " 여기서는 저를 믿고",  # #523 질문 반복 루프       <- #524
}

_TOK = re.compile(r'<[0-9A-Fa-f]{2}>|<[A-Za-z][0-9A-Fa-f]{2}>|<[^>]{1,3}>|\\n|.', re.S)
_HEX1 = re.compile(r'<([0-9A-Fa-f]{2})>')
_CK = {'魔': 0x00, '士': 0x01, '見': 0x02, '入': 0x1F}
# 제어 골격. 줄바꿈(E3)은 번역에서 다시 흘리고, ★(E2·E4·E5)은 원문 판독에서
# 글자로 보이므로 뺀다. 魔士見入(00·01·02·1F)는 제어 인자이기도 하고 본문
# 글리프이기도 해서(手に入れた 의 入) 번역에서 사라질 수 있으므로 뺀다.
SKEL = set(CTRL) - {0xE3, 0xE2, 0xE4, 0xE5, 0x00, 0x01, 0x02, 0x1F}


def _unskel_f4(toks, vi):
    """`<F4>xx` 는 2바이트 글리프(魔 등)다 — 둘 다 골격에서 뺀다.
    `<EB>xx` 의 xx 는 단어 번호다 — 판독문에 글자(入)로도 태그(<1F>)로도
    적히므로 골격에서 뺀다."""
    out = list(toks)
    def drop(i): out[i] = out[i][:vi] + (None,) + out[i][vi+1:]
    for i, x in enumerate(out):
        if x[vi] == 0xF4:
            drop(i)
            if i + 1 < len(out): drop(i + 1)
        elif x[vi] == 0xEB and i + 1 < len(out):
            drop(i + 1)
    return out


def orig_tokens(text):
    """원문 판독(orig_text) -> [(토큰, 바이트 수, 골격 값|None)]."""
    out = []
    for m in _TOK.finditer(text):
        s = m.group(); v = None
        h = _HEX1.fullmatch(s)
        if h: n = 1; v = int(h.group(1), 16)
        elif len(s) == 3 and s[0] == '<' and s[1] in _CK: n = 1; v = _CK[s[1]]
        elif s == '\\n': n = 1
        elif re.fullmatch(r'<[A-Za-z][0-9A-Fa-f]{2}>', s): n = 2
        elif s in DAKU.values(): n = 2
        else: n = 1
        out.append((s, n, v if v in SKEL else None))
    return _unskel_f4(out, 2)


def kr_tokens(text, codes, tbl):
    """번역문 -> [(바이트, 골격 값|None)] (encode 와 같은 순서·같은 바이트)."""
    out = []
    for kind, v in krcodec.parse(text):
        b = v if kind == "raw" else krcodec.encode(v, codes, tbl)
        out.append((b, b[0] if kind == "raw" and len(b) == 1 and b[0] in SKEL else None))
    return _unskel_f4(out, 1)


# 착지점을 품은 명령: 첫 바이트(<E9> 는 둘째까지) -> 포인터의 위치.
# <EE> 만 옮기던 동안 선택지의 「아니오」(<E9>@)와 조건 분기(<EF>·<E2>)가
# 문장 중간에 떨어졌다. 위치는 엔진 핸들러 표($C0:821A, $C0:8266)에서 읽었다.
BRANCH = {0xEE: 1, 0xEF: 3, 0xE2: 3, 0xFD: 1, 0xF0: 2}
BRANCH_E9 = {0x02: 5, 0x19: 3, 0x1B: 2, 0x1C: 2, 0x1F: 3, 0x28: 3, 0x2D: 3,
             0x34: 2, 0x40: 2, 0x44: 6, 0x45: 3, 0x50: 3}

# 인자로 0xED~0xEF 가 실제로 나오는 <E9> 명령의 전체 길이.
ARGS_E9 = {b"\x05": 5, b"\x08": 3}

# 텍스트가 아니라 엔진 코드가 들고 있는 착지점 (LDA #imm 의 피연산자 주소).
# $C0:85AF LDA #$1D17 — 시체에서 찾았지만 더 못 가질 때
CODE_TARGET = {0x85B0: 0x041D17}


def _ptr_offsets(raw, i, full):
    """raw[i] 명령이 가진 포인터들의 위치. full = 종료자 뒤까지 이어진 바이트."""
    if raw[i] == 0xE9 and i + 1 < len(raw):
        if raw[i+1] == 0x3F:                      # 무작위 분기 표, 0xFFFF 로 끝난다
            end = next((j for j in range(i + 2, len(full) - 1, 2)
                        if full[j:j+2] == b"\xff\xff"), i + 2)
            return list(range(i + 2, end, 2))
        p = BRANCH_E9.get(raw[i+1])
    else:
        p = BRANCH.get(raw[i])
        if raw[i] == 0xF0 and raw[i+1:i+2] != b"\xc4": p = None   # 다른 뱅크 호출
    return [i + p] if p is not None and i + p + 2 <= len(raw) else []


def _owned(a):
    return any(lo <= a < hi for lo, hi in OWNED)


def jumps(rows):
    """원본의 분기 [(포인터 주소 - 1, 원본 착지점, 출처 행|None, 명령 토큰 번호,
    대상 행, 대상 안 토큰 번호)] — 착지점이 번역된 세그먼트의 중간인 것만.
    출처 행이 None 이면 엔진 코드(CODE_TARGET)다."""
    segs = sorted(((int(c[2], 16), int(c[3]), c) for c in rows), key=lambda x: x[0])
    keys = [s for s, _, _ in segs]
    def seg_of(a):
        i = bisect.bisect_right(keys, a) - 1
        if i >= 0 and segs[i][0] <= a < segs[i][0] + segs[i][1]: return segs[i]
    def add(a, t, src, k):
        sg = seg_of(t)
        if (_owned(t) or not sg or sg[0] == t
                or not (len(sg[2]) > 8 and sg[2][8].strip())): return
        o2 = 0
        for j, (_, n2, _) in enumerate(orig_tokens(sg[2][6])):
            if o2 == t - sg[0]: break
            o2 += n2
        else:
            raise SystemExit(f"eejump: {t:#08x} 가 #{sg[2][0]} 토큰 경계가 아니다")
        out.append((a, t, src, k, sg[2], j))
    out = []
    for q, (s, l, c) in enumerate(segs):
        T = orig_tokens(c[6]); raw = bytes.fromhex(c[5])
        if sum(n for _, n, _ in T) != l:
            raise SystemExit(f"eejump: #{c[0]} 원문 토큰 길이 불일치")
        full = raw + b"\xff\xff"
        off = skip = 0
        for i, (x, n, v) in enumerate(T):
            if (v is not None or raw[off] == 0xE2 and n == 1) and off >= skip and s + off not in NOT_JUMP and not _owned(s + off):
                if raw[off] == 0xE9: skip = off + ARGS_E9.get(raw[off+1:off+2], 0)
                for p in _ptr_offsets(raw, off, full):
                    skip = p + 2                      # 인자 안의 0xEE·0xEF 는 명령이 아니다
                    add(s + p - 1, 0x040000 | raw[p] | raw[p+1] << 8, c, i)
            off += n
    for a, t in CODE_TARGET.items():
        add(a - 1, t, None, 0)
    return out


def _kr_offset_of_target(t, trow, j, codes, tbl):
    """대상 세그먼트 번역 안에서 원본 착지점(토큰 j)에 해당하는 바이트 오프셋."""
    tr = trow[8]
    if t in TEXT_SPLIT:
        key = TEXT_SPLIT[t]
        if tr.count(key) != 1:
            raise SystemExit(f"eejump: {t:#08x} 꼬리 「{key}」 가 #{trow[0]} 번역에 "
                             f"{tr.count(key)}번 나온다 (한 번이어야 한다)")
        p = tr.index(key)
        head = krcodec.encode(tr[:p], codes, tbl)
        if head + krcodec.encode(tr[p:], codes, tbl) != krcodec.encode(tr, codes, tbl):
            raise SystemExit(f"eejump: {t:#08x} 꼬리 「{key}」 가 토큰 경계가 아니다")
        return len(head)
    ot = orig_tokens(trow[6]); kt = kr_tokens(tr, codes, tbl)
    os_ = [v for _, _, v in ot if v is not None]
    ks = [v for _, v in kt if v is not None]
    if os_ != ks:
        raise SystemExit(f"eejump: #{trow[0]} 제어 골격이 원문과 다르다")
    if ot[j][2] is not None:
        c = sum(1 for _, _, v in ot[j:] if v is not None)       # 끝에서 c 번째
        idx = [i for i, (_, v) in enumerate(kt) if v is not None][len(ks) - c]
        return sum(len(b) for b, _ in kt[:idx])
    p = _after_mark(bytes.fromhex(trow[5]), ot, j, kt)
    if p is None:
        raise SystemExit(f"eejump: {t:#08x} (#{trow[0]}) 착지점이 문장 가운데다 — "
                         f"TEXT_SPLIT 에 한국어 꼬리를 정해야 한다: {''.join(x for x, _, _ in ot[j:])[:40]!r}")
    return p


_MARK = {0xE2, 0xE4, 0xE5}      # ★ — 판독문에서는 글자로 보이지만 명령이다


def _after_mark(raw, ot, j, kt):
    """착지점이 글자라도 명령(과 그 인자) 바로 뒤면 문구와 무관하게 정해진다.

    착지점 앞의 가장 가까운 명령을 찾고, 그 명령부터 착지점까지의 바이트가
    번역에서도 같으면 그 끝이 착지점이다. 아니면 None."""
    off, pos = 0, []
    for _, n, v in ot:
        pos.append((off, v if v is not None else raw[off] if n == 1 and raw[off] in _MARK else None))
        off += n
    km, off = [], 0
    for b, v in kt:
        km.append((off, v if v is not None else b[0] if len(b) == 1 and b[0] in _MARK else None))
        off += len(b)
    kraw = b"".join(b for b, _ in kt)
    om = [(o, v) for o, v in pos if v is not None]
    km = [(o, v) for o, v in km if v is not None]
    if [v for _, v in om] != [v for _, v in km]: return None
    i = max((i for i, (o, _) in enumerate(om) if o < pos[j][0]), default=None)
    if i is None: return None
    lead = raw[om[i][0]:pos[j][0]]
    at = km[i][0]
    return at + len(lead) if kraw[at:at+len(lead)] == lead else None


def _kr_offset_of_source(a, srow, k, codes, tbl):
    """출처 세그먼트 안에서 포인터 바로 앞 바이트의 오프셋."""
    s = int(srow[2], 16)
    if not (len(srow) > 8 and srow[8].strip()): return a - s
    raw = bytes.fromhex(srow[5]); ot = orig_tokens(srow[6])
    pos = [sum(n for _, n, _ in ot[:i]) for i in range(len(ot))]
    op = raw[pos[k]]                              # 0xE2 는 판독문에 ★ 로 적힌다
    src = [i for i, (_, n, v) in enumerate(ot)
           if v == op or op == 0xE2 and n == 1 and raw[pos[i]] == op]
    nth = src.index(k)
    kt = kr_tokens(srow[8], codes, tbl)
    at = [i for i, (b, v) in enumerate(kt) if v == op or op == 0xE2 and b == b"\xe2"]
    if len(at) != len(src):
        raise SystemExit(f"eejump: #{srow[0]} 번역의 <{op:02X}> 개수가 원문과 다르다")
    return sum(len(b) for b, _ in kt[:at[nth]]) + a - s - pos[k]


class MenuGap(ValueError):
    pass


# 남는 칸에서 문장을 끝낼 글자 — 공백은 이 뒤에 둔다.
_TEXT_END = set("！？‥。」』…）")


def pad(addr, cap, text, codes, tbl):
    """번역 세그먼트를 칸에 맞춘 바이트와 (끼운 위치, 끼운 길이).

    남는 칸을 **끝에 공백으로 채우면 그 공백이 그려진다.** 용사·루큐 전투
    명령 창(#59)은 끝이 창 닫기(`FC 05 07` + 장식 글자 `de df`)인데, 그 뒤의
    공백 두 칸이 테두리 위에 찍혀 창 위·왼쪽 테두리가 사라졌다 (실기 확인).

      끝이 <EE> 점프      남는 칸에 도달하지 않는다 — 끝에 공백
      3바이트 이상 남음   <EE>→세그먼트 끝(종료자 또는 다음 세그먼트)으로 건너뛴다
      1~2바이트 남음      마지막 한글·문장부호 바로 뒤에 공백 (같은 줄의 빈칸)

    전투 개시(<E9><12>·<E9><0E>)나 무작위 분기(<E9>？)로 끝나면 그 명령을 원래 자리에 둔다. 엔진
    ($C0:8DFF)이 종료자 0xFF 와 그 뒤의 적 편성까지 이어서 인자로 읽으므로,
    뒤에 <EE> 를 두면 적 수·적 번호가 쓰레기가 되어 멈춘다.
    """
    toks = krcodec.parse(text)
    b = krcodec.encode(text, codes, tbl)
    gap = cap - len(b)
    if gap <= 0: return b, len(b), 0
    if len(toks) >= 3 and toks[-3] == ("raw", b"\xee"):
        return b + b"\x20" * gap, len(b), 0
    tail = _open_tail(toks, codes, tbl)
    at = len(b) - tail
    end = addr + cap - tail
    if gap >= 3 and 0xFF not in (end & 0xFF, (end >> 8) & 0xFF):
        jump = bytes([0xEE, end & 0xFF, (end >> 8) & 0xFF]) + b"\x20" * (gap - 3)
        return b[:at] + jump + b[at:], at, gap if tail else 0
    if gap == 2 and ITEMS[0] <= addr < ITEMS[1]:
        # 아이템 이름은 포인터 표($04:0260)로 읽는다 — 이름 바로 뒤에서 끝낸다
        return b + b"\xff\x20", len(b), 0
    if "<ED>界" in text or "<E9>Ａ<03>" in text:
        # 메뉴 창(<ED>界 항목·<E9>Ａ 선택지)은 1~2칸을 공백으로 두면 어디든 창이
        # 깨진다. 창 닫기 뒤에 두면 테두리 위에 그려지고(루큐 전투), 항목 안에
        # 두면 항목이 넘친다(용사 전투). 항목을 줄여도 그 줄에 구멍이 난다.
        #
        # 원본 항목은 탁점(げ = け+01) 때문에 칸보다 바이트가 많다. 한글은 칸 =
        # 바이트라 2바이트가 모자라는 것이 보통이다. 마지막 <ED>出(글자 속성
        # 지정, 엔진 $911F) 을 한 번 더 넣어 메운다. 같은 값을 두 번 지정하는
        # 것이라 그려지는 것이 없다.
        if gap == 2:
            enc = _encoded(toks, codes, tbl)
            i = max((j for j in range(len(toks) - 1)
                     if toks[j] == ("raw", b"\xed") and toks[j+1] == ("ch", "出")),
                    default=None)
            if i is not None:
                at = sum(len(x) for x in enc[:i])
                return b[:at] + b"\xed\x24" + b[at:], at, 2
        if gap == 1 and "<ED>界" not in text:
            # 선택지 프롬프트(<E9>Ａ, #139 「돌리기/그만」)는 선택 필드의 칸 수가
            # 고정이고(trcheck [10]) 칸 없는 1바이트 채움이 없다. 이전 빌드와
            # 같이 선택 명령 뒤 맨 끝에 둔다.
            return b + b"\x20", len(b), 0
        raise MenuGap(f"{addr:#08x} 메뉴 창 번역이 {gap}바이트 남는다 "
                      f"(0 이거나 3 이상이어야 한다): {text[-40:]!r}")
    # 마지막 한글, 그리고 그 바로 뒤에 붙은 문장부호까지. 제어 코드 뒤의 ！
    # 같은 글자는 명령 인자다(<E9>！者) — 그 사이에 끼우면 명령이 깨진다.
    last = max((i for i, (k, v) in enumerate(toks)
                if k == "ch" and krcodec.is_hangul(v)), default=None)
    while last is not None and last + 1 < len(toks) \
            and toks[last+1][0] == "ch" and toks[last+1][1] in _TEXT_END:
        last += 1
    if last is None:
        return b + b"\x20" * gap, len(b), 0
    head = sum(len(x) for x in _encoded(toks[:last + 1], codes, tbl))
    return b[:head] + b"\x20" * gap + b[head:], head, gap


def _open_tail(toks, codes, tbl):
    """끝을 넘어 인자를 읽는 명령의 바이트 수 (없으면 0). 전투 개시 둘과,
    0xFFFF 까지 읽는 무작위 분기 표 <E9>？."""
    def arg(k, v): return v if k == "raw" else krcodec.encode(v, codes, tbl)
    i = max((j for j in range(len(toks) - 1) if toks[j] == ("raw", b"\xe9")
             and arg(*toks[j+1]) in (b"\x12", b"\x0e", b"\x3f")), default=None)
    return 0 if i is None else sum(len(x) for x in _encoded(toks[i:], codes, tbl))


def _encoded(toks, codes, tbl):
    return [v if k == "raw" else krcodec.encode(v, codes, tbl) for k, v in toks]


def _shift(row, off, codes, tbl):
    """encode 기준 오프셋을 pad() 배치 기준으로."""
    if not (len(row) > 8 and row[8].strip()): return off
    _, at, n = pad(int(row[2], 16), int(row[3]), row[8], codes, tbl)
    return off + n if off >= at and n else off


def plan(rows, codes, tbl):
    """[(포인터 주소 - 1, 새 착지점, 원본 착지점)]"""
    out = []
    for a, t, srow, k, trow, j in jumps(rows):
        ts = int(trow[2], 16)
        nt = ts + _shift(trow, _kr_offset_of_target(t, trow, j, codes, tbl), codes, tbl)
        ns = a if srow is None else \
            int(srow[2], 16) + _shift(srow, _kr_offset_of_source(a, srow, k, codes, tbl), codes, tbl)
        if 0xFF in (nt & 0xFF, (nt >> 8) & 0xFF):
            raise SystemExit(f"eejump: {t:#08x} 새 착지점 {nt:#08x} 에 0xFF 가 섞인다")
        out.append((ns, nt, t))
    return out


def apply(rom, rows, codes, tbl, verbose=False):
    """대사를 넣은 뒤에 부른다. 포인터 2바이트만 고친다."""
    p = plan(rows, codes, tbl)
    for ns, nt, t in p:
        if rom[ns+1] | rom[ns+2] << 8 != t & 0xFFFF:
            raise SystemExit(f"eejump: {ns:#08x} 뒤가 {t:#08x} 가 아니다 "
                             f"({rom[ns:ns+3].hex()})")
        rom[ns+1] = nt & 0xFF; rom[ns+2] = (nt >> 8) & 0xFF
    if verbose:
        moved = sum(1 for _, nt, t in p if nt != t)
        print(f"분기 착지점: {len(p)}개 확인, {moved}개 재지정 "
              f"(문장 꼬리 {len(TEXT_SPLIT)}곳은 TEXT_SPLIT)")
    return p
