# -*- coding: utf-8 -*-
"""Retranscribe all 16 lectures with faster-whisper large-v3 (GPU), then stage output in _new/."""
import os, re, sys, time, subprocess
import numpy as np

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

LIBS = r"D:\pantongtong\Documents\01work\01Invest\_asr_libs"
for sub in (r"nvidia\cublas\bin", r"nvidia\cudnn\bin", r"nvidia\cuda_nvrtc\bin"):
    p = os.path.join(LIBS, sub)
    if os.path.isdir(p):
        os.add_dll_directory(p)
        os.environ["PATH"] = p + os.pathsep + os.environ.get("PATH", "")

from faster_whisper import WhisperModel

DIR = r"D:\pantongtong\Documents\01work\01Invest\卢老师聊天资料"
OUT = os.path.join(DIR, "_new")
MODEL_NAME = "large-v3"
CHUNK_S = 300  # 5 分钟一块，块内启用上下文以保留标点，块间重置避免长音频退化

P_MENCIUS = (
    "以上是卢麒元老师《孟子》课程的课堂录音。孟子、万章、告子、公孙丑、伯夷、柳下惠、伊尹、"
    "子思、盆成括、乐正子、陈臻、冯妇、高子、尧、舜、禹、周公、孔子。"
    "人性本善。仁义礼智。天命民本。民贵君轻。尽心知性。存心养性。浩然之气。"
)
P_INVEST = (
    "以上是卢麒元老师的投资课录音。短股长金。金转油。黄金。石油。紫金矿业。中海油。"
    "MACD指标。金叉。死叉。喇叭口。建仓。持仓成本。复利。保本。中庸之道。执两用中。"
    "向心坍缩。人民币。通胀。房地产。"
)
P_TALK = (
    "以上是卢麒元老师的投资与时政讲座录音。明斯基时刻。金融不稳定假说。卡莱斯基利润方程。"
    "庞氏融资。投机性融资。对冲性融资。伯南克。格林斯潘。保罗·沃尔克。弗里德曼。"
    "沃什。贝森特。凯恩斯。熊彼特。列昂惕夫。弗莱堡学派。芝加哥学派。淡水学派。咸水学派。"
    "后凯恩斯主义。MMT。债务通缩。向心坍缩。弱汇强币。广场协议。平成战败。天降组。"
    "新殖民主义。资本殖民。直接税立法。国家资管。均输平准。战略储备。资本三流。"
    "加速主义。硅基生命。AGI。哈梅内伊。霍梅尼。萨米尔·阿明。雅尔塔协议。SWIFT。"
)

GLOSSARY = [
    ("禀五年", "丙午年"), ("并5年", "丙午年"), ("丙五年", "丙午年"),
    ("明时及时刻", "明斯基时刻"), ("明四季时刻", "明斯基时刻"),
    ("明时机", "明斯基"), ("明时及", "明斯基"), ("明四季", "明斯基"),
    ("民宿机", "明斯基"), ("名词机", "明斯基"),
    ("冥时机", "明斯基"), ("明司机", "明斯基"), ("米斯基", "明斯基"),
    ("福莱宝", "弗莱堡"), ("佛来堡", "弗莱堡"), ("福莱堡", "弗莱堡"),
    ("猎过弗莱堡", "掠过弗莱堡"), ("列过弗莱堡", "掠过弗莱堡"),
    ("六国弗莱堡", "掠过弗莱堡"),
    ("次激按揭", "次级按揭"), ("刺激按揭", "次级按揭"),
    ("布兰克", "伯南克"), ("伯兰克", "伯南克"),
    ("格林斯坦", "格林斯潘"), ("格林斯班", "格林斯潘"),
    ("卧实", "沃什"), ("我室", "沃什"), ("握实", "沃什"), ("过实", "沃什"),
    ("贝申特", "贝森特"), ("北申特", "贝森特"),
    ("哈门内一", "哈梅内伊"), ("哈梅内一", "哈梅内伊"),
    ("霍明你", "霍梅尼"),
    ("萨面阿明", "萨米尔·阿明"), ("三面阿明", "萨米尔·阿明"), ("大米尔阿明", "萨米尔·阿明"),
    ("弗利德曼", "弗里德曼"), ("股负利德曼", "弗里德曼"),
    ("保罗沃克", "保罗·沃尔克"), ("保罗尔克", "保罗·沃尔克"), ("保罗沃克尔", "保罗·沃尔克"),
    ("列昂节夫", "列昂惕夫"), ("凯因斯", "凯恩斯"),
    ("向心瘫缩", "向心坍缩"), ("向心摊缩", "向心坍缩"),
    ("平城战败", "平成战败"), ("形成战败", "平成战败"), ("平困战败", "平成战败"),
    ("天将组", "天降组"),
    ("万张", "万章"), ("梦子", "孟子"),
    ("柳佳辉", "柳下惠"), ("柳家惠", "柳下惠"), ("柳夏辉", "柳下惠"),
    ("银以", "伊尹"),
    ("彭腾阔", "盆成括"), ("盆腾阔", "盆成括"),
    ("乐政子", "乐正子"),
    ("陈菜", "陈臻"), ("臣蔡", "陈臻"),
    ("舒淇", "叔齐"),
    ("博仪", "伯夷"), ("薄弈", "伯夷"), ("博夷", "伯夷"), ("薄夷", "伯夷"), ("冯夫", "冯妇"),
    ("群子", "荀子"), ("言行库法", "严刑峻法"), ("严刑库法", "严刑峻法"), ("严行峻法", "严刑峻法"),
]
GLOSSARY.sort(key=lambda x: -len(x[0]))


