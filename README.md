# 📜 AI Social Archive - Public Template

這是專門為 [AI 實戰] 教學所準備的開源模板。包含資料處理腳本與免伺服器網頁面板。

## 📁 資料夾結構
- `organizer.py`: 資料處理 Python 腳本（支援 FB/IG 的 HTML/JSON 匯出）。
- `dashboard.html`: 零依賴、SPA 風格的個人編年史面板。
- `data.js`: (腳本產生) 包含全文內容的加密/嵌入資料檔。

## 🚀 快速開始
1. **環境準備**：確保安裝了 Python 3.9+ 以及 `pip install beautifulsoup4`。
2. **資料處理**：
   ```bash
   python organizer.py --fb "你的FB解壓縮路徑" --out "./output"
   ```
3. **開啟面板**：直接雙擊 `dashboard.html` 即可開始瀏覽你的數位編年史。

## 🛡️ 資料隱私
所有的處理均在本地端完成，腳本產出的 `data.js` 僅供本地網頁讀取，不會上傳到任何伺服器。
