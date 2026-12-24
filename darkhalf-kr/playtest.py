#!/usr/bin/env python3
"""자동 실기 — 대사를 실제 렌더러로 전수 표시하고 화면 글자를 되읽는다.

usage:
  playtest.py force  <원본.sfc> <한글.sfc> <codes.json> <출력폴더> [작업수]
  playtest.py report <원본.sfc> <한글.sfc> <codes.json> <출력폴더>
  playtest.py explore <롬.sfc> <출력폴더> [화면수]

## 어떻게 띄우나 (강제 표시)

대사를 여는 루틴 `$C0:7C4C` 은 번호 `$7E:7F56` 으로 포인터 표 `$C4:0000` 을
읽는다. 도입부 첫 대사(번호 0x0455)가 열리기 직전의 상태를 저장해 두고,
**메모리 위의 롬 사본**에서 그 번호의 포인터만 원하는 대사로 바꿔 끼운다.
창 · 글꼴 · 줄바꿈 · 쪽 넘김은 전부 게임 코드가 한다.

「강제 표시」는 그 대사가 게임에서 그 창으로 뜬다는 증거가 아니다. 렌더러가
그 바이트를 어떻게 그리는지에 대한 증거다. 메뉴·전투용 문자열은 실제 창이
달라 넘침 판정에서 뺀다.

## 실제 도달 (explore)

롬을 고치지 않고 전원부터 버튼만 눌러 도입부를 지나 조작 가능한 필드까지 간
뒤, 버튼을 하나씩 눌러 새 화면을 너비 우선으로 모은다. 한글판과 원본에 같은
순서로 돌려 견준다. 파일 이름이 누른 버튼 순서다.

## 어떻게 되읽나

글리프 인덱스가 확정되는 `$C0:9546`(16x16) 과 `$C0:9502`(8x8) 에 기록 훅을
넣는다. 글자마다 (인덱스, 칸, 줄, 텍스트 주소, 모드) 8바이트를 `$7F:F000` 에
적고 매 프레임 비운다. 훅은 사본에만 들어가며 배포 롬과 무관하다.
"""
import json
import os
import sys
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from emu import Emu

PROBE = 0x0455                  # 도입부 첫 대사의 번호
HOOK16, HOOK8 = 0xF380, 0xF3D0  # 뱅크 $C0 빈 공간
LOGN, LOG = 0x1EFFE, 0x1F000    # WRAM 오프셋 ($7F:EFFE, $7F:F000)
WRAM_SRC = 0x3E0000             # 기록된 주소가 이 위면 롬이 아니다
MAX_FRAMES = 6000
DP = 0x200                      # 직접 페이지 (WRAM 오프셋)


def _logger():
    """글자 하나를 기록한다. A/X/P 를 보존한다."""
    return bytes.fromhex(
        "08c23048da" "affeef7faa"            # PHP REP#30 PHA PHX / LDA $7FEFFE TAX
        "a5699f00f07f" "a5669f02f07f"        # 인덱스 / 칸·줄
        "a5729f04f07f" "e220"                # 텍스트 주소
        "a5749f06f07f" "a56c9f07f07f"        # 뱅크 / 모드
        "c2208a186908008ffeef7f" "fa6828")   # X+8 -> $7FEFFE / PLX PLA PLP


def instrument(rom):
    """기록 훅을 넣은 롬 사본. 원본과 한글판 둘 다 받는다."""
    r = bytearray(rom)
    log = _logger()
    tail = bytes(r[0x9548:0x954B])
    if tail[0] == 0x4C:                       # 엔진 패치판: JMP $F300
        back = tail
    else:
        if bytes(r[0x9546:0x954C]) != bytes.fromhex("856ac220a569"):
            raise ValueError("0x9546 이 예상과 다릅니다")
        back = bytes.fromhex("c220a5694c4c95")
    h16 = b"\x85\x6a" + log + back
    if bytes(r[0x9502:0x9507]) != bytes.fromhex("a5699dea7f"):
        raise ValueError("0x9502 이 예상과 다릅니다")
    h8 = log + bytes.fromhex("a5699dea7f4c0795")
    for at, code in ((HOOK16, h16), (HOOK8, h8)):
        if any(b != 0xFF for b in r[at:at + len(code)]):
            raise ValueError(f"훅 자리 {at:#x} 가 비어 있지 않습니다")
        r[at:at + len(code)] = code
    r[0x9546:0x9549] = b"\x4c" + HOOK16.to_bytes(2, "little")
    r[0x9502:0x9505] = b"\x4c" + HOOK8.to_bytes(2, "little")
    return r


