"""Reproduce README figures and CSV tables from committed evidence; no API calls."""
import csv, json, hashlib
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/readme-results"
NAMES = {"seoul": "서울", "daejeon": "대전", "sejong": "세종"}

def run():
    OUT.mkdir(parents=True, exist_ok=True)
    fonts = [f.name for f in font_manager.fontManager.ttflist]
    plt.rcParams["font.family"] = next((f for f in ["NanumGothic", "Noto Sans CJK JP", "DejaVu Sans"] if f in fonts), "DejaVu Sans")
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
    evidence = json.loads((ROOT / "docs/README_EVIDENCE_20261123.json").read_text())
    core = json.loads((ROOT / "docs/common-december-validation-20261118.json").read_text())["metrics"]
    tables = {}
    def save(name, rows):
        tables[name] = rows
        with (OUT / (name + ".csv")).open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader(); writer.writerows(rows)
    def finish(fig, name):
        fig.tight_layout(pad=2)
        fig.savefig(OUT / (name + ".png"), dpi=170, facecolor="white")
        plt.close(fig)
    rows = []
    for city in NAMES:
        m = core[city]["goal_metrics"]
        rows.append({"city": city, "rentals": core[city]["rentals"], "anchor_300m_pct": m["anchor_300m_ratio"]*100, "linked_od_pct": m["linked_trip_share"]*100, "outside500_active": m["outside_500m_active_count"]})
    save("city_metrics", rows)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    y = np.arange(3)
    for ax, key, title in [(axes[0], "anchor_300m_pct", "앵커 300m 내 대여소 비율"), (axes[1], "linked_od_pct", "앵커 인접 출발·도착 OD 비중")]:
        values = [r[key] for r in rows]
        ax.barh(y, values, color=["#2563eb", "#0d9488", "#d97706"])
        ax.set_yticks(y, NAMES.values()); ax.invert_yaxis(); ax.set_xlim(0,100)
        ax.set_xlabel("%"); ax.set_title(title)
        for i,v in enumerate(values): ax.text(v+1,i,f"{v:.3f}%",va="center")
    fig.suptitle("공통 2025년 12월 · 실제 환승률이 아닌 거리 기반 지표", fontsize=13)
    finish(fig, "city_metrics")
    selected = []
    for city in NAMES:
        m=evidence["masking"][city]
        row={"city":city,"baseline_pct":m["baseline_summary"][0]["recall10"]*100,"selected_pct":m["selected_summary"][0]["recall10"]*100,"demand_pct":m["demand_baseline_summary"][0]["recall10"]*100,"random_pct":m["selected_summary"][0]["random_recall"]*100}
        selected.append(row)
    save("masking_recall",selected)
    fig,ax=plt.subplots(figsize=(10,4.5)); x=np.arange(3); width=.19
    for i,(key,label,color) in enumerate([("baseline_pct","既存 점수","#64748b"),("selected_pct","6월 선택 방법","#2563eb"),("demand_pct","수요만","#0d9488"),("random_pct","무작위 평균","#d97706")]):
        vals=[r[key] for r in selected]; bars=ax.bar(x+(i-1.5)*width, vals,width,label=label.replace("既存","기존"),color=color)
        ax.bar_label(bars,labels=[f"{v:.2f}%" if v<1 else f"{v:.0f}%" for v in vals],padding=3,fontsize=9)
    ax.set_xticks(x,NAMES.values());ax.set_ylim(0,40);ax.set_ylabel("Recall@10 (%)");ax.legend(ncol=4,loc="upper center")
    ax.set_title("7월 공백 지역 고이용 대여소 10곳 · 6월 선택/잠금 후 별도 평가\n기존 12월 인기 대여소 실험은 종합점수 0/10씩")
    finish(fig,"masking_recall")
    conditions=[(300,"equal"),(500,"equal"),(800,"equal"),(500,"demand"),(500,"gap")]
    matrix=[];srows=[]
    for city in NAMES:
        values=[]
        for radius,policy in conditions:
            r=next(r for r in evidence["sensitivity"][city] if r["anchor_radius_m"]==radius and r["grid_step_m"]==500 and r["policy"]==policy)
            v=r["geographic_top10_overlap"]*100;values.append(v)
            srows.append({"city":city,"anchor_m":radius,"grid_m":500,"policy":policy,"top10_overlap_pct":v})
        matrix.append(values)
    save("sensitivity",srows)
    fig,ax=plt.subplots(figsize=(10,3.7));im=ax.imshow(matrix,vmin=0,vmax=100,cmap="Blues")
    ax.set_xticks(range(5),["앵커 300m","기준 500m","앵커 800m","수요 우선","공백 우선"]);ax.set_yticks(range(3),NAMES.values())
    for i in range(3):
        for j in range(5):ax.text(j,i,f"{matrix[i][j]:.0f}%",ha="center",va="center",color="white" if matrix[i][j]>=65 else "#111827")
    ax.set_title("2025년 12월 · 기준 TOP10 대비 겹침률 (격자 500m 고정)")
    fig.colorbar(im,ax=ax,label="%");finish(fig,"sensitivity")
    sources=["docs/README_EVIDENCE_20261123.json","docs/common-december-validation-20261118.json"]
    (OUT/"manifest.json").write_text(json.dumps({"sources":[{"path":s,"sha256":hashlib.sha256((ROOT/s).read_bytes()).hexdigest()} for s in sources],"notes":["Existing committed analysis only; no new experiment.","Cities use different anchors: rail for Seoul/Daejeon, BRT for Sejong.","Recall panel is July gap_high_usage, n=10 each, one-to-one within 300m."]},ensure_ascii=False,indent=2)+"\n")
    print("Generated 3 PNG figures, 3 CSV tables and source hash manifest.")
if __name__ == "__main__":
    run()
