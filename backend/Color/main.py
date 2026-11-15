import json
import os
import sys
from pathlib import Path
from math import atan2, degrees


# ============================================================
# Project Path
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(
    0,
    str(PROJECT_ROOT)
)


# ============================================================
# Lipstick Color Extraction
# ============================================================

from Color.extraction.color_extract import (
    imread_unicode as lipstick_imread,
    get_color_roi,
    extract_lipstick_color,
    rgb_to_lab as lipstick_rgb_to_lab
)


# ============================================================
# Blush Color Extraction
# ============================================================

from Color.extraction.blush_color_extract import (
    imread_unicode as blush_imread,
    get_guide_and_roi,
    get_skin_reference,
    create_candidate_mask,
    extract_blush_color,
    rgb_to_lab as blush_rgb_to_lab
)


# ============================================================
# Similarity Functions
# ============================================================

from Color.extraction.similarity_search_hybrid import (
    delta_e_2000,
    hue_difference,
    hybrid_score,
    MAX_DELTA_E,
    MAX_HUE_DIFF
)


# ============================================================
# Settings
# ============================================================

SUPPORTED_CATEGORIES = {
    "lipstick",
    "blush"
}

TOP_K = 3


# ============================================================
# RGB -> HEX
# ============================================================

def rgb_to_hex(rgb):

    r, g, b = rgb

    return (
        f"#{int(r):02X}"
        f"{int(g):02X}"
        f"{int(b):02X}"
    )



# ============================================================
# HEX -> RGB
# ============================================================

def hex_to_rgb(color_hex):

    if not color_hex:
        return None

    color_hex = (
        str(color_hex)
        .strip()
        .lstrip("#")
    )

    if len(color_hex) == 3:

        color_hex = "".join(
            char * 2
            for char in color_hex
        )

    if len(color_hex) != 6:
        return None

    try:

        r = int(color_hex[0:2], 16)
        g = int(color_hex[2:4], 16)
        b = int(color_hex[4:6], 16)

        return (r, g, b)

    except ValueError:

        return None


# ============================================================
# RGB -> LAB
# ============================================================

def rgb_to_lab(rgb):

    lab = lipstick_rgb_to_lab(
        rgb
    )

    return tuple(
        float(value)
        for value in lab
    )


# ============================================================
# LAB -> Hue
# ============================================================

def lab_to_hue(lab):

    _, a, b = lab

    hue = (
        degrees(
            atan2(b, a)
        )
        % 360
    )

    return round(
        float(hue),
        2
    )


# ============================================================
# Validate Category
# ============================================================

def normalize_category(category):

    category = (
        str(category)
        .strip()
        .lower()
    )

    if category not in SUPPORTED_CATEGORIES:

        raise ValueError(
            "category 目前只支援 "
            "'lipstick' 或 'blush'"
        )

    return category


# ============================================================
# Lipstick Extraction
# ============================================================

def extract_lipstick(image_path):

    image_path = str(image_path)

    # --------------------------------------------------------
    # Check File
    # --------------------------------------------------------

    if not os.path.exists(image_path):

        raise FileNotFoundError(
            f"Image not found: {image_path}"
        )

    # --------------------------------------------------------
    # Read Image
    # --------------------------------------------------------

    image = lipstick_imread(
        image_path
    )

    if image is None:

        raise ValueError(
            "無法讀取口紅圖片"
        )

    # --------------------------------------------------------
    # ROI
    # --------------------------------------------------------

    roi = get_color_roi(
        image
    )

    if (
        roi is None
        or roi.size == 0
    ):

        raise ValueError(
            "無法取得口紅 ROI"
        )

    # --------------------------------------------------------
    # Representative Color
    # --------------------------------------------------------

    rgb, mask = (
        extract_lipstick_color(
            roi
        )
    )

    if rgb is None:

        raise ValueError(
            "無法取得口紅代表色"
        )

    # --------------------------------------------------------
    # RGB -> LAB
    # --------------------------------------------------------

    lab = lipstick_rgb_to_lab(
        rgb
    )

    rgb = tuple(
        int(value)
        for value in rgb
    )

    lab = tuple(
        float(value)
        for value in lab
    )

    return {
        "rgb": rgb,
        "lab": lab
    }


# ============================================================
# Blush Extraction
# ============================================================