def drain(emu):
    """이번 프레임까지 쌓인 글자 기록을 꺼내고 비운다."""
    n = int.from_bytes(emu.mem(off=LOGN, n=2), "little")
    out = []
    if 0 < n <= 0x0F00:
        b = emu.mem(off=LOG, n=n)
        out = [(b[i] | b[i + 1] << 8, b[i + 2], b[i + 3],
                b[i + 4] | b[i + 5] << 8 | (b[i + 6] & 0x3F) << 16, b[i + 7])
               for i in range(0, n, 8)]
    if n:
        emu.poke(LOGN, b"\0\0")
    return out


def boot_state(emu, rom):
    """도입부 첫 대사가 열리기 직전 상태."""
    emu.load(rom)
    emu.poke(LOGN, b"\0\0")
    last = None
    for f in range(4000):
        k = f % 60
        emu.step(1, *(("start",) if f > 300 and k < 3 else ("a",) if 30 <= k < 33 else ()))
        if emu.mem(off=0x7F56, n=2) == PROBE.to_bytes(2, "little"):
            return last
        if f > 600 and f % 4 == 0:
            emu.step(0)
            last = emu.save()
    raise RuntimeError("도입부 대사에 도달하지 못했습니다")


def show(emu, rom, state, addr, shots=True):
    """addr 의 대사를 강제로 띄운다 -> {pages, end, frames}."""
    r = bytearray(rom)
    r[0x40000 + 2 * PROBE:0x40002 + 2 * PROBE] = (addr & 0xFFFF).to_bytes(2, "little")
    emu.load(r)
    emu.restore(state)
    emu.poke(LOGN, b"\0\0")
    pages, cells, started, idle, f, win = [], [], False, 0, 0, None
    end = "hang"

    def flush(tag):
        nonlocal cells
        if cells:
            pages.append({"cells": cells, "win": win, "wait": tag,
                          "img": emu.image() if shots else None})
        cells = []

    while f < MAX_FRAMES:
        emu.step(1)
        f += 1
        m = emu.mem(off=DP + 0x60, n=8)
        flags, wait = m[2], m[3]
        new = drain(emu)
        if not started:
            started = bool(flags & 0x40)
            if f > 200:
                end = "nostart"
                break
        if started:
            w = emu.mem(off=0x7F4C, n=4)
            win = tuple(w)
            cells += new
            idle = 0 if new else idle + 1
            if not flags & 0x40:
                end = "closed"
                emu.step(4)                   # 마지막 글자의 DMA 를 기다린다
                cells += drain(emu)
                break
            if idle >= 20 and (wait & 0x81 or idle % 90 == 0):
                flush("button" if wait & 0x80 else "choice" if wait & 1 else "idle")
                emu.step(3, "a")
                emu.step(3)
                f += 6
                idle = 0
            if idle == 0 and len(pages) > 60:
                end = "loop"
                break
    flush(end)
    return {"pages": pages, "end": end, "frames": f}


def targets(orig):
    """포인터 표의 고유 목적지 -> 첫 번호."""
    n = (orig[0x40000] | orig[0x40001] << 8) // 2
    out = {}
    for i in range(n):
        out.setdefault(0x40000 | orig[0x40000 + 2 * i] | orig[0x40001 + 2 * i] << 8, i)
    return out


def _work(a):
    path, chunk, outdir = a
    rom = instrument(open(path, "rb").read())
    emu = Emu()
    st = boot_state(emu, rom)
    res = {}
    for addr in chunk:
        r = show(emu, rom, st, addr)
        for i, p in enumerate(r["pages"]):
            name = f"{addr:06x}_{i:02d}.png"
            p.pop("img").save(os.path.join(outdir, name))
            p["shot"] = name
        res[addr] = r
    return res


def sweep(path, addrs, outdir, jobs):
    os.makedirs(outdir, exist_ok=True)
    chunks = [(path, addrs[i::jobs], outdir) for i in range(jobs)]
    out = {}
    with Pool(jobs) as p:
        for r in p.map(_work, chunks):
            out.update(r)
    json.dump({f"{k:#x}": v for k, v in sorted(out.items())},
              open(os.path.join(outdir, "log.json"), "w"))
    return out


def glyph_map(codes):
    """codes.json -> {글리프 인덱스: 음절}. 대사 폰트의 16x16 만."""
    hi = {0xF4: 0, 0xF5: 1, 0xF6: 2, 0xF7: 3, 0x5D: 4, 0xD5: 5}
    out = {}
    for ch, h in codes.items():
        b = bytes.fromhex(h)
        out[b[0] if len(b) == 1 else hi[b[0]] << 8 | b[1]] = ch
    return out


