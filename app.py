import json
import os
import uuid
import graphviz
import streamlit as st
import streamlit.components.v1 as components

DATA_FILE = "data_keluarga.json"

st.set_page_config(page_title="Pohon Silsilah Keluarga", page_icon="🌳", layout="wide")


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

        raw_gender = str(info.get("gender") or info.get("jenis_kelamin") or "Laki-laki").lower()
        if raw_gender in ["perempuan", "p", "female", "f", "wanita"]:
            gender = "Perempuan"
        else:
            gender = "Laki-laki"

        raw_status = str(info.get("status") or "Hidup").lower()
        if raw_status in ["meninggal", "wafat", "deceased", "dead"] or info.get("meninggal") is True:
            status = "Meninggal"
        else:
            status = "Hidup"

        pasangan_id = info.get("pasangan_id") or info.get("spouse_id") or info.get("partner_id")

        if isinstance(info.get("parent_ids"), list):
            parent_ids = info["parent_ids"]
        elif info.get("parent_id"):
            parent_ids = [info["parent_id"]]
        else:
            parent_ids = []

        try:
            anak_ke = int(info.get("anak_ke", 1))
            if anak_ke < 1:
                anak_ke = 1
        except (TypeError, ValueError):
            anak_ke = 1

        normalized[pid] = {
            "nama": nama,
            "ttl": ttl,
            "gender": gender,
            "status": status,
            "pasangan_id": pasangan_id,
            "parent_ids": parent_ids,
            "anak_ke": anak_ke,
        }

    return normalized


def load_data():
    if "keluarga" not in st.session_state:
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                st.session_state.keluarga = normalize_data(raw)
            except Exception:
                st.session_state.keluarga = {}
        else:
            st.session_state.keluarga = {}


