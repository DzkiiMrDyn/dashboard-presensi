"""
Dashboard presensi.

- Ada secrets [supabase] (Streamlit Cloud, atau .streamlit/secrets.toml di laptop):
  presensi & status dibaca dari Supabase, yang diisi main.py di laptop.
- Tanpa secrets: dibaca dari file di folder data/.
Hasil evaluasi model selalu dari data/*_metrics.json (ikut di-upload ke GitHub).

Jalankan:  python -m streamlit run dashboard.py
"""

import json
import time
from datetime import datetime, timedelta, timezone

import altair as alt
import pandas as pd
import requests
import streamlit as st

import config

STATES = {
    "IDLE": (st.info, "Menunggu gerakan"),
    "SCANNING": (st.info, "Sedang memindai"),
    "PRESENT": (st.success, "Hadir"),
    "ALREADY": (st.warning, "Sudah presensi hari ini"),
    "BAD_UNIFORM": (st.error, "Ditolak karena seragam"),
    "UNKNOWN": (st.error, "Ditolak: wajah tidak dikenal"),
    "RETRY": (st.warning, "Hasil tidak jelas, ulangi"),
    "NO_FACE": (st.warning, "Wajah tidak terlihat"),
    "CAM_ERROR": (st.error, "Kamera terputus"),
}
OFFLINE_AFTER_S = 10
HISTORY_DAYS = 60
COLUMNS = ["date", "time", "name", "confidence"]


def today():
    return datetime.now(timezone(timedelta(hours=config.UTC_OFFSET_HOURS))).date()


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------- sumber data
def supabase():
    """Return (url, key) dari secrets, atau None jika dashboard dipakai lokal tanpa cloud."""
    try:
        s = st.secrets["supabase"]
        return s["url"].rstrip("/"), s["key"]
    except (FileNotFoundError, KeyError):
        return None


@st.cache_data(ttl=2, show_spinner=False)  # semua pengunjung berbagi 1 permintaan tiap 2 dtk
def cloud_get(table, params):
    url, key = supabase()
    headers = {"apikey": key}
    if not key.startswith("sb_"):
        headers["Authorization"] = f"Bearer {key}"
    r = requests.get(f"{url}/rest/v1/{table}", params=dict(params), headers=headers, timeout=5)
    r.raise_for_status()
    return r.json()


def read_status():
    if not supabase():
        return read_json(config.STATUS_JSON)
    rows = cloud_get("status", (("select", "*"), ("id", "eq.1")))
    return rows[0] if rows else None


def read_attendance():
    if supabase():
        since = today() - timedelta(days=HISTORY_DAYS)
        rows = cloud_get("attendance", (("select", ",".join(COLUMNS)), ("date", f"gte.{since}")))
        return pd.DataFrame(rows, columns=COLUMNS)
    try:
        return pd.read_csv(config.ATTENDANCE_CSV, dtype={"date": str, "time": str, "name": str})
    except (OSError, pd.errors.EmptyDataError):
        return pd.DataFrame(columns=COLUMNS)


# ---------------------------------------------------------------- kehadiran
def show_status():
    status = read_status()
    if not status or time.time() - status["time"] > OFFLINE_AFTER_S:
        st.warning("Sistem tidak berjalan. Jalankan `python main.py`.", icon=":material/power_off:")
        return
    box, text = STATES[status["state"]]
    if status["state"] in ("PRESENT", "ALREADY", "BAD_UNIFORM"):
        text += f": {status['lines'][1]}"
    if status["state"] == "BAD_UNIFORM":
        text += f" ({status['lines'][-1]})"
    box(text, icon=":material/sensors:")
    if not status["serial"]:
        st.caption("ESP32 Utama tidak terhubung.")


@st.fragment(run_every=2)
def attendance_view():
    try:
        show_status()
        log = read_attendance()
    except requests.RequestException as e:
        st.error(f"Gagal membaca Supabase, dicoba lagi otomatis. ({type(e).__name__})")
        return

    day = st.date_input("Tanggal", value=today(), format="DD/MM/YYYY")
    rows = log[log["date"] == str(day)]
    present = set(rows["name"])
    metrics = read_json(config.FACE_METRICS)
    members = [c for c in metrics["classes"] if c != "Unknown"] if metrics else []
    absent = [m for m in members if m not in present]

    col1, col2 = st.columns(2)
    col1.metric("Hadir", len(present))
    col2.metric("Belum hadir", len(absent) if members else "-")
    if absent:
        st.caption("Belum hadir: " + ", ".join(absent))

    if rows.empty:
        st.write("Belum ada presensi pada tanggal ini.")
    else:
        st.dataframe(
            rows[["time", "name", "confidence"]].sort_values("time", ascending=False),
            hide_index=True,
            column_config={
                "time": "Jam",
                "name": "Nama",
                "confidence": st.column_config.NumberColumn("Confidence wajah", format="%.2f"),
            },
        )

    daily = log.groupby("date").size().reset_index(name="jumlah").sort_values("date").tail(14)
    if len(daily) > 1:
        st.subheader("Kehadiran per hari")
        st.altair_chart(
            alt.Chart(daily)
            .mark_bar(color="#338ced", size=24, cornerRadiusEnd=4)
            .encode(
                x=alt.X("date:O", title=None, axis=alt.Axis(labelAngle=0, labelOverlap=True)),
                y=alt.Y("jumlah:Q", title="Orang", axis=alt.Axis(tickMinStep=1)),
                tooltip=[alt.Tooltip("date:O", title="Tanggal"), alt.Tooltip("jumlah:Q", title="Hadir")],
            )
            .properties(height=220)
        )


# ---------------------------------------------------------------- model
def confusion_chart(metrics):
    labels = list(metrics["classes"])
    cells = pd.DataFrame(
        [
            {"asli": a, "prediksi": p, "jumlah": metrics["confusion"][i][j]}
            for i, a in enumerate(labels)
            for j, p in enumerate(labels)
        ]
    )
    top = max(1, int(cells["jumlah"].max()))
    # Tema gelap: sel mendekati nol gelap (menyatu dengan latar), sel besar terang.
    cells["tinta"] = ["#191919" if n > 0.5 * top else "#ffffff" for n in cells["jumlah"]]

    base = alt.Chart(cells).encode(
        x=alt.X("prediksi:N", sort=labels, title="Prediksi", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("asli:N", sort=labels, title="Asli"),
        tooltip=["asli", "prediksi", "jumlah"],
    )
    color = alt.Color("jumlah:Q", scale=alt.Scale(domain=[0, top], range=["#0e3d7e", "#cce3fd"]), legend=None)
    heat = base.mark_rect(cornerRadius=4).encode(color=color)
    text = base.mark_text(fontSize=16).encode(text="jumlah:Q", color=alt.Color("tinta:N", scale=None))
    return (
        alt.layer(heat, text)
        .resolve_scale(color="independent")
        .properties(height=60 * len(labels) + 40)
        .configure_scale(bandPaddingInner=0.03)
    )


def model_view(title, path):
    st.subheader(title)
    metrics = read_json(path)
    if not metrics:
        st.write("Belum ada hasil. Jalankan `python train_model.py`.")
        return
    cols = st.columns(4)
    cols[0].metric("Accuracy", f"{metrics['accuracy']:.1%}")
    cols[1].metric("Precision", f"{metrics['macro']['precision']:.1%}")
    cols[2].metric("Recall", f"{metrics['macro']['recall']:.1%}")
    cols[3].metric("F1-Score", f"{metrics['macro']['f1-score']:.1%}")
    st.caption(
        f"Dataset {metrics['rows']} baris, diuji pada {metrics['test_rows']} baris. "
        "Precision, recall, dan F1 adalah rata-rata semua kelas."
    )
    st.markdown("**Confusion matrix**")
    st.altair_chart(confusion_chart(metrics))
    table = pd.DataFrame(metrics["classes"]).T.rename_axis("Kelas").reset_index()
    table["support"] = table["support"].astype(int)
    st.dataframe(
        table,
        hide_index=True,
        column_config={
            "precision": st.column_config.NumberColumn("Precision", format="%.3f"),
            "recall": st.column_config.NumberColumn("Recall", format="%.3f"),
            "f1-score": st.column_config.NumberColumn("F1-Score", format="%.3f"),
            "support": "Data uji",
        },
    )


st.set_page_config(page_title="Presensi", page_icon=":material/how_to_reg:")
st.title("Presensi")
tab_attendance, tab_model = st.tabs(["Kehadiran", "Evaluasi model"])
with tab_attendance:
    attendance_view()
with tab_model:
    model_view("Model wajah", config.FACE_METRICS)
    model_view("Model seragam", config.UNIFORM_METRICS)