def text_of(page, gm, tbl):
    """쪽의 글자를 줄 단위 문자열로. 모르는 글리프는 [xxx]."""
    lines, last = [], None
    for g, x, y, _, mode in page["cells"]:
        if last is None or y != last[1] or x <= last[0]:
            lines.append(" " * (x // 2))
        lines[-1] += gm.get(g) or tbl.get(g) or f"[{g:03x}]"
        last = (x, y)
    return lines


def wraps(page, rom, gm):
    """엔진이 자동으로 줄을 바꾼 자리 [(앞 글자, 뒷 글자)] — 원문에 개행이 없는데
    줄이 바뀐 곳. 16x16 글자만 본다."""
    out, prev = [], None
    for c in page["cells"]:
        g, x, y, src, mode = c
        if prev and mode & 0x80 and prev[4] & 0x80 and x == 0 and prev[1] + 2 >= page["win"][2]:
            start = src - (2 if g > 0xFF else 1)
            # 숫자는 WRAM 에서 읽는다 — 롬 바이트로 판정할 수 없다
            at = [i for i in (prev[3], start - 1) if i < WRAM_SRC]
            if not any(rom[i] in (0xE3, 0xF1) for i in at):
                out.append((gm.get(prev[0], " "), gm.get(g, " ")))
        prev = c
    return out


def report(orig, kr, codes, out):
    from dump import load_tbl
    here = os.path.dirname(os.path.abspath(__file__))
    tbl = {i: " " if i == 0x20 else c for i, c in load_tbl(os.path.join(here, "darkhalf.tbl")).items()
           if isinstance(i, int)}
    gm = glyph_map(json.load(open(codes, encoding="utf-8")))
    rom = open(kr, "rb").read()
    K = json.load(open(os.path.join(out, "kr", "log.json")))
    J = json.load(open(os.path.join(out, "jp", "log.json")))
    segs = {}
    for l in open(os.path.join(here, "script_main.tsv"), encoding="utf-8"):
        if l[0] != "#":
            c = l.split("\t")
            segs[int(c[2], 16)] = c[0]
    ends = [k for k in K if K[k]["end"] != J[k]["end"]]
    print(f"종료 상태가 원본과 다른 대사 {len(ends)}개 {ends}")
    with open(os.path.join(out, "transcript.txt"), "w", encoding="utf-8") as f:
        n = 0
        for k, r in K.items():
            f.write(f"== #{segs.get(int(k, 16), '?')} {k} {r['end']}\n")
            for i, p in enumerate(r["pages"]):
                w = wraps(p, rom, gm)
                broken = [a + "/" + b for a, b in w if a != " " and b != " "]
                n += bool(broken)
                f.write(f"-- {i} {p['wait']}" + (f"  !단어끊김 {broken}" if broken else
                                                 "  !자동줄바꿈" if w else "") + "\n")
                f.write("\n".join(text_of(p, gm, tbl)) + "\n")
    print(f"단어 중간에서 끊긴 쪽 {n}개 -> {out}/transcript.txt")


BUTTONS = ("a", "b", "up", "down", "left", "right", "l", "r", "x", "y")


def explore(path, out, limit=70):
    """실제 입력만으로 메뉴 화면을 모은다. 본 화면은 다시 세지 않는다."""
    os.makedirs(out, exist_ok=True)
    e = Emu(); e.load(open(path, "rb").read())
    for f in range(12000):                      # 도입부: START 로 시작, A 로 넘김
        key = "start" if 300 < f < 1200 and f % 60 < 3 else "a" if 30 <= f % 60 < 33 else None
        e.step(1, *((key,) if key else ()))
    seen, queue, n = set(), [("field", e.save())], 0
    while queue and n < limit:
        name, st = queue.pop(0)
        for b in ("y",) if name == "field" else BUTTONS:
            e.restore(st); e.tap(b, 3, 70)
            im = e.image(); k = im.crop((0, 30, 256, 224)).tobytes()
            if k in seen or n >= limit: continue
            seen.add(k); n += 1
            im.save(os.path.join(out, f"{n:03d}_{name}-{b}.png"))
            queue.append((f"{name}-{b}", e.save()))
    print(f"실제 입력으로 도달한 화면 {n}개 -> {out}")


def main(argv):
    if len(argv) >= 3 and argv[0] == "explore":
        return explore(argv[1], argv[2], int(argv[3]) if len(argv) > 3 else 70)
    if len(argv) < 5 or argv[0] not in ("force", "report"):
        raise SystemExit(__doc__)
    orig, kr, codes, out = argv[1:5]
    if argv[0] == "report":
        return report(orig, kr, codes, out)
    jobs = int(argv[5]) if len(argv) > 5 else os.cpu_count() or 2
    addrs = sorted(targets(open(orig, "rb").read()))
    for tag, path in (("kr", kr), ("jp", orig)):
        res = sweep(path, addrs, os.path.join(out, tag), jobs)
        ends = {}
        for r in res.values():
            ends[r["end"]] = ends.get(r["end"], 0) + 1
        print(tag, len(res), "대사", sum(len(r["pages"]) for r in res.values()), "쪽", ends)
    report(orig, kr, codes, out)


if __name__ == "__main__":
    main(sys.argv[1:])
