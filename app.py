import base64
import html
import io
import json
import os
import re
import urllib.error
import urllib.request
import uuid
from collections import deque
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image, ImageDraw, ImageFont, ImageOps

DATA_FILE = "data_keluarga.json"
st.set_page_config(page_title="Pohon Silsilah Keluarga", page_icon="🌳", layout="wide")


def process_avatar_b64(file_or_b64, gender="Laki-laki", status="Hidup", size=(90, 90)):
    """Membuat foto profil lingkaran (base64 PNG) dengan bingkai warna sesuai gender & status."""
    if gender == "Laki-laki":
        border_color = "#1565C0" if status == "Hidup" else "#78909C"
        bg_color = "#90CAF9" if status == "Hidup" else "#D6E4F0"
    else:
        border_color = "#C2185B" if status == "Hidup" else "#9E7B86"
        bg_color = "#F48FB1" if status == "Hidup" else "#EAD5DC"

    img = None
    try:
        if file_or_b64:
            if isinstance(file_or_b64, str) and file_or_b64.startswith("data:image"):
                raw_b64 = file_or_b64.split(",", 1)[1]
                img = Image.open(io.BytesIO(base64.b64decode(raw_b64))).convert("RGBA")
            elif isinstance(file_or_b64, str) and os.path.exists(file_or_b64):
                img = Image.open(file_or_b64).convert("RGBA")
            elif hasattr(file_or_b64, "read"):
                file_or_b64.seek(0)
                img = Image.open(file_or_b64).convert("RGBA")
    except Exception:
        img = None

    w, h = size
    if img:
        img = ImageOps.fit(img, (w, h), Image.Resampling.LANCZOS)
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).ellipse((2, 2, w - 2, h - 2), fill=255)
        output = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        output.paste(img, (0, 0), mask)
        ImageDraw.Draw(output).ellipse((1, 1, w - 1, h - 1), outline=border_color, width=4)
    else:
        output = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(output).ellipse((2, 2, w - 2, h - 2), fill=bg_color, outline=border_color, width=4)

    buf = io.BytesIO()
    output.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("utf-8")


def is_github_sync_configured():
    try:
        return bool(st.secrets.get("GITHUB_TOKEN") and st.secrets.get("GITHUB_REPO"))
    except Exception:
        return False


def sync_to_github(json_str):
    """Menyimpan data_keluarga.json ke GitHub secara otomatis jika Secrets sudah diatur."""
    try:
        token = st.secrets.get("GITHUB_TOKEN", "")
        repo = st.secrets.get("GITHUB_REPO", "")
        branch = st.secrets.get("GITHUB_BRANCH", "main")
    except Exception:
        return False, "Secrets belum diatur"

    if not token or not repo:
        return False, "GITHUB_TOKEN / GITHUB_REPO kosong"

    api_url = f"https://api.github.com/repos/{repo}/contents/{DATA_FILE}"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "Streamlit-Family-Tree",
    }

    sha = None
    try:
        req_get = urllib.request.Request(f"{api_url}?ref={branch}", headers=headers, method="GET")
        with urllib.request.urlopen(req_get, timeout=10) as resp:
            sha = json.loads(resp.read().decode("utf-8")).get("sha")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            return False, f"GitHub error: {e.code}"
    except Exception as e:
        return False, str(e)

    payload = {
        "message": "Update data_keluarga.json dari Streamlit",
        "content": base64.b64encode(json_str.encode("utf-8")).decode("utf-8"),
        "branch": branch,
    }
    if sha:
        payload["sha"] = sha

    try:
        req_put = urllib.request.Request(
            api_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={**headers, "Content-Type": "application/json"},
            method="PUT",
        )
        with urllib.request.urlopen(req_put, timeout=10) as resp:
            if resp.status in (200, 201):
                return True, "Tersimpan ke GitHub"
    except Exception as e:
        return False, str(e)

    return False, "Gagal menyimpan ke GitHub"


def normalize_data(raw_data):
    """Menyesuaikan format data lama agar kompatibel dan bebas KeyError."""
    normalized = {}
    if isinstance(raw_data, list):
        temp = {}
        for item in raw_data:
            if isinstance(item, dict):
                pid = item.get("id") or f"p_{uuid.uuid4().hex[:8]}"
                temp[pid] = item
        raw_data = temp

    if not isinstance(raw_data, dict):
        return {}

    for pid, info in raw_data.items():
        if not isinstance(info, dict):
            continue

        nama = info.get("nama") or info.get("name") or "Tanpa Nama"
        ttl = info.get("ttl") or info.get("tempat_tanggal_lahir") or info.get("birth") or ""
        foto = info.get("foto") or info.get("foto_path") or ""

        raw_gender = str(info.get("gender") or info.get("jenis_kelamin") or "Laki-laki").lower()
        gender = "Perempuan" if raw_gender in ["perempuan", "p", "female", "f", "wanita"] else "Laki-laki"

        raw_status = str(info.get("status") or "Hidup").lower()
        status = (
            "Meninggal"
            if (raw_status in ["meninggal", "wafat", "deceased", "dead"] or info.get("meninggal") is True)
            else "Hidup"
        )

        pasangan_id = info.get("pasangan_id") or info.get("spouse_id") or info.get("partner_id")
        tanggal_nikah = str(
            info.get("tanggal_nikah") or info.get("tgl_nikah") or info.get("marriage_date") or ""
        ).strip()

        if isinstance(info.get("parent_ids"), list):
            parent_ids = info["parent_ids"]
        elif info.get("parent_id"):
            parent_ids = [info["parent_id"]]
        else:
            parent_ids = []

        try:
            anak_ke = max(1, int(info.get("anak_ke", 1)))
        except (TypeError, ValueError):
            anak_ke = 1

        normalized[pid] = {
            "nama": nama,
            "ttl": ttl,
            "gender": gender,
            "status": status,
            "foto": foto,
            "pasangan_id": pasangan_id,
            "tanggal_nikah": tanggal_nikah if pasangan_id else "",
            "parent_ids": parent_ids,
            "anak_ke": anak_ke,
        }
    return normalized


def load_data():
    if "keluarga" not in st.session_state:
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    st.session_state.keluarga = normalize_data(json.load(f))
            except Exception:
                st.session_state.keluarga = {}
        else:
            st.session_state.keluarga = {}


def save_data():
    json_str = json.dumps(st.session_state.keluarga, ensure_ascii=False, indent=2)
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            f.write(json_str)
    except Exception:
        pass
    if is_github_sync_configured():
        ok, msg = sync_to_github(json_str)
        if not ok:
            st.toast(f"⚠️ Gagal sinkron ke GitHub: {msg}")


def set_pasangan(id_a, id_b_baru, tanggal_nikah=None):
    data = st.session_state.keluarga
    if id_a not in data:
        return
    id_b_lama = data[id_a].get("pasangan_id")
    if id_b_lama and id_b_lama in data and id_b_lama != id_b_baru:
        data[id_b_lama]["pasangan_id"] = None
        data[id_b_lama]["tanggal_nikah"] = ""

    if id_b_baru and id_b_baru in data and id_b_baru != id_a:
        pas_lama_target = data[id_b_baru].get("pasangan_id")
        if pas_lama_target and pas_lama_target in data and pas_lama_target != id_a:
            data[pas_lama_target]["pasangan_id"] = None
            data[pas_lama_target]["tanggal_nikah"] = ""
        data[id_a]["pasangan_id"] = id_b_baru
        data[id_b_baru]["pasangan_id"] = id_a
        if tanggal_nikah is not None:
            tgl_clean = str(tanggal_nikah).strip()
            data[id_a]["tanggal_nikah"] = tgl_clean
            data[id_b_baru]["tanggal_nikah"] = tgl_clean
    else:
        data[id_a]["pasangan_id"] = None
        data[id_a]["tanggal_nikah"] = ""


def get_couple_marriage_date(data, id_a, id_b):
    if not id_a or not id_b:
        return ""
    tgl_a = data.get(id_a, {}).get("tanggal_nikah", "").strip()
    tgl_b = data.get(id_b, {}).get("tanggal_nikah", "").strip()
    return tgl_a or tgl_b


