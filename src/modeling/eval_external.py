"""Chấm A, B, C (k=1,2,3,toàn bộ) trên tập kiểm chứng ngoài (hội thoại Zalo thật), chạy trên CPU.

Cần: models/baseline_a/model.joblib, models/vietnamese_intent_models/ (5 mô hình PhoBERT), Java cho VnCoreNLP.
Chạy:  python -m src.modeling.eval_external [đường_dẫn.jsonl]
Ghi:   reports/external_<tên thư mục dữ liệu>/report.txt (chỉ số tổng, không chứa câu thoại)
       reports/external_<tên thư mục dữ liệu>/predictions.csv (từng câu, KHÔNG đưa lên GitHub)
"""
import csv
import json
import sys
from collections import Counter

import joblib

from src.config import LABELS, MODELS_DIR, REPORTS_DIR, ROOT
from src.demo import du_doan, nap_mo_hinh, tao_tach_tu
from src.modeling.evaluate import needs_context

SRC = ROOT / "data" / "external" / "zalo_that" / "hoi_thoai.jsonl"


def main(path=SRC):
    sys.stdout.reconfigure(encoding="utf-8")
    dialogues = [json.loads(l) for l in open(path, encoding="utf-8")]
    samples = []  # (id, i, turns, label)
    for d in dialogues:
        turns = [(t["speaker"], t["vi"]) for t in d["turns"]]
        samples += [(d["id"], t["i"], turns, t["intent"]) for t in d["turns"]
                    if t["speaker"] == "USER" and t.get("intent") in LABELS]
    y = [s[3] for s in samples]
    texts = [s[2][s[1]][1] for s in samples]

    preds = {"A (TF-IDF+LR)": list(joblib.load(MODELS_DIR / "baseline_a" / "model.joblib").predict(texts))}
    models = nap_mo_hinh(None)
    tach = tao_tach_tu()
    for name, cfg, tok, model in models:
        preds[name] = [du_doan(turns, i, cfg, tok, model, tach)[0] for _, i, turns, _ in samples]

    ctx = ["NONE" if lab == "NONE" else ("can_ngu_canh" if needs_context(t, lab) else "co_nhac_domain")
           for t, lab in zip(texts, y)]
    groups = Counter(ctx)
    lines = [f"Tập kiểm chứng ngoài: {path.name} — {len(dialogues)} đoạn, {len(samples)} lượt khách được chấm",
             f"Nhãn: {dict(Counter(y))}",
             f"Nhóm: {dict(groups)}", "",
             f"{'Mô hình':<16}{'Accuracy':>10}" + "".join(f"{g:>16}" for g in groups) + f"{'nhầm domain':>13}{'tìm↔đặt':>9}"]
    for name, p in preds.items():
        acc = sum(a == b for a, b in zip(p, y)) / len(y)
        by = {g: sum(p[j] == y[j] for j in range(len(y)) if ctx[j] == g) / n for g, n in groups.items()}
        dom = sum(a != b and "_" in a and "_" in b and a.split("_")[1] != b.split("_")[1] for a, b in zip(p, y))
        fb = sum(a != b and "_" in a and "_" in b and a.split("_")[1] == b.split("_")[1] for a, b in zip(p, y))
        lines.append(f"{name:<16}{acc:>10.1%}" + "".join(f"{by[g]:>16.1%}" for g in groups) + f"{dom:>13}{fb:>9}")
    lines += ["", f"Lưu ý: chỉ {len(samples)} lượt, sai số rất lớn — chỉ dùng để xem xu hướng và kiểu lỗi."]

    out = REPORTS_DIR / f"external_{path.parent.name}"  # mỗi bộ một thư mục: external_zalo_that, external_zalo_tong_hop
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.txt").write_text("\n".join(lines), encoding="utf-8")
    with open(out / "predictions.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "luot", "cau_khach", "nhom", "nhan_dung"] + list(preds))
        for j, (did, i, turns, lab) in enumerate(samples):
            w.writerow([did, i, turns[i][1], ctx[j], lab] + [preds[n][j] for n in preds])
    print("\n".join(lines))


if __name__ == "__main__":
    main(*[__import__("pathlib").Path(a) for a in sys.argv[1:]])