def extract_blush(image_path):

    image_path = str(image_path)

    # --------------------------------------------------------
    # Check File
    # --------------------------------------------------------

    if not os.path.exists(image_path):

        raise FileNotFoundError(
            f"Image not found: {image_path}"
        )

    # --------------------------------------------------------
    # Read Image
    # --------------------------------------------------------

    image = blush_imread(
        image_path
    )

    if image is None:

        raise ValueError(
            "無法讀取腮紅圖片"
        )

    # --------------------------------------------------------
    # Guide / ROI
    # --------------------------------------------------------

    guide, roi, roi_coords = (
        get_guide_and_roi(
            image
        )
    )

    if (
        roi is None
        or roi.size == 0
    ):

        raise ValueError(
            "無法取得腮紅 ROI"
        )

    # --------------------------------------------------------
    # Skin Reference
    # --------------------------------------------------------

    skin_bgr, skin_mask = (
        get_skin_reference(
            guide,
            roi_coords
        )
    )

    if skin_bgr is None:

        raise ValueError(
            "無法取得 Skin Reference"
        )

    # --------------------------------------------------------
    # Candidate Mask
    # --------------------------------------------------------

    candidate_mask = (
        create_candidate_mask(
            roi,
            skin_bgr
        )
    )

    # --------------------------------------------------------
    # Representative Color
    # --------------------------------------------------------

    rgb, final_mask = (
        extract_blush_color(
            roi,
            candidate_mask,
            skin_bgr
        )
    )

    if rgb is None:

        raise ValueError(
            "無法取得腮紅代表色"
        )

    # --------------------------------------------------------
    # RGB -> LAB
    # --------------------------------------------------------

    lab = blush_rgb_to_lab(
        rgb
    )

    rgb = tuple(
        int(value)
        for value in rgb
    )

    lab = tuple(
        float(value)
        for value in lab
    )

    # --------------------------------------------------------
    # Skin RGB
    # --------------------------------------------------------

    skin_rgb = (
        int(skin_bgr[2]),
        int(skin_bgr[1]),
        int(skin_bgr[0])
    )

    return {
        "rgb": rgb,
        "lab": lab,
        "skin_rgb": skin_rgb
    }


# ============================================================
# Extract Color Only
#
# 給商品新增 / 更新時使用
#
# 不查相似色
# 不讀 CSV
# ============================================================

def extract_color(
    image_path,
    category
):

    category = normalize_category(
        category
    )

    image_path = Path(
        image_path
    )

    if not image_path.exists():

        raise FileNotFoundError(
            f"Image not found: {image_path}"
        )

    # --------------------------------------------------------
    # Lipstick
    # --------------------------------------------------------

    if category == "lipstick":

        color_result = (
            extract_lipstick(
                image_path
            )
        )

    # --------------------------------------------------------
    # Blush
    # --------------------------------------------------------

    else:

        color_result = (
            extract_blush(
                image_path
            )
        )

    rgb = color_result[
        "rgb"
    ]

    lab = color_result[
        "lab"
    ]

    result = {

        "success": True,

        "category": category,

        "color": {

            "color_hex": (
                rgb_to_hex(
                    rgb
                )
            ),

            "rgb": [
                int(value)
                for value in rgb
            ],

            "lab": [
                round(
                    float(value),
                    2
                )
                for value in lab
            ],

            "hue": (
                lab_to_hue(
                    lab
                )
            )
        }
    }

    # --------------------------------------------------------
    # Blush Skin Reference
    # --------------------------------------------------------

    if (
        category == "blush"
        and "skin_rgb" in color_result
    ):

        skin_rgb = (
            color_result[
                "skin_rgb"
            ]
        )

        result[
            "skin_reference"
        ] = {

            "color_hex": (
                rgb_to_hex(
                    skin_rgb
                )
            ),

            "rgb": [
                int(value)
                for value in skin_rgb
            ]
        }

    return result


# ============================================================
# Normalize Product Data
#
# 支援：
# 1. 已有 rgb + lab -> 直接使用
# 2. 只有 color_hex -> HEX -> RGB -> LAB
#
# 同時保留前端顯示需要的商品資訊
# ============================================================

def normalize_product_data(
    product_data
):

    normalized = []

    for item in product_data:

        product_id = (
            item.get("product_id")
            or item.get("_id")
        )

        if not product_id:
            continue

        product_id = str(product_id)

        category = (
            item.get("category")
            or ""
        )

        brand = (
            item.get("brand")
            or ""
        )

        product_name = (
            item.get("product_name")
            or ""
        )

        shade = (
            item.get("shade")
            or ""
        )

        image_url = (
            item.get("image_url")
            or ""
        )

        color_hex = (
            item.get("color_hex")
            or ""
        )

        rgb = item.get("rgb")
        lab = item.get("lab")

        if rgb is not None:

            try:

                rgb = tuple(
                    int(value)
                    for value in rgb
                )

                if len(rgb) != 3:
                    rgb = None

            except (TypeError, ValueError):

                rgb = None

        if (
            rgb is None
            and color_hex
        ):

            rgb = hex_to_rgb(
                color_hex
            )

        if rgb is None:
            continue

        if lab is not None:

            try:

                lab = tuple(
                    float(value)
                    for value in lab
                )

                if len(lab) != 3:
                    lab = None

            except (TypeError, ValueError):

                lab = None

        if lab is None:

            lab = rgb_to_lab(
                rgb
            )

        color_hex = rgb_to_hex(
            rgb
        )

        category = (
            str(category)
            .strip()
            .lower()
        )

        normalized.append({

            "product_id": product_id,
            "category": category,
            "brand": str(brand),
            "product_name": str(product_name),
            "shade": str(shade),
            "image_url": str(image_url),
            "color_hex": color_hex,
            "rgb": rgb,
            "lab": lab
        })

    return normalized


# ============================================================
# Find Similar Products
#
# product_data 由 MongoDB / 後端提供
# 支援 rgb/lab 或 color_hex
# ============================================================

