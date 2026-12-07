import streamlit as st
import json
import os
import graphviz

DATA_FILE = "data_keluarga.json"

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r") as f:
            return json.load(f)
    return {}

def save_data(data):
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=4)

data_keluarga = load_data()

st.set_page_config(page_title="Pohon Silsilah Keluarga", layout="wide")
st.title("🌳 Aplikasi Silsilah Pohon Keluarga")

menu = st.sidebar.selectbox("Pilih Menu", ["Lihat Pohon Silsilah", "Tambah Anggota", "Hapus Anggota"])

# -------------------------------------------------------------
# 1. MENU TAMBAH ANGGOTA
# -------------------------------------------------------------
if menu == "Tambah Anggota":
    st.header("📝 Input Anggota Keluarga")
    
    with st.form("form_tambah"):
        nama = st.text_input("Nama Lengkap")
        gender = st.radio("Jenis Kelamin", ["Laki-laki", "Perempuan"], horizontal=True)
        
        tempat_lahir = st.text_input("Tempat Lahir")
        tgl_lahir = st.date_input("Tanggal Lahir")
        
        status_hidup = st.radio("Status Keberadaan", ["Hidup", "Meninggal"], horizontal=True)
        tgl_meninggal = None
        if status_hidup == "Meninggal":
            tgl_meninggal = str(st.date_input("Tanggal Meninggal"))
            
        status_nikah = st.radio("Status Pernikahan", ["Belum Menikah", "Sudah Menikah"], horizontal=True)
        nama_pasangan = ""
        if status_nikah == "Sudah Menikah":
            # Bisa memilih dari daftar yang ada atau mengetik baru
            daftar_pasangan = ["Ketik Nama Baru..."] + list(data_keluarga.keys())
            pilihan_pasangan = st.selectbox("Pilih Suami / Istri (jika sudah ada di sistem)", daftar_pasangan)
            if pilihan_pasangan == "Ketik Nama Baru...":
                nama_pasangan = st.text_input("Nama Suami / Istri")
            else:
                nama_pasangan = pilihan_pasangan
            
        daftar_ortu = ["Tidak Ada / Generasi Pertama"] + list(data_keluarga.keys())
        orang_tua = st.selectbox("Anak Dari (Orang Tua)", daftar_ortu)
        
        submitted = st.form_submit_button("💾 Simpan Anggota")
        
        if submitted:
            if not nama:
                st.error("Nama lengkap wajib diisi!")
            elif nama in data_keluarga:
                st.error("Nama ini sudah terdaftar dalam silsilah!")
            else:
                data_keluarga[nama] = {
                    "gender": gender,
                    "tempat_lahir": tempat_lahir,
                    "tgl_lahir": str(tgl_lahir),
                    "status_hidup": status_hidup,
                    "tgl_meninggal": tgl_meninggal,
                    "status_nikah": status_nikah,
                    "nama_pasangan": nama_pasangan,
                    "orang_tua": orang_tua if orang_tua != "Tidak Ada / Generasi Pertama" else None
                }
                save_data(data_keluarga)
                st.success(f"Data **{nama}** berhasil disimpan!")
                st.rerun()

# -------------------------------------------------------------
# 2. MENU HAPUS ANGGOTA
# -------------------------------------------------------------
elif menu == "Hapus Anggota":
    st.header("🗑️ Hapus Anggota Keluarga")
    if not data_keluarga:
        st.info("Belum ada data anggota keluarga.")
    else:
        nama_hapus = st.selectbox("Pilih Anggota yang Ingin Dihapus", list(data_keluarga.keys()))
        if st.button("❌ Hapus Data Permanen"):
            del data_keluarga[nama_hapus]
            save_data(data_keluarga)
            st.success(f"Data **{nama_hapus}** berhasil dihapus!")
            st.rerun()

