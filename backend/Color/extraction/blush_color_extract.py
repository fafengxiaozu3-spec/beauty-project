import os
import csv
import cv2
import numpy as np

# =========================
# 路徑設定
# =========================

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INPUT_FOLDER = os.path.join(BASE_DIR, "data", "processed", "blush")
OUTPUT_FOLDER = os.path.join(BASE_DIR, "results", "color_extract", "blush")
CSV_PATH = os.path.join(BASE_DIR, "results", "blush_color_results.csv")

os.makedirs(OUTPUT_FOLDER, exist_ok=True)

# =========================
# ROI 設定
# =========================

ROI_CONFIG = {
    "x": 0.31,
    "y": 0.55,
    "width": 0.28,
    "height": 0.22
}

INNER_RATIO = 0.50

# =========================
# V4 參數
# =========================

SKIN_DELTA_THRESHOLD = 5.0
K_CLUSTERS = 3
MIN_CLUSTER_RATIO = 0.08

AREA_WEIGHT = 0.60
SKIN_DIFF_WEIGHT = 0.30
CHROMA_WEIGHT = 0.10

# =========================
# 中文路徑讀寫
# =========================

def imread_unicode(path):
    return cv2.imdecode(
        np.fromfile(path, dtype=np.uint8),
        cv2.IMREAD_COLOR
    )

def imwrite_unicode(path, image):
    ext = os.path.splitext(path)[1]
    success, encoded = cv2.imencode(ext, image)

    if success:
        encoded.tofile(path)

    return success

# =========================
# 取得 Guide 與 ROI
# =========================

def get_guide_and_roi(image):
    h, w = image.shape[:2]

    gx1 = int(ROI_CONFIG["x"] * w)
    gy1 = int(ROI_CONFIG["y"] * h)
    gx2 = int((ROI_CONFIG["x"] + ROI_CONFIG["width"]) * w)
    gy2 = int((ROI_CONFIG["y"] + ROI_CONFIG["height"]) * h)

    guide = image[
        gy1:gy2,
        gx1:gx2
    ]

    gh, gw = guide.shape[:2]

    inner_w = int(gw * INNER_RATIO)
    inner_h = int(gh * INNER_RATIO)

    cx = gw // 2
    cy = gh // 2

    rx1 = cx - inner_w // 2
    ry1 = cy - inner_h // 2
    rx2 = cx + inner_w // 2
    ry2 = cy + inner_h // 2

    roi = guide[
        ry1:ry2,
        rx1:rx2
    ]

    return guide, roi, (
        rx1,
        ry1,
        rx2,
        ry2
    )

# =========================
# 取得 Skin Reference
# =========================

def get_skin_reference(guide, roi_coords):
    rx1, ry1, rx2, ry2 = roi_coords

    skin_mask = np.ones(
        guide.shape[:2],
        dtype=np.uint8
    ) * 255

    # 排除中央 ROI
    skin_mask[
        ry1:ry2,
        rx1:rx2
    ] = 0

    # 排除 Guide 外圍，避免陰影
    margin_x = int(guide.shape[1] * 0.08)
    margin_y = int(guide.shape[0] * 0.08)

    if margin_y > 0:
        skin_mask[:margin_y, :] = 0
        skin_mask[-margin_y:, :] = 0

    if margin_x > 0:
        skin_mask[:, :margin_x] = 0
        skin_mask[:, -margin_x:] = 0

    skin_pixels = guide[
        skin_mask > 0
    ]

    if len(skin_pixels) == 0:
        return None, skin_mask

    skin_bgr = np.median(
        skin_pixels,
        axis=0
    ).astype(np.uint8)

    return skin_bgr, skin_mask

# =========================
# BGR → 標準 LAB
# =========================

def bgr_to_lab_image(image):
    lab = cv2.cvtColor(
        image,
        cv2.COLOR_BGR2LAB
    ).astype(np.float32)

    L = lab[:, :, 0] * 100.0 / 255.0
    a = lab[:, :, 1] - 128.0
    b = lab[:, :, 2] - 128.0

    return np.dstack(
        (L, a, b)
    )

def bgr_pixel_to_lab(bgr):
    pixel = np.array(
        [[bgr]],
        dtype=np.uint8
    )

    lab = cv2.cvtColor(
        pixel,
        cv2.COLOR_BGR2LAB
    )[0][0]

    L = float(lab[0]) * 100.0 / 255.0
    a = float(lab[1]) - 128.0
    b = float(lab[2]) - 128.0

    return np.array(
        [L, a, b],
        dtype=np.float32
    )

