import { useState, useEffect } from "react";
import Cropper from "react-easy-crop";
import Sidebar from "../components/Sidebar";
import Header from "../components/Header";
import { initLiff } from "../services/liff";
function Skincare() {
  const [menuOpen, setMenuOpen] = useState(false);

  const [products, setProducts] = useState([]);
  const [loadingProducts, setLoadingProducts] = useState(true);

  const [showForm, setShowForm] = useState(false);
  
  // 商品照片
  const [selectedImage, setSelectedImage] = useState(null);
  const [imagePreview, setImagePreview] = useState("");
  const [removeImage, setRemoveImage] = useState(false);

  // 照片剪裁
  const [showCrop, setShowCrop] = useState(false);
  const [cropImage, setCropImage] = useState("");
  const [crop, setCrop] = useState({ x: 0, y: 0 });
  const [zoom, setZoom] = useState(1);
  const [croppedAreaPixels, setCroppedAreaPixels] = useState(null);

  // 詳細資料
  const [showDetail, setShowDetail] = useState(false);
  const [selectedProduct, setSelectedProduct] = useState(null);

  // 刪除確認視窗
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);

  // 編輯模式
  const [editMode, setEditMode] = useState(false);

  // 搜尋
  const [showSearch, setShowSearch] = useState(false);
  const [searchText, setSearchText] = useState("");

  const [form, setForm] = useState({
    product_name: "",
    brand: "",
    category: "",
    manufacture_date: "",
    expire_months: "",
    expire_date: ""
  });

  const [dateMode, setDateMode] = useState("manufacture");

  // =========================
  // OCR 商品資訊辨識
  // =========================
  const [showOcr, setShowOcr] = useState(false);
  const [ocrFrontImage, setOcrFrontImage] = useState(null);
  const [ocrLabelImage, setOcrLabelImage] = useState(null);
  const [analyzingProduct, setAnalyzingProduct] = useState(false);
  const [ocrError, setOcrError] = useState("");

  const [ocrFrontPreview, setOcrFrontPreview] = useState("");
  const [ocrLabelPreview, setOcrLabelPreview] = useState("");

  // =========================
  // OCR 正面照片預覽
  // =========================
  useEffect(() => {
    if (!ocrFrontImage) {
      setOcrFrontPreview("");
      return;
    }

    const url = URL.createObjectURL(ocrFrontImage);
    setOcrFrontPreview(url);

    return () => URL.revokeObjectURL(url);
  }, [ocrFrontImage]);

  // =========================
  // OCR 背面照片預覽
  // =========================
  useEffect(() => {
    if (!ocrLabelImage) {
      setOcrLabelPreview("");
      return;
    }

    const url = URL.createObjectURL(ocrLabelImage);
    setOcrLabelPreview(url);

    return () => URL.revokeObjectURL(url);
  }, [ocrLabelImage]);

  function toggleMenu() {
    setMenuOpen((prev) => !prev);
  }

  // =========================
  // 重設表單
  // =========================

  function resetForm() {
    setEditMode(false);

    setForm({
      product_name: "",
      brand: "",
      category: "",
      manufacture_date: "",
      expire_months: "",
      expire_date: ""
    });

    if (imagePreview.startsWith("blob:")) {
      URL.revokeObjectURL(imagePreview);
    }

    setSelectedImage(null);
    setImagePreview("");
    setRemoveImage(false);

    setShowCrop(false);
    setCropImage("");
    setCrop({ x: 0, y: 0 });
    setZoom(1);
    setCroppedAreaPixels(null);

    setDateMode("manufacture");
  }

  // =========================
// 開啟 OCR 商品資訊掃描
// =========================
function openOcr() {
  setOcrFrontImage(null);
  setOcrLabelImage(null);
  setOcrError("");
  setShowOcr(true);
}

function closeOcr() {
  if (analyzingProduct) return;

  setShowOcr(false);
  setOcrFrontImage(null);
  setOcrLabelImage(null);
  setOcrError("");
}

// =========================
// OCR 圖片檢查
// =========================
function handleOcrImage(e, type) {
  const file = e.target.files?.[0];
  e.target.value = "";

  if (!file) return;

  if (!file.type.startsWith("image/")) {
    setOcrError("請選擇圖片檔案");
    return;
  }

  if (file.size > 10 * 1024 * 1024) {
    setOcrError("單張圖片不能超過 10 MB");
    return;
  }

  setOcrError("");

  if (type === "front") {
    setOcrFrontImage(file);
  } else {
    setOcrLabelImage(file);
  }
}