# -------------------------------------------------------------
# 3. MENU VISUALISASI POHON & DETAIL POPUP
# -------------------------------------------------------------
elif menu == "Lihat Pohon Silsilah":
    st.header("🖼️ Diagram Pohon Silsilah")
    
    if not data_keluarga:
        st.info("Belum ada data. Silakan isi data lewat menu 'Tambah Anggota' di sidebar.")
    else:
        # Keterangan Warna (Legend)
        col1, col2, col3, col4 = st.columns(4)
        col1.markdown("🟦 **Laki-laki (Hidup)**")
        col2.markdown("🟥 **Perempuan (Hidup)**")
        col3.markdown("⬛ **Meninggal** *(Warna Pudar/Samar)*")
        col4.markdown("💖 **Garis Merah**: Hubungan Suami-Istri")
        
        st.write("---")
        
        # Membuat Diagram Graphviz
        graph = graphviz.Digraph()
        graph.attr(rankdir='TB', spline='ortho')
        
        # 1. Gambar Wadah Nama (Nodes)
        for nama, detail in data_keluarga.items():
            # Penentuan Warna Berdasarkan Gender & Status Keberadaan
            if detail["status_hidup"] == "Meninggal":
                # Warna Abu-abu / Pudar jika Meninggal
                bg_color = "#E0E0E0"
                font_color = "#757575"
                border_color = "#9E9E9E"
                style_node = "filled,dashed"
            else:
                # Warna Cerah / Jelas jika Masih Hidup
                if detail["gender"] == "Laki-laki":
                    bg_color = "#BBDEFB"  # Biru Muda Segar
                    font_color = "#0D47A1" # Biru Tua
                    border_color = "#1976D2"
                else:
                    bg_color = "#F8BBD0"  # Pink Muda Segar
                    font_color = "#880E4F" # Pink Tua/Merah Marun
                    border_color = "#C2185B"
                style_node = "filled"
            
            # Hanya Menampilkan NAMA SAJA di dalam wadah
            graph.node(
                nama, 
                label=nama, 
                shape="box", 
                style=style_node, 
                fillcolor=bg_color, 
                fontcolor=font_color,
                color=border_color,
                fontname="Helvetica-Bold",
                width="1.8",
                height="0.6"
            )
        
        # 2. Gambar Garis Hubungan (Edges)
        pasangan_tergambar = set()
        
        for nama, detail in data_keluarga.items():
            # Garis Orang Tua -> Anak (Abu-abu)
            if detail.get("orang_tua") and detail["orang_tua"] in data_keluarga:
                graph.edge(detail["orang_tua"], nama, color="#78909C", penwidth="1.5")
                
            # Garis Suami <-> Istri (Merah/Pink Merona tanpa Panah)
            pasangan = detail.get("nama_pasangan")
            if pasangan and pasangan in data_keluarga:
                edge_pair = tuple(sorted([nama, pasangan]))
                if edge_pair not in pasangan_tergambar:
                    graph.edge(
                        nama, 
                        pasangan, 
                        color="#E91E63", 
                        penwidth="3.0", 
                        dir="none", 
                        style="solid",
                        constraint="false"
                    )
                    pasangan_tergambar.add(edge_pair)
                
        # Tampilkan Diagram
        st.graphviz_chart(graph, use_container_width=True)
        
        st.write("---")
        
        # 4. KARTU DETAIL ANGGOTA (Bila Nama Dipilih)
        st.subheader("🔍 Detail Keterangan Anggota")
        
        pilihan_detail = st.selectbox("Pilih nama anggota keluarga untuk melihat keterangan lengkap:", ["-- Pilih Nama --"] + list(data_keluarga.keys()))
        
        if pilihan_detail != "-- Pilih Nama --":
            info = data_keluarga[pilihan_detail]
            
            # Tampilan Kartu Detail
            with st.expander(f"📌 Kartu Informasi: {pilihan_detail}", expanded=True):
                c1, c2 = st.columns(2)
                with c1:
                    st.write(f"**Nama Lengkap:** {pilihan_detail}")
                    st.write(f"**Jenis Kelamin:** {info.get('gender', '-')}")
                    st.write(f"**Tempat, Tgl Lahir:** {info.get('tempat_lahir', '-')}, {info.get('tgl_lahir', '-')}")
                    st.write(f"**Anak Dari:** {info.get('orang_tua') if info.get('orang_tua') else 'Generasi Pertama / Tidak Terdaftar'}")
                with c2:
                    st.write(f"**Status Keberadaan:** {info.get('status_hidup')}")
                    if info.get('status_hidup') == "Meninggal":
                        st.write(f"**Tanggal Meninggal:** {info.get('tgl_meninggal', '-')}")
                    st.write(f"**Status Pernikahan:** {info.get('status_nikah')}")
                    if info.get('status_nikah') == "Sudah Menikah":
                        st.write(f"**Nama Suami/Istri:** {info.get('nama_pasangan', '-')}")
