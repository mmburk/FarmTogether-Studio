# 🌾 FarmTogether Studio

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero-22c55e.svg)](#quick-start)
[![Release v1.0.0](https://img.shields.io/badge/Release-v1.0.0-a855f7.svg)](https://github.com/mmburk/FarmTogether-Studio/releases)

A lightweight, **zero-dependency**, open-source **2D interactive farm map viewer, legit-mode automation assistant, and safe save editor** for **Farm Together** (Steam).

No `pip install`. No `npm install`. Just clone or download, double-click `start.bat` (or run `python app.py`), and inspect your entire **280×140** farm in a crisp 2D canvas!

---

## ✨ Features

### 🗺️ Interactive 2D Grid Map
* **Full 280×140 Canvas Renderer:** Smooth mouse-wheel zoom, right/middle-click pan, and live tile hover inspector (`(x, y)`, Chunk `(cx, cy)`, item ID, building/pond/animal ID).
* **13×13 Farmhand Coverage Overlay:** Instantly see every Farmhand's exact work area, efficiency score (`168/168`), and empty/wasted tiles.
* **Map Inventory & Highlighting:** See exact counts of every tree, flower, fish, animal, crop, and road on your farm — click any item in the catalog to **highlight all of its tiles in bright yellow** on the 2D map.

### 🛡️ Legit Mode (Hilesiz Mod — Default)
Built for players who want quality-of-life automation **without cheating**:
* **Strict 1:1 Item Conservation:** Move Farmhands directly on the 2D map without spawning or deleting any items.
* **Instant Fair Resource Conversion:** Skip 1-minute stall cooldowns using exact in-game exchange ratios:
  * `20 Honey → 1 Medal` (Honey Stand rate)
  * `50 Fruit → 1 Jam` (Fruit Press rate)
  * `10 Jam → 1 Medal` (Jam Stall rate)

### 🧪 Sandbox Mode (Optional)
Toggle Sandbox Mode in the top bar for creative/test farms:
* **Visual Wiki Catalog:** Automatically fetches & caches item thumbnails and stats (Cost, Harvest, XP, Season/Time, Resource, Feed) from the Farm Together Wiki.
* **2D Brush Placement (`1×1`, `3×3`, `5×5`) & Safe Eraser:** Paint trees, flowers, fish ponds (auto-joins adjacent ponds), animals (auto-joins adjacent pens), crops, and roads directly onto empty tiles.
* **Item Level & Currency Editor:** Edit any item's level (1–250) or adjust Coins, Diamonds, Medals, and Tickets.

### 🔒 Built-in Safety & Automatic Backups
* **Live Game Lock:** Automatically detects if `FarmTogether.exe` is running and locks all write operations to prevent save corruption.
* **Automatic Timestamped Backups:** Creates a backup in `backups/` **before every single write** with **1-click Rollback** right in the UI.
* **Resilient GZIP Parser:** Handles Milkstone's relaxed-JSON format and trailing-byte quirks cleanly with round-trip validation before writing.

---

## 🚀 Quick Start

### Requirements
* **Windows** with **Farm Together** (Steam) installed
* **Python 3.10+** (standard library only — zero external packages needed)

### Run in 2 Steps
1. Download the latest release or clone this repository:
   ```bash
   git clone https://github.com/mmburk/FarmTogether-Studio.git
   cd FarmTogether-Studio
   ```
2. Launch the studio:
   * **Windows:** Double-click `start.bat`
   * **Terminal:**
     ```bash
     python app.py
     ```
3. Your browser opens automatically at **`http://127.0.0.1:8765`** with your active Steam save (`farm_0.data`) loaded!

> **Steam Cloud Tip:** Make sure Farm Together is closed before making edits. If Steam asks about a Cloud Sync conflict when you launch the game next, choose **"Use Local Files"**.

---

## 🇹🇷 Türkçe Kısa Kullanım Kılavuzu
1. **Python 3.10+** yüklü olması yeterlidir — ekstra hiçbir paket (`pip` / `npm`) kurmanıza gerek yok.
2. `start.bat` dosyasına çift tıklayın; tarayıcıda `http://127.0.0.1:8765` adresinde kendi çiftliğiniz otomatik açılır.
3. **🛡️ Hilesiz Mod** varsayılan olarak açıktır: sadece işçi taşıyabilir ve stant beklemeden birebir adil oranla bal/meyve/reçel dönüştürebilirsiniz.
4. **🧪 Sandbox Mod** ile sağdaki Wiki kataloğundan eşya seçip fırçayla haritaya ekleyebilir, eşya seviyelerini ve para birimlerini düzenleyebilirsiniz.
5. Her değişiklikten önce `backups/` klasörüne otomatik yedek alınır; tek tıkla **Geri Al** yapabilirsiniz.

---

## 🗺️ Roadmap
- [ ] Multi-slot switcher (`farm_0.data`, `farm_1.data`, `farm_2.data`...)
- [ ] Box-select & bulk move tool in Legit Mode
- [ ] 1-click Pond & Orchard organizer
- [ ] Optional standalone desktop executable (PyInstaller / Tauri)

## 📄 License
Distributed under the **MIT License**. See [LICENSE](LICENSE) for more information.

*Not affiliated with or endorsed by Milkstone Studios. Farm Together is a trademark of Milkstone Studios.*