# =========================
# 建立候選腮紅區
# =========================

def create_candidate_mask(roi, skin_bgr):
    lab = bgr_to_lab_image(
        roi
    )

    skin_lab = bgr_pixel_to_lab(
        skin_bgr
    )

    # ROI 每個 pixel 與皮膚的 LAB 距離
    delta = np.sqrt(
        np.sum(
            (lab - skin_lab) ** 2,
            axis=2
        )
    )

    hsv = cv2.cvtColor(
        roi,
        cv2.COLOR_BGR2HSV
    )

    _, _, v = cv2.split(
        hsv
    )

    # 與皮膚差異夠大，並排除高光
    candidate_mask = (
        (delta >= SKIN_DELTA_THRESHOLD)
        & (v <= 245)
    ).astype(np.uint8) * 255

    kernel = np.ones(
        (3, 3),
        np.uint8
    )

    candidate_mask = cv2.morphologyEx(
        candidate_mask,
        cv2.MORPH_CLOSE,
        kernel
    )

    return candidate_mask

# =========================
# K-means 找主要腮紅色群
# =========================

def extract_blush_color(
    roi,
    candidate_mask,
    skin_bgr
):
    coords = np.where(
        candidate_mask > 0
    )

    if len(coords[0]) == 0:
        return None, None

    pixels_bgr = roi[
        coords
    ]

    if len(pixels_bgr) < K_CLUSTERS:
        return None, None

    # BGR pixel → OpenCV LAB
    pixels_lab = cv2.cvtColor(
        pixels_bgr.reshape(-1, 1, 3),
        cv2.COLOR_BGR2LAB
    ).reshape(-1, 3).astype(np.float32)

    pixel_count = len(
        pixels_lab
    )

    criteria = (
        cv2.TERM_CRITERIA_EPS
        + cv2.TERM_CRITERIA_MAX_ITER,
        50,
        0.2
    )

    _, labels, _ = cv2.kmeans(
        pixels_lab,
        K_CLUSTERS,
        None,
        criteria,
        10,
        cv2.KMEANS_PP_CENTERS
    )

    labels = labels.flatten()

    # Skin LAB
    skin_lab = bgr_pixel_to_lab(
        skin_bgr
    )

    skin_L, skin_a, skin_b = skin_lab

    cluster_info = []

    # =========================
    # 分析每個 cluster
    # =========================

    for cluster_id in range(K_CLUSTERS):
        cluster_indices = np.where(
            labels == cluster_id
        )[0]

        count = len(
            cluster_indices
        )

        if count == 0:
            continue

        ratio = (
            count / pixel_count
        )

        if ratio < MIN_CLUSTER_RATIO:
            continue

        cluster_pixels = pixels_bgr[
            cluster_indices
        ]

        median_bgr = np.median(
            cluster_pixels,
            axis=0
        ).astype(np.uint8)

        lab = bgr_pixel_to_lab(
            median_bgr
        )

        L, a, b = lab

        chroma = np.sqrt(
            a ** 2 +
            b ** 2
        )

        # =========================
        # 與皮膚的 a*/b* 色差
        # 不使用 L，避免陰影影響
        # =========================

        skin_color_difference = np.sqrt(
            (a - skin_a) ** 2
            + (b - skin_b) ** 2
        )

        cluster_info.append({
            "id": cluster_id,
            "count": count,
            "ratio": ratio,
            "median_bgr": median_bgr,
            "L": float(L),
            "a": float(a),
            "b": float(b),
            "chroma": float(chroma),
            "skin_diff": float(
                skin_color_difference
            )
        })

    if len(cluster_info) == 0:
        return None, None

    # =========================
    # V4：選主要腮紅 Cluster
    # =========================

    for cluster in cluster_info:

        # 面積本身已經 0~1
        area_score = cluster["ratio"]

        # Chroma 正規化
        chroma_score = min(
            cluster["chroma"] / 50.0,
            1.0
        )

        # 與皮膚 a/b 色差正規化
        skin_diff_score = min(
            cluster["skin_diff"] / 30.0,
            1.0
        )

        # 避免選到非常暗的陰影
        brightness_penalty = 0.0

        if cluster["L"] < 25:
            brightness_penalty = 0.5

        cluster["score"] = (
            area_score * AREA_WEIGHT
            + skin_diff_score * SKIN_DIFF_WEIGHT
            + chroma_score * CHROMA_WEIGHT
            - brightness_penalty
        )

        print(
            f"Cluster {cluster['id']} | "
            f"ratio={cluster['ratio']:.3f} | "
            f"L={cluster['L']:.2f} | "
            f"a={cluster['a']:.2f} | "
            f"b={cluster['b']:.2f} | "
            f"chroma={cluster['chroma']:.2f} | "
            f"skin_diff={cluster['skin_diff']:.2f} | "
            f"score={cluster['score']:.4f}"
        )

    best_cluster = max(
        cluster_info,
        key=lambda x: x["score"]
    )

    best_id = best_cluster["id"]

    print(
        f"Selected Cluster: {best_id}"
    )

    # =========================
    # 建立最終 Cluster Mask
    # =========================

    final_mask = np.zeros(
        candidate_mask.shape,
        dtype=np.uint8
    )

    selected_indices = np.where(
        labels == best_id
    )[0]

    selected_y = coords[0][
        selected_indices
    ]

    selected_x = coords[1][
        selected_indices
    ]

    final_mask[
        selected_y,
        selected_x
    ] = 255

    kernel = np.ones(
        (3, 3),
        np.uint8
    )

    final_mask = cv2.morphologyEx(
        final_mask,
        cv2.MORPH_CLOSE,
        kernel
    )

    final_pixels = roi[
        final_mask > 0
    ]

    if len(final_pixels) == 0:
        return None, final_mask

    # =========================
    # 最終代表色
    # =========================

    median_bgr = np.median(
        final_pixels,
        axis=0
    ).astype(np.uint8)

    rgb = (
        int(median_bgr[2]),
        int(median_bgr[1]),
        int(median_bgr[0])
    )

    return rgb, final_mask

