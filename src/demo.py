"""Demo trên máy: nhập hội thoại, in nhãn ý định của từng lượt khách theo từng mô hình (B, C k=1,2,3,toàn bộ).

Chuẩn bị (một lần):
  - Cài Java (JDK) để chạy công cụ tách từ VnCoreNLP.
  - Tải thư mục vietnamese_intent_models từ Google Drive về models/vietnamese_intent_models/
    (do notebook 1.0 với LUU_DRIVE = True tạo ra).
  - models/vncorenlp/ chứa VnCoreNLP-1.2.jar và models/wordsegmenter/.

Chạy:
  python -m src.demo                     # gõ/dán hội thoại, dòng trống để chấm, q để thoát
  python -m src.demo --file hoi_thoai.txt
  python -m src.demo --chon 0,2          # chỉ dùng B (k=0) và C (k=2)
Mỗi dòng hội thoại bắt đầu bằng "Khách:" hoặc "NV:"; chỉ lượt khách được gán nhãn.
"""
import argparse
import json
import os
import sys
from pathlib import Path

from src.config import ROOT

MODELS_DIR = ROOT / "models" / "vietnamese_intent_models"
VNCORENLP_DIR = ROOT / "models" / "vncorenlp"
SPK = {"USER": "Khách", "SYSTEM": "NV"}


def doc_hoi_thoai(text):
    """'Khách: ...' / 'NV: ...' mỗi dòng -> [(USER|SYSTEM, câu)]; bỏ dòng không có dấu ':'."""
    turns = []
    for line in text.strip().splitlines():
        if ":" not in line:
            continue
        who, u = line.split(":", 1)
        turns.append(("USER" if who.strip().lower().startswith("khách") else "SYSTEM", u.strip()))
    return turns


def ten_k(k):
    return "B (k=0)" if k == 0 else f"C (k={'toàn bộ' if k is None else k})"


def nap_mo_hinh(chon):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    from transformers.utils import logging as hf_logging
    hf_logging.set_verbosity_error()  # bớt cảnh báo và thanh tiến độ khi nạp mô hình
    hf_logging.disable_progress_bar()
    models = []
    for cfg_file in sorted(MODELS_DIR.glob("*/demo_config.json")):
        cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
        if chon is not None and cfg["k"] not in chon:
            continue
        tok = AutoTokenizer.from_pretrained(cfg_file.parent)
        tok.truncation_side = "left"  # giống lúc huấn luyện: lịch sử quá dài thì cắt phần cũ nhất
        model = AutoModelForSequenceClassification.from_pretrained(cfg_file.parent).eval()
        models.append((ten_k(cfg["k"]), cfg, tok, model))
        print(f"  đã nạp {ten_k(cfg['k']):<14} ({cfg_file.parent.name})")
    if not models:
        sys.exit(f"Không thấy mô hình nào trong {MODELS_DIR}. Tải thư mục vietnamese_intent_models từ Drive về đây.")
    torch.set_grad_enabled(False)
    return models


def tao_tach_tu():
    import py_vncorenlp
    cwd = os.getcwd()
    try:
        seg = py_vncorenlp.VnCoreNLP(annotators=["wseg"], save_dir=str(VNCORENLP_DIR))
    except Exception as e:  # thường do chưa cài Java hoặc chưa đặt JAVA_HOME
        sys.exit(f"Không khởi động được VnCoreNLP ({e}).\nKiểm tra đã cài Java (JDK) và đặt biến JAVA_HOME chưa.")
    finally:
        os.chdir(cwd)  # py_vncorenlp tự đổi thư mục làm việc
    return lambda t: " ".join(seg.word_segment(t))


def du_doan(turns, i, cfg, tok, model, tach):
    k = cfg["k"]
    cur = tach(turns[i][1]) if cfg["segment"] else turns[i][1]
    if k == 0:
        enc = tok(cur, truncation=True, max_length=cfg["max_len"], return_tensors="pt")
    else:
        ctx = turns[:i] if k is None else turns[max(0, i - k):i]
        hist = " ".join(f"{SPK[s]}: {tach(u) if cfg['segment'] else u}" for s, u in ctx)
        enc = tok(hist, cur, truncation="only_first", max_length=cfg["max_len"], return_tensors="pt")
    p = model(**enc).logits.softmax(-1)[0]
    j = int(p.argmax())
    return cfg["labels"][j], float(p[j])


def in_bang(turns, models, tach):
    rows = [[u] + [f"{lab} ({pr:.0%})" for lab, pr in (du_doan(turns, i, cfg, tok, m, tach) for _, cfg, tok, m in models)]
            for i, (s, u) in enumerate(turns) if s == "USER"]
    head = ["Lượt khách"] + [name for name, *_ in models]
    w = [min(max(len(r[c]) for r in rows + [head]), 50) for c in range(len(head))]
    fmt = lambda r: " | ".join(str(x)[:w[c]].ljust(w[c]) for c, x in enumerate(r))
    print("\n" + fmt(head) + "\n" + "-+-".join("-" * x for x in w))
    for r in rows:
        print(fmt(r))
    print()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Demo phân loại ý định có ngữ cảnh")
    ap.add_argument("--file", help="file hội thoại (mỗi dòng Khách:/NV:)")
    ap.add_argument("--chon", help="các k cần dùng, vd 0,2 hoặc 0,1,2,3,none (mặc định: tất cả)")
    a = ap.parse_args()
    chon = None if not a.chon else {None if x.strip().lower() == "none" else int(x) for x in a.chon.split(",")}

    print("Nạp mô hình...")
    models = nap_mo_hinh(chon)
    print("Khởi động công cụ tách từ...")
    tach = tao_tach_tu()

    if a.file:
        in_bang(doc_hoi_thoai(Path(a.file).read_text(encoding="utf-8")), models, tach)
        return
    print("\nDán hội thoại (mỗi dòng bắt đầu bằng 'Khách:' hoặc 'NV:'), Enter ở dòng trống để chấm, 'q' để thoát.")
    while True:
        lines = []
        while True:
            line = input("> " if not lines else "  ")
            if line.strip().lower() == "q":
                return
            if not line.strip():
                break
            lines.append(line)
        turns = doc_hoi_thoai("\n".join(lines))
        if any(s == "USER" for s, _ in turns):
            in_bang(turns, models, tach)
        else:
            print("Chưa có dòng nào bắt đầu bằng 'Khách:'.")


if __name__ == "__main__":
    main()
