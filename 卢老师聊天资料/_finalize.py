# -*- coding: utf-8 -*-
"""Finalize transcripts: glossary fix, merge fragment lines into paragraphs, full-width commas."""
import os, re

DIR = r"D:\pantongtong\Documents\01work\01Invest\卢老师聊天资料"

GLOSSARY = [
    ("明世纪时刻", "明斯基时刻"), ("明世纪", "明斯基"),
    ("民主级时刻", "明斯基时刻"), ("民主级", "明斯基"),
    ("。05年", "。丙午年"), ("，05年", "，丙午年"),
    ("明时及时刻", "明斯基时刻"), ("明四季时刻", "明斯基时刻"),
    ("明时及", "明斯基"), ("明四季", "明斯基"), ("明时机", "明斯基"),
    ("民宿机", "明斯基"), ("名词机", "明斯基"), ("冥时机", "明斯基"),
    ("明司机", "明斯基"), ("米斯基", "明斯基"),
    ("禀五年", "丙午年"), ("并5年", "丙午年"), ("丙五年", "丙午年"),
    ("猎国弗莱堡", "掠过弗莱堡"), ("列过弗莱堡", "掠过弗莱堡"),
    ("六国弗莱堡", "掠过弗莱堡"), ("猎过弗莱堡", "掠过弗莱堡"),
    ("福莱宝", "弗莱堡"), ("佛来堡", "弗莱堡"), ("福莱堡", "弗莱堡"),
    ("次激按揭", "次级按揭"), ("刺激按揭", "次级按揭"),
    ("布兰克", "伯南克"), ("伯兰克", "伯南克"),
    ("格林斯坦", "格林斯潘"), ("格林斯班", "格林斯潘"),
    ("卧实", "沃什"), ("我室", "沃什"), ("握实", "沃什"), ("过实", "沃什"),
    ("贝申特", "贝森特"), ("北申特", "贝森特"),
    ("哈门内一", "哈梅内伊"), ("哈梅内一", "哈梅内伊"),
    ("霍明你", "霍梅尼"),
    ("萨面阿明", "萨米尔·阿明"), ("三面阿明", "萨米尔·阿明"), ("大米尔阿明", "萨米尔·阿明"),
    ("弗利德曼", "弗里德曼"), ("股负利德曼", "弗里德曼"),
    ("保罗沃克", "保罗·沃尔克"), ("保罗尔克", "保罗·沃尔克"),
    ("列昂节夫", "列昂惕夫"), ("凯因斯", "凯恩斯"),
    ("向心瘫缩", "向心坍缩"), ("向心摊缩", "向心坍缩"),
    ("平城战败", "平成战败"), ("形成战败", "平成战败"), ("平困战败", "平成战败"),
    ("天将组", "天降组"),
    ("万张", "万章"), ("梦子", "孟子"),
    ("柳佳辉", "柳下惠"), ("柳家惠", "柳下惠"), ("柳夏辉", "柳下惠"),
    ("彭腾阔", "盆成括"), ("盆腾阔", "盆成括"),
    ("乐政子", "乐正子"), ("陈菜", "陈臻"), ("臣蔡", "陈臻"),
    ("舒淇", "叔齐"), ("博仪", "伯夷"), ("薄弈", "伯夷"), ("冯夫", "冯妇"),
    ("尧顺", "尧舜"), ("功耕权募", "躬耕垄亩"), ("功耕垄亩", "躬耕垄亩"),
    ("遇见到了", "预见到了"), ("金主立宪", "君主立宪"),
]
GLOSSARY.sort(key=lambda x: -len(x[0]))

END = ("。", "！", "？")
PARA_MIN, PARA_MAX = 150, 380


def fix_dict(t):
    for a, b in GLOSSARY:
        t = t.replace(a, b)
    return t


def fullwidth_comma(t):
    t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "\x00", t)
    t = t.replace(",", "，")
    return t.replace("\x00", ",")


def fullwidth_punct(t):
    for a, b in (("?", "？"), ("!", "！"), (":", "："), (";", "；")):
        t = re.sub(r"(?<=[\u4e00-\u9fff])" + re.escape(a), b, t)
    return t


def split_long(s, limit=PARA_MAX):
    out = []
    while len(s) > limit:
        idx = -1
        for ch in "。！？；，":
            j = s.rfind(ch, 0, limit)
            if j > idx:
                idx = j
        if idx < limit // 3:
            idx = limit - 1
        out.append(s[:idx + 1])
        s = s[idx + 1:]
    if s:
        out.append(s)
    return out


FILLER_CHARS = set("嗯啊呃哦额呀哎唉噢诶")


def is_filler(s):
    core = s.strip("。，、！？；：,. !?…")
    return bool(core) and all(c in FILLER_CHARS for c in core)


def drop_repeats(lines):
    """去掉模型循环产生的相邻重复行/重复句子。"""
    out = []
    for ln in lines:
        s = ln.strip()
        if not s or is_filler(s):
            continue
        if out:
            prev = out[-1]
            if s == prev:
                continue
            if len(s) >= 8 and s in prev:
                continue
            # 相邻两句完全相同（中间可能有标点差异）
            if len(s) >= 15 and prev[-len(s):] == s:
                continue
        out.append(s)
    return out


def merge(lines):
    """把碎片行合并成自然段：句末标点+长度够则断段，超长强断。"""
    lines = drop_repeats(lines)
    paras, buf = [], ""
    for ln in lines:
        if len(ln) > PARA_MAX:
            if buf:
                paras.append(buf); buf = ""
            paras.extend(split_long(ln.strip()))
            continue
        buf += ln.strip()
        if buf.endswith(END) and len(buf) >= PARA_MIN:
            paras.append(buf); buf = ""
        elif len(buf) >= PARA_MAX:
            paras.append(buf); buf = ""
    if buf:
        if paras and len(buf) < 60:
            paras[-1] += buf
        else:
            paras.append(buf)
    return paras


def main():
    for f in sorted(x for x in os.listdir(DIR) if x.endswith("转写稿.txt")):
        p = os.path.join(DIR, f)
        raw = open(p, encoding="utf-8").read()
        t = fix_dict(raw)
        t = fullwidth_comma(t)
        t = fullwidth_punct(t)
        paras = merge(t.splitlines())
        out = fix_dict(fullwidth_punct("\n\n".join(paras))) + "\n"
        open(p, "w", encoding="utf-8").write(out)
        print(f"{f}: {len(t)} chars -> {len(paras)} paras")


if __name__ == "__main__":
    main()