def save_data():
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(st.session_state.keluarga, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def set_pasangan(id_a, id_b_baru):
    """Mengatur hubungan pasangan dua arah secara aman."""
    data = st.session_state.keluarga
    if id_a not in data:
        return

    id_b_lama = data[id_a].get("pasangan_id")
    if id_b_lama and id_b_lama in data:
        data[id_b_lama]["pasangan_id"] = None

    if id_b_baru and id_b_baru in data and id_b_baru != id_a:
        pasangan_lama_target = data[id_b_baru].get("pasangan_id")
        if pasangan_lama_target and pasangan_lama_target in data:
            data[pasangan_lama_target]["pasangan_id"] = None

        data[id_a]["pasangan_id"] = id_b_baru
        data[id_b_baru]["pasangan_id"] = id_a
    else:
        data[id_a]["pasangan_id"] = None


def get_opsi_orang_tua(exclude_id=None):
    """Menghasilkan daftar pilihan orang tua: diutamakan pasangan menikah."""
    data = st.session_state.keluarga
    opsi = {"-- Tidak Ada (Akar Keluarga) --": []}

    pasangan_tercatat = set()
    for pid, info in data.items():
        pas_id = info.get("pasangan_id")
        if pas_id and pas_id in data:
            if pid == exclude_id or pas_id == exclude_id:
                continue
            kunci_pair = tuple(sorted([pid, pas_id]))
            if kunci_pair not in pasangan_tercatat:
                pasangan_tercatat.add(kunci_pair)
                id_1, id_2 = kunci_pair
                nama_1 = data[id_1].get("nama", "Tanpa Nama")
                nama_2 = data[id_2].get("nama", "Tanpa Nama")
                label = f"Pasangan: {nama_1} ❤️ {nama_2}"
                opsi[label] = [id_1, id_2]

    for pid, info in data.items():
        if pid == exclude_id:
            continue
        pas_id = info.get("pasangan_id")
        if not pas_id or pas_id not in data:
            label = f"Tunggal: {info.get('nama', 'Tanpa Nama')}"
            opsi[label] = [pid]

    return opsi


def cari_label_orang_tua_saat_ini(parent_ids, opsi_dict):
    """Mencocokkan parent_ids yang tersimpan dengan label dropdown."""
    if not parent_ids:
        return "-- Tidak Ada (Akar Keluarga) --"
    target = set(parent_ids)
    for label, ids in opsi_dict.items():
        if set(ids) == target:
            return label
    return "-- Tidak Ada (Akar Keluarga) --"


def get_node_style(gender, status):
    """Menentukan warna node sesuai gender; lebih redup jika meninggal."""
    if gender == "Laki-laki":
        if status == "Hidup":
            return {"fillcolor": "#90CAF9", "color": "#1565C0", "fontcolor": "#0D47A1"}
        else:
            return {"fillcolor": "#D6E4F0", "color": "#78909C", "fontcolor": "#546E7A"}
    else:
        if status == "Hidup":
            return {"fillcolor": "#F48FB1", "color": "#C2185B", "fontcolor": "#880E4F"}
        else:
            return {"fillcolor": "#EAD5DC", "color": "#9E7B86", "fontcolor": "#6D4C57"}


def buat_grafik_silsilah_svg():
    data = st.session_state.keluarga
    dot = graphviz.Digraph(format="svg")
    dot.attr(rankdir="TB", splines="polyline", nodesep="0.5", ranksep="0.85", compound="true")
    dot.attr("node", shape="box", style="filled,rounded", fontname="Helvetica", fontsize="11", margin="0.18,0.10")

    # 1. Buat Node Anggota
    for pid, info in data.items():
        nama = info.get("nama", "Tanpa Nama")
        ttl = info.get("ttl", "").strip()
        gender = info.get("gender", "Laki-laki")
        status = info.get("status", "Hidup")
        style = get_node_style(gender, status)
        ikon = "♂" if gender == "Laki-laki" else "♀"

        if ttl:
            label = f"{ikon} {nama}\n{ttl}"
        else:
            label = f"{ikon} {nama}"

        dot.node(
            pid,
            label=label,
            fillcolor=style["fillcolor"],
            color=style["color"],
            fontcolor=style["fontcolor"],
            penwidth="2" if status == "Hidup" else "1.2",
        )

    # 2. Kelompokkan Pasangan (Menikah) Tepat Berdampingan
    marriage_nodes = {}
    pasangan_tergambar = set()

    for pid, info in data.items():
        pas_id = info.get("pasangan_id")
        if pas_id and pas_id in data:
            kunci_pair = tuple(sorted([pid, pas_id]))
            if kunci_pair not in pasangan_tergambar:
                pasangan_tergambar.add(kunci_pair)
                id_1, id_2 = kunci_pair
                m_id = f"m_{id_1}_{id_2}"
                marriage_nodes[kunci_pair] = m_id

                # Buat Subgraph Keketatan Tinggi agar Pasangan TIDAK Terpisah
                with dot.subgraph(name=f"sg_m_{id_1}_{id_2}") as s:
                    s.attr(rank="same")
                    s.node(id_1)
                    s.node(
                        m_id,
                        label="",
                        shape="circle",
                        width="0.16",
                        height="0.16",
                        fixedsize="true",
                        style="filled",
                        fillcolor="#E91E63",
                        color="#E91E63",
                    )
                    s.node(id_2)

                dot.edge(id_1, m_id, dir="none", color="#E91E63", penwidth="2.2", weight="10")
                dot.edge(m_id, id_2, dir="none", color="#E91E63", penwidth="2.2", weight="10")

    # 3. Kelompokkan Anak Berdasarkan Sumber Orang Tua & Urutkan "Anak ke-"
    children_by_source = {}
    for pid, info in data.items():
        parent_ids = [p for p in info.get("parent_ids", []) if p in data]
        if not parent_ids:
            continue

        if len(parent_ids) >= 2:
            kunci_pair = tuple(sorted(parent_ids[:2]))
            if kunci_pair in marriage_nodes:
                source_id = marriage_nodes[kunci_pair]
                children_by_source.setdefault(source_id, []).append(pid)
            else:
                for p in parent_ids[:2]:
                    children_by_source.setdefault(p, []).append(pid)
        else:
            p = parent_ids[0]
            pas_p = data[p].get("pasangan_id")
            if pas_p and pas_p in data:
                kunci_pair = tuple(sorted([p, pas_p]))
                source_id = marriage_nodes[kunci_pair]
                children_by_source.setdefault(source_id, []).append(pid)
            else:
                children_by_source.setdefault(p, []).append(pid)

    # 4. Gambar Garis Keturunan & Kunci Urutan Berdampingan (Rapi dari Kiri ke Kanan)
    for source_id, child_ids in children_by_source.items():
        child_ids_sorted = sorted(
            child_ids,
            key=lambda cid: (data[cid].get("anak_ke", 1), data[cid].get("nama", "").lower()),
        )

        sibling_units = []
        for cid in child_ids_sorted:
            dot.edge(source_id, cid, color="#455A64", penwidth="1.5", weight="2")

            pas_c = data[cid].get("pasangan_id")
            if pas_c and pas_c in data:
                kunci_pair = tuple(sorted([cid, pas_c]))
                m_node = marriage_nodes.get(kunci_pair)
                if m_node:
                    id_first, id_second = kunci_pair
                    sibling_units.append([id_first, m_node, id_second])
                else:
                    sibling_units.append([cid])
            else:
                sibling_units.append([cid])

        # Rantai Garis Kasat Mata (Invisible) untuk Menjaga Urutan Anak 1, 2 (+ Pasangan), 3, dst.
        for idx in range(len(sibling_units) - 1):
            left_node = sibling_units[idx][-1]
            right_node = sibling_units[idx + 1][0]
            dot.edge(left_node, right_node, style="invis", weight="5")

    svg_data = dot.pipe(format="svg").decode("utf-8")
    return svg_data


def display_interactive_family_tree(svg_code):
    """Menampilkan grafik silsilah yang dapat di-Zoom In/Out dan di-Pan (Geser)."""
    html_code = f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="utf-8">
      <style>
        body {{
          margin: 0;
          padding: 0;
          overflow: hidden;
          font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
          user-select: none;
        }}
        #canvas-container {{
          width: 100%;
          height: 620px;
          border: 1px solid #d0d7de;
          border-radius: 12px;
          overflow: hidden;
          position: relative;
          background-color: #fcfcfc;
          cursor: grab;
          box-shadow: inset 0 0 10px rgba(0,0,0,0.03);
        }}
        #canvas-container:active {{
          cursor: grabbing;
        }}
        #controls {{
          position: absolute;
          top: 14px;
          right: 14px;
          z-index: 1000;
          display: flex;
          gap: 6px;
          background: rgba(255, 255, 255, 0.95);
          padding: 6px 8px;
          border-radius: 8px;
          box-shadow: 0 4px 14px rgba(0,0,0,0.12);
          border: 1px solid #e1e4e8;
        }}
        .btn {{
          padding: 6px 12px;
          cursor: pointer;
          border: 1px solid #d0d7de;
          border-radius: 6px;
          background: #ffffff;
          font-weight: 600;
          font-size: 13px;
          color: #24292e;
          display: flex;
          align-items: center;
          gap: 4px;
          transition: all 0.15s ease;
        }}
        .btn:hover {{
          background: #f3f4f6;
          border-color: #0969da;
          color: #0969da;
        }}
        #viewport {{
          width: 100%;
          height: 100%;
          transform-origin: 0 0;
          display: flex;
          align-items: center;
          justify-content: center;
        }}
        svg {{
          max-width: none !important;
          max-height: none !important;
          width: auto !important;
          height: auto !important;
        }}
      </style>
    </head>
    <body>
      <div id="canvas-container">
        <div id="controls">
          <button class="btn" onclick="zoomIn()">🔍➕ Zoom In</button>
          <button class="btn" onclick="zoomOut()">🔍➖ Zoom Out</button>
          <button class="btn" onclick="resetZoom()">🔄 Reset</button>
        </div>
        <div id="viewport">
          {svg_code}
        </div>
      </div>

      <script>
        const container = document.getElementById('canvas-container');
        const viewport = document.getElementById('viewport');

        let scale = 1;
        let pointX = 0;
        let pointY = 0;
        let isDragging = false;
        let startX = 0;
        let startY = 0;

        function setTransform() {{
          viewport.style.transform = `translate(${{pointX}}px, ${{pointY}}px) scale(${{scale}})`;
        }}

        function zoomIn() {{
          scale *= 1.25;
          setTransform();
        }}

        function zoomOut() {{
          scale /= 1.25;
          setTransform();
        }}

        function resetZoom() {{
          scale = 1;
          pointX = 0;
          pointY = 0;
          setTransform();
        }}

        container.addEventListener('mousedown', (e) => {{
          if (e.target.closest('#controls')) return;
          isDragging = true;
          startX = e.clientX - pointX;
          startY = e.clientY - pointY;
        }});

        window.addEventListener('mouseup', () => {{
          isDragging = false;
        }});

        container.addEventListener('mousemove', (e) => {{
          if (!isDragging) return;
          e.preventDefault();
          pointX = e.clientX - startX;
          pointY = e.clientY - startY;
          setTransform();
        }});

        container.addEventListener('wheel', (e) => {{
          e.preventDefault();
          const rect = container.getBoundingClientRect();
          const mouseX = e.clientX - rect.left;
          const mouseY = e.clientY - rect.top;

          const delta = (e.deltaY < 0) ? 1.15 : 0.85;
          const newScale = scale * delta;

          if (newScale < 0.15 || newScale > 6) return;

          pointX = mouseX - (mouseX - pointX) * delta;
          pointY = mouseY - (mouseY - pointY) * delta;
          scale = newScale;
          setTransform();
        }}, {{ passive: false }});
      </script>
    </body>
    </html>
    """
    components.html(html_code, height=650)


# --- INISIALISASI ---
load_data()
data = st.session_state.keluarga

st.title("🌳 Pohon Silsilah Keluarga")

# --- SIDEBAR: TAMBAH & EDIT ---
with st.sidebar:
    tab_tambah, tab_edit = st.tabs(["➕ Tambah Anggota", "✏️ Edit / Hapus"])

    with tab_tambah:
        with st.form("form_tambah", clear_on_submit=True):
            nama_baru = st.text_input("Nama Lengkap*")
            ttl_baru = st.text_input("Tempat, Tanggal Lahir (TTL)", placeholder="Contoh: Jakarta, 12 Mei 1980")
            gender_baru = st.selectbox("Jenis Kelamin", ["Laki-laki", "Perempuan"])
            status_baru = st.selectbox("Status", ["Hidup", "Meninggal"])

            opsi_ortu = get_opsi_orang_tua()
            pilihan_ortu = st.selectbox("Orang Tua (Pasangan)", list(opsi_ortu.keys()))
            anak_ke_baru = st.number_input("Anak ke-", min_value=1, step=1, value=1)

            daftar_calon_pasangan = {"-- Belum Menikah / Tidak Ada --": None}
            for pid, info in data.items():
                daftar_calon_pasangan[info.get("nama", "Tanpa Nama")] = pid
            pilihan_pasangan = st.selectbox("Pasangan (Menikah dengan)", list(daftar_calon_pasangan.keys()))

            submit_tambah = st.form_submit_button("Simpan Anggota", use_container_width=True)

            if submit_tambah:
                if not nama_baru.strip():
                    st.error("Nama tidak boleh kosong!")
                else:
                    new_id = f"p_{uuid.uuid4().hex[:8]}"
                    data[new_id] = {
                        "nama": nama_baru.strip(),
                        "ttl": ttl_baru.strip(),
                        "gender": gender_baru,
                        "status": status_baru,
                        "pasangan_id": None,
                        "parent_ids": opsi_ortu[pilihan_ortu],
                        "anak_ke": int(anak_ke_baru),
                    }
                    pas_id = daftar_calon_pasangan[pilihan_pasangan]
                    if pas_id:
                        set_pasangan(new_id, pas_id)

                    save_data()
                    st.success(f"**{nama_baru}** berhasil ditambahkan!")
                    st.rerun()

    with tab_edit:
        if not data:
            st.info("Belum ada data anggota untuk diedit.")
        else:
            daftar_anggota = {
                f"{info.get('nama', 'Tanpa Nama')} ({info.get('gender', 'Laki-laki')})": pid
                for pid, info in data.items()
            }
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
                for pid, info in data.items():
                    if pid != edit_id:
                        nama_kandidat = info.get("nama", "Tanpa Nama")
                        opsi_pas_edit[nama_kandidat] = pid
                        if pid == info_saat_ini.get("pasangan_id"):
                            label_pas_awal = nama_kandidat

                list_pas_keys = list(opsi_pas_edit.keys())
                idx_pas = list_pas_keys.index(label_pas_awal) if label_pas_awal in list_pas_keys else 0
                edit_pasangan = st.selectbox("Pasangan (Menikah dengan)", list_pas_keys, index=idx_pas)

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
                        set_pasangan(edit_id, opsi_pas_edit[edit_pasangan])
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

# --- AREA UTAMA: GRAFIK SILSILAH ---
if not data:
    st.info("👈 Silakan mulai tambahkan anggota keluarga melalui panel di sebelah kiri.")
else:
    st.caption(
        "💡 **Tips Interaktif:** Gunakan **Scroll Mouse** untuk Zoom In/Out | **Klik & Tahan (Drag)** untuk menggeser canvas pohon silsilah."
    )
    svg_result = buat_grafik_silsilah_svg()
    display_interactive_family_tree(svg_result)
