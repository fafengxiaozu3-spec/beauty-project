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
# Lipstick Similarity
# ============================================================

from Color.extraction.similarity_search_hybrid import (
    load_data as load_lipstick_data,
    find_similar_colors as find_lipstick_similar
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
# Blush Similarity
# ============================================================

from Color.extraction.blush_similarity_search_hybrid import (
    load_data as load_blush_data,
    find_similar_colors as find_blush_similar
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
        f"#{r:02X}"
        f"{g:02X}"
        f"{b:02X}"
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
# Lipstick Analysis
# ============================================================

def analyze_lipstick(image_path):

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

    # --------------------------------------------------------
    # Convert To Python Native Type
    # --------------------------------------------------------

    rgb = tuple(
        int(value)
        for value in rgb
    )

    lab = tuple(
        float(value)
        for value in lab
    )

    # --------------------------------------------------------
    # Result
    # --------------------------------------------------------

    return {
        "rgb": rgb,
        "lab": lab
    }


# ============================================================
# Blush Analysis
# ============================================================

def analyze_blush(image_path):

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

    # --------------------------------------------------------
    # Convert To Python Native Type
    # --------------------------------------------------------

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

    # --------------------------------------------------------
    # Result
    # --------------------------------------------------------

    return {
        "rgb": rgb,
        "lab": lab,
        "skin_rgb": skin_rgb
    }


# ============================================================
# Similarity Search
# ============================================================

def search_similar_colors(
    rgb,
    lab,
    category,
    query_product_id=None
):

    # ========================================================
    # Query
    # ========================================================

    query = {
        "product_id": (
            query_product_id
            if query_product_id
            else "__query__"
        ),

        "rgb": rgb,
        "lab": lab
    }

    # ========================================================
    # Lipstick
    # ========================================================

    if category == "lipstick":

        data = load_lipstick_data()

        results = (
            find_lipstick_similar(
                query,
                data
            )
        )

    # ========================================================
    # Blush
    # ========================================================

    elif category == "blush":

        data = load_blush_data()

        results = (
            find_blush_similar(
                query,
                data
            )
        )

    # ========================================================
    # Unsupported
    # ========================================================

    else:

        raise ValueError(
            f"Unsupported category: {category}"
        )

    # ========================================================
    # 建立商品資料索引
    #
    # blush similarity 回傳本身沒有 rgb / lab
    # 所以從原始資料補回來
    # ========================================================

    data_map = {
        item["product_id"]: item
        for item in data
    }

    # ========================================================
    # TOP K
    # ========================================================

    results = results[:TOP_K]

    formatted_results = []

    # ========================================================
    # Format Result
    # ========================================================

    for item in results:

        product_id = (
            item["product_id"]
        )

        product_data = (
            data_map.get(
                product_id,
                {}
            )
        )

        item_rgb = (
            product_data.get(
                "rgb",
                ()
            )
        )

        item_lab = (
            product_data.get(
                "lab",
                ()
            )
        )

        item_color_hex = (
            rgb_to_hex(
                item_rgb
            )
            if item_rgb
            else ""
        )

        item_hue = (
            lab_to_hue(
                item_lab
            )
            if item_lab
            else None
        )

        formatted_results.append({

            "product_id": (
                product_id
            ),

            "color_hex": (
                item_color_hex
            ),

            "rgb": [
                int(value)
                for value in item_rgb
            ],

            "lab": [
                round(
                    float(value),
                    2
                )
                for value in item_lab
            ],

            "hue": (
                item_hue
            ),

            "delta_e": round(
                float(
                    item["delta_e"]
                ),
                4
            ),

            "hue_difference": round(
                float(
                    item["hue_diff"]
                ),
                4
            ),

            "score": round(
                float(
                    item["score"]
                ),
                6
            )
        })

    return formatted_results


# ============================================================
# Main Color Analysis
# ============================================================

def analyze_color(
    image_path,
    category
):

    # ========================================================
    # Normalize Category
    # ========================================================

    category = (
        str(category)
        .strip()
        .lower()
    )

    # ========================================================
    # Validate Category
    # ========================================================

    if category not in SUPPORTED_CATEGORIES:

        raise ValueError(
            "category 目前只支援 "
            "'lipstick' 或 'blush'"
        )

    # ========================================================
    # Check Image
    # ========================================================

    image_path = Path(
        image_path
    )

    if not image_path.exists():

        raise FileNotFoundError(
            f"Image not found: {image_path}"
        )

    # ========================================================
    # Extract Color
    # ========================================================

    if category == "lipstick":

        color_result = (
            analyze_lipstick(
                image_path
            )
        )

    else:

        color_result = (
            analyze_blush(
                image_path
            )
        )

    # ========================================================
    # RGB / LAB
    # ========================================================

    rgb = color_result[
        "rgb"
    ]

    lab = color_result[
        "lab"
    ]

    # ========================================================
    # HEX / Hue
    # ========================================================

    color_hex = rgb_to_hex(
        rgb
    )

    hue = lab_to_hue(
        lab
    )

    # ========================================================
    # Product ID
    #
    # lipstick_01.jpg
    # ->
    # lipstick_01
    #
    # 用來排除 similarity 裡的自己
    # ========================================================

    query_product_id = (
        image_path.stem
    )

    # ========================================================
    # Similarity Search
    # ========================================================

    similar_products = (
        search_similar_colors(
            rgb,
            lab,
            category,
            query_product_id
        )
    )

    # ========================================================
    # Final Result
    # ========================================================

    result = {

        "success": True,

        "category": category,

        "color": {

            "color_hex": (
                color_hex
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
                hue
            )
        },

        "similar_products": (
            similar_products
        )
    }

    # ========================================================
    # Blush Skin Reference
    # ========================================================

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
# Test Lipstick
# ============================================================

def test_lipstick():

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

    result = analyze_color(
        lipstick_image,
        "lipstick"
    )

    print(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2
        )
    )


# ============================================================
# Test Blush
# ============================================================

def test_blush():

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

    result = analyze_color(
        blush_image,
        "blush"
    )

    print(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=2
        )
    )


# ============================================================
# Main
# ============================================================

def main():

    # --------------------------------------------------------
    # Lipstick
    # --------------------------------------------------------

    test_lipstick()

    # --------------------------------------------------------
    # Blush
    # --------------------------------------------------------

    test_blush()


# ============================================================
# Run
# ============================================================

if __name__ == "__main__":
    main()