def get_opsi_orang_tua(exclude_id=None):
    data = st.session_state.keluarga
    opsi = {"-- Tidak Ada (Akar Keluarga) --": []}
    pasangan_tercatat = set()

    daftar_pasangan = []
    for pid, info in data.items():
        pas_id = info.get("pasangan_id")
        if pas_id and pas_id in data:
            if pid == exclude_id or pas_id == exclude_id:
                continue
            kunci_pair = tuple(sorted([pid, pas_id]))
            if kunci_pair not in pasangan_tercatat:
                pasangan_tercatat.add(kunci_pair)
                id_1, id_2 = kunci_pair
                label = f"Pasangan: {data[id_1].get('nama', 'Tanpa Nama')} ❤️ {data[id_2].get('nama', 'Tanpa Nama')}"
                daftar_pasangan.append((label, [id_1, id_2]))

    for label, ids in sorted(daftar_pasangan, key=lambda x: x[0].lower()):
        opsi[label] = ids

    daftar_tunggal = []
    for pid, info in data.items():
        if pid == exclude_id:
            continue
        pas_id = info.get("pasangan_id")
        if not pas_id or pas_id not in data:
            daftar_tunggal.append((f"Tunggal: {info.get('nama', 'Tanpa Nama')}", [pid]))

    for label, ids in sorted(daftar_tunggal, key=lambda x: x[0].lower()):
        opsi[label] = ids

    return opsi


def get_opsi_tampilan_pasangan():
    """Daftar pilihan tampilan: hanya pasangan dengan format 'Keluarga : Pasangan', urut abjad."""
    data = st.session_state.keluarga
    opsi = {}
    pasangan_tercatat = set()
    items = []

    for pid, info in data.items():
        pas_id = info.get("pasangan_id")
        if pas_id and pas_id in data:
            kunci_pair = tuple(sorted([pid, pas_id]))
            if kunci_pair not in pasangan_tercatat:
                pasangan_tercatat.add(kunci_pair)
                id_1, id_2 = kunci_pair
                nama_1 = data[id_1].get("nama", "Tanpa Nama")
                nama_2 = data[id_2].get("nama", "Tanpa Nama")
                items.append((f"Keluarga : {nama_1} & {nama_2}", (id_1, id_2)))

    for label, pair in sorted(items, key=lambda x: x[0].lower()):
        opsi[label] = pair

    return opsi


def cari_label_orang_tua_saat_ini(parent_ids, opsi_dict):
    if not parent_ids:
        return "-- Tidak Ada (Akar Keluarga) --"
    target = set(parent_ids)
    for label, ids in opsi_dict.items():
        if set(ids) == target:
            return label
    return "-- Tidak Ada (Akar Keluarga) --"


class TreeUnit:
    def __init__(self, primary_id, spouse_id=None):
        self.primary_id = primary_id
        self.spouse_id = spouse_id
        self.children = []
        self.subtree_w = 0
        self.primary_x = 0
        self.spouse_x = 0
        self.anchor_x = 0
        self.y = 0


def build_tree_layout(data, filter_couple=None):
    NODE_W = 155
    COUPLE_GAP = 48
    SIBLING_GAP = 28
    LEVEL_H = 200
    AVATAR_SIZE = 76
    AVATAR_R = AVATAR_SIZE / 2
    MARGIN = 40

    placed = set()

    def get_children_ids(p1, p2=None):
        parent_set = {p1} | ({p2} if p2 else set())
        kids = []
        for cid, info in data.items():
            if cid in placed:
                continue
            pids = [p for p in info.get("parent_ids", []) if p in data]
            if any(p in parent_set for p in pids):
                kids.append(cid)
        kids.sort(key=lambda cid: (data[cid].get("anak_ke", 1), data[cid].get("nama", "").lower()))
        return kids

    def build_unit(pid, forced_spouse=None):
        placed.add(pid)
        spouse_id = None
        if forced_spouse and forced_spouse in data and forced_spouse not in placed:
            spouse_id = forced_spouse
            placed.add(forced_spouse)
        else:
            pas_id = data[pid].get("pasangan_id")
            if pas_id and pas_id in data and pas_id not in placed:
                pas_parents = [p for p in data[pas_id].get("parent_ids", []) if p in data]
                if not pas_parents:
                    spouse_id = pas_id
                    placed.add(pas_id)

        unit = TreeUnit(pid, spouse_id)
        for cid in get_children_ids(pid, spouse_id):
            if cid not in placed:
                unit.children.append(build_unit(cid))
        return unit

    roots = []
    if filter_couple and len(filter_couple) == 2:
        id_1, id_2 = filter_couple
        if id_1 in data and id_2 in data:
            roots.append(build_unit(id_1, forced_spouse=id_2))
    else:
        root_candidates = [
            pid for pid, info in data.items() if not [p for p in info.get("parent_ids", []) if p in data]
        ]
        root_candidates.sort(key=lambda pid: (data[pid].get("anak_ke", 1), data[pid].get("nama", "").lower()))
        for pid in root_candidates:
            if pid not in placed:
                pas_id = data[pid].get("pasangan_id")
                if pas_id and pas_id in data and [p for p in data[pas_id].get("parent_ids", []) if p in data]:
                    continue
                roots.append(build_unit(pid))

        for pid in data:
            if pid not in placed:
                roots.append(build_unit(pid))

    def compute_width(unit):
        own_w = NODE_W if not unit.spouse_id else (NODE_W * 2 + COUPLE_GAP)
        if not unit.children:
            unit.subtree_w = own_w
        else:
            for c in unit.children:
                compute_width(c)
            children_w = sum(c.subtree_w for c in unit.children) + SIBLING_GAP * (len(unit.children) - 1)
            unit.subtree_w = max(own_w, children_w)

    max_level = 0

    def assign_pos(unit, left_x, level):
        nonlocal max_level
        max_level = max(max_level, level)
        center_x = left_x + unit.subtree_w / 2
        unit.y = MARGIN + level * LEVEL_H
        unit.anchor_x = center_x

        if unit.spouse_id:
            offset = (NODE_W + COUPLE_GAP) / 2
            unit.primary_x = center_x - offset
            unit.spouse_x = center_x + offset
        else:
            unit.primary_x = center_x

        if unit.children:
            children_w = sum(c.subtree_w for c in unit.children) + SIBLING_GAP * (len(unit.children) - 1)
            cur_x = center_x - children_w / 2
            for c in unit.children:
                assign_pos(c, cur_x, level + 1)
                cur_x += c.subtree_w + SIBLING_GAP

    total_w = 0
    for r in roots:
        compute_width(r)
        assign_pos(r, MARGIN + total_w, 0)
        total_w += r.subtree_w + SIBLING_GAP * 2

    svg_w = max(500, total_w + MARGIN * 2 - SIBLING_GAP * 2)
    svg_h = max(350, MARGIN * 2 + (max_level + 1) * LEVEL_H)

    return roots, svg_w, svg_h, AVATAR_SIZE, AVATAR_R, LEVEL_H


