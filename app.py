import gzip
import json
import os
import random
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
import webbrowser
import zlib
from collections import Counter
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
BACKUP_DIR = APP_DIR / "backups"
ICON_CACHE_DIR = APP_DIR / "cache" / "icons"
INFO_CACHE_DIR = APP_DIR / "cache" / "info"
BACKUP_DIR.mkdir(exist_ok=True)
ICON_CACHE_DIR.mkdir(parents=True, exist_ok=True)
INFO_CACHE_DIR.mkdir(parents=True, exist_ok=True)

PORT = 8765


# ---------------------------------------------------------------------------
# Milkstone relaxed-JSON save parser / serializer (byte-exact round-trip)
# ---------------------------------------------------------------------------
def milkstone_loads(raw_text: str) -> dict:
    fixed = re.sub(r'([{,])([A-Za-z_][A-Za-z0-9_]*):', r'\1"\2":', raw_text)
    return json.loads(fixed)


def milkstone_dumps(obj: dict) -> str:
    s = json.dumps(obj, separators=(",", ":"), ensure_ascii=False)
    s = re.sub(r'([{,])"([A-Za-z_][A-Za-z0-9_]*)":', r"\1\2:", s)
    return s


def read_save(path: Path) -> dict:
    raw_bytes = path.read_bytes()
    dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
    text = dec.decompress(raw_bytes).decode("utf-8-sig")
    return milkstone_loads(text)


def write_save(path: Path, data: dict) -> None:
    raw = milkstone_dumps(data)
    _ = milkstone_loads(raw)
    with gzip.open(path, "wb") as f:
        f.write(b"\xef\xbb\xbf" + raw.encode("utf-8"))


def is_game_running() -> bool:
    if os.name == "nt":
        try:
            out = subprocess.check_output(
                ["tasklist", "/FI", "IMAGENAME eq FarmTogether.exe"],
                stderr=subprocess.DEVNULL,
                text=True,
            )
            return "FarmTogether.exe" in out
        except Exception:
            return False
    return False


def find_save_files() -> list[str]:
    candidates: list[Path] = []
    steam_paths: list[Path] = []

    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
                sp, _ = winreg.QueryValueEx(k, "SteamPath")
                steam_paths.append(Path(sp))
        except Exception:
            pass
        for p in [
            Path(r"C:\Program Files (x86)\Steam"),
            Path(r"C:\Program Files\Steam"),
            Path.home() / "Desktop" / "Steam",
        ]:
            if p.exists() and p not in steam_paths:
                steam_paths.append(p)

    for sp in steam_paths:
        ud = sp / "userdata"
        if ud.exists():
            for user_dir in ud.iterdir():
                farms_dir = user_dir / "673950" / "remote" / "Farms"
                if farms_dir.exists():
                    for f in sorted(farms_dir.glob("farm_*.data")):
                        candidates.append(f)

    seen = set()
    res = []
    for c in candidates:
        s = str(c.resolve())
        if s not in seen:
            seen.add(s)
            res.append(s)
    return res


def create_backup(save_path: Path, reason: str = "auto") -> str:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_reason = re.sub(r"[^a-zA-Z0-9_-]", "", reason)[:24]
    bak_name = f"{save_path.stem}_{ts}_{safe_reason}.data.bak"
    dest = BACKUP_DIR / bak_name
    shutil.copy2(save_path, dest)
    return bak_name


def list_backups() -> list[dict]:
    items = []
    for f in sorted(BACKUP_DIR.glob("*.bak"), key=lambda p: p.stat().st_mtime, reverse=True):
        st = f.stat()
        items.append({
            "name": f.name,
            "size": st.st_size,
            "mtime": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        })
    return items[:30]


