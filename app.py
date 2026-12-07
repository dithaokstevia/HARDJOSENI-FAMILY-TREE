import json
import os
import uuid
import graphviz
import streamlit as st

DATA_FILE = "data_keluarga.json"

st.set_page_config(page_title="Pohon Silsilah Keluarga", page_icon="🌳", layout="wide")


def load_data():
    if "keluarga" not in st.session_state:
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    st.session_state.keluarga = json.load(f)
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

    # Putuskan hubungan dengan pasangan lama milik id_a (jika ada)
    id_b_lama = data[id_a].get("pasangan_id")
    if id_b_lama and id_b_lama in data:
        data[id_b_lama]["pasangan_id"] = None

    # Set pasangan baru
    if id_b_baru and id_b_baru in data and id_b_baru != id_a:
        # Putuskan hubungan lama milik pasangan baru (jika ada)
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

    # 1. Kumpulkan pasangan yang sudah menikah
    pasangan_tercatat = set()
    for pid, info in data.items():
        pas_id = info.get("pasangan_id")
        if pas_id and pas_id in data:
            if pid == exclude_id or pas_id == exclude_id:
                continue
            kunci_pair = tuple(sorted([pid, pas_id]))
            if kunci_pair not in pasangan_tercatat:
                pasangan_tercatat.add(kunci_pair)
                nama_1 = data[kunci_pair[0]]["nama"]
                nama_2 = data[kunci_pair[1]]["nama"]
                label = f"Pasangan: {nama_1} ❤️ {nama_2}"
                opsi[label] = list(kunci_pair)

    # 2. Tambahkan opsi orang tua tunggal (untuk anggota yang belum punya pasangan)
    for pid, info in data.items():
        if pid == exclude_id:
            continue
        if not info.get("pasangan_id"):
            label = f"Tunggal: {info['nama']}"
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
    else:  # Perempuan
        if status == "Hidup":
            return {"fillcolor": "#F48FB1", "color": "#C2185B", "fontcolor": "#880E4F"}
        else:
            return {"fillcolor": "#EAD5DC", "color": "#9E7B86", "fontcolor": "#6D4C57"}


def buat_grafik_silsilah():
    data = st.session_state.keluarga
    dot = graphviz.Digraph(format="svg")
    dot.attr(rankdir="TB", splines="ortho", nodesep="0.6", ranksep="0.8")
    dot.attr("node", shape="box", style="filled,rounded", fontname="Helvetica", fontsize="11", margin="0.18,0.10")

    # 1. Gambar semua node anggota keluarga
    for pid, info in data.items():
        style = get_node_style(info["gender"], info["status"])
        ikon = "♂" if info["gender"] == "Laki-laki" else "♀"
        ket_status = "" if info["status"] == "Hidup" else "\n(Meninggal)"
        label = f"{ikon} {info['nama']}{ket_status}"

        dot.node(
            pid,
            label=label,
            fillcolor=style["fillcolor"],
            color=style["color"],
            fontcolor=style["fontcolor"],
            penwidth="2" if info["status"] == "Hidup" else "1.2",
        )

    # 2. Gambar garis pernikahan & node titik pernikahan (union node)
    marriage_nodes = {}
    for pid, info in data.items():
        pas_id = info.get("pasangan_id")
        if pas_id and pas_id in data:
            kunci_pair = tuple(sorted([pid, pas_id]))
            if kunci_pair not in marriage_nodes:
                m_id = f"m_{kunci_pair[0]}_{kunci_pair[1]}"
                marriage_nodes[kunci_pair] = m_id

                # Buat titik tengah pernikahan sejajar horizontal dengan kedua pasangan
                with dot.subgraph() as s:
                    s.attr(rank="same")
                    s.node(kunci_pair[0])
                    s.node(
                        m_id,
                        label="",
                        shape="circle",
                        width="0.18",
                        height="0.18",
                        style="filled",
                        fillcolor="#E91E63",
                        color="#E91E63",
                    )
                    s.node(kunci_pair[1])

                dot.edge(kunci_pair[0], m_id, dir="none", color="#E91E63", penwidth="2.2")
                dot.edge(m_id, kunci_pair[1], dir="none", color="#E91E63", penwidth="2.2")

    # 3. Gambar garis orang tua -> anak
    for pid, info in data.items():
        parent_ids = [p for p in info.get("parent_ids", []) if p in data]
        if len(parent_ids) == 2:
            kunci_pair = tuple(sorted(parent_ids))
            if kunci_pair in marriage_nodes:
                # Anak turun dari titik pernikahan A & B
                dot.edge(marriage_nodes[kunci_pair], pid, color="#455A64", penwidth="1.5")
            else:
                # Fallback jika pasangan sudah terpisah
                for p in parent_ids:
                    dot.edge(p, pid, color="#455A64", penwidth="1.5")
        elif len(parent_ids) == 1:
            p = parent_ids[0]
            pas_p = data[p].get("pasangan_id")
            if pas_p and pas_p in data:
                kunci_pair = tuple(sorted([p, pas_p]))
                dot.edge(marriage_nodes[kunci_pair], pid, color="#455A64", penwidth="1.5")
            else:
                dot.edge(p, pid, color="#455A64", penwidth="1.5")

    return dot


# --- INISIALISASI ---
load_data()
data = st.session_state.keluarga

st.title("🌳 Pohon Silsilah Keluarga")