// =========================
// OCR 商品資訊辨識
// =========================
async function analyzeProductInfo() {
  if (analyzingProduct) return;

  if (!ocrFrontImage && !ocrLabelImage) {
    setOcrError("請至少上傳一張商品照片");
    return;
  }

  setAnalyzingProduct(true);
  setOcrError("");

  try {
    const formData = new FormData();

    // 告訴後端目前辨識的是保養品
    formData.append("product_type", "skincare");

    if (ocrFrontImage) {
      formData.append("front_image", ocrFrontImage);
    }

    if (ocrLabelImage) {
      formData.append("label_image", ocrLabelImage);
    }

    const response = await fetch(
      "https://mybeautystudio-backend.onrender.com/api/analyze-product",
      {
        method: "POST",
        body: formData
      }
    );

    const result = await response.json();

    if (
      !response.ok ||
      !result.success ||
      !result.product
    ) {
      throw new Error(
        result.message ||
        result.error ||
        "商品資訊辨識失敗"
      );
    }

    const product = result.product;

    // 取得保養品下拉選單支援的分類
    const validCategories = Array.from(
      document.querySelectorAll(
        '.popup select[name="category"] option'
      )
    )
      .map((option) => option.value)
      .filter(Boolean);

    const recognizedCategory =
      typeof product.category === "string"
        ? product.category.trim()
        : "";

    const category = validCategories.includes(
      recognizedCategory
    )
      ? recognizedCategory
      : "";

    // 判斷日期輸入模式
    let nextDateMode = "manufacture";

    if (product.date_mode === "direct") {
      nextDateMode = "direct";
    } else if (
      product.date_mode === "manufacture" ||
      product.date_mode === "calculate"
    ) {
      nextDateMode = "manufacture";
    } else if (
      product.expire_date &&
      !product.manufacture_date
    ) {
      nextDateMode = "direct";
    }

    // 將辨識結果填入保養品表單
    setForm((prev) => ({
      ...prev,
      brand: product.brand || prev.brand,
      product_name:
        product.product_name || prev.product_name,
      category: category || prev.category,
      manufacture_date:
        product.manufacture_date || "",
      expire_months:
        product.expire_months ?? "",
      expire_date:
        product.expire_date || ""
    }));

    setDateMode(nextDateMode);

    // 關閉 OCR 視窗
    setShowOcr(false);
    setOcrFrontImage(null);
    setOcrLabelImage(null);

  } catch (error) {
    console.error("OCR 商品辨識失敗：", error);

    setOcrError(
      error.message || "商品資訊辨識失敗，請重試"
    );

  } finally {
    setAnalyzingProduct(false);
  }
}



  // =========================
  // 取得保養品
  // =========================

  useEffect(() => {
    async function start() {
      const profile = await initLiff();

      if (!profile) return;

      loadProducts(profile.userId);
    }

    start();
  }, []);

  // =========================
  // 控制背景不能滑動
  // =========================

  useEffect(() => {
    if (showForm || showDetail) {
      document.body.style.overflow = "hidden";
    } else {
      document.body.style.overflow = "";
    }

    return () => {
      document.body.style.overflow = "";
    };
  }, [showForm, showDetail]);

  // =========================
  // 取得產品
  // =========================

  async function loadProducts(userId) {
    setLoadingProducts(true);

    try {
      const res = await fetch(
        `https://mybeautystudio-backend.onrender.com/api/products?user_id=${userId}&product_type=skincare`
      );

      const data = await res.json();

      setProducts(data);
    } catch (err) {
      console.log(err);
    } finally {
      setLoadingProducts(false);
    }
  }

  // =========================
  // 表單輸入
  // =========================

  function handleChange(e) {
    setForm({
      ...form,
      [e.target.name]: e.target.value
    });
  }

  
  // =========================
  // 選擇商品照片
  // =========================
  function handleImageChange(e) {
    const file = e.target.files?.[0];

    if (!file) return;

    if (!file.type.startsWith("image/")) {
      alert("請選擇圖片檔案");
      e.target.value = "";
      return;
    }

    if (file.size > 10 * 1024 * 1024) {
      alert("圖片大小不能超過 10 MB");
      e.target.value = "";
      return;
    }

    const reader = new FileReader();

    reader.onload = () => {
      setCropImage(reader.result);
      setCrop({ x: 0, y: 0 });
      setZoom(1);
      setCroppedAreaPixels(null);
      setShowCrop(true);
    };

    reader.readAsDataURL(file);

    e.target.value = "";
  }

  // =========================
  // 產生剪裁後的正方形照片
  // =========================
  async function getCroppedImage(imageSrc, pixelCrop) {
    const image = new Image();
    image.src = imageSrc;

    await new Promise((resolve, reject) => {
      image.onload = resolve;
      image.onerror = reject;
    });

    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d");

    if (!ctx) {
      throw new Error("無法建立圖片剪裁畫布");
    }

    canvas.width = 600;
    canvas.height = 600;

    ctx.drawImage(
      image,
      pixelCrop.x,
      pixelCrop.y,
      pixelCrop.width,
      pixelCrop.height,
      0,
      0,
      600,
      600
    );

    const blob = await new Promise((resolve) => {
      canvas.toBlob(resolve, "image/jpeg", 0.9);
    });

    if (!blob) {
      throw new Error("照片剪裁失敗");
    }

    return new File(
      [blob],
      "product-photo.jpg",
      { type: "image/jpeg" }
    );
  }

  // =========================
  // 確認剪裁
  // =========================
  async function confirmCrop() {
    if (!cropImage || !croppedAreaPixels) return;

    try {
      const croppedFile = await getCroppedImage(
        cropImage,
        croppedAreaPixels
      );

      setSelectedImage(croppedFile);

      const previewUrl = URL.createObjectURL(croppedFile);

      if (imagePreview.startsWith("blob:")) {
        URL.revokeObjectURL(imagePreview);
      }

      setImagePreview(previewUrl);

      setShowCrop(false);
      setCropImage("");
      setCroppedAreaPixels(null);

    } catch (err) {
      console.error("剪裁照片失敗：", err);
      alert("照片剪裁失敗，請重新選擇圖片");
    }
  }

  // =========================
  // 新增保養品
  // =========================
  async function createProduct() {
    try {
      const userId = localStorage.getItem("lineUserId");

      if (!userId) {
        alert("無法取得使用者資料，請重新開啟頁面");
        return;
      }

      let imageUrl = "";

      // 1. 上傳剪裁後的照片
      if (selectedImage) {
        const imageData = new FormData();
        imageData.append("image", selectedImage);

        const uploadRes = await fetch(
          "https://mybeautystudio-backend.onrender.com/api/upload-image",
          {
            method: "POST",
            body: imageData
          }
        );

        if (!uploadRes.ok) {
          throw new Error("照片上傳失敗");
        }

        const uploadData = await uploadRes.json();

        if (!uploadData.image_url) {
          throw new Error("後端沒有回傳圖片網址");
        }

        imageUrl = uploadData.image_url;
      }

      // 2. 儲存保養品資料與照片網址
      const productRes = await fetch(
        "https://mybeautystudio-backend.onrender.com/api/products",
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            user_id: userId,
            product_type: "skincare",
            product_name: form.product_name,
            brand: form.brand,
            category: form.category,
            date_mode: dateMode,

            manufacture_date:
              dateMode === "manufacture"
                ? form.manufacture_date
                : null,

            expire_months:
              dateMode === "manufacture" && form.expire_months
                ? Number(form.expire_months)
                : null,

            expire_date:
              dateMode === "direct"
                ? form.expire_date
                : null,

            image_url: imageUrl
          })
        }
      );

      if (!productRes.ok) {
        const errorText = await productRes.text();
        console.error("新增保養品失敗：", errorText);
        throw new Error("保養品資料儲存失敗");
      }

      setShowForm(false);
      resetForm();

      await loadProducts(userId);

    } catch (err) {
      console.error("新增保養品失敗：", err);
      alert(err.message || "新增失敗，請稍後再試");
    }
  }


  // =========================
  // 刪除產品
  // =========================

  async function deleteProduct() {
    if (!selectedProduct) return;

    try {
      await fetch(
        `https://mybeautystudio-backend.onrender.com/api/products/${selectedProduct.id}`,
        {
          method: "DELETE"
        }
      );

      const userId = localStorage.getItem("lineUserId");

      await loadProducts(userId);

      setShowDetail(false);
      setSelectedProduct(null);
      setShowDeleteConfirm(false);
    } catch (err) {
      console.log(err);
    }
  }

  
  // =========================
  // 更新產品
  // =========================
  async function updateProduct() {
    if (!selectedProduct) return;

    try {
      // 預設保留原本照片
      let imageUrl = selectedProduct.image_url || "";

      // 如果使用者移除照片
      if (removeImage) {
        imageUrl = "";
      }

      // 如果使用者選擇新照片，先上傳
      if (selectedImage) {
        const imageData = new FormData();
        imageData.append("image", selectedImage);

        const uploadRes = await fetch(
          "https://mybeautystudio-backend.onrender.com/api/upload-image",
          {
            method: "POST",
            body: imageData
          }
        );

        if (!uploadRes.ok) {
          throw new Error("照片上傳失敗");
        }

        const uploadData = await uploadRes.json();

        if (!uploadData.image_url) {
          throw new Error("後端沒有回傳圖片網址");
        }

        imageUrl = uploadData.image_url;
      }

      // 更新保養品資料
      const productRes = await fetch(
        `https://mybeautystudio-backend.onrender.com/api/products/${selectedProduct.id}`,
        {
          method: "PATCH",
          headers: {
            "Content-Type": "application/json"
          },
          body: JSON.stringify({
            product_type: "skincare",

            product_name: form.product_name,
            brand: form.brand,
            category: form.category,

            date_mode: dateMode,

            manufacture_date:
              dateMode === "manufacture"
                ? form.manufacture_date
                : null,

            expire_months:
              dateMode === "manufacture" && form.expire_months
                ? Number(form.expire_months)
                : null,

            expire_date:
              dateMode === "direct"
                ? form.expire_date
                : null,

            image_url: imageUrl
          })
        }
      );

      if (!productRes.ok) {
        throw new Error("更新保養品失敗");
      }

      const userId = localStorage.getItem("lineUserId");

      await loadProducts(userId);

      setEditMode(false);
      setShowForm(false);
      setShowDetail(false);
      setSelectedProduct(null);
      resetForm();

    } catch (err) {
      console.error("更新保養品失敗：", err);
      alert(err.message || "更新失敗，請稍後再試");
    }
  }


  // =========================
  // 搜尋
  // =========================

  const filteredProducts = products.filter((item) => {
    const keyword = searchText.toLowerCase();

    return (
      (item.product_name || "")
        .toLowerCase()
        .includes(keyword) ||

      (item.brand || "")
        .toLowerCase()
        .includes(keyword) ||

      (item.category || "")
        .toLowerCase()
        .includes(keyword)
    );
  });

  // =========================
  // 關閉搜尋
  // =========================

  function closeSearch() {
    setSearchText("");
    setShowSearch(false);
  }

  return (
    <div className="layout">

      <Sidebar
        active="skincare"
        menuOpen={menuOpen}
        toggleMenu={toggleMenu}
      />

      <div
        className="main"
        onClick={() => {
          if (showSearch) {
            closeSearch();
          }
        }}
      >

        {/* =========================
            Header
        ========================= */}

        <Header
          title="我的保養品🧴"
          toggleMenu={toggleMenu}
          showSearchButton={true}
        >

          {!showSearch ? (

            <button
              className="search-btn"
              onClick={(e) => {
                e.stopPropagation();
                setShowSearch(true);
              }}
            >
              <svg
                viewBox="0 0 24 24"
                width="22"
                height="22"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <circle
                  cx="11"
                  cy="11"
                  r="7"
                />

                <line
                  x1="16.65"
                  y1="16.65"
                  x2="21"
                  y2="21"
                />
              </svg>
            </button>

          ) : (

            <div
              className="search-bar"
              onClick={(e) => e.stopPropagation()}
            >

              <input
                autoFocus
                placeholder="搜尋品牌、分類、產品..."
                value={searchText}
                onChange={(e) =>
                  setSearchText(e.target.value)
                }
              />

              <button
                className="search-close"
                onClick={closeSearch}
              >
                ✕
              </button>

            </div>

          )}

        </Header>


        {/* =========================
            商品 Loading
        ========================= */}

        {loadingProducts ? (

          <div className="product-loading">

            <div className="loading-circle"></div>

            <p>
              正在取得你的保養品資料...
            </p>

          </div>

        ) : (

          /* =========================
             商品列表
          ========================= */

          <div className="cosmetics-list">

            {filteredProducts.length === 0 ? (

              <div className="shopping-empty">
                {searchText
                  ? "找不到符合的保養品❌"
                  : "目前還沒有保養品😭"}
              </div>

            ) : (

              filteredProducts.map((item) => (
                <div
                  key={item.id}
                  className="cosmetic-card"
                  onClick={() => {
                    setSelectedProduct(item);
                    setShowDetail(true);
                  }}
                >
                  <div className="cosmetic-photo">
                    {item.image_url ? (
                      <img
                        src={item.image_url}
                        alt={item.product_name}
                      />
                    ) : (
                      <span>🧴</span>
                    )}
                  </div>

                  <div className="cosmetic-info">
                    <p className="cosmetic-brand">
                      {item.brand || "未填品牌"}
                    </p>

                    <p className="cosmetic-name">
                      {item.product_name}
                    </p>

                    <p className="cosmetic-category">
                      {item.category || "未分類"}
                    </p>
                  </div>

                  <div className="cosmetic-arrow">
                    ›
                  </div>
                </div>
              ))

            )}

          </div>

        )}


        {/* =========================
            新增按鈕
        ========================= */}

        <button
          className="add-btn"
          onClick={() => {
            resetForm();
            setShowForm(true);
          }}
        >
          ＋
        </button>


        {/* =========================
            產品詳細資料
        ========================= */}

        {showDetail && selectedProduct && (

          <>

            <div
              className="product-detail-overlay"
              onClick={() => {
                setShowDetail(false);
                setSelectedProduct(null);
              }}
            />

            <div
              className="product-detail"
              onClick={(e) => e.stopPropagation()}
            >

              <button
                className="detail-close"
                onClick={() => {
                  setShowDetail(false);
                  setSelectedProduct(null);
                }}
              >
                ✕
              </button>


              <div className="detail-photo">
                {selectedProduct.image_url ? (
                  <img
                    src={selectedProduct.image_url}
                    alt={selectedProduct.product_name}
                  />
                ) : (
                  <span>📷</span>
                )}
              </div>


              <p className="detail-brand">
                {selectedProduct.brand}
              </p>

              <h2>
                {selectedProduct.product_name}
              </h2>


              <div className="detail-info">

                <div>
                  <span>分類</span>

                  <strong>
                    {selectedProduct.category || "-"}
                  </strong>
                </div>


                <div>
                  <span>製造日期</span>

                  <strong>
                    {selectedProduct.manufacture_date || "-"}
                  </strong>
                </div>


                <div>
                  <span>保存期限</span>

                  <strong>
                    {selectedProduct.expire_months
                      ? `${selectedProduct.expire_months} 個月`
                      : "-"}
                  </strong>
                </div>


                <div>
                  <span>有效期限</span>

                  <strong>
                    {selectedProduct.expire_date || "-"}
                  </strong>
                </div>

              </div>


              <div className="detail-actions">

                <button
                  className="edit-product-btn"
                  onClick={() => {

                    setForm({
                      product_name:
                        selectedProduct.product_name,

                      brand:
                        selectedProduct.brand,

                      category:
                        selectedProduct.category,

                      manufacture_date:
                        selectedProduct.manufacture_date || "",

                      expire_months:
                        selectedProduct.expire_months || "",

                      expire_date:
                        selectedProduct.expire_date || ""
                    });

                    setDateMode(
                      selectedProduct.date_mode ||
                      "manufacture"
                    );

                    // 帶入原本的產品照片
                    setSelectedImage(null);
                    setImagePreview(selectedProduct.image_url || "");

                    // 重設照片移除狀態
                    setRemoveImage(false);

                    setEditMode(true);

                    setShowDetail(false);

                    setShowForm(true);

                  }}
                >
                  <svg
                    width="20"
                    height="20"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                  >
                    <path d="m16 3 5 5L9 20l-6 1 1-6L16 3Z" />
                    <path d="m13 6 5 5" />
                  </svg>
                  編輯
                </button>


                <button
                  className="delete-product-btn"
                  onClick={() => setShowDeleteConfirm(true)}
                >
                  <svg
                    width="20"
                    height="20"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                  >
                    <path d="M3 6h18" />
                    <path d="M8 6V4h8v2" />
                    <path d="M19 6l-1 14H6L5 6" />
                    <path d="M10 10v6" />
                    <path d="M14 10v6" />
                  </svg>
                  刪除
                </button>

              </div>

            </div>

          </>

        )}
        {/* =========================
            刪除確認視窗
        ========================= */}

        {showDeleteConfirm && selectedProduct && (
          <div
            className="delete-confirm-overlay"
            onClick={() => setShowDeleteConfirm(false)}
          >
            <div
              className="delete-confirm-modal"
              onClick={(e) => e.stopPropagation()}
              role="alertdialog"
              aria-modal="true"
              aria-label="確認刪除商品"
            >
              <div className="delete-confirm-icon">
                <svg
                  width="28"
                  height="28"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M3 6h18" />
                  <path d="M8 6V4h8v2" />
                  <path d="M19 6l-1 14H6L5 6" />
                  <path d="M10 10v6" />
                  <path d="M14 10v6" />
                </svg>
              </div>

              <h3>確定要刪除商品嗎？</h3>

              <p className="delete-confirm-name">
                {selectedProduct.brand} {selectedProduct.product_name}
              </p>

              <p className="delete-confirm-hint">
                刪除後將無法復原。
              </p>

              <div className="delete-confirm-actions">
                <button
                  type="button"
                  className="delete-confirm-cancel"
                  onClick={() => setShowDeleteConfirm(false)}
                >
                  取消
                </button>

                <button
                  type="button"
                  className="delete-confirm-submit"
                  onClick={deleteProduct}
                >
                  確認刪除
                </button>
              </div>
            </div>
          </div>
        )}


        {/* =========================
            新增 / 編輯表單
        ========================= */}

        {showForm && (

          <>

            <div
              className="popup-overlay"
              onClick={() => {
                setShowForm(false);
                resetForm();
              }}
            />


            <div
              className="popup"
              onClick={(e) => e.stopPropagation()}
            >

            <div className="form-header">
              <h2>
                {editMode
                  ? "編輯保養品"
                  : "新增保養品"}
              </h2>

              <button
                type="button"
                className="form-close"
                onClick={() => {
                  setShowForm(false);
                  resetForm();
                }}
              >
                ✕
              </button>
            </div>

              {/* 照片上傳 */}

              <label
                className="photo-upload"
                htmlFor="skincare-image"
              >
                {imagePreview ? (
                  <img
                    src={imagePreview}
                    alt="保養品照片預覽"
                    className="photo-upload-preview"
                  />
                ) : (
                  <>
                    <div className="photo-upload-icon">
                      📷
                    </div>

                    <span>新增產品照片</span>
                    <small>點擊選擇圖片</small>
                  </>
                )}
              </label>

              <input
                id="skincare-image"
                type="file"
                accept="image/*"
                hidden
                onChange={handleImageChange}
              />

              {imagePreview && (
                <button
                  type="button"
                  className="photo-remove-btn"
                  onClick={() => {
                    if (imagePreview.startsWith("blob:")) {
                      URL.revokeObjectURL(imagePreview);
                    }

                    setSelectedImage(null);
                    setImagePreview("");
                    setRemoveImage(true);

                    const input = document.getElementById("skincare-image");
                    if (input) input.value = "";
                  }}
                >
                  移除照片
                </button>
              )}

              {/* 掃描辨識產品資訊 */}
              <div className="scan-section">
                <button
                  type="button"
                  className="scan-product-btn"
                  onClick={openOcr}
                >
                  <svg
                    className="scan-icon"
                    width="22"
                    height="22"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <path d="M4 8V5a1 1 0 0 1 1-1h3" />
                    <path d="M16 4h3a1 1 0 0 1 1 1v3" />
                    <path d="M20 16v3a1 1 0 0 1-1 1h-3" />
                    <path d="M8 20H5a1 1 0 0 1-1-1v-3" />
                    <path d="M4 12h16" />
                  </svg>
                  掃描自動輸入產品資訊
                </button>

                <p className="scan-hint">
                  拍攝產品包裝，自動填入下方資料
                </p>
              </div>

              <input
                name="product_name"
                value={form.product_name}
                placeholder="產品名稱"
                onChange={handleChange}
              />


              <input
                name="brand"
                value={form.brand}
                placeholder="品牌"
                onChange={handleChange}
              />


              <input
                name="category"
                value={form.category}
                placeholder="分類"
                onChange={handleChange}
              />


              <select
                value={dateMode}
                onChange={(e) =>
                  setDateMode(e.target.value)
                }
              >

                <option value="manufacture">
                  製造日期 + 保存期限
                </option>

                <option value="direct">
                  直接輸入有效日期
                </option>

              </select>


              {dateMode === "manufacture" ? (

                <>

                  <div className="date-input-wrapper">

                    <span
                      className={`date-placeholder ${
                        form.manufacture_date
                          ? "has-value"
                          : ""
                      }`}
                    >
                      {form.manufacture_date ||
                        "請輸入日期"}
                    </span>

                    <input
                      type="date"
                      name="manufacture_date"
                      value={form.manufacture_date}
                      onChange={handleChange}
                    />

                  </div>


                  <input
                    type="number"
                    name="expire_months"
                    value={form.expire_months}
                    placeholder="保存期限（月）"
                    onChange={handleChange}
                  />

                </>

              ) : (

                <div className="date-input-wrapper">

                  <span
                    className={`date-placeholder ${
                      form.expire_date
                        ? "has-value"
                        : ""
                    }`}
                  >
                    {form.expire_date ||
                      "請輸入日期"}
                  </span>

                  <input
                    type="date"
                    name="expire_date"
                    value={form.expire_date}
                    onChange={handleChange}
                  />

                </div>

              )}


              <button
                className="form-submit-btn"
                onClick={
                  editMode
                    ? updateProduct
                    : createProduct
                }
              >
                {editMode
                  ? "儲存修改"
                  : "新增產品"}
              </button>

            </div>

          </>

        )}

        {/* =========================
            OCR 商品資訊掃描視窗
        ========================= */}

        {showOcr && (
          <div className="ocr-overlay">
            <div className="ocr-modal">

              <div className="ocr-header">
                <h2>AI 掃描產品資訊</h2>

                <button
                  type="button"
                  className="ocr-close"
                  onClick={closeOcr}
                  disabled={analyzingProduct}
                >
                  ✕
                </button>
              </div>

              <p className="ocr-description">
                拍攝產品正面或背面標籤，自動辨識品牌、
                名稱、分類與效期資訊。
              </p>

              {/* 正面與背面照片 */}
              <div className="ocr-image-group">

                {/* 商品正面 */}
                <div className="ocr-image-item">
                  <input
                    id="ocr-front-image"
                    type="file"
                    accept="image/*"
                    onChange={(e) =>
                      handleOcrImage(e, "front")
                    }
                    disabled={analyzingProduct}
                    hidden
                  />

                  <label
                    htmlFor="ocr-front-image"
                    className="ocr-upload-box"
                  >
                    {ocrFrontImage ? (
                      <>
                        <img
                          src={ocrFrontPreview}
                          alt="商品正面預覽"
                          className="ocr-preview"
                        />
                        <span className="ocr-upload-overlay">
                          更換照片
                        </span>
                      </>
                    ) : (
                      <>
                        <svg
                          width="30"
                          height="30"
                          viewBox="0 0 24 24"
                          fill="none"
                          stroke="currentColor"
                          strokeWidth="1.7"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                        >
                          <rect
                            x="3"
                            y="3"
                            width="18"
                            height="18"
                            rx="3"
                          />
                          <circle cx="8.5" cy="8.5" r="1.5" />
                          <path d="m3 16 5-5 4 4 3-3 6 6" />
                        </svg>

                        <strong>商品正面</strong>
                        <span>點擊上傳</span>
                      </>
                    )}
                  </label>

                  {ocrFrontImage && (
                    <button
                      type="button"
                      className="ocr-remove-image"
                      onClick={() => setOcrFrontImage(null)}
                      disabled={analyzingProduct}
                    >
                      ✕
                    </button>
                  )}
                </div>

                {/* 商品背面 */}
                <div className="ocr-image-item">
                  <input
                    id="ocr-label-image"
                    type="file"
                    accept="image/*"
                    onChange={(e) =>
                      handleOcrImage(e, "label")
                    }
                    disabled={analyzingProduct}
                    hidden
                  />

                  <label
                    htmlFor="ocr-label-image"
                    className="ocr-upload-box"
                  >
                    {ocrLabelImage ? (
                      <>
                        <img
                          src={ocrLabelPreview}
                          alt="商品背面預覽"
                          className="ocr-preview"
                        />
                        <span className="ocr-upload-overlay">
                          更換照片
                        </span>
                      </>
                    ) : (
                      <>
                        <svg
                          width="30"
                          height="30"
                          viewBox="0 0 24 24"
                          fill="none"
                          stroke="currentColor"
                          strokeWidth="1.7"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                        >
                          <rect
                            x="3"
                            y="3"
                            width="18"
                            height="18"
                            rx="3"
                          />
                          <circle cx="8.5" cy="8.5" r="1.5" />
                          <path d="m3 16 5-5 4 4 3-3 6 6" />
                        </svg>

                        <strong>背面／標籤</strong>
                        <span>點擊上傳</span>
                      </>
                    )}
                  </label>

                  {ocrLabelImage && (
                    <button
                      type="button"
                      className="ocr-remove-image"
                      onClick={() => setOcrLabelImage(null)}
                      disabled={analyzingProduct}
                    >
                      ✕
                    </button>
                  )}
                </div>

              </div>

              <p className="ocr-upload-hint">
                至少上傳一張照片即可進行辨識
              </p>

              {ocrError && (
                <p className="ocr-error">
                  {ocrError}
                </p>
              )}

              {analyzingProduct && (
                <div className="ocr-loading">
                  <p>AI 正在辨識產品資訊，請稍候...</p>

                  <div className="ocr-loading-track">
                    <div className="ocr-loading-bar"></div>
                  </div>
                </div>
              )}
              
              {/* 操作按鈕 */}
              <div className="ocr-actions">
                <button
                  type="button"
                  className="ocr-cancel"
                  onClick={closeOcr}
                  disabled={analyzingProduct}
                >
                  取消
                </button>

                <button
                  type="button"
                  className="ocr-confirm"
                  onClick={analyzeProductInfo}
                  disabled={
                    analyzingProduct ||
                    (!ocrFrontImage && !ocrLabelImage)
                  }
                >
                  <svg
                    width="20"
                    height="20"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                  >
                    <path d="M4 8V5a1 1 0 0 1 1-1h3" />
                    <path d="M16 4h3a1 1 0 0 1 1 1v3" />
                    <path d="M20 16v3a1 1 0 0 1-1 1h-3" />
                    <path d="M8 20H5a1 1 0 0 1-1-1v-3" />
                    <path d="M4 12h16" />
                  </svg>

                  {analyzingProduct
                    ? "辨識中..."
                    : "開始辨識"}
                </button>
              </div>

            </div>
          </div>
        )}
        
        {/* =========================
            照片剪裁視窗
        ========================= */}

        {showCrop && cropImage && (
          <div className="crop-overlay">
            <div className="crop-modal">

              <h2>剪裁產品照片</h2>

              <div className="crop-container">
                <Cropper
                  image={cropImage}
                  crop={crop}
                  zoom={zoom}
                  aspect={1}
                  cropShape="rect"
                  showGrid={true}
                  onCropChange={setCrop}
                  onZoomChange={setZoom}
                  onCropComplete={(_, croppedPixels) => {
                    setCroppedAreaPixels(croppedPixels);
                  }}
                />
              </div>

              <div className="crop-zoom">
                <span>－</span>

                <input
                  type="range"
                  min={1}
                  max={3}
                  step={0.01}
                  value={zoom}
                  onChange={(e) =>
                    setZoom(Number(e.target.value))
                  }
                />

                <span>＋</span>
              </div>

              <div className="crop-actions">
                <button
                  type="button"
                  className="crop-cancel"
                  onClick={() => {
                    setShowCrop(false);
                    setCropImage("");
                    setCroppedAreaPixels(null);
                  }}
                >
                  取消
                </button>

                <button
                  type="button"
                  className="crop-confirm"
                  onClick={confirmCrop}
                >
                  確認剪裁
                </button>
              </div>

            </div>
          </div>
        )}


      </div>

    </div>
  );
}

export default Skincare;