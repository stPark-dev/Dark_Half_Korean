#!/usr/bin/env python3
"""이름표 한글화 — 원본 자리에 그대로 덮어쓴다.

제자리여야 하는 이유는 nametbl.py 주석을 볼 것. 요약하면 마법 문자열을
가리키는 표가 셋이고(0x040300, 0x04f139, 0x05b517) 그중 하나는 설명문
본문에 박힌 「F0 C4 <포인터>」 다. 옮기면 메뉴에서 게임이 멈춘다.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nametbl, krcodec


def _body(b, cap):
    """이름 + 종료자 + 채움. 0xFF 는 엔트리마다 정확히 하나다.

    한때 남는 칸을 전부 0xFF 로 채웠다가 화면 전체가 붕괴했고(image/깨짐2.png),
    그 뒤로는 종료자 앞에 공백을 채워 이름 뒤 공백이 그려졌다. 채움을 종료자
    **뒤에** 두면 0xFF 는 여전히 하나고 공백도 안 보인다.
    """
    return b + b"\xff" + b"\x20" * (cap - len(b))


def apply(rom, codes, tbl, verbose=False):
    over = []
    for spec, wl in nametbl.TABLES:
        for k, ((addr, cap), (ja, kr)) in enumerate(zip(nametbl.slots(rom, spec), wl)):
            if kr is None: continue
            try:
                b = krcodec.encode(kr, codes, tbl)
            except KeyError as e:
                raise SystemExit(f"{spec['name']} [{k:02X}] {kr!r} 인코딩 불가: {e}")
            if len(b) > cap:
                over.append((spec["name"], k, kr, len(b), cap)); continue
            rom[addr:addr+cap+1] = _body(b, cap)
        if verbose and not over:
            print(f"{spec['name']}: {sum(1 for _, k2 in wl if k2)}엔트리 제자리 삽입 "
                  f"(포인터 표 {spec['ptr']:#08x} 무변경)")
    return over


def verify(rom, orig, codes, tbl):
    bad = []
    for spec, wl in nametbl.TABLES:
        for k, ((addr, cap), (ja, kr)) in enumerate(zip(nametbl.slots(orig, spec), wl)):
            if kr is None: continue
            # apply 가 쓰는 배치를 그대로 대조한다 (patch_words.verify 주석 참조).
            want = krcodec.encode(kr, codes, tbl)
            exp = _body(want, cap)
            got = bytes(rom[addr:addr+cap+1])
            if got != exp: bad.append((spec["name"], k, kr, got.hex(), exp.hex()))
        n = 2 * spec["count"]
        if bytes(rom[spec["ptr"]:spec["ptr"]+n]) != bytes(orig[spec["ptr"]:spec["ptr"]+n]):
            bad.append((spec["name"], -1, "포인터 표가 바뀌었다", "", ""))
    return bad
