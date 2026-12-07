import streamlit as st
import json
import os
import graphviz

# Nama file untuk menyimpan data secara permanen
DATA_FILE = "data_keluarga.json"

# Fungsi membaca data dari file JSON
def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r") as f:
            return json.load(f)
    return {}

# Fungsi menyimpan data ke file JSON
def save_data(data):
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=4)

# Load data saat aplikasi dibuka
data_keluarga = load_data()

st.set_page_config(page_title="Pohon Keluarga", layout="wide")
st.title("🌳 Aplikasi Silsilah Pohon Keluarga")

# Navigation Menu
menu = st.sidebar.selectbox("Pilih Menu", ["Lihat Pohon Silsilah", "Tambah Anggota", "Hapus Anggota"])

# -------------------------------------------------------------
# 1. MENU TAMBAH ANGGOTA
# -------------------------------------------------------------
if menu == "Tambah Anggota":
    st.header("📝 Form Input Anggota Keluarga Baru")
    
    with st.form("form_tambah"):
        nama = st.text_input("Nama Lengkap")
        tempat_lahir = st.text_input("Tempat Lahir")
        tgl_lahir = st.date_input("Tanggal Lahir")
        
        status_hidup = st.radio("Status Keberadaan", ["Hidup", "Meninggal"])
        tgl_meninggal = None
        if status_hidup == "Meninggal":
            tgl_meninggal = str(st.date_input("Tanggal Meninggal"))
            
        status_nikah = st.radio("Status Pernikahan", ["Belum Menikah", "Sudah Menikah"])
        nama_pasangan = ""
        if status_nikah == "Sudah Menikah":
            nama_pasangan = st.text_input("Nama Suami / Istri")
            
        # Pilihan Orang Tua dari daftar anggota yang sudah tersimpan
        daftar_ortu = ["Tidak Ada / Generasi Pertama"] + list(data_keluarga.keys())
        orang_tua = st.selectbox("Anak Dari (Orang Tua)", daftar_ortu)
        
        submitted = st.form_submit_button("💾 Simpan Anggota")
        
        if submitted:
            if not nama:
                st.error("Nama lengkap wajib diisi!")
            elif nama in data_keluarga:
                st.error("Nama ini sudah terdaftar dalam silsilah!")
            else:
                # Simpan detail data
                data_keluarga[nama] = {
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
        if st.button("❌ Hapus Data"):
            del data_keluarga[nama_hapus]
            save_data(data_keluarga)
            st.success(f"Data **{nama_hapus}** berhasil dihapus!")
            st.rerun()

# -------------------------------------------------------------
# 3. MENU VISUALISASI POHON & DATA
# -------------------------------------------------------------
elif menu == "Lihat Pohon Silsilah":
    st.header("🖼️ Diagram Pohon Silsilah")
    
    if not data_keluarga:
        st.info("Belum ada data. Silakan isi data lewat menu 'Tambah Anggota' di sidebar sebelah kiri.")
    else:
        # Gambar Diagram Silsilah
        graph = graphviz.Digraph()
        graph.attr(rankdir='TB')
        
        for nama, detail in data_keluarga.items():
            label_text = f"{nama}\n({detail['status_hidup']})"
            if detail.get('nama_pasangan'):
                label_text += f"\n💍 Pasangan: {detail['nama_pasangan']}"
            if detail['status_hidup'] == "Meninggal" and detail.get('tgl_meninggal'):
                label_text += f"\n✝️ Wafat: {detail['tgl_meninggal']}"
                
            graph.node(nama, label=label_text)
            
            # Hubungkan Garis dari Orang Tua -> Anak
            if detail.get("orang_tua") and detail["orang_tua"] in data_keluarga:
                graph.edge(detail["orang_tua"], nama)
                
        st.graphviz_chart(graph)
        
        # Tampilkan Ringkasan Tabel
        st.subheader("📋 Ringkasan Data Seluruh Anggota")
        st.json(data_keluarga)