def decode(path, sr=16000):
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-f", "f32le",
           "-ac", "1", "-ar", str(sr), "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def cleanup(text):
    for a, b in GLOSSARY:
        text = text.replace(a, b)
    return text


def cfg_for(mp3):
    if "孟子" in mp3:
        return P_MENCIUS
    if "投资课" in mp3:
        return P_INVEST
    return P_TALK


def transcribe_with_fallback(model, audio, prompt, depth=0):
    """长块解码可能撞 448 token 上限；失败时二分重试，最小 30s 后退化为无上下文解码。"""
    try:
        segments, _ = model.transcribe(
            audio, language="zh", initial_prompt=prompt,
            vad_filter=False,
            beam_size=5, temperature=[0.0, 0.2, 0.4, 0.6, 0.8, 1.0],
            condition_on_previous_text=True,
            hallucination_silence_threshold=2.0,
        )
        return [s.text.strip() for s in segments if s.text.strip()]
    except RuntimeError as e:
        if depth >= 5 or len(audio) <= 30 * 16000:
            print(f"    !! fallback no-ctx ({e})", flush=True)
            segments, _ = model.transcribe(
                audio, language="zh", initial_prompt=prompt,
                vad_filter=False, beam_size=5,
                temperature=[0.0, 0.2, 0.4, 0.6, 0.8, 1.0],
                condition_on_previous_text=False,
                hallucination_silence_threshold=2.0,
            )
            return [s.text.strip() for s in segments if s.text.strip()]
        mid = len(audio) // 2
        print(f"    .. split {len(audio)/16000:.0f}s -> two halves", flush=True)
        out = transcribe_with_fallback(model, audio[:mid], prompt, depth + 1)
        out += transcribe_with_fallback(model, audio[mid:], prompt, depth + 1)
        return out


def main():
    os.makedirs(OUT, exist_ok=True)
    mp3s = sorted([f for f in os.listdir(DIR) if f.lower().endswith(".mp3")])
    print(f"loading {MODEL_NAME} ...", flush=True)
    model = WhisperModel(MODEL_NAME, device="cuda", compute_type="int8_float16")
    total = len(mp3s)
    for i, mp3 in enumerate(mp3s, 1):
        prefix = mp3.split("-")[0] + "-" + mp3.split("-")[1]
        hits = [f for f in os.listdir(DIR) if f.startswith(prefix) and f.endswith("转写稿.txt")]
        txt = hits[0] if hits else (prefix + "_转写稿.txt")
        dst = os.path.join(OUT, txt)
        if os.path.exists(dst):
            print(f"[{i}/{total}] SKIP exists {txt}", flush=True)
            continue
        prompt = cfg_for(mp3)
        t0 = time.time()
        try:
            audio = decode(os.path.join(DIR, mp3))
        except Exception as e:
            print(f"[{i}/{total}] FAIL decode {mp3}: {e}", flush=True)
            continue
        dur = len(audio) / 16000
        print(f"[{i}/{total}] START {mp3} {dur/60:.1f}min", flush=True)
        lines = []
        step = CHUNK_S * 16000
        try:
            for pos in range(0, len(audio), step):
                lines.extend(transcribe_with_fallback(model, audio[pos:pos + step], prompt))
        except Exception as e:
            print(f"[{i}/{total}] FAIL transcribe {mp3}: {e}", flush=True)
            continue
        text = cleanup("\n".join(lines))
        with open(dst, "w", encoding="utf-8") as f:
            f.write(text)
        dt = time.time() - t0
        print(f"[{i}/{total}] DONE {dur/60:.1f}min in {dt:.0f}s (x{dur/dt:.1f}) chars={len(text)}", flush=True)
    print("ALL DONE", flush=True)


if __name__ == "__main__":
    main()