def compute_family_stats(data, roots):
    """Menghitung jumlah Anak, Menantu, Cucu, Cicit, dst. beserta rincian Laki-laki/Perempuan & Hidup/Meninggal."""
    gen_labels = {
        1: "Anak",
        2: "Cucu",
        3: "Cicit",
        4: "Canggah",
        5: "Wareng",
    }

    gen_members = {}
    menantu_ids = []
    seen_descendants = set()
    seen_menantu = set()

    def walk(unit, depth):
        if depth >= 1:
            if unit.primary_id not in seen_descendants:
                seen_descendants.add(unit.primary_id)
                gen_members.setdefault(depth, []).append(unit.primary_id)
            if unit.spouse_id and unit.spouse_id not in seen_menantu:
                seen_menantu.add(unit.spouse_id)
                menantu_ids.append(unit.spouse_id)
        for c in unit.children:
            walk(c, depth + 1)

    for r in roots:
        walk(r, 0)

    def count_details(id_list):
        lk = sum(1 for pid in id_list if data.get(pid, {}).get("gender") == "Laki-laki")
        pr = sum(1 for pid in id_list if data.get(pid, {}).get("gender") == "Perempuan")
        hidup = sum(1 for pid in id_list if data.get(pid, {}).get("status", "Hidup") == "Hidup")
        meninggal = sum(1 for pid in id_list if data.get(pid, {}).get("status", "Hidup") == "Meninggal")
        return len(id_list), lk, pr, hidup, meninggal

    stats = []
    max_depth = max(gen_members.keys()) if gen_members else 0

    anak_total, anak_lk, anak_pr, anak_hidup, anak_meninggal = count_details(gen_members.get(1, []))
    stats.append(("👶 Anak", anak_total, anak_lk, anak_pr, anak_hidup, anak_meninggal))

    men_total, men_lk, men_pr, men_hidup, men_meninggal = count_details(menantu_ids)
    stats.append(("💍 Menantu", men_total, men_lk, men_pr, men_hidup, men_meninggal))

    if max_depth >= 2:
        for d in range(2, max_depth + 1):
            label_base = gen_labels.get(d, f"Generasi ke-{d}")
            ikon = "🧒" if d == 2 else "🍼"
            tot, lk, pr, hdp, mng = count_details(gen_members.get(d, []))
            stats.append((f"{ikon} {label_base}", tot, lk, pr, hdp, mng))
    else:
        stats.append(("🧒 Cucu", 0, 0, 0, 0, 0))

    return stats


def collect_visible_ids(roots):
    """Mengumpulkan semua ID anggota yang ada dalam pohon silsilah yang sedang ditampilkan."""
    ids = set()

    def walk(unit):
        ids.add(unit.primary_id)
        if unit.spouse_id:
            ids.add(unit.spouse_id)
        for c in unit.children:
            walk(c)

    for r in roots:
        walk(r)
    return ids


def compute_relationships(data, visible_ids):
    """Mengelompokkan hubungan keluarga: Kakak Beradik, Persepupuan, Permenantuan, Pasangan."""
    by_parents = {}
    for pid in visible_ids:
        info = data.get(pid, {})
        pids = tuple(sorted(p for p in info.get("parent_ids", []) if p in data))
        if pids:
            by_parents.setdefault(pids, []).append(pid)

    kakak_beradik = {}
    for p_tuple, kids in by_parents.items():
        if len(kids) >= 2:
            kids_sorted = sorted(
                kids, key=lambda cid: (data[cid].get("anak_ke", 1), data[cid].get("nama", "").lower())
            )
            parent_names = " & ".join(data[p].get("nama", "?") for p in p_tuple)
            kakak_beradik[parent_names] = kids_sorted

    by_grandparents = {}
    for pid in visible_ids:
        info = data.get(pid, {})
        parent_ids = [p for p in info.get("parent_ids", []) if p in data]
        for p in parent_ids:
            gp_ids = tuple(sorted(gp for gp in data[p].get("parent_ids", []) if gp in data))
            if gp_ids:
                by_grandparents.setdefault(gp_ids, []).append((pid, p))

    persepupuan = {}
    for gp_tuple, entries in by_grandparents.items():
        distinct_parents = {p for _, p in entries}
        if len(distinct_parents) >= 2:
            gp_names = " & ".join(data[gp].get("nama", "?") for gp in gp_tuple)
            seen_c = set()
            unique_entries = []
            for cid, pid_ortu in entries:
                if cid not in seen_c:
                    seen_c.add(cid)
                    unique_entries.append((cid, pid_ortu))
            unique_entries.sort(key=lambda item: (data[item[0]].get("nama", "").lower(), data[item[0]].get("anak_ke", 1)))
            persepupuan[gp_names] = unique_entries

    permenantuan = {}
    seen_menantu = set()
    for pid in visible_ids:
        info = data.get(pid, {})
        pids = tuple(sorted(p for p in info.get("parent_ids", []) if p in data))
        pas_id = info.get("pasangan_id")
        if pids and pas_id and pas_id in visible_ids:
            pas_pids = [p for p in data[pas_id].get("parent_ids", []) if p in data]
            if not pas_pids and pas_id not in seen_menantu:
                seen_menantu.add(pas_id)
                mertua_names = " & ".join(data[p].get("nama", "?") for p in pids)
                permenantuan.setdefault(mertua_names, []).append((pas_id, pid))

    pasangan_list = []
    seen_pairs = set()
    for pid in visible_ids:
        pas_id = data.get(pid, {}).get("pasangan_id")
        if pas_id and pas_id in visible_ids:
            pair = tuple(sorted([pid, pas_id]))
            if pair not in seen_pairs:
                seen_pairs.add(pair)
                pasangan_list.append(pair)

    return {
        "kakak_beradik": kakak_beradik,
        "persepupuan": persepupuan,
        "permenantuan": permenantuan,
        "pasangan": pasangan_list,
    }


def get_ancestors_with_dist(data, start_id):
    """Mengembalikan dict {ancestor_id: jarak_generasi} dari start_id ke atas."""
    ancestors = {start_id: 0}
    queue = deque([(start_id, 0)])
    while queue:
        curr, dist = queue.popleft()
        for p in data.get(curr, {}).get("parent_ids", []):
            if p in data and p not in ancestors:
                ancestors[p] = dist + 1
                queue.append((p, dist + 1))
    return ancestors


def describe_blood_relation(data, id_a, id_b, d_a, d_b):
    """Menjelaskan hubungan darah dari sudut pandang: A adalah [hasil] dari B."""
    g_a = data[id_a].get("gender", "Laki-laki")
    if d_a == 0 and d_b == 1:
        return "Ayah" if g_a == "Laki-laki" else "Ibu"
    if d_a == 1 and d_b == 0:
        return "Anak Laki-laki" if g_a == "Laki-laki" else "Anak Perempuan"
    if d_a == 0 and d_b == 2:
        return "Kakek" if g_a == "Laki-laki" else "Nenek"
    if d_a == 2 and d_b == 0:
        return "Cucu"
    if d_a == 0 and d_b == 3:
        return "Buyut (Kakek/Nenek Buyut)"
    if d_a == 3 and d_b == 0:
        return "Cicit"
    if d_a == 0 and d_b >= 4:
        return f"Leluhur ({d_b} generasi di atas)"
    if d_b == 0 and d_a >= 4:
        return f"Keturunan ({d_a} generasi di bawah)"
    if d_a == 1 and d_b == 1:
        ak_a = data[id_a].get("anak_ke", 1)
        ak_b = data[id_b].get("anak_ke", 1)
        if ak_a < ak_b:
            return "Kakak Kandung"
        elif ak_a > ak_b:
            return "Adik Kandung"
        return "Saudara Kandung (Kakak/Adik)"
    if d_a == 1 and d_b == 2:
        return "Paman (Om)" if g_a == "Laki-laki" else "Bibi (Tante)"
    if d_a == 2 and d_b == 1:
        return "Keponakan"
    if d_a == 1 and d_b >= 3:
        return "Paman/Bibi Jauh"
    if d_b == 1 and d_a >= 3:
        return "Keponakan Jauh"
    if d_a == 2 and d_b == 2:
        return "Sepupu (Sepupu 1x)"
    if d_a == 3 and d_b == 3:
        return "Sepupu Kedua (Sepupu 2x)"
    if d_a == d_b:
        return f"Sepupu ke-{d_a - 1}"
    if d_a < d_b:
        return "Paman/Bibi Jauh (Sepupu Orang Tua)"
    return "Keponakan Jauh (Anak dari Sepupu)"