# ---------------------------------------------------------------------------
# Wiki Icon Fetcher & Local Cache
# ---------------------------------------------------------------------------
WIKI_SPECIAL_NAMES = {
    "TreeSweetTree": "Cotton Candy Tree",
    "TreeMoneyTree": "Money Tree",
    "TreeLunarPalmTree": "Lunar Palm",
    "TreeLunarMushroomTree": "Glowing Mushroom Tree",
    "TreeMagnoliaTreeWhite": "White Magnolia Tree",
    "FlowerCrassula": "Money Plant",
    "FlowerBellsPurple": "Purple Campanula",
    "FlowerBellsRed": "Red Campanula",
    "FlowerBellsBlue": "Blue Campanula",
    "FlowerBellsWhite": "White Campanula",
    "FlowerCandyCaneSorrel": "Candy Cane Sorrel",
    "AnimalCow": "Holstein Cow",
    "AnimalCow2": "Jersey Cow",
    "AnimalChicken": "Leghorn Chicken",
    "AnimalChicken2": "Rhode Island Red",
    "AnimalDuck": "Mallard Duck",
    "AnimalDuck3": "Pekin Duck",
    "AnimalRabbit": "New Zealand Rabbit",
    "AnimalRabbitTricolor": "Dutch Rabbit",
    "AnimalDeer": "Roe Deer",
    "AnimalOstrich": "Ostrich",
    "AnimalOstrichEmu": "Emu",
    "AnimalPig": "Pink Pig",
    "AnimalSheepWhite": "Suffolk Sheep",
    "AnimalAlpaca": "White Alpaca",
    "AnimalGoatWhiteSpotted": "Alpine Goat",
    "AnimalHorseHolsteiner": "Holsteiner Horse",
    "AnimalDonkeyAndalusian": "Andalusian Donkey",
    "AnimalTurkeyBlack": "Black Turkey",
    "PondBreamRed": "Red Sea Bream",
    "PondSnapperRed": "Red Snapper",
    "PondKoiFish": "Koi Fish",
    "PondTropicalFish": "Tropical Fish",
    "PondRedScorpionfish": "Red Scorpionfish",
    "PondIridescentShark": "Iridescent Shark",
}


def item_id_to_display_name(item_id: str) -> str:
    if item_id in WIKI_SPECIAL_NAMES:
        return WIKI_SPECIAL_NAMES[item_id]
    stripped = re.sub(r"^(Tree|Flower|Animal|Pond|Crop|Road)", "", item_id)
    words = re.sub(r"([a-z])([A-Z0-9])", r"\1 \2", stripped)
    return words.strip() or item_id


def item_id_to_category(item_id: str) -> str:
    for prefix, cat in [
        ("Tree", "tree"),
        ("Flower", "flower"),
        ("Animal", "animal"),
        ("Pond", "pond"),
        ("Crop", "crop"),
        ("Road", "road"),
    ]:
        if item_id.startswith(prefix):
            return cat
    return "other"


def fallback_svg(item_id: str) -> bytes:
    cat = item_id_to_category(item_id)
    bg, emoji = {
        "tree": ("#14532d", "🌳"),
        "flower": ("#831843", "🌸"),
        "animal": ("#78350f", "🐄"),
        "pond": ("#0c4a6e", "🐟"),
        "crop": ("#365314", "🌾"),
        "road": ("#334155", "🛣️"),
    }.get(cat, ("#1e293b", "📦"))
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 96 96">'
        f'<rect width="96" height="96" rx="14" fill="{bg}"/>'
        f'<text x="48" y="60" font-size="44" text-anchor="middle">{emoji}</text>'
        f"</svg>"
    )
    return svg.encode("utf-8")