# --- SIDEBAR: TAMBAH & EDIT ---
with st.sidebar:
    tab_tambah, tab_edit = st.tabs(["➕ Tambah Anggota", "✏️ Edit / Hapus"])

    # TAB 1: TAMBAH ANGGOTA
    with tab_tambah:
        with st.form("form_tambah", clear_on_submit=True):
            nama_baru = st.text_input("Nama Lengkap*")
            gender_baru = st.selectbox("Jenis Kelamin", ["Laki-laki", "Perempuan"])
            status_baru = st.selectbox("Status", ["Hidup", "Meninggal"])

            opsi_ortu = get_opsi_orang_tua()
            pilihan_ortu = st.selectbox("Orang Tua (Pasangan)", list(opsi_ortu.keys()))

            daftar_calon_pasangan = {"-- Belum Menikah / Tidak Ada --": None}
            for pid, info in data.items():
                daftar_calon_pasangan[info["nama"]] = pid
            pilihan_pasangan = st.selectbox("Pasangan (Menikah dengan)", list(daftar_calon_pasangan.keys()))

            submit_tambah = st.form_submit_button("Simpan Anggota", use_container_width=True)

            if submit_tambah:
                if not nama_baru.strip():
                    st.error("Nama tidak boleh kosong!")
                else:
                    new_id = f"p_{uuid.uuid4().hex[:8]}"
                    data[new_id] = {
                        "nama": nama_baru.strip(),
                        "gender": gender_baru,
                        "status": status_baru,
                        "pasangan_id": None,
                        "parent_ids": opsi_ortu[pilihan_ortu],
                    }
                    pas_id = daftar_calon_pasangan[pilihan_pasangan]
                    if pas_id:
                        set_pasangan(new_id, pas_id)

                    save_data()
                    st.success(f"**{nama_baru}** berhasil ditambahkan!")
                    st.rerun()

    # TAB 2: EDIT / HAPUS ANGGOTA
    with tab_edit:
        if not data:
            st.info("Belum ada data anggota untuk diedit.")
        else:
            daftar_anggota = {f"{info['nama']} ({info['gender']})": pid for pid, info in data.items()}
            pilih_label = st.selectbox("Pilih Anggota", list(daftar_anggota.keys()))
            edit_id = daftar_anggota[pilih_label]
            info_saat_ini = data[edit_id]

            with st.form("form_edit"):
                edit_nama = st.text_input("Nama Lengkap", value=info_saat_ini["nama"])
                edit_gender = st.selectbox(
                    "Jenis Kelamin",
                    ["Laki-laki", "Perempuan"],
                    index=0 if info_saat_ini["gender"] == "Laki-laki" else 1,
                )
                edit_status = st.selectbox(
                    "Status",
                    ["Hidup", "Meninggal"],
                    index=0 if info_saat_ini["status"] == "Hidup" else 1,
                )

                # Opsi orang tua (tidak boleh memilih diri sendiri)
                opsi_ortu_edit = get_opsi_orang_tua(exclude_id=edit_id)
                label_ortu_awal = cari_label_orang_tua_saat_ini(info_saat_ini.get("parent_ids", []), opsi_ortu_edit)
                list_ortu_keys = list(opsi_ortu_edit.keys())
                edit_ortu = st.selectbox(
                    "Orang Tua (Pasangan)",
                    list_ortu_keys,
                    index=list_ortu_keys.index(label_ortu_awal),
                )

                # Opsi pasangan (tidak boleh memilih diri sendiri)
                opsi_pas_edit = {"-- Belum Menikah / Tidak Ada --": None}
                label_pas_awal = "-- Belum Menikah / Tidak Ada --"
                for pid, info in data.items():
                    if pid != edit_id:
                        opsi_pas_edit[info["nama"]] = pid
                        if pid == info_saat_ini.get("pasangan_id"):
                            label_pas_awal = info["nama"]

                list_pas_keys = list(opsi_pas_edit.keys())
                edit_pasangan = st.selectbox(
                    "Pasangan (Menikah dengan)",
                    list_pas_keys,
                    index=list_pas_keys.index(label_pas_awal),
                )

                col1, col2 = st.columns(2)
                simpan_edit = col1.form_submit_button("💾 Simpan", use_container_width=True)
                hapus_anggota = col2.form_submit_button("🗑️ Hapus", use_container_width=True)

                if simpan_edit:
                    if not edit_nama.strip():
                        st.error("Nama tidak boleh kosong!")
                    else:
                        data[edit_id]["nama"] = edit_nama.strip()
                        data[edit_id]["gender"] = edit_gender
                        data[edit_id]["status"] = edit_status
                        data[edit_id]["parent_ids"] = opsi_ortu_edit[edit_ortu]
                        set_pasangan(edit_id, opsi_pas_edit[edit_pasangan])
                        save_data()
                        st.success("Perubahan disimpan!")
                        st.rerun()

                if hapus_anggota:
                    # Putuskan ikatan pasangan & orang tua yang merujuk ke edit_id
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
        "🎨 **Keterangan Warna:** Biru Cerah = Laki-laki (Hidup) | Biru Redup = Laki-laki (Meninggal) | "
        "Pink Cerah = Perempuan (Hidup) | Pink Redup = Perempuan (Meninggal) | Garis Pink = Menikah"
    )
    grafik = buat_grafik_silsilah()
    st.graphviz_chart(grafik, use_container_width=True)
