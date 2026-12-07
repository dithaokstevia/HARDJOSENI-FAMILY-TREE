import json
import os
import uuid
import graphviz
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image, ImageDraw, ImageOps

DATA_FILE = "data_keluarga.json"
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

st.set_page_config(page_title="Pohon Silsilah Keluarga", page_icon="🌳", layout="wide")


def process_avatar(file_or_path, gender="Laki-laki", status="Hidup", pid="temp", size=(90, 90)):
    """Memotong foto menjadi bentuk lingkaran dengan bingkai warna sesuai gender/status."""
    if gender == "Laki-laki":
        border_color = "#1565C0" if status == "Hidup" else "#78909C"
        bg_color = "#90CAF9" if status == "Hidup" else "#D6E4F0"
    else:
        border_color = "#C2185B" if status == "Hidup" else "#9E7B86"
        bg_color = "#F48FB1" if status == "Hidup" else "#EAD5DC"

    out_file = os.path.join(UPLOAD_DIR, f"{pid}.png")

    try:
        if file_or_path:
            if isinstance(file_or_path, str) and os.path.exists(file_or_path):
                img = Image.open(file_or_path).convert("RGBA")
            elif hasattr(file_or_path, "read"):
                file_or_path.seek(0)
                img = Image.open(file_or_path).convert("RGBA")
            else:
                img = None
        else:
            img = None
    except Exception:
        img = None

    if img:
        img = ImageOps.fit(img, size, Image.Resampling.LANCZOS)
        mask = Image.new("L", size, 0)
        draw_mask = ImageDraw.Draw(mask)
        draw_mask.ellipse((2, 2, size[0] - 2, size[1] - 2), fill=255)

        output = Image.new("RGBA", size, (0, 0, 0, 0))
        output.paste(img, (0, 0), mask)

        draw_out = ImageDraw.Draw(output)
        draw_out.ellipse((1, 1, size[0] - 1, size[1] - 1), outline=border_color, width=4)
        output.save(out_file, "PNG")
        return out_file
    else:
        output = Image.new("RGBA", size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(output)
        draw.ellipse((2, 2, size[0] - 2, size[1] - 2), fill=bg_color, outline=border_color, width=4)
        output.save(out_file, "PNG")
        return out_file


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
            "foto": foto,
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


def buat_grafik_silsilah_svg():
    data = st.session_state.keluarga
    dot = graphviz.Digraph(format="svg")
    dot.attr(rankdir="TB", splines="ortho", nodesep="0.75", ranksep="0.75", newrank="true")
    dot.attr("node", shape="plaintext", fontname="Helvetica", fontsize="11")

    # 1. Node Anggota (Foto Lingkaran + Nama + TTL)
    for pid, info in data.items():
        nama = info.get("nama", "Tanpa Nama")
        ttl = info.get("ttl", "").strip()
        gender = info.get("gender", "Laki-laki")
        status = info.get("status", "Hidup")
        foto_input = info.get("foto")

        avatar_path = process_avatar(foto_input, gender=gender, status=status, pid=pid)

        ikon = "♂" if gender == "Laki-laki" else "♀"
        color_text = "#0D47A1" if gender == "Laki-laki" else "#880E4F"
        if status == "Meninggal":
            color_text = "#546E7A" if gender == "Laki-laki" else "#6D4C57"

        if ttl:
            ttl_html = f'<TR><TD ALIGN="CENTER"><FONT POINT-SIZE="9" COLOR="#555555">{ttl}</FONT></TD></TR>'
        else:
            ttl_html = ""

        label_html = f"""<
        <TABLE BORDER="0" CELLBORDER="0" CELLSPACING="1">
          <TR><TD ALIGN="CENTER"><IMG SRC="{avatar_path}"/></TD></TR>
          <TR><TD ALIGN="CENTER"><B><FONT COLOR="{color_text}">{ikon} {nama}</FONT></B></TD></TR>
          {ttl_html}
        </TABLE>
        >"""

        dot.node(pid, label=label_html)

    # 2. Garis Pernikahan Sejajar Horizontal (Pasangan)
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

                with dot.subgraph() as s:
                    s.attr(rank="same")
                    s.node(id_1)
                    s.node(
                        m_id,
                        label="",
                        shape="circle",
                        width="0.14",
                        height="0.14",
                        fixedsize="true",
                        style="filled",
                        fillcolor="#E91E63",
                        color="#E91E63",
                    )
                    s.node(id_2)

                dot.edge(id_1, m_id, dir="none", color="#E91E63", penwidth="2.2")
                dot.edge(m_id, id_2, dir="none", color="#E91E63", penwidth="2.2")

    # 3. Kelompokkan Anak Berdasarkan Orang Tua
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
                source_id = marriage_nodes.get(kunci_pair, p)
                children_by_source.setdefault(source_id, []).append(pid)
            else:
                children_by_source.setdefault(p, []).append(pid)

    # 4. Garis Hubung Anak (1 Anak vs >1 Anak):
    for source_id, child_ids in children_by_source.items():
        child_ids_sorted = sorted(
            child_ids,
            key=lambda cid: (data[cid].get("anak_ke", 1), data[cid].get("nama", "").lower()),
        )

        if len(child_ids_sorted) == 1:
            # Anak Tunggal: 1 Garis Vertikal Langsung
            cid = child_ids_sorted[0]
            dot.edge(source_id, cid, dir="none", color="#455A64", penwidth="1.8")
        else:
            # >1 Anak: 1 Garis Vertikal -> Garis Horizontal Bus -> Garis Vertikal ke tiap Anak
            bus_id = f"bus_{source_id}"
            dot.node(bus_id, label="", shape="point", width="0.01", height="0.01")
            dot.edge(source_id, bus_id, dir="none", color="#455A64", penwidth="1.8")

            for cid in child_ids_sorted:
                dot.edge(bus_id, cid, dir="none", color="#455A64", penwidth="1.8")

            with dot.subgraph() as s:
                s.attr(rank="same")
                for cid in child_ids_sorted:
                    s.node(cid)
                for i in range(len(child_ids_sorted) - 1):
                    s.edge(child_ids_sorted[i], child_ids_sorted[i + 1], style="invis")

    svg_data = dot.pipe(format="svg").decode("utf-8")
    return svg_data


def display_interactive_family_tree(svg_code):
    """Menampilkan grafik silsilah interaktif (Zoom In/Out + Drag/Pan)."""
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
          height: 640px;
          border: 1px solid #d0d7de;
          border-radius: 12px;
          overflow: hidden;
          position: relative;
          background-color: #fafbfc;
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
    components.html(html_code, height=670)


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

            foto_file = st.file_uploader("🖼️ Foto Profil (Opsional)", type=["png", "jpg", "jpeg", "webp"])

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
                    foto_path = ""
                    if foto_file:
                        foto_path = process_avatar(foto_file, gender=gender_baru, status=status_baru, pid=new_id)

                    data[new_id] = {
                        "nama": nama_baru.strip(),
                        "ttl": ttl_baru.strip(),
                        "gender": gender_baru,
                        "status": status_baru,
                        "foto": foto_path,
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

                        if edit_foto_file:
                            data[edit_id]["foto"] = process_avatar(
                                edit_foto_file, gender=edit_gender, status=edit_status, pid=edit_id
                            )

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
        "💡 **Tips Interaktif:** Gunakan **Scroll Mouse** untuk Zoom In/Out | **Klik & Tahan (Drag)** untuk menggeser canvas silsilah."
    )
    svg_result = buat_grafik_silsilah_svg()
    display_interactive_family_tree(svg_result)