def cek_hubungan_dua_orang(data, id_a, id_b):
    """Mengembalikan tuple (baris_a_ke_b, baris_b_ke_a) lengkap dengan keterangan asal hubungan."""
    if id_a not in data or id_b not in data:
        return ("Data anggota tidak ditemukan.", "")

    nama_a = data[id_a].get("nama", "Tanpa Nama")
    nama_b = data[id_b].get("nama", "Tanpa Nama")

    if id_a == id_b:
        return (f"**{nama_a}** dan **{nama_b}** adalah orang yang sama.", "")

    g_a = data[id_a].get("gender", "Laki-laki")
    g_b = data[id_b].get("gender", "Laki-laki")

    if data[id_a].get("pasangan_id") == id_b:
        peran_a = "Suami" if g_a == "Laki-laki" else "Istri"
        peran_b = "Suami" if g_b == "Laki-laki" else "Istri"
        tgl_nikah = get_couple_marriage_date(data, id_a, id_b)
        ket_nikah = f" *(menikah: {tgl_nikah})*" if tgl_nikah else ""
        return (
            f"**{nama_a}** adalah **{peran_a}** dari **{nama_b}**{ket_nikah}.",
            f"**{nama_b}** adalah **{peran_b}** dari **{nama_a}**{ket_nikah}.",
        )

    # 1. Hubungan darah langsung / leluhur bersama
    anc_a = get_ancestors_with_dist(data, id_a)
    anc_b = get_ancestors_with_dist(data, id_b)
    common = set(anc_a.keys()) & set(anc_b.keys())

    if common:
        best_lca = min(common, key=lambda c: anc_a[c] + anc_b[c])
        d_a, d_b = anc_a[best_lca], anc_b[best_lca]
        rel_ab = describe_blood_relation(data, id_a, id_b, d_a, d_b)
        rel_ba = describe_blood_relation(data, id_b, id_a, d_b, d_a)
        lca_name = data[best_lca].get("nama", "?")
        ket = f" *(leluhur bersama: {lca_name})*" if (d_a > 0 and d_b > 0) else ""
        return (
            f"**{nama_a}** adalah **{rel_ab}** dari **{nama_b}**{ket}.",
            f"**{nama_b}** adalah **{rel_ba}** dari **{nama_a}**{ket}.",
        )

    # 2. Hubungan pernikahan melalui pasangan A atau pasangan B
    def format_inlaw(id_spouse_side, id_blood_side, pas_id, da, db):
        n_sp = data[id_spouse_side].get("nama", "?")
        n_bl = data[id_blood_side].get("nama", "?")
        n_pas = data[pas_id].get("nama", "?")
        g_sp = data[id_spouse_side].get("gender", "Laki-laki")
        g_pas = data[pas_id].get("gender", "Laki-laki")
        sebutan_pas_ke_sp = "suami" if g_sp == "Laki-laki" else "istri"

        if da == 1 and db == 0:
            return (
                f"**{n_sp}** adalah **Menantu** dari **{n_bl}** *({sebutan_pas_ke_sp} dari anak {n_bl}, {n_pas})*.",
                f"**{n_bl}** adalah **Mertua** dari **{n_sp}** *(orang tua dari {n_pas})*.",
            )
        if da == 0 and db == 1:
            return (
                f"**{n_sp}** adalah **Mertua** dari **{n_bl}** *(orang tua dari {n_pas})*.",
                f"**{n_bl}** adalah **Menantu** dari **{n_sp}** *(pasangan dari anak {n_sp}, {n_pas})*.",
            )
        if da == 1 and db == 1:
            return (
                f"**{n_sp}** adalah **Ipar** dari **{n_bl}** *({sebutan_pas_ke_sp} dari saudara {n_bl}, {n_pas})*.",
                f"**{n_bl}** adalah **Ipar** dari **{n_sp}** *(saudara dari {n_pas})*.",
            )
        if da == 1 and db == 2:
            seb_sp = "Paman (Ipar)" if g_sp == "Laki-laki" else "Bibi (Ipar)"
            seb_pas = "paman" if g_pas == "Laki-laki" else "bibi"
            return (
                f"**{n_sp}** adalah **{seb_sp}** dari **{n_bl}** *({sebutan_pas_ke_sp} dari {seb_pas}, {n_pas})*.",
                f"**{n_bl}** adalah **Keponakan (Ipar)** dari **{n_sp}** *(keponakan dari {n_pas})*.",
            )
        if da == 2 and db == 1:
            seb_bl = "Paman (Ipar)" if data[id_blood_side].get("gender") == "Laki-laki" else "Bibi (Ipar)"
            return (
                f"**{n_sp}** adalah **Keponakan (Ipar)** dari **{n_bl}** *({sebutan_pas_ke_sp} dari keponakan {n_bl}, {n_pas})*.",
                f"**{n_bl}** adalah **{seb_bl}** dari **{n_sp}** *(saudara orang tua {n_pas})*.",
            )
        if da == 2 and db == 2:
            return (
                f"**{n_sp}** adalah **Sepupu (Ipar)** dari **{n_bl}** *({sebutan_pas_ke_sp} dari sepupu {n_bl}, {n_pas})*.",
                f"**{n_bl}** adalah **Sepupu (Ipar)** dari **{n_sp}** *(sepupu dari {n_pas})*.",
            )
        return None

    pas_a = data[id_a].get("pasangan_id")
    if pas_a and pas_a in data:
        anc_pa = get_ancestors_with_dist(data, pas_a)
        common_pa = set(anc_pa.keys()) & set(anc_b.keys())
        if common_pa:
            best = min(common_pa, key=lambda c: anc_pa[c] + anc_b[c])
            res = format_inlaw(id_a, id_b, pas_a, anc_pa[best], anc_b[best])
            if res:
                return res

    pas_b = data[id_b].get("pasangan_id")
    if pas_b and pas_b in data:
        anc_pb = get_ancestors_with_dist(data, pas_b)
        common_pb = set(anc_a.keys()) & set(anc_pb.keys())
        if common_pb:
            best = min(common_pb, key=lambda c: anc_a[c] + anc_pb[c])
            res = format_inlaw(id_b, id_a, pas_b, anc_pb[best], anc_a[best])
            if res:
                return (res[1], res[0])

    # 3. Cek Besan (anak A menikah dengan anak B)
    anak_a = [cid for cid, info in data.items() if id_a in info.get("parent_ids", [])]
    anak_b = [cid for cid, info in data.items() if id_b in info.get("parent_ids", [])]
    for ca in anak_a:
        cb = data[ca].get("pasangan_id")
        if cb in anak_b:
            n_ca, n_cb = data[ca].get("nama", "?"), data[cb].get("nama", "?")
            return (
                f"**{nama_a}** adalah **Besan** dari **{nama_b}** *(anak {n_ca} menikah dengan {n_cb})*.",
                f"**{nama_b}** adalah **Besan** dari **{nama_a}** *(anak {n_cb} menikah dengan {n_ca})*.",
            )

    # 4. Fallback BFS jalur terpendek di graf keluarga
    adj = {pid: [] for pid in data}
    for pid, info in data.items():
        for p in info.get("parent_ids", []):
            if p in data:
                adj[pid].append((p, "orang tua"))
                adj[p].append((pid, "anak"))
        pas = info.get("pasangan_id")
        if pas and pas in data:
            adj[pid].append((pas, "pasangan"))

    visited = {id_a}
    q = deque([(id_a, [])])
    while q:
        curr, path = q.popleft()
        if curr == id_b:
            langkah = " ➔ ".join(f"{data[nxt].get('nama', '?')} ({rel})" for nxt, rel in path)
            return (
                f"**{nama_a}** adalah **Kerabat Jauh** dari **{nama_b}** *(jalur: {nama_a} ➔ {langkah})*.",
                f"**{nama_b}** adalah **Kerabat Jauh** dari **{nama_a}**.",
            )
        for nxt, rel in adj.get(curr, []):
            if nxt not in visited:
                visited.add(nxt)
                q.append((nxt, path + [(nxt, rel)]))

    return (f"**{nama_a}** dan **{nama_b}** belum memiliki hubungan darah atau pernikahan yang tercatat.", "")