def find_similar_products(
    query_color,
    product_data,
    category,
    query_product_id=None,
    top_k=TOP_K
):

    category = normalize_category(
        category
    )

    query_lab = tuple(
        float(value)
        for value in query_color["lab"]
    )

    data = normalize_product_data(
        product_data
    )

    results = []

    for item in data:

        if (
            query_product_id
            and item["product_id"]
            == str(query_product_id)
        ):
            continue

        if (
            item["category"]
            and item["category"]
            != category
        ):
            continue

        delta_e = delta_e_2000(
            query_lab,
            item["lab"]
        )

        hue_diff = hue_difference(
            query_lab,
            item["lab"]
        )

        score = hybrid_score(
            delta_e,
            hue_diff
        )

        if (
            delta_e <= MAX_DELTA_E
            and hue_diff <= MAX_HUE_DIFF
        ):

            results.append({

                "product_id": item["product_id"],
                "brand": item["brand"],
                "product_name": item["product_name"],
                "shade": item["shade"],
                "image_url": item["image_url"],

                "color_hex": item["color_hex"],

                "rgb": [
                    int(value)
                    for value in item["rgb"]
                ],

                "lab": [
                    round(float(value), 2)
                    for value in item["lab"]
                ],

                "hue": lab_to_hue(
                    item["lab"]
                ),

                "delta_e": round(
                    float(delta_e),
                    4
                ),

                "hue_difference": round(
                    float(hue_diff),
                    4
                ),

                "score": round(
                    float(score),
                    6
                )
            })

    results.sort(
        key=lambda item: item["score"]
    )

    return results[:top_k]


# ============================================================
# Full Analyze
#
# 取色 + 後端 DB 商品相似色
# ============================================================

def analyze_color(
    image_path,
    category,
    product_data=None,
    query_product_id=None
):

    # ========================================================
    # Step 1：取色
    # ========================================================

    result = extract_color(
        image_path,
        category
    )

    # ========================================================
    # Step 2：如果後端沒有提供商品資料
    # 就只回傳取色結果
    # ========================================================

    if product_data is None:

        result[
            "similar_products"
        ] = []

        return result

    # ========================================================
    # Step 3：從後端提供的商品資料找相似色
    # ========================================================

    similar_products = (
        find_similar_products(
            query_color=result[
                "color"
            ],
            product_data=product_data,
            category=category,
            query_product_id=query_product_id
        )
    )

    result[
        "similar_products"
    ] = (
        similar_products
    )

    return result


# ============================================================
# Test
# ============================================================

def main():

    # ========================================================
    # 模擬後端資料庫資料
    # ========================================================

    product_data = [

        {
            "product_id": "lipstick_01",
            "category": "lipstick",
            "brand": "Demo Brand",
            "product_name": "Demo Lipstick 01",
            "shade": "01",
            "image_url": "",
            "color_hex": "#904A4C"
        },

        {
            "product_id": "lipstick_08",
            "category": "lipstick",
            "brand": "Demo Brand",
            "product_name": "Demo Lipstick 08",
            "shade": "08",
            "image_url": "",
            "color_hex": "#A05F5D"
        },

        {
            "product_id": "blush_03",
            "category": "blush",
            "brand": "Demo Brand",
            "product_name": "Demo Blush 03",
            "shade": "03",
            "image_url": "",
            "color_hex": "#9D7B6F"
        },

        {
            "product_id": "blush_07",
            "category": "blush",
            "brand": "Demo Brand",
            "product_name": "Demo Blush 07",
            "shade": "07",
            "image_url": "",
            "color_hex": "#9F7E74"
        },

        {
            "product_id": "blush_08",
            "category": "blush",
            "brand": "Demo Brand",
            "product_name": "Demo Blush 08",
            "shade": "08",
            "image_url": "",
            "color_hex": "#94776C"
        }
    ]

    # ========================================================
    # Lipstick Test
    # ========================================================

    lipstick_image = (
        PROJECT_ROOT
        / "Color"
        / "data"
        / "processed"
        / "lipstick"
        / "lipstick_01.jpg"
    )

    print()
    print("=" * 70)
    print("LIPSTICK TEST")
    print("=" * 70)

    lipstick_result = (
        analyze_color(
            image_path=lipstick_image,
            category="lipstick",
            product_data=product_data,
            query_product_id="lipstick_01"
        )
    )

    print(
        json.dumps(
            lipstick_result,
            ensure_ascii=False,
            indent=2
        )
    )

    # ========================================================
    # Blush Test
    # ========================================================

    blush_image = (
        PROJECT_ROOT
        / "Color"
        / "data"
        / "processed"
        / "blush"
        / "blush_01.jpg"
    )

    print()
    print("=" * 70)
    print("BLUSH TEST")
    print("=" * 70)

    blush_result = (
        analyze_color(
            image_path=blush_image,
            category="blush",
            product_data=product_data,
            query_product_id="blush_01"
        )
    )

    print(
        json.dumps(
            blush_result,
            ensure_ascii=False,
            indent=2
        )
    )


# ============================================================
# Run
# ============================================================

if __name__ == "__main__":
    main()  