# =========================
# RGB → CIELAB
# =========================

def rgb_to_lab(rgb):
    r, g, b = rgb

    pixel = np.array(
        [[[r, g, b]]],
        dtype=np.uint8
    )

    lab = cv2.cvtColor(
        pixel,
        cv2.COLOR_RGB2LAB
    )[0][0]

    L = (
        float(lab[0])
        * 100.0
        / 255.0
    )

    a = (
        float(lab[1])
        - 128.0
    )

    b = (
        float(lab[2])
        - 128.0
    )

    return (
        round(L, 2),
        round(a, 2),
        round(b, 2)
    )

# =========================
# 建立代表色塊
# =========================

def create_color_block(
    rgb,
    lab
):
    block = np.zeros(
        (320, 320, 3),
        dtype=np.uint8
    )

    r, g, b = rgb

    block[:] = (
        b,
        g,
        r
    )

    brightness = (
        r * 299
        + g * 587
        + b * 114
    ) / 1000

    text_color = (
        (0, 0, 0)
        if brightness > 150
        else (255, 255, 255)
    )

    cv2.putText(
        block,
        f"RGB {rgb}",
        (20, 270),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        text_color,
        2
    )

    cv2.putText(
        block,
        f"LAB {lab}",
        (20, 300),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        text_color,
        2
    )

    return block

# =========================
# Skin Reference 色塊
# =========================

def create_skin_block(
    skin_bgr
):
    block = np.zeros(
        (250, 250, 3),
        dtype=np.uint8
    )

    block[:] = skin_bgr

    skin_rgb = (
        int(skin_bgr[2]),
        int(skin_bgr[1]),
        int(skin_bgr[0])
    )

    brightness = (
        skin_rgb[0] * 299
        + skin_rgb[1] * 587
        + skin_rgb[2] * 114
    ) / 1000

    text_color = (
        (0, 0, 0)
        if brightness > 150
        else (255, 255, 255)
    )

    cv2.putText(
        block,
        f"Skin RGB {skin_rgb}",
        (15, 225),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        text_color,
        2
    )

    return block

# =========================
# 主程式
# =========================