def get_wiki_icon(item_id: str) -> tuple[bytes, str]:
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "", item_id)
    png_path = ICON_CACHE_DIR / f"{safe_id}.png"
    miss_path = ICON_CACHE_DIR / f"{safe_id}.miss"

    if png_path.exists():
        return png_path.read_bytes(), "image/png"
    if miss_path.exists():
        return fallback_svg(item_id), "image/svg+xml"

    # Build candidate wiki filenames
    display = item_id_to_display_name(item_id)
    candidates = [display]
    if display.endswith(" Tree"):
        candidates.append(display[:-5])
    # Also try reversed color names e.g. "Tulip Pink" -> "Pink Tulip"
    parts = display.split()
    if len(parts) == 2:
        candidates.append(f"{parts[1]} {parts[0]}")

    titles = "|".join(f"File:{c}.png" for c in candidates)
    try:
        q = urllib.parse.urlencode({
            "action": "query",
            "titles": titles,
            "prop": "imageinfo",
            "iiprop": "url",
            "iiurlwidth": 96,
            "format": "json",
        })
        url = f"https://farmtogether.fandom.com/api.php?{q}"
        req = urllib.request.Request(url, headers={"User-Agent": "FarmTogether2DStudio/1.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        pages = payload.get("query", {}).get("pages", {})
        img_url = None
        for page in pages.values():
            ii = page.get("imageinfo")
            if ii:
                img_url = ii[0].get("thumburl") or ii[0].get("url")
                if img_url:
                    break
        if img_url:
            img_req = urllib.request.Request(img_url, headers={"User-Agent": "FarmTogether2DStudio/1.0"})
            with urllib.request.urlopen(img_req, timeout=6) as img_resp:
                img_bytes = img_resp.read()
            png_path.write_bytes(img_bytes)
            return img_bytes, "image/png"
    except Exception:
        pass

    miss_path.write_text("miss", encoding="utf-8")
    return fallback_svg(item_id), "image/svg+xml"


def get_wiki_info(item_id: str) -> dict:
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "", item_id)
    cache_path = INFO_CACHE_DIR / f"{safe_id}.json"
    if cache_path.exists():
        return json.loads(cache_path.read_text(encoding="utf-8"))

    display = item_id_to_display_name(item_id)
    candidates = [display]
    if display.endswith(" Tree"):
        candidates.append(display[:-5])
    parts = display.split()
    if len(parts) == 2:
        candidates.append(f"{parts[1]} {parts[0]}")

    info = {"title": display, "fields": {}}
    try:
        q = urllib.parse.urlencode({
            "action": "query",
            "titles": "|".join(candidates),
            "prop": "revisions",
            "rvprop": "content",
            "rvslots": "main",
            "format": "json",
            "redirects": 1,
        })
        url = f"https://farmtogether.fandom.com/api.php?{q}"
        req = urllib.request.Request(url, headers={"User-Agent": "FarmTogether2DStudio/1.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        pages = payload.get("query", {}).get("pages", {})
        wikitext = ""
        # Prefer exact match for primary candidate (e.g. "Cotton Candy Tree" over "Cotton Candy")
        valid_pages = [p for p in pages.values() if p.get("revisions")]
        valid_pages.sort(key=lambda p: 0 if p.get("title", "").lower() == display.lower() else 1)
        if valid_pages:
            p = valid_pages[0]
            wikitext = p["revisions"][0].get("slots", {}).get("main", {}).get("*", "")
            info["title"] = p.get("title", display)

        if wikitext:
            raw_kv = {}
            for m in re.finditer(r"\|\s*([A-Za-z0-9 _()-]+?)\s*=\s*([^\n|}]+)", wikitext):
                k = m.group(1).strip().lower()
                v = re.sub(r"\[\[([^|\]]+\|)?([^\]]+)\]\]", r"\2", m.group(2).strip())
                v = re.sub(r"\{\{[^}]+\}\}", "", v).strip()
                if v and k not in raw_kv:
                    raw_kv[k] = v

            def pick(*keys):
                for k in keys:
                    if k in raw_kv and raw_kv[k]:
                        return raw_kv[k]
                return None

            fields = {}
            buy = pick("buy money", "cost", "buy diamonds", "buy medals")
            if buy: fields["Alış"] = buy
            harv = pick("harvest money", "harvest diamonds", "standard1")
            if harv: fields["Hasat"] = harv
            res = pick("resource", "resource type (plural)", "resource type")
            if res: fields["Kaynak"] = res
            xp = pick("harvest xp", "harvest exp")
            if xp: fields["XP"] = xp
            time_s = pick("harvest each", "harvest time", "grow time", "season1")
            if not time_s:
                seasons = [s for s, k in [("İlkbahar", "harvest spring"), ("Yaz", "harvest summer"), ("Sonbahar", "harvest fall"), ("Kış", "harvest winter")] if raw_kv.get(k)]
                if seasons:
                    time_s = ", ".join(seasons)
            if time_s: fields["Süre / Mevsim"] = time_s
            feed = pick("total feed", "feed money")
            if feed: fields["Yem"] = feed
            req_lvl = pick("required level")
            if req_lvl and req_lvl != "?": fields["Gereken Lv."] = req_lvl
            info["fields"] = fields
    except Exception:
        pass

    cache_path.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return info


# ---------------------------------------------------------------------------
# Map & Catalog Projection
# ---------------------------------------------------------------------------
def classify_tile(contents: dict | None, building_map: dict) -> tuple[str, str, int]:
    if not contents:
        return "empty", "", 0
    cid = contents.get("id", "")
    bid = contents.get("building_id", 0)
    ctype = contents.get("type", -1)
    if cid.startswith("Tree"):
        return "tree", cid, bid
    if cid.startswith("Flower"):
        return "flower", cid, bid
    if cid.startswith("Pond") or ctype == 3:
        return "pond", cid, bid
    if cid.startswith("Animal") or ctype == 2:
        return "animal", cid, bid
    if cid.startswith("Crop"):
        return "crop", cid, bid
    if cid.startswith("Road") or ctype == 7:
        return "road", cid, bid
    if bid and bid in building_map:
        b_id = building_map[bid].get("id", "Building")
        if b_id == "BuildingFarmhand":
            return "farmhand", b_id, bid
        if "House" in b_id:
            return "house", b_id, bid
        return "building", b_id, bid
    return "other", cid or f"type_{ctype}", bid


def build_map_payload(save_path: Path) -> dict:
    data = read_save(save_path)
    building_map = {b["building_id"]: b for b in data.get("Buildings", []) if "building_id" in b}

    unlocked_chunks = []
    tiles = []
    cat_counts = Counter()
    tile_lookup = {}

    for c in data.get("Chunks", []):
        cx, cy = map(int, c["ChunkPosition"].split(","))
        unl = c.get("Unlocked") in (True, "true")
        unlocked_chunks.append({"cx": cx, "cy": cy, "unlocked": unl, "chunkId": c.get("ChunkId", "")})
        if not unl:
            continue
        for t in c.get("Tiles", []):
            tx, ty = map(int, t["tile"].split(","))
            gx, gy = cx * 40 + tx, cy * 20 + ty
            cnt = t.get("contents")
            if cnt:
                cat, item_id, bid = classify_tile(cnt, building_map)
                tiles.append([gx, gy, cat, item_id, bid])
                cat_counts[cat] += 1
                tile_lookup[(gx, gy)] = (cat, item_id, bid)

    farmhands = []
    for b in data.get("Buildings", []):
        if b.get("id") == "BuildingFarmhand":
            fx, fy = map(int, b["tile"].split(","))
            covered = 0
            ponds_touched = set()
            animals_touched = set()
            top_items = Counter()
            for dx in range(-6, 7):
                for dy in range(-6, 7):
                    if dx == 0 and dy == 0:
                        continue
                    info = tile_lookup.get((fx + dx, fy + dy))
                    if info:
                        covered += 1
                        cat, iid, bid = info
                        top_items[iid] += 1
                        if cat == "pond" and bid:
                            ponds_touched.add(bid)
                        elif cat == "animal" and bid:
                            animals_touched.add(bid)
            farmhands.append({
                "building_id": b["building_id"],
                "x": fx,
                "y": fy,
                "covered": covered,
                "empty": 168 - covered,
                "wait": b.get("BuildingWaitTime", 0),
                "ponds": sorted(ponds_touched),
                "animals": sorted(animals_touched),
                "top": top_items.most_common(4),
            })

    res_map = {r["Resource"]: r for r in data.get("Resources", [])}
    resources = {
        "fruit": res_map.get(2, {}).get("Amount", 0),
        "fish": res_map.get(4, {}).get("Amount", 0),
        "flowers": res_map.get(9, {}).get("Amount", 0),
        "spices": res_map.get(10, {}).get("Amount", 0),
        "honey": res_map.get(15, {}).get("Amount", 0),
        "jam": res_map.get(16, {}).get("Amount", 0),
    }

    return {
        "savePath": str(save_path),
        "gameRunning": is_game_running(),
        "level": data.get("Experience", {}).get("Level", 0),
        "style": data.get("FarmStyle", ""),
        "money": data.get("Money", {}),
        "resources": resources,
        "chunks": unlocked_chunks,
        "tiles": tiles,
        "counts": dict(cat_counts),
        "farmhands": farmhands,
        "pondsCount": len(data.get("Ponds", [])),
        "animalsCount": len(data.get("Animals", [])),
        "backups": list_backups(),
    }


def build_catalog_payload(save_path: Path) -> dict:
    data = read_save(save_path)
    exp_map = {
        x["Id"]: x.get("Experience", {}).get("Level", 1)
        for x in data.get("ItemExperience", [])
        if "Id" in x
    }
    map_counts = Counter()
    for c in data.get("Chunks", []):
        if c.get("Unlocked") not in (True, "true"):
            continue
        for t in c.get("Tiles", []):
            cnt = t.get("contents")
            if cnt and "id" in cnt:
                map_counts[cnt["id"]] += 1

    all_ids = set(exp_map.keys()) | set(map_counts.keys())
    for vid in data.get("ViewedItems", []):
        if item_id_to_category(vid) != "other":
            all_ids.add(vid)

    items = []
    for iid in sorted(all_ids):
        cat = item_id_to_category(iid)
        if cat == "other":
            continue
        items.append({
            "id": iid,
            "name": item_id_to_display_name(iid),
            "category": cat,
            "level": exp_map.get(iid, 1),
            "count": map_counts.get(iid, 0),
            "experienced": iid in exp_map,
            "icon": f"/api/wiki-icon?id={urllib.parse.quote(iid)}",
        })

    items.sort(key=lambda x: (-int(x["count"] > 0), -x["count"], x["category"], -x["level"], x["name"]))
    return {"items": items}


# ---------------------------------------------------------------------------
# Save Mutations (Legit Mode & Sandbox Mode)
# ---------------------------------------------------------------------------
ACTIVE_SAVE: Path | None = None


def get_active_save() -> Path:
    global ACTIVE_SAVE
    if ACTIVE_SAVE and ACTIVE_SAVE.exists():
        return ACTIVE_SAVE
    found = find_save_files()
    if not found:
        raise FileNotFoundError("Farm Together save file (farm_0.data) not found.")
    ACTIVE_SAVE = Path(found[0])
    return ACTIVE_SAVE


def handle_convert_resource(save_path: Path, kind: str) -> dict:
    if is_game_running():
        raise RuntimeError("Farm Together şu an çalışıyor! Önce oyunu kapatın.")
    data = read_save(save_path)
    res_map = {r["Resource"]: r for r in data.get("Resources", [])}

    if kind == "honey_to_medals":
        r = res_map[15]
        medals = r["Amount"] // 20
        if medals <= 0:
            raise ValueError("En az 20 Bal gerekiyor.")
        used = medals * 20
        bak = create_backup(save_path, "honey2medals")
        r["Amount"] -= used
        data["Money"]["Medals"] += medals
        write_save(save_path, data)
        return {"message": f"{used} Bal → +{medals} Madalya dönüştürüldü (Yedek: {bak})."}

    if kind == "fruit_to_jam":
        r_fruit = res_map[2]
        r_jam = res_map[16]
        space = max(0, r_jam["Max"] - r_jam["Amount"])
        jams = min(r_fruit["Amount"] // 50, space)
        if jams <= 0:
            raise ValueError("En az 50 Meyve (ve Reçel deposunda boş yer) gerekiyor.")
        used = jams * 50
        bak = create_backup(save_path, "fruit2jam")
        r_fruit["Amount"] -= used
        r_jam["Amount"] += jams
        write_save(save_path, data)
        return {"message": f"{used} Meyve → +{jams} Reçel dönüştürüldü (Yedek: {bak})."}

    if kind == "jam_to_medals":
        r_jam = res_map[16]
        medals = r_jam["Amount"] // 10
        if medals <= 0:
            raise ValueError("En az 10 Reçel gerekiyor.")
        used = medals * 10
        bak = create_backup(save_path, "jam2medals")
        r_jam["Amount"] -= used
        data["Money"]["Medals"] += medals
        write_save(save_path, data)
        return {"message": f"{used} Reçel → +{medals} Madalya dönüştürüldü (Yedek: {bak})."}

    raise ValueError(f"Bilinmeyen dönüşüm türü: {kind}")


def handle_move_farmhand(save_path: Path, bid: int, new_x: int, new_y: int) -> dict:
    if is_game_running():
        raise RuntimeError("Farm Together şu an çalışıyor! Önce oyunu kapatın.")
    data = read_save(save_path)
    tile_lookup = {}
    for c in data["Chunks"]:
        cx, cy = map(int, c["ChunkPosition"].split(","))
        if c.get("Unlocked") not in (True, "true"):
            continue
        for t in c["Tiles"]:
            tx, ty = map(int, t["tile"].split(","))
            tile_lookup[(cx * 40 + tx, cy * 20 + ty)] = t

    target = tile_lookup.get((new_x, new_y))
    if not target:
        raise ValueError("Hedef kare kilitli veya harita dışında.")
    if "contents" in target or target.get("state", 0) != 0:
        raise ValueError("Hedef kare boş ve düz değil.")

    b_obj = next((b for b in data["Buildings"] if b.get("building_id") == bid and b.get("id") == "BuildingFarmhand"), None)
    if not b_obj:
        raise ValueError(f"İşçi #{bid} bulunamadı.")

    old_x, old_y = map(int, b_obj["tile"].split(","))
    old_t = tile_lookup[(old_x, old_y)]
    bak = create_backup(save_path, f"movefh{bid}")

    st, cnt = old_t["state"], dict(old_t["contents"])
    old_t.pop("state", None)
    old_t.pop("contents", None)
    target["state"] = st
    target["contents"] = cnt
    b_obj["tile"] = f"{new_x},{new_y}"

    write_save(save_path, data)
    return {"message": f"İşçi #{bid}: ({old_x},{old_y}) → ({new_x},{new_y}) taşındı (Yedek: {bak})."}


def handle_sandbox_money(save_path: Path, payload: dict) -> dict:
    if is_game_running():
        raise RuntimeError("Farm Together şu an çalışıyor! Önce oyunu kapatın.")
    data = read_save(save_path)
    bak = create_backup(save_path, "sandbox_money")
    for k in ("Coins", "Bills", "Medals", "Tickets"):
        if k in payload and payload[k] is not None:
            data["Money"][k] = max(0, int(payload[k]))
    write_save(save_path, data)
    return {"message": f"Sandbox para birimleri güncellendi (Yedek: {bak})."}


def handle_sandbox_level(save_path: Path, item_id: str, level: int) -> dict:
    if is_game_running():
        raise RuntimeError("Farm Together şu an çalışıyor! Önce oyunu kapatın.")
    level = max(1, min(250, int(level)))
    data = read_save(save_path)
    bak = create_backup(save_path, f"lvl_{item_id[:12]}")
    found = False
    for entry in data.get("ItemExperience", []):
        if entry.get("Id") == item_id:
            entry["Experience"]["Level"] = level
            entry["Experience"]["Progress"] = 0
            found = True
            break
    if not found:
        data.setdefault("ItemExperience", []).append({
            "Id": item_id,
            "Experience": {"Level": level, "Progress": 0},
        })
    write_save(save_path, data)
    return {"message": f"{item_id_to_display_name(item_id)} seviyesi Lv.{level} yapıldı (Yedek: {bak})."}


def handle_sandbox_place(save_path: Path, item_id: str, coords: list) -> dict:
    if is_game_running():
        raise RuntimeError("Farm Together şu an çalışıyor! Önce oyunu kapatın.")
    if not coords:
        raise ValueError("Hiç kare seçilmedi.")

    data = read_save(save_path)
    tile_lookup = {}
    for c in data["Chunks"]:
        cx, cy = map(int, c["ChunkPosition"].split(","))
        if c.get("Unlocked") not in (True, "true"):
            continue
        for t in c["Tiles"]:
            tx, ty = map(int, t["tile"].split(","))
            tile_lookup[(cx * 40 + tx, cy * 20 + ty)] = t

    bak = create_backup(save_path, "place")
    placed = 0
    cat = item_id_to_category(item_id)

    # Helper to allocate new Pond/Animal building_id if needed
    def alloc_bid() -> int:
        bid = data["NextBuildingId"]
        data["NextBuildingId"] = bid + 1
        return bid

    pond_bid = None
    animal_bid = None

    for xy in coords:
        gx, gy = int(xy[0]), int(xy[1])
        t = tile_lookup.get((gx, gy))
        if not t:
            continue

        if item_id == "__eraser__":
            cnt = t.get("contents")
            # Protect Farmhands/Buildings from accidental eraser clicks
            if cnt and cnt.get("type") == 4:
                continue
            if "contents" in t:
                t.pop("state", None)
                t.pop("contents", None)
                placed += 1
            continue

        # Only place on empty tiles
        if "contents" in t:
            continue

        if cat == "tree":
            t["state"] = 3
            t["contents"] = {"type": 1, "state": 1, "id": item_id}
            placed += 1
        elif cat == "flower":
            t["state"] = 6
            t["contents"] = {
                "type": 9,
                "id": item_id,
                "state": 0,
                "growthPoints": 100,
                "wateredPoints": 100,
                "waterLevel": 1000,
            }
            placed += 1
        elif cat == "crop":
            t["state"] = 2
            t["contents"] = {"type": 0, "id": item_id, "growth": 0, "water": 0}
            placed += 1
        elif cat == "road":
            t["state"] = 3
            t["contents"] = {"type": 7, "id": item_id}
            placed += 1
        elif cat == "pond":
            if pond_bid is None:
                # Check neighbors for an existing pond
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nt = tile_lookup.get((gx + dx, gy + dy))
                    if nt and nt.get("contents", {}).get("type") == 3:
                        pond_bid = nt["contents"]["building_id"]
                        break
                if pond_bid is None:
                    pond_bid = alloc_bid()
                    data.setdefault("Ponds", []).append({
                        "building_id": pond_bid,
                        "tile": f"{gx},{gy}",
                        "random_seed": random.randint(-2**62, 2**62),
                    })
            t["state"] = 5
            t["contents"] = {"type": 3, "building_id": pond_bid, "time": 1800, "id": item_id}
            placed += 1
        elif cat == "animal":
            if animal_bid is None:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nt = tile_lookup.get((gx + dx, gy + dy))
                    if nt and nt.get("contents", {}).get("type") == 2 and nt["contents"].get("id") == item_id:
                        animal_bid = nt["contents"]["building_id"]
                        break
                if animal_bid is None:
                    animal_bid = alloc_bid()
                    data.setdefault("Animals", []).append({
                        "building_id": animal_bid,
                        "tile": f"{gx},{gy}",
                        "races": [{"id": item_id, "food": 0, "extraFood": 0}],
                        "lastfeedertileindex": 0,
                    })
            t["state"] = 4
            t["contents"] = {"type": 2, "building_id": animal_bid, "state": 1, "food": 1800, "id": item_id}
            placed += 1

    if placed == 0:
        raise ValueError("Uygun boş kare bulunamadı (mevcut eşyaların üzerine yazılmaz).")

    write_save(save_path, data)
    label = "Silgi" if item_id == "__eraser__" else item_id_to_display_name(item_id)
    return {"message": f"{placed} kareye {label} uygulandı (Yedek: {bak})."}


def handle_restore_backup(save_path: Path, backup_name: str) -> dict:
    if is_game_running():
        raise RuntimeError("Farm Together şu an çalışıyor! Önce oyunu kapatın.")
    src = BACKUP_DIR / Path(backup_name).name
    if not src.exists():
        raise FileNotFoundError("Yedek dosyası bulunamadı.")
    create_backup(save_path, "pre_restore")
    shutil.copy2(src, save_path)
    return {"message": f"{src.name} yedeği geri yüklendi!"}


# ---------------------------------------------------------------------------
# HTTP Server
# ---------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, obj: dict, status: int = 200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/farm":
            try:
                self._send_json(build_map_payload(get_active_save()))
            except Exception as e:
                self._send_json({"error": str(e)}, 500)
            return

        if path == "/api/catalog":
            try:
                self._send_json(build_catalog_payload(get_active_save()))
            except Exception as e:
                self._send_json({"error": str(e)}, 500)
            return

        if path == "/api/wiki-icon":
            qs = parse_qs(parsed.query)
            iid = qs.get("id", [""])[0]
            img_bytes, ctype = get_wiki_icon(iid)
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "public, max-age=86400")
            self.send_header("Content-Length", str(len(img_bytes)))
            self.end_headers()
            self.wfile.write(img_bytes)
            return

        if path == "/api/wiki-info":
            qs = parse_qs(parsed.query)
            iid = qs.get("id", [""])[0]
            self._send_json(get_wiki_info(iid))
            return

        if path == "/api/saves":
            saves = find_save_files()
            self._send_json({"saves": saves, "active": str(get_active_save()) if saves else None})
            return

        rel = "index.html" if path == "/" else path.lstrip("/")
        fpath = (STATIC_DIR / rel).resolve()
        if not str(fpath).startswith(str(STATIC_DIR.resolve())) or not fpath.exists():
            self.send_error(404)
            return
        ctype = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
        }.get(fpath.suffix, "application/octet-stream")
        data = fpath.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json()
            sp = get_active_save()
            if path == "/api/convert":
                res = handle_convert_resource(sp, body.get("kind", ""))
            elif path == "/api/move-farmhand":
                res = handle_move_farmhand(sp, int(body["building_id"]), int(body["x"]), int(body["y"]))
            elif path == "/api/sandbox-money":
                res = handle_sandbox_money(sp, body)
            elif path == "/api/sandbox-level":
                res = handle_sandbox_level(sp, body["id"], int(body["level"]))
            elif path == "/api/sandbox-place":
                res = handle_sandbox_place(sp, body["id"], body.get("tiles", []))
            elif path == "/api/restore":
                res = handle_restore_backup(sp, body.get("name", ""))
            elif path == "/api/backup":
                bak = create_backup(sp, "manual")
                res = {"message": f"Manuel yedek alındı: {bak}"}
            else:
                self._send_json({"error": "Not found"}, 404)
                return
            self._send_json(res)
        except Exception as e:
            self._send_json({"error": str(e)}, 400)


def main():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://127.0.0.1:{PORT}"
    print(f"Farm Together 2D Studio running at {url}")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")


if __name__ == "__main__":
    main()