def buat_grafik_silsilah_svg(data, roots, svg_w, svg_h, AVATAR_SIZE, AVATAR_R, LEVEL_H):
    lines = []
    nodes_svg = []

    def render_person(pid, cx, cy):
        info = data[pid]
        nama = html.escape(info.get("nama", "Tanpa Nama"))
        ttl = html.escape(info.get("ttl", "").strip())
        gender = info.get("gender", "Laki-laki")
        status = info.get("status", "Hidup")
        ikon = "♂" if gender == "Laki-laki" else "♀"
        color_text = "#0D47A1" if gender == "Laki-laki" else "#880E4F"
        if status == "Meninggal":
            color_text = "#546E7A" if gender == "Laki-laki" else "#6D4C57"

        foto_val = info.get("foto", "")
        if not (isinstance(foto_val, str) and foto_val.startswith("data:image")):
            foto_val = process_avatar_b64(foto_val, gender=gender, status=status)

        nodes_svg.append(
            f'<image href="{foto_val}" x="{cx - AVATAR_R}" y="{cy}" width="{AVATAR_SIZE}" height="{AVATAR_SIZE}" />'
        )
        nodes_svg.append(
            f'<text x="{cx}" y="{cy + AVATAR_SIZE + 18}" text-anchor="middle" '
            f'font-family="Helvetica, Arial, sans-serif" font-size="13" font-weight="bold" fill="{color_text}">'
            f'{ikon} {nama}</text>'
        )
        if ttl:
            nodes_svg.append(
                f'<text x="{cx}" y="{cy + AVATAR_SIZE + 35}" text-anchor="middle" '
                f'font-family="Helvetica, Arial, sans-serif" font-size="11" fill="#555555">{ttl}</text>'
            )

    def render_unit(unit):
        render_person(unit.primary_id, unit.primary_x, unit.y)
        if unit.spouse_id:
            render_person(unit.spouse_id, unit.spouse_x, unit.y)
            my = unit.y + AVATAR_R
            lines.append(
                f'<line x1="{unit.primary_x + AVATAR_R}" y1="{my}" x2="{unit.spouse_x - AVATAR_R}" y2="{my}" '
                f'stroke="#E91E63" stroke-width="2.5" />'
            )
            lines.append(f'<circle cx="{unit.anchor_x}" cy="{my}" r="5" fill="#E91E63" />')
            tgl_nikah = get_couple_marriage_date(data, unit.primary_id, unit.spouse_id)
            if tgl_nikah:
                nodes_svg.append(
                    f'<text x="{unit.anchor_x}" y="{my - 11}" text-anchor="middle" '
                    f'font-family="Helvetica, Arial, sans-serif" font-size="10" font-weight="600" fill="#B45309">'
                    f'💍 {html.escape(tgl_nikah)}</text>'
                )
            start_y = my
        else:
            start_y = unit.y + AVATAR_SIZE + (44 if data[unit.primary_id].get("ttl", "").strip() else 26)

        if unit.children:
            bus_y = unit.y + LEVEL_H - 32
            child_xs = [c.primary_x for c in unit.children]
            if len(unit.children) == 1 and abs(unit.anchor_x - child_xs[0]) < 1:
                lines.append(
                    f'<line x1="{unit.anchor_x}" y1="{start_y}" x2="{child_xs[0]}" y2="{unit.children[0].y}" '
                    f'stroke="#455A64" stroke-width="2" />'
                )
            else:
                lines.append(
                    f'<line x1="{unit.anchor_x}" y1="{start_y}" x2="{unit.anchor_x}" y2="{bus_y}" '
                    f'stroke="#455A64" stroke-width="2" />'
                )
                hx1 = min(min(child_xs), unit.anchor_x)
                hx2 = max(max(child_xs), unit.anchor_x)
                lines.append(
                    f'<line x1="{hx1}" y1="{bus_y}" x2="{hx2}" y2="{bus_y}" stroke="#455A64" stroke-width="2" />'
                )
                for c in unit.children:
                    lines.append(
                        f'<line x1="{c.primary_x}" y1="{bus_y}" x2="{c.primary_x}" y2="{c.y}" '
                        f'stroke="#455A64" stroke-width="2" />'
                    )

            for c in unit.children:
                render_unit(c)

    for r in roots:
        render_unit(r)

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" '
        f'viewBox="0 0 {svg_w} {svg_h}">'
        + "\n".join(lines)
        + "\n"
        + "\n".join(nodes_svg)
        + "</svg>"
    )


def export_all_formats(data, roots, svg_w, svg_h, AVATAR_SIZE, AVATAR_R, LEVEL_H, scale=2):
    """Merender silsilah menjadi file PNG, JPG, WEBP (IMG), dan PDF beresolusi tinggi."""
    img_w = int(svg_w * scale)
    img_h = int(svg_h * scale)
    canvas = Image.new("RGBA", (img_w, img_h), (255, 255, 255, 255))
    draw = ImageDraw.Draw(canvas)

    def get_font(size, bold=False):
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
        for path in candidates:
            if os.path.exists(path):
                try:
                    return ImageFont.truetype(path, int(size * scale))
                except Exception:
                    pass
        return ImageFont.load_default()

    font_name = get_font(13, bold=True)
    font_ttl = get_font(11, bold=False)
    font_nikah = get_font(10, bold=True)

    def draw_person(pid, cx, cy):
        info = data[pid]
        nama = info.get("nama", "Tanpa Nama")
        ttl = info.get("ttl", "").strip()
        gender = info.get("gender", "Laki-laki")
        status = info.get("status", "Hidup")
        ikon = "♂" if gender == "Laki-laki" else "♀"
        color_text = "#0D47A1" if gender == "Laki-laki" else "#880E4F"
        if status == "Meninggal":
            color_text = "#546E7A" if gender == "Laki-laki" else "#6D4C57"

        foto_val = info.get("foto", "")
        if not (isinstance(foto_val, str) and foto_val.startswith("data:image")):
            foto_val = process_avatar_b64(foto_val, gender=gender, status=status)

        raw_b64 = foto_val.split(",", 1)[1]
        av_img = Image.open(io.BytesIO(base64.b64decode(raw_b64))).convert("RGBA")
        av_s = int(AVATAR_SIZE * scale)
        av_img = av_img.resize((av_s, av_s), Image.Resampling.LANCZOS)
        ax = int((cx - AVATAR_R) * scale)
        ay = int(cy * scale)
        canvas.paste(av_img, (ax, ay), av_img)

        draw.text(
            (cx * scale, (cy + AVATAR_SIZE + 14) * scale),
            f"{ikon} {nama}",
            fill=color_text,
            font=font_name,
            anchor="mm",
        )
        if ttl:
            draw.text(
                (cx * scale, (cy + AVATAR_SIZE + 31) * scale),
                ttl,
                fill="#555555",
                font=font_ttl,
                anchor="mm",
            )

    def draw_unit(unit):
        if unit.spouse_id:
            my = unit.y + AVATAR_R
            draw.line(
                [(unit.primary_x + AVATAR_R) * scale, my * scale, (unit.spouse_x - AVATAR_R) * scale, my * scale],
                fill="#E91E63",
                width=max(2, int(2.5 * scale)),
            )
            r_px = 5 * scale
            draw.ellipse(
                [unit.anchor_x * scale - r_px, my * scale - r_px, unit.anchor_x * scale + r_px, my * scale + r_px],
                fill="#E91E63",
            )
            tgl_nikah = get_couple_marriage_date(data, unit.primary_id, unit.spouse_id)
            if tgl_nikah:
                draw.text(
                    (unit.anchor_x * scale, (my - 14) * scale),
                    tgl_nikah,
                    fill="#B45309",
                    font=font_nikah,
                    anchor="mm",
                )
            start_y = my
        else:
            start_y = unit.y + AVATAR_SIZE + (44 if data[unit.primary_id].get("ttl", "").strip() else 26)

        if unit.children:
            bus_y = unit.y + LEVEL_H - 32
            child_xs = [c.primary_x for c in unit.children]
            line_w = max(2, int(2 * scale))
            if len(unit.children) == 1 and abs(unit.anchor_x - child_xs[0]) < 1:
                draw.line(
                    [unit.anchor_x * scale, start_y * scale, child_xs[0] * scale, unit.children[0].y * scale],
                    fill="#455A64",
                    width=line_w,
                )
            else:
                draw.line(
                    [unit.anchor_x * scale, start_y * scale, unit.anchor_x * scale, bus_y * scale],
                    fill="#455A64",
                    width=line_w,
                )
                hx1 = min(min(child_xs), unit.anchor_x)
                hx2 = max(max(child_xs), unit.anchor_x)
                draw.line([hx1 * scale, bus_y * scale, hx2 * scale, bus_y * scale], fill="#455A64", width=line_w)
                for c in unit.children:
                    draw.line(
                        [c.primary_x * scale, bus_y * scale, c.primary_x * scale, c.y * scale],
                        fill="#455A64",
                        width=line_w,
                    )

            for c in unit.children:
                draw_unit(c)

        draw_person(unit.primary_id, unit.primary_x, unit.y)
        if unit.spouse_id:
            draw_person(unit.spouse_id, unit.spouse_x, unit.y)

    for r in roots:
        draw_unit(r)

    rgb_canvas = canvas.convert("RGB")

    png_buf = io.BytesIO()
    canvas.save(png_buf, format="PNG")

    jpg_buf = io.BytesIO()
    rgb_canvas.save(jpg_buf, format="JPEG", quality=95)

    webp_buf = io.BytesIO()
    canvas.save(webp_buf, format="WEBP", quality=95)

    pdf_buf = io.BytesIO()
    rgb_canvas.save(pdf_buf, format="PDF", resolution=150.0)

    return png_buf.getvalue(), jpg_buf.getvalue(), webp_buf.getvalue(), pdf_buf.getvalue()


