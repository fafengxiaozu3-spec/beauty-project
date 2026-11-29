import { useState, useEffect } from "react";
import Sidebar from "../components/Sidebar";
import Header from "../components/Header";
import { initLiff } from "../services/liff";

function Shopping() {
  const [menuOpen, setMenuOpen] = useState(false);

  const [items, setItems] = useState([]);
  const [loadingItems, setLoadingItems] = useState(true);

  const [showForm, setShowForm] = useState(false);
  const [showDetail, setShowDetail] = useState(false);

  const [selectedItem, setSelectedItem] = useState(null);
  const [editMode, setEditMode] = useState(false);

  // 刪除確認視窗
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const [deletingItem, setDeletingItem] = useState(false);
  const [deleteError, setDeleteError] = useState("");

  const [form, setForm] = useState({
    item_name: "",
    brand: "",
    category: "",
    source: "",
    note: ""
  });

  function toggleMenu() {
    setMenuOpen((prev) => !prev);
  }

  function resetForm() {
    setEditMode(false);

    setForm({
      item_name: "",
      brand: "",
      category: "",
      source: "",
      note: ""
    });
  }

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

  useEffect(() => {
    async function start() {
      const profile = await initLiff();

      if (!profile) {
        setLoadingItems(false);
        return;
      }

      loadShoppingList(profile.userId);
    }

    start();
  }, []);

  // =========================
  // 取得購物清單
  // =========================

  async function loadShoppingList(userId) {
    setLoadingItems(true);

    try {
      const res = await fetch(
        `https://mybeautystudio-backend.onrender.com/api/shopping-list?user_id=${userId}`
      );

      const data = await res.json();

      setItems(data);
    } catch (err) {
      console.log("取得購物清單失敗:", err);
    } finally {
      setLoadingItems(false);
    }
  }

  // =========================
  // 輸入
  // =========================

  function handleChange(e) {
    setForm({
      ...form,
      [e.target.name]: e.target.value
    });
  }

  // =========================
  // 新增
  // =========================

  async function createItem() {
    try {
      const userId = localStorage.getItem("lineUserId");

      await fetch(
        "https://mybeautystudio-backend.onrender.com/api/shopping-list",
        {
          method: "POST",

          headers: {
            "Content-Type": "application/json"
          },

          body: JSON.stringify({
            user_id: userId,
            item_name: form.item_name,
            brand: form.brand,
            category: form.category,
            source: form.source,
            note: form.note
          })
        }
      );

      setShowForm(false);
      resetForm();

      loadShoppingList(userId);
    } catch (err) {
      console.log("新增購物清單失敗:", err);
    }
  }

  // =========================
  // 點擊購物項目
  // =========================

  function openDetail(item) {
    setSelectedItem(item);
    setShowDetail(true);
  }

  // =========================
  // 刪除
  // =========================

  async function deleteItem() {
    if (!selectedItem || deletingItem) return;

    try {
      setDeletingItem(true);
      setDeleteError("");

      const res = await fetch(
        `https://mybeautystudio-backend.onrender.com/api/shopping-list/${selectedItem.id}`,
        {
          method: "DELETE"
        }
      );

      if (!res.ok) {
        throw new Error("刪除失敗");
      }

      const userId = localStorage.getItem("lineUserId");

      setShowDeleteConfirm(false);
      setShowDetail(false);
      setSelectedItem(null);

      loadShoppingList(userId);

    } catch (err) {
      console.log("刪除購物清單失敗:", err);
      setDeleteError("刪除失敗，請稍後再試");

    } finally {
      setDeletingItem(false);
    }
  }

  // =========================
  // 開啟編輯
  // =========================

  function openEdit() {
    if (!selectedItem) return;

    setForm({
      item_name: selectedItem.item_name || "",
      brand: selectedItem.brand || "",
      category: selectedItem.category || "",
      source: selectedItem.source || "",
      note: selectedItem.note || ""
    });

    setEditMode(true);
    setShowDetail(false);
    setShowForm(true);
  }

  // =========================
  // 編輯
  // =========================

  async function updateItem() {
    if (!selectedItem) return;

    try {
      await fetch(
        `https://mybeautystudio-backend.onrender.com/api/shopping-list/${selectedItem.id}`,
        {
          method: "PATCH",

          headers: {
            "Content-Type": "application/json"
          },

          body: JSON.stringify({
            item_name: form.item_name,
            brand: form.brand,
            category: form.category,
            source: form.source,
            note: form.note
          })
        }
      );

      const userId = localStorage.getItem("lineUserId");

      setShowForm(false);
      setSelectedItem(null);
      resetForm();

      loadShoppingList(userId);
    } catch (err) {
      console.log("修改購物清單失敗:", err);
    }
  }

  return (
    <div className="layout">

      <Sidebar
        active="shopping"
        menuOpen={menuOpen}
        toggleMenu={toggleMenu}
      />

      {/* =========================
          新增 / 編輯背景
      ========================= */}

      {showForm && (
        <div
          className="popup-overlay"
          onClick={() => {
            setShowForm(false);
            resetForm();
          }}
        />
      )}

      {/* =========================
          詳細內容背景
      ========================= */}

      {showDetail && (
        <div
          className="popup-overlay"
          onClick={() => {
            setShowDetail(false);
            setSelectedItem(null);
          }}
        />
      )}

      <div className="main">

        <Header
          title="購物清單🛒"
          toggleMenu={toggleMenu}
        />

        {/* =========================
            Loading
        ========================= */}

        {loadingItems ? (

          <div className="product-loading">
            <div className="loading-circle"></div>
            <p>正在取得你的購物清單...</p>
          </div>

        ) : (

          <div className="shopping-list">

            {items.length === 0 ? (

              <div className="shopping-empty">
                <p>目前還沒有購物清單 🛒</p>
              </div>

            ) : (

              items.map((item) => (

                <div
                  key={item.id}
                  className="shopping-item"
                  onClick={() => openDetail(item)}
                >

                  <div className="shopping-info">

                    <span className="shopping-brand">
                      {item.brand}
                    </span>

                    <span className="shopping-name">
                      {item.item_name}
                    </span>

                    {item.category && (
                      <span className="shopping-category">
                        {item.category}
                      </span>
                    )}

                  </div>

                  <div className="shopping-arrow">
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
            詳細內容
        ========================= */}

        {showDetail && selectedItem && (

          <div
            className="shopping-detail"
            onClick={(e) => e.stopPropagation()}
          >

            <button
              className="shopping-detail-close"
              onClick={() => {
                setShowDetail(false);
                setSelectedItem(null);
              }}
            >
              ×
            </button>

            <div className="shopping-detail-header">

              <div className="shopping-detail-icon">
                🛒
              </div>

              <div className="shopping-detail-title">

                <p>
                  {selectedItem.brand}
                </p>

                <h2>
                  {selectedItem.item_name}
                </h2>

              </div>

            </div>

            <div className="shopping-detail-info">

              <div className="shopping-detail-row">
                <span>分類</span>
                <strong>
                  {selectedItem.category || "未分類"}
                </strong>
              </div>

              <div className="shopping-detail-row">
                <span>購買來源</span>
                <strong>
                  {selectedItem.source || "未填寫"}
                </strong>
              </div>

              <div className="shopping-detail-row">
                <span>備註</span>
                <strong>
                  {selectedItem.note || "沒有備註"}
                </strong>
              </div>

            </div>

            <div className="shopping-detail-actions">

              <button
                type="button"
                className="shopping-edit-btn"
                onClick={openEdit}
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
                type="button"
                className="shopping-delete-btn"
                onClick={() => {
                  setDeleteError("");
                  setShowDeleteConfirm(true);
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

        )}
        {/* =========================
            刪除確認視窗
        ========================= */}

        {showDeleteConfirm && selectedItem && (
          <div
            className="delete-confirm-overlay"
            onClick={() => {
              if (deletingItem) return;
              setShowDeleteConfirm(false);
            }}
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
                  aria-hidden="true"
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
                {selectedItem.brand} {selectedItem.item_name}
              </p>

              <p className="delete-confirm-hint">
                刪除後將無法復原。
              </p>

              {deleteError && (
                <p className="delete-confirm-error" role="alert">
                  {deleteError}
                </p>
              )}

              <div className="delete-confirm-actions">
                <button
                  type="button"
                  className="delete-confirm-cancel"
                  disabled={deletingItem}
                  onClick={() => setShowDeleteConfirm(false)}
                >
                  取消
                </button>

                <button
                  type="button"
                  className="delete-confirm-submit"
                  disabled={deletingItem}
                  onClick={deleteItem}
                >
                  {deletingItem ? "刪除中..." : "確認刪除"}
                </button>
              </div>
            </div>
          </div>
        )}

        {/* =========================
            新增 / 編輯視窗
        ========================= */}

        {showForm && (

          <div
            className="popup"
            onClick={(e) => e.stopPropagation()}
          >

            <button
              className="detail-close"
              onClick={() => {
                setShowForm(false);
                resetForm();
              }}
            >
              ×
            </button>

            <h2>
              {editMode ? "編輯購物清單" : "新增購物清單"}
            </h2>

            <input
              name="item_name"
              value={form.item_name}
              placeholder="商品名稱"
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

            <input
              name="source"
              value={form.source}
              placeholder="來源"
              onChange={handleChange}
            />

            <input
              name="note"
              value={form.note}
              placeholder="備註"
              onChange={handleChange}
            />

            <button
              className="form-submit-btn"
              onClick={
                editMode
                  ? updateItem
                  : createItem
              }
            >
              {editMode ? "儲存修改" : "新增"}
            </button>

          </div>

        )}

      </div>

    </div>
  );
}

export default Shopping;