def main():

    files = [
        file
        for file in os.listdir(
            INPUT_FOLDER
        )
        if file.lower().endswith(
            (
                ".jpg",
                ".jpeg",
                ".png"
            )
        )
    ]

    files.sort()

    results = []

    print(
        "Blush Color Extraction V4"
    )

    print("=" * 70)

    print(
        f"Skin Delta Threshold = "
        f"{SKIN_DELTA_THRESHOLD}"
    )

    print(
        f"Weights: "
        f"Area={AREA_WEIGHT}, "
        f"SkinDiff={SKIN_DIFF_WEIGHT}, "
        f"Chroma={CHROMA_WEIGHT}"
    )

    # =========================
    # 每張圖片
    # =========================

    for file in files:

        print()
        print("=" * 70)
        print(
            f"Processing: {file}"
        )

        input_path = os.path.join(
            INPUT_FOLDER,
            file
        )

        image = imread_unicode(
            input_path
        )

        if image is None:
            print(
                f"讀取失敗：{file}"
            )
            continue

        # =====================
        # Guide / ROI
        # =====================

        guide, roi, roi_coords = (
            get_guide_and_roi(
                image
            )
        )

        # =====================
        # Skin Reference
        # =====================

        skin_bgr, skin_mask = (
            get_skin_reference(
                guide,
                roi_coords
            )
        )

        if skin_bgr is None:
            print(
                f"{file} -> "
                f"Skin Reference 失敗"
            )
            continue

        skin_rgb = (
            int(skin_bgr[2]),
            int(skin_bgr[1]),
            int(skin_bgr[0])
        )

        print(
            f"Skin RGB: {skin_rgb}"
        )

        # =====================
        # Candidate Mask
        # =====================

        candidate_mask = (
            create_candidate_mask(
                roi,
                skin_bgr
            )
        )

        candidate_pixels = (
            np.count_nonzero(
                candidate_mask
            )
        )

        print(
            f"Candidate pixels: "
            f"{candidate_pixels}"
        )

        # =====================
        # K-means
        # =====================

        rgb, final_mask = (
            extract_blush_color(
                roi,
                candidate_mask,
                skin_bgr
            )
        )

        if rgb is None:
            print(
                f"{file} -> "
                f"腮紅代表色擷取失敗"
            )
            continue

        # =====================
        # RGB → LAB
        # =====================

        lab = rgb_to_lab(
            rgb
        )

        name = os.path.splitext(
            file
        )[0]

        # =====================
        # 建立輸出影像
        # =====================

        color_block = (
            create_color_block(
                rgb,
                lab
            )
        )

        skin_block = (
            create_skin_block(
                skin_bgr
            )
        )

        # Guide
        imwrite_unicode(
            os.path.join(
                OUTPUT_FOLDER,
                f"{name}_guide.jpg"
            ),
            guide
        )

        # ROI
        imwrite_unicode(
            os.path.join(
                OUTPUT_FOLDER,
                f"{name}_roi.jpg"
            ),
            roi
        )

        # Candidate mask
        imwrite_unicode(
            os.path.join(
                OUTPUT_FOLDER,
                f"{name}_candidate_mask.jpg"
            ),
            candidate_mask
        )

        # Final mask
        imwrite_unicode(
            os.path.join(
                OUTPUT_FOLDER,
                f"{name}_mask.jpg"
            ),
            final_mask
        )

        # Skin mask
        imwrite_unicode(
            os.path.join(
                OUTPUT_FOLDER,
                f"{name}_skin_mask.jpg"
            ),
            skin_mask
        )

        # Skin color
        imwrite_unicode(
            os.path.join(
                OUTPUT_FOLDER,
                f"{name}_skin_color.jpg"
            ),
            skin_block
        )

        # Final color
        imwrite_unicode(
            os.path.join(
                OUTPUT_FOLDER,
                f"{name}_color.jpg"
            ),
            color_block
        )

        # =====================
        # CSV
        # =====================

        results.append({
            "product_id": name,
            "R": rgb[0],
            "G": rgb[1],
            "B": rgb[2],
            "L": lab[0],
            "a": lab[1],
            "b": lab[2]
        })

        print(
            f"Final -> "
            f"RGB {rgb} | "
            f"LAB {lab}"
        )

    # =========================
    # 輸出 CSV
    # =========================

    with open(
        CSV_PATH,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as csvfile:

        fieldnames = [
            "product_id",
            "R",
            "G",
            "B",
            "L",
            "a",
            "b"
        ]

        writer = csv.DictWriter(
            csvfile,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(
            results
        )

    print()
    print("=" * 70)
    print("完成")
    print(
        f"影像結果："
        f"{OUTPUT_FOLDER}"
    )
    print(
        f"CSV 結果："
        f"{CSV_PATH}"
    )

if __name__ == "__main__":
    main()