def display_interactive_family_tree(svg_code):
    html_code = f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="utf-8">
      <style>
        body {{ margin: 0; padding: 0; overflow: hidden; font-family: sans-serif; user-select: none; }}
        #canvas-container {{
          width: 100%; height: 640px; border: 1px solid #d0d7de; border-radius: 12px;
          overflow: hidden; position: relative; background-color: #fafbfc; cursor: grab;
        }}
        #canvas-container:active {{ cursor: grabbing; }}
        #controls {{
          position: absolute; top: 14px; right: 14px; z-index: 1000; display: flex; gap: 6px;
          background: rgba(255, 255, 255, 0.95); padding: 6px 8px; border-radius: 8px;
          box-shadow: 0 4px 14px rgba(0,0,0,0.12); border: 1px solid #e1e4e8;
        }}
        .btn {{
          padding: 6px 12px; cursor: pointer; border: 1px solid #d0d7de; border-radius: 6px;
          background: #fff; font-weight: 600; font-size: 13px; color: #24292e;
        }}
        .btn:hover {{ background: #f3f4f6; border-color: #0969da; color: #0969da; }}
        #viewport {{
          width: 100%; height: 100%; transform-origin: 0 0;
          display: flex; align-items: center; justify-content: center;
        }}
        svg {{ flex-shrink: 0; }}
      </style>
    </head>
    <body>
      <div id="canvas-container">
        <div id="controls">
          <button class="btn" onclick="zoomIn()">🔍➕ Zoom In</button>
          <button class="btn" onclick="zoomOut()">🔍➖ Zoom Out</button>
          <button class="btn" onclick="resetZoom()">🔄 Reset</button>
        </div>
        <div id="viewport">{svg_code}</div>
      </div>
      <script>
        const container = document.getElementById('canvas-container');
        const viewport = document.getElementById('viewport');
        let scale = 1, pointX = 0, pointY = 0, isDragging = false, startX = 0, startY = 0;

        function setTransform() {{
          viewport.style.transform = `translate(${{pointX}}px, ${{pointY}}px) scale(${{scale}})`;
        }}
        function zoomIn() {{ scale *= 1.25; setTransform(); }}
        function zoomOut() {{ scale /= 1.25; setTransform(); }}
        function resetZoom() {{ scale = 1; pointX = 0; pointY = 0; setTransform(); }}

        container.addEventListener('mousedown', (e) => {{
          if (e.target.closest('#controls')) return;
          isDragging = true; startX = e.clientX - pointX; startY = e.clientY - pointY;
        }});
        window.addEventListener('mouseup', () => {{ isDragging = false; }});
        container.addEventListener('mousemove', (e) => {{
          if (!isDragging) return;
          e.preventDefault(); pointX = e.clientX - startX; pointY = e.clientY - startY; setTransform();
        }});
        container.addEventListener('wheel', (e) => {{
          e.preventDefault();
          const rect = container.getBoundingClientRect();
          const mouseX = e.clientX - rect.left, mouseY = e.clientY - rect.top;
          const delta = (e.deltaY < 0) ? 1.15 : 0.85;
          const newScale = scale * delta;
          if (newScale < 0.15 || newScale > 6) return;
          pointX = mouseX - (mouseX - pointX) * delta;
          pointY = mouseY - (mouseY - pointY) * delta;
          scale = newScale; setTransform();
        }}, {{ passive: false }});
      </script>
    </body>
    </html>
    """
    components.html(html_code, height=670)


# --- INISIALISASI ---
load_data()
data = st.session_state.keluarga

st.title("🌳 Pohon Silsilah Keluarga")

# --- SIDEBAR: TAMBAH, EDIT & SIMPAN PERMANEN ---
with st.sidebar:
    if is_github_sync_configured():
        st.success("☁️ Auto-Save GitHub Aktif (Data tersimpan permanen)")
    else:
        st.info("💾 Mode Simpan Lokal — gunakan Backup/Secrets agar permanen")

    tab_tambah, tab_edit = st.tabs(["➕ Tambah Anggota", "✏️ Edit / Hapus"])

    with tab_tambah:
        daftar_calon_pasangan = {"-- Belum Menikah / Tidak Ada --": None}
        for pid, info in sorted(data.items(), key=lambda x: x[1].get("nama", "").lower()):
            nama_kandidat = info.get("nama", "Tanpa Nama")
            if nama_kandidat in daftar_calon_pasangan:
                nama_kandidat = f"{nama_kandidat} [{pid[-4:]}]"
            daftar_calon_pasangan[nama_kandidat] = pid

        with st.form("form_tambah", clear_on_submit=True):
            nama_baru = st.text_input("Nama Lengkap*")
            ttl_baru = st.text_input("Tempat, Tanggal Lahir (TTL)", placeholder="Contoh: Jakarta, 12 Mei 1980")
            gender_baru = st.selectbox("Jenis Kelamin", ["Laki-laki", "Perempuan"])
            status_baru = st.selectbox("Status", ["Hidup", "Meninggal"])

            foto_file = st.file_uploader("🖼️ Foto Profil (Opsional)", type=["png", "jpg", "jpeg", "webp"])

            opsi_ortu = get_opsi_orang_tua()
            pilihan_ortu = st.selectbox("Orang Tua (Pasangan)", list(opsi_ortu.keys()))
            anak_ke_baru = st.number_input("Anak ke-", min_value=1, step=1, value=1)

            pilihan_pasangan = st.selectbox("Pasangan (Menikah dengan)", list(daftar_calon_pasangan.keys()))
            tgl_nikah_baru = st.text_input(
                "💍 Tanggal Pernikahan (isi jika sudah memilih pasangan)",
                placeholder="Contoh: 17 Agustus 2010",
            )

            submit_tambah = st.form_submit_button("Simpan Anggota", use_container_width=True)

            if submit_tambah:
                if not nama_baru.strip():
                    st.error("Nama tidak boleh kosong!")
                else:
                    new_id = f"p_{uuid.uuid4().hex[:8]}"
                    foto_b64 = ""
                    if foto_file:
                        foto_b64 = process_avatar_b64(foto_file, gender=gender_baru, status=status_baru)

                    data[new_id] = {
                        "nama": nama_baru.strip(),
                        "ttl": ttl_baru.strip(),
                        "gender": gender_baru,
                        "status": status_baru,
                        "foto": foto_b64,
                        "pasangan_id": None,
                        "tanggal_nikah": "",
                        "parent_ids": opsi_ortu[pilihan_ortu],
                        "anak_ke": int(anak_ke_baru),
                    }
                    pas_id = daftar_calon_pasangan[pilihan_pasangan]
                    if pas_id:
                        set_pasangan(new_id, pas_id, tanggal_nikah=tgl_nikah_baru)

                    save_data()
                    st.success(f"**{nama_baru}** berhasil ditambahkan!")
                    st.rerun()

    with tab_edit:
        if not data:
            st.info("Belum ada data anggota untuk diedit.")
        else:
            daftar_anggota = {}
            for pid, info in sorted(data.items(), key=lambda x: x[1].get("nama", "").lower()):
                label = f"{info.get('nama', 'Tanpa Nama')} ({info.get('gender', 'Laki-laki')})"
                if label in daftar_anggota:
                    label = f"{label} [{pid[-4:]}]"
                daftar_anggota[label] = pid

            pilih_label = st.selectbox("Pilih Anggota", list(daftar_anggota.keys()))
            edit_id = daftar_anggota[pilih_label]
            info_saat_ini = data[edit_id]

            with st.form("form_edit"):
                edit_nama = st.text_input("Nama Lengkap", value=info_saat_ini.get("nama", ""))
                edit_ttl = st.text_input("Tempat, Tanggal Lahir (TTL)", value=info_saat_ini.get("ttl", ""))
                edit_gender = st.selectbox(
                    "Jenis Kelamin",
                    ["Laki-laki", "Perempuan"],
                    index=0 if info_saat_ini.get("gender", "Laki-laki") == "Laki-laki" else 1,
                )
                edit_status = st.selectbox(
                    "Status",
                    ["Hidup", "Meninggal"],
                    index=0 if info_saat_ini.get("status", "Hidup") == "Hidup" else 1,
                )

                edit_foto_file = st.file_uploader("🖼️ Ubah Foto Profil (Opsional)", type=["png", "jpg", "jpeg", "webp"])

                opsi_ortu_edit = get_opsi_orang_tua(exclude_id=edit_id)
                label_ortu_awal = cari_label_orang_tua_saat_ini(info_saat_ini.get("parent_ids", []), opsi_ortu_edit)
                list_ortu_keys = list(opsi_ortu_edit.keys())
                idx_ortu = list_ortu_keys.index(label_ortu_awal) if label_ortu_awal in list_ortu_keys else 0
                edit_ortu = st.selectbox("Orang Tua (Pasangan)", list_ortu_keys, index=idx_ortu)

                edit_anak_ke = st.number_input(
                    "Anak ke-",
                    min_value=1,
                    step=1,
                    value=int(info_saat_ini.get("anak_ke", 1)),
                )

                opsi_pas_edit = {"-- Belum Menikah / Tidak Ada --": None}
                label_pas_awal = "-- Belum Menikah / Tidak Ada --"
                for pid, info in sorted(data.items(), key=lambda x: x[1].get("nama", "").lower()):
                    if pid != edit_id:
                        nama_kandidat = info.get("nama", "Tanpa Nama")
                        if nama_kandidat in opsi_pas_edit:
                            nama_kandidat = f"{nama_kandidat} [{pid[-4:]}]"
                        opsi_pas_edit[nama_kandidat] = pid
                        if pid == info_saat_ini.get("pasangan_id"):
                            label_pas_awal = nama_kandidat

                list_pas_keys = list(opsi_pas_edit.keys())
                idx_pas = list_pas_keys.index(label_pas_awal) if label_pas_awal in list_pas_keys else 0
                edit_pasangan = st.selectbox("Pasangan (Menikah dengan)", list_pas_keys, index=idx_pas)

                pas_saat_ini = info_saat_ini.get("pasangan_id")
                tgl_nikah_awal = get_couple_marriage_date(data, edit_id, pas_saat_ini) if pas_saat_ini else ""
                edit_tgl_nikah = st.text_input(
                    "💍 Tanggal Pernikahan (isi jika memiliki pasangan)",
                    value=tgl_nikah_awal,
                    placeholder="Contoh: 17 Agustus 2010",
                )

                col1, col2 = st.columns(2)
                simpan_edit = col1.form_submit_button("💾 Simpan", use_container_width=True)
                hapus_anggota = col2.form_submit_button("🗑️ Hapus", use_container_width=True)

                if simpan_edit:
                    if not edit_nama.strip():
                        st.error("Nama tidak boleh kosong!")
                    else:
                        data[edit_id]["nama"] = edit_nama.strip()
                        data[edit_id]["ttl"] = edit_ttl.strip()
                        data[edit_id]["gender"] = edit_gender
                        data[edit_id]["status"] = edit_status
                        data[edit_id]["parent_ids"] = opsi_ortu_edit[edit_ortu]
                        data[edit_id]["anak_ke"] = int(edit_anak_ke)

                        if edit_foto_file:
                            data[edit_id]["foto"] = process_avatar_b64(
                                edit_foto_file, gender=edit_gender, status=edit_status
                            )
                        elif data[edit_id].get("foto"):
                            data[edit_id]["foto"] = process_avatar_b64(
                                data[edit_id]["foto"], gender=edit_gender, status=edit_status
                            )

                        pas_baru_id = opsi_pas_edit[edit_pasangan]
                        set_pasangan(edit_id, pas_baru_id, tanggal_nikah=edit_tgl_nikah if pas_baru_id else "")
                        save_data()
                        st.success("Perubahan disimpan!")
                        st.rerun()

                if hapus_anggota:
                    set_pasangan(edit_id, None)
                    for pid, info in data.items():
                        if edit_id in info.get("parent_ids", []):
                            info["parent_ids"] = [p for p in info["parent_ids"] if p != edit_id]
                    del data[edit_id]
                    save_data()
                    st.warning("Anggota telah dihapus.")
                    st.rerun()

    with st.expander("💾 Backup & Restore Data"):
        if data:
            st.download_button(
                "⬇️ Download Backup (.json)",
                data=json.dumps(data, ensure_ascii=False, indent=2),
                file_name="data_keluarga.json",
                mime="application/json",
                use_container_width=True,
            )
        uploaded_json = st.file_uploader("⬆️ Restore dari Backup (.json)", type=["json"])
        if uploaded_json and st.button("Muat Data Backup", use_container_width=True):
            try:
                loaded = normalize_data(json.load(uploaded_json))
                st.session_state.keluarga = loaded
                save_data()
                st.success("Data berhasil dipulihkan!")
                st.rerun()
            except Exception as e:
                st.error(f"File tidak valid: {e}")

# --- AREA UTAMA: PILIHAN KELUARGA, STATISTIK, DOWNLOAD, CANVAS, HUBUNGAN & CEK HUBUNGAN ---
if not data:
    st.info("👈 Silakan mulai tambahkan anggota keluarga melalui panel di sebelah kiri.")
else:
    opsi_tampilan = get_opsi_tampilan_pasangan()
    col_view, col_dl = st.columns([4, 1], vertical_alignment="bottom")

    with col_view:
        pilihan_view = st.selectbox(
            "👨‍👩‍👧‍👦 Pilih Tampilan Silsilah",
            list(opsi_tampilan.keys()),
            index=None,
            placeholder="Pilih Keluarga : Pasangan (kosongkan untuk semua)",
        )
    filter_couple = opsi_tampilan[pilihan_view] if pilihan_view else None

    roots, svg_w, svg_h, AVATAR_SIZE, AVATAR_R, LEVEL_H = build_tree_layout(data, filter_couple=filter_couple)
    svg_result = buat_grafik_silsilah_svg(data, roots, svg_w, svg_h, AVATAR_SIZE, AVATAR_R, LEVEL_H)
    png_bytes, jpg_bytes, webp_bytes, pdf_bytes = export_all_formats(
        data, roots, svg_w, svg_h, AVATAR_SIZE, AVATAR_R, LEVEL_H
    )

    if filter_couple and pilihan_view:
        slug_nama = re.sub(r"[^a-zA-Z0-9]+", "_", pilihan_view.replace("Keluarga :", "")).strip("_").lower()
        base_filename = f"silsilah_keluarga_{slug_nama}"
    else:
        base_filename = "silsilah_keluarga"

    with col_dl:
        with st.popover("⬇️ Download", use_container_width=True):
            st.caption("Pilih format file:")
            st.download_button(
                "🖼️ PNG (.png)",
                data=png_bytes,
                file_name=f"{base_filename}.png",
                mime="image/png",
                use_container_width=True,
            )
            st.download_button(
                "🖼️ JPG (.jpg)",
                data=jpg_bytes,
                file_name=f"{base_filename}.jpg",
                mime="image/jpeg",
                use_container_width=True,
            )
            st.download_button(
                "🖼️ IMG / WEBP (.webp)",
                data=webp_bytes,
                file_name=f"{base_filename}.webp",
                mime="image/webp",
                use_container_width=True,
            )
            st.download_button(
                "📐 SVG (.svg)",
                data=svg_result.encode("utf-8"),
                file_name=f"{base_filename}.svg",
                mime="image/svg+xml",
                use_container_width=True,
            )
            st.download_button(
                "📄 PDF (.pdf)",
                data=pdf_bytes,
                file_name=f"{base_filename}.pdf",
                mime="application/pdf",
                use_container_width=True,
            )

    # --- STATISTIK JUMLAH KETURUNAN & MENANTU (DENGAN RINCIAN L/P & HIDUP/MENINGGAL) ---
    stats_list = compute_family_stats(data, roots)
    stat_cols = st.columns(len(stats_list))
    for col, (label, total, lk, pr, hidup, meninggal) in zip(stat_cols, stats_list):
        with col:
            st.markdown(
                f"""
                <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:10px 12px;margin-bottom:8px;">
                  <div style="font-size:13px;color:#475569;font-weight:600;">{label}</div>
                  <div style="font-size:24px;font-weight:700;color:#0f172a;line-height:1.2;margin:2px 0;">{total}</div>
                  <div style="font-size:12px;color:#334155;">
                    <span style="color:#1565C0;font-weight:600;">♂ {lk} Laki-laki</span>
                    &nbsp;·&nbsp;
                    <span style="color:#C2185B;font-weight:600;">♀ {pr} Perempuan</span>
                  </div>
                  <div style="font-size:12px;color:#334155;margin-top:2px;">
                    <span style="color:#15803D;font-weight:600;">🟢 {hidup} Hidup</span>
                    &nbsp;·&nbsp;
                    <span style="color:#64748B;font-weight:600;">🕊️ {meninggal} Meninggal</span>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.caption(
        "💡 **Tips Interaktif:** Gunakan **Scroll Mouse** untuk Zoom In/Out | **Klik & Tahan (Drag)** untuk menggeser canvas silsilah."
    )
    display_interactive_family_tree(svg_result)

    # --- PILIHAN HUBUNGAN KELUARGA DI BAWAH CANVAS ---
    st.divider()
    st.subheader("🔍 Daftar Hubungan Keluarga")

    visible_ids = collect_visible_ids(roots)
    rel_data = compute_relationships(data, visible_ids)

    pilihan_hubungan = st.radio(
        "Pilih jenis hubungan:",
        ["👫 Kakak Beradik", "🤝 Persepupuan", "💍 Permenantuan", "💑 Pasangan"],
        horizontal=True,
    )

    def format_nama_gender(pid):
        info = data.get(pid, {})
        ikon = "♂" if info.get("gender") == "Laki-laki" else "♀"
        return f"{ikon} {info.get('nama', 'Tanpa Nama')}"

    if pilihan_hubungan == "👫 Kakak Beradik":
        groups = rel_data["kakak_beradik"]
        if not groups:
            st.info("Belum ada data kakak beradik pada tampilan ini.")
        else:
            pilih_ortu_kb = st.selectbox(
                "Pilih Pasangan (Orang Tua):",
                list(groups.keys()),
                index=None,
                placeholder="Pilih pasangan orang tua untuk melihat daftar anaknya...",
            )
            if pilih_ortu_kb:
                kids = groups[pilih_ortu_kb]
                st.markdown(f"**Anak dari {pilih_ortu_kb} ({len(kids)} bersaudara):**")
                for idx, cid in enumerate(kids, start=1):
                    anak_ke = data[cid].get("anak_ke", idx)
                    st.markdown(f"- **Anak ke-{anak_ke}:** {format_nama_gender(cid)}")

    elif pilihan_hubungan == "🤝 Persepupuan":
        groups = rel_data["persepupuan"]
        if not groups:
            st.info("Belum ada data sepupu pada tampilan ini.")
        else:
            pilih_kakek = st.selectbox(
                "Pilih Pasangan (Kakek & Nenek):",
                list(groups.keys()),
                index=None,
                placeholder="Pilih pasangan kakek & nenek untuk melihat daftar sepupunya...",
            )
            if pilih_kakek:
                entries = groups[pilih_kakek]
                st.markdown(f"**Daftar Sepupu (Cucu dari {pilih_kakek} — {len(entries)} orang):**")
                for cid, pid_ortu in entries:
                    ortu_nama = data[pid_ortu].get("nama", "?")
                    st.markdown(f"- {format_nama_gender(cid)} *(anak dari {ortu_nama})*")

    elif pilihan_hubungan == "💍 Permenantuan":
        groups = rel_data["permenantuan"]
        if not groups:
            st.info("Belum ada data menantu pada tampilan ini.")
        else:
            pilih_mertua = st.selectbox(
                "Pilih Pasangan (Mertua):",
                list(groups.keys()),
                index=None,
                placeholder="Pilih pasangan mertua untuk melihat daftar menantunya...",
            )
            if pilih_mertua:
                entries = groups[pilih_mertua]
                st.markdown(f"**Daftar Menantu dari {pilih_mertua} ({len(entries)} orang):**")
                for menantu_id, pasangan_id in entries:
                    st.markdown(
                        f"- {format_nama_gender(menantu_id)} — pasangan dari **{data[pasangan_id].get('nama', '?')}**"
                    )

    elif pilihan_hubungan == "💑 Pasangan":
        pairs = rel_data["pasangan"]
        if not pairs:
            st.info("Belum ada data pasangan pada tampilan ini.")
        else:
            st.markdown(f"**Daftar Pasangan ({len(pairs)} pasangan):**")
            for id_1, id_2 in pairs:
                tgl_nikah = get_couple_marriage_date(data, id_1, id_2)
                ket = f" *(Menikah: {tgl_nikah})*" if tgl_nikah else ""
                st.markdown(f"- {format_nama_gender(id_1)} ❤️ {format_nama_gender(id_2)}{ket}")

    # --- FITUR CEK HUBUNGAN ANTAR 2 ANGGOTA ---
    st.divider()
    st.subheader("🔗 Cek Hubungan Antar Anggota")

    opsi_nama_anggota = {}
    for pid, info in sorted(data.items(), key=lambda x: x[1].get("nama", "").lower()):
        ikon = "♂" if info.get("gender") == "Laki-laki" else "♀"
        label = f"{ikon} {info.get('nama', 'Tanpa Nama')}"
        if label in opsi_nama_anggota:
            label = f"{label} ({pid[-4:]})"
        opsi_nama_anggota[label] = pid

    col_org1, col_org2 = st.columns(2)
    with col_org1:
        pilih_org1 = st.selectbox(
            "Pilih Anggota Pertama",
            list(opsi_nama_anggota.keys()),
            index=None,
            placeholder="Pilih nama pertama...",
        )
    with col_org2:
        pilih_org2 = st.selectbox(
            "Pilih Anggota Kedua",
            list(opsi_nama_anggota.keys()),
            index=None,
            placeholder="Pilih nama kedua...",
        )

    if pilih_org1 and pilih_org2:
        id_1 = opsi_nama_anggota[pilih_org1]
        id_2 = opsi_nama_anggota[pilih_org2]
        baris_1, baris_2 = cek_hubungan_dua_orang(data, id_1, id_2)
        if baris_2:
            st.success(f"**Hasil:**\n\n{baris_1}\n\n{baris_2}")
        else:
            st.success(f"**Hasil:**\n\n{baris_1}")
