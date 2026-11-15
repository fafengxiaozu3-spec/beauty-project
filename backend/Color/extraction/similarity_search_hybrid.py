import os
import csv
from math import sqrt, cos, sin, atan2, exp, radians, degrees

# =========================
# 路徑設定
# =========================

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_PATH = os.path.join(BASE_DIR, "results", "lipstick_color_results.csv")

# =========================
# 參數設定
# =========================

TOP_K = 3

DELTA_E_WEIGHT = 0.7
HUE_WEIGHT = 0.3

# 相似色門檻
MAX_DELTA_E = 10.0
MAX_HUE_DIFF = 8.0

# =========================
# ΔE2000
# =========================

def delta_e_2000(lab1, lab2):
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2

    C1 = sqrt(a1 ** 2 + b1 ** 2)
    C2 = sqrt(a2 ** 2 + b2 ** 2)
    C_bar = (C1 + C2) / 2

    G = 0.5 * (1 - sqrt((C_bar ** 7) / (C_bar ** 7 + 25 ** 7)))

    a1p = (1 + G) * a1
    a2p = (1 + G) * a2

    C1p = sqrt(a1p ** 2 + b1 ** 2)
    C2p = sqrt(a2p ** 2 + b2 ** 2)

    h1p = degrees(atan2(b1, a1p)) % 360
    h2p = degrees(atan2(b2, a2p)) % 360

    dLp = L2 - L1
    dCp = C2p - C1p

    dhp = h2p - h1p

    if C1p * C2p == 0:
        dhp = 0
    elif dhp > 180:
        dhp -= 360
    elif dhp < -180:
        dhp += 360

    dHp = 2 * sqrt(C1p * C2p) * sin(radians(dhp / 2))

    L_bar = (L1 + L2) / 2
    C_bar_p = (C1p + C2p) / 2

    if C1p * C2p == 0:
        h_bar = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        h_bar = (h1p + h2p) / 2
    elif h1p + h2p < 360:
        h_bar = (h1p + h2p + 360) / 2
    else:
        h_bar = (h1p + h2p - 360) / 2

    T = (
        1
        - 0.17 * cos(radians(h_bar - 30))
        + 0.24 * cos(radians(2 * h_bar))
        + 0.32 * cos(radians(3 * h_bar + 6))
        - 0.20 * cos(radians(4 * h_bar - 63))
    )

    dtheta = 30 * exp(-((h_bar - 275) / 25) ** 2)

    RC = 2 * sqrt((C_bar_p ** 7) / (C_bar_p ** 7 + 25 ** 7))

    SL = 1 + (0.015 * (L_bar - 50) ** 2) / sqrt(
        20 + (L_bar - 50) ** 2
    )

    SC = 1 + 0.045 * C_bar_p
    SH = 1 + 0.015 * C_bar_p * T

    RT = -sin(radians(2 * dtheta)) * RC

    return sqrt(
        (dLp / SL) ** 2
        + (dCp / SC) ** 2
        + (dHp / SH) ** 2
        + RT * (dCp / SC) * (dHp / SH)
    )

# =========================
# LAB Hue
# =========================

def lab_hue(lab):
    _, a, b = lab
    return degrees(atan2(b, a)) % 360

# =========================
# Hue Difference
# =========================

def hue_difference(lab1, lab2):
    h1 = lab_hue(lab1)
    h2 = lab_hue(lab2)

    diff = abs(h1 - h2)

    return min(diff, 360 - diff)

# =========================
# Hybrid Score
# =========================

def hybrid_score(delta_e, hue_diff):
    normalized_delta_e = min(delta_e / 100.0, 1.0)
    normalized_hue = hue_diff / 180.0

    return (
        DELTA_E_WEIGHT * normalized_delta_e
        + HUE_WEIGHT * normalized_hue
    )

# =========================
# 讀取 CSV
# =========================

def load_data():
    data = []

    with open(CSV_PATH, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)

        for row in reader:
            data.append({
                "product_id": row["product_id"],
                "rgb": (
                    int(row["R"]),
                    int(row["G"]),
                    int(row["B"])
                ),
                "lab": (
                    float(row["L"]),
                    float(row["a"]),
                    float(row["b"])
                )
            })

    return data

# =========================
# 尋找相似色
# =========================

def find_similar_colors(query, data):
    results = []

    for item in data:
        if item["product_id"] == query["product_id"]:
            continue

        delta_e = delta_e_2000(
            query["lab"],
            item["lab"]
        )

        hue_diff = hue_difference(
            query["lab"],
            item["lab"]
        )

        score = hybrid_score(
            delta_e,
            hue_diff
        )

        # 只有符合門檻才加入
        if (
            delta_e <= MAX_DELTA_E
            and hue_diff <= MAX_HUE_DIFF
        ):
            results.append({
                "product_id": item["product_id"],
                "rgb": item["rgb"],
                "lab": item["lab"],
                "delta_e": delta_e,
                "hue_diff": hue_diff,
                "score": score
            })

    results.sort(key=lambda x: x["score"])

    return results

# =========================
# 主程式
# =========================

def main():
    data = load_data()

    print("Lipstick Similarity Search - Hybrid")
    print("=" * 70)

    print(
        f"Delta E Weight = {DELTA_E_WEIGHT} | "
        f"Hue Weight = {HUE_WEIGHT}"
    )

    print(
        f"Threshold: Delta E <= {MAX_DELTA_E} | "
        f"Hue Diff <= {MAX_HUE_DIFF} degrees"
    )

    for query in data:
        results = find_similar_colors(
            query,
            data
        )

        print()
        print("=" * 70)

        print(
            f"Query: {query['product_id']} | "
            f"RGB {query['rgb']} | "
            f"LAB {query['lab']}"
        )

        print("-" * 70)

        if len(results) == 0:
            print("沒有找到足夠相似的顏色")
            continue

        for rank, item in enumerate(
            results[:TOP_K],
            start=1
        ):
            print(
                f"Top {rank}: "
                f"{item['product_id']} | "
                f"Delta E 2000 = {item['delta_e']:.2f} | "
                f"Hue Diff = {item['hue_diff']:.2f} degrees | "
                f"Score = {item['score']:.4f}"
            )

if __name__ == "__main__":
    main()