"""
Kirim presensi & status dari laptop ke Supabase, supaya dashboard online bisa membacanya.

- Berjalan di thread terpisah: internet lambat/putus tidak memperlambat kamera & LED.
- data/attendance.csv tetap jadi catatan utama. Saat main.py mulai, semua barisnya
  dikirim ulang (baris yang sudah ada di cloud diabaikan), jadi presensi yang tercatat
  saat offline otomatis tersusul.
- Kredensial dibaca dari .streamlit/secrets.toml (jangan di-upload ke GitHub).
"""

import csv
import threading
import tomllib

import requests

import config


def rest_headers(key):
    headers = {"apikey": key, "Content-Type": "application/json"}
    if not key.startswith("sb_"):  # kunci format lama (JWT) juga butuh header Authorization
        headers["Authorization"] = f"Bearer {key}"
    return headers


def load_cloud():
    """Return CloudSync jika secrets.toml berisi url & write_key, selain itu None."""
    try:
        with open(config.SECRETS_TOML, "rb") as f:
            secrets = tomllib.load(f).get("supabase", {})
    except FileNotFoundError:
        print("[CLOUD] secrets.toml tidak ada -> presensi hanya disimpan lokal.")
        return None
    if not secrets.get("url") or not secrets.get("write_key"):
        print("[CLOUD] secrets.toml belum berisi url/write_key -> hanya lokal.")
        return None
    return CloudSync(secrets["url"], secrets["write_key"]).start()


class CloudSync:
    def __init__(self, url, key, timeout=5.0):
        self.base = url.rstrip("/") + "/rest/v1"
        self.session = requests.Session()
        self.session.headers.update(rest_headers(key))
        self.timeout = timeout

        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._rows = self._csv_rows()  # sinkronkan ulang semua presensi lokal
        self._status = None
        self.online = None

    def start(self):
        self._wake.set()  # kirim baris CSV lama langsung, tanpa menunggu interval pertama
        threading.Thread(target=self._run, name="cloud", daemon=True).start()
        return self

    def stop(self):
        self._stop.set()
        self._wake.set()

    def push_attendance(self, date, time, name, confidence):
        with self._lock:
            self._rows.append(
                {"date": date, "time": time, "name": name, "confidence": round(float(confidence), 3)}
            )
        self._wake.set()

    def push_status(self, status):
        with self._lock:
            self._status = status  # hanya status terbaru yang perlu dikirim
        self._wake.set()

    # ------------------------------------------------------------ internal
    def _csv_rows(self):
        try:
            with open(config.ATTENDANCE_CSV, newline="", encoding="utf-8") as f:
                return [
                    {**row, "confidence": round(float(row["confidence"]), 3)}
                    for row in csv.DictReader(f)
                ]
        except FileNotFoundError:
            return []

    def _post(self, table, rows, prefer, conflict):
        r = self.session.post(
            f"{self.base}/{table}",
            params={"on_conflict": conflict},
            headers={"Prefer": prefer},
            json=rows,
            timeout=self.timeout,
        )
        r.raise_for_status()

    def _run(self):
        while not self._stop.is_set():
            self._wake.wait(timeout=10)  # tetap mencoba ulang tiap 10 dtk jika ada sisa
            self._wake.clear()
            with self._lock:
                rows, status = list(self._rows), self._status
                self._status = None
            try:
                if rows:
                    self._post("attendance", rows, "resolution=ignore-duplicates", "date,name")
                    with self._lock:
                        del self._rows[: len(rows)]
                if status:
                    self._post("status", [{"id": 1, **status}], "resolution=merge-duplicates", "id")
                if self.online is not True:
                    print("[CLOUD] tersambung ke Supabase.")
                self.online = True
            except requests.RequestException as e:
                if self.online is not False:
                    print(f"[CLOUD] gagal kirim, dicoba lagi otomatis: {e}")
                self.online = False
