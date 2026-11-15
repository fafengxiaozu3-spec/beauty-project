import os
import csv
import cv2
import numpy as np

# =========================
# 路徑設定
# =========================

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INPUT_FOLDER = os.path.join(BASE_DIR, "data", "processed", "lipstick")
OUTPUT_FOLDER = os.path.join(BASE_DIR, "results", "color_extract", "lipstick")
CSV_PATH = os.path.join(BASE_DIR, "results", "lipstick_color_results.csv")

os.makedirs(OUTPUT_FOLDER, exist_ok=True)

# =========================
# ROI 設定
# =========================

ROI_CONFIG = {
    "x": 0.37,
    "y": 0.42,
    "width": 0.18,
    "height": 0.28
}

INNER_RATIO = 0.50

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
# 取得 Color ROI
# =========================

def get_color_roi(image):
    h, w = image.shape[:2]

    guide_x1 = int(ROI_CONFIG["x"] * w)
    guide_y1 = int(ROI_CONFIG["y"] * h)
    guide_x2 = int((ROI_CONFIG["x"] + ROI_CONFIG["width"]) * w)
    guide_y2 = int((ROI_CONFIG["y"] + ROI_CONFIG["height"]) * h)

    guide_w = guide_x2 - guide_x1
    guide_h = guide_y2 - guide_y1

    inner_w = int(guide_w * INNER_RATIO)
    inner_h = int(guide_h * INNER_RATIO)

    center_x = (guide_x1 + guide_x2) // 2
    center_y = (guide_y1 + guide_y2) // 2

    x1 = center_x - inner_w // 2
    y1 = center_y - inner_h // 2
    x2 = center_x + inner_w // 2
    y2 = center_y + inner_h // 2

    return image[y1:y2, x1:x2]

# =========================
# 擷取口紅顏色
# =========================

def extract_lipstick_color(roi):
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    _, s, v = cv2.split(hsv)

    mask = (
        (s >= 45) &
        (v >= 50) &
        (v <= 235)
    ).astype(np.uint8) * 255

    kernel = np.ones((5, 5), np.uint8)

    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    pixels = roi[mask > 0]

    if len(pixels) == 0:
        return None, mask

    median_bgr = np.median(pixels, axis=0).astype(np.uint8)

    rgb = (
        int(median_bgr[2]),
        int(median_bgr[1]),
        int(median_bgr[0])
    )

    return rgb, mask

# =========================
# RGB → CIELAB
# =========================

def rgb_to_lab(rgb):
    r, g, b = rgb

    rgb_pixel = np.array(
        [[[r, g, b]]],
        dtype=np.uint8
    )

    lab = cv2.cvtColor(
        rgb_pixel,
        cv2.COLOR_RGB2LAB
    )[0][0]

    # OpenCV LAB:
    # L = 0~255
    # a,b = 0~255
    # 轉成標準 CIELAB
    L = lab[0] * 100.0 / 255.0
    a = float(lab[1]) - 128.0
    b = float(lab[2]) - 128.0

    return (
        round(L, 2),
        round(a, 2),
        round(b, 2)
    )

# =========================
# 建立代表色塊
# =========================

def create_color_block(rgb, lab):
    block = np.zeros((320, 320, 3), dtype=np.uint8)

    r, g, b = rgb
    block[:] = (b, g, r)

    brightness = (r * 299 + g * 587 + b * 114) / 1000
    text_color = (0, 0, 0) if brightness > 150 else (255, 255, 255)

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
# 主程式
# =========================

def main():
    files = [
        file for file in os.listdir(INPUT_FOLDER)
        if file.lower().endswith((".jpg", ".jpeg", ".png"))
    ]

    files.sort()

    results = []

    print("Lipstick Color Extraction V1")
    print("=" * 60)

    for file in files:
        input_path = os.path.join(INPUT_FOLDER, file)
        image = imread_unicode(input_path)

        if image is None:
            print(f"讀取失敗：{file}")
            continue

        roi = get_color_roi(image)
        rgb, mask = extract_lipstick_color(roi)

        if rgb is None:
            print(f"{file} -> 無法取得代表色")
            continue

        lab = rgb_to_lab(rgb)

        name = os.path.splitext(file)[0]
        color_block = create_color_block(rgb, lab)

        imwrite_unicode(
            os.path.join(OUTPUT_FOLDER, f"{name}_roi.jpg"),
            roi
        )

        imwrite_unicode(
            os.path.join(OUTPUT_FOLDER, f"{name}_mask.jpg"),
            mask
        )

        imwrite_unicode(
            os.path.join(OUTPUT_FOLDER, f"{name}_color.jpg"),
            color_block
        )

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
            f"{file} -> "
            f"RGB {rgb} | "
            f"LAB {lab}"
        )

    # =========================
    # 輸出 CSV
    # =========================

    with open(CSV_PATH, "w", newline="", encoding="utf-8-sig") as csvfile:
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
        writer.writerows(results)

    print()
    print("完成")
    print(f"影像結果：{OUTPUT_FOLDER}")
    print(f"CSV 結果：{CSV_PATH}")

if __name__ == "__main__":
    main()