"""Konfigurasi pusat backend presensi. Ubah nilai di sini saja."""

# ---------------- ESP32-CAM ----------------
CAM_IP = "192.168.145.234"            # lihat Serial Monitor ESP32-CAM saat boot
STREAM_URL = f"http://{CAM_IP}:81/stream"
CAPTURE_URL = f"http://{CAM_IP}/capture"
STATUS_URL = f"http://{CAM_IP}/status"

STREAM_READ_TIMEOUT_S = 5.0        # tidak ada byte selama ini -> reconnect
FRAME_STALE_S = 2.0                # frame lebih tua dari ini dianggap basi
CAM_ROTATE = 0                     # 0/90/180/270 searah jarum jam; 90 atau 270 jika kamera dipasang tegak

# ---------------- ESP32 Utama (Serial) ----------------
SERIAL_PORT = "COM12"               # cek Device Manager > Ports (COM & LPT)
SERIAL_BAUD = 115200
SERIAL_LINK_TIMEOUT_S = 6.0        # tidak ada HB selama ini -> dianggap putus

# ---------------- Logika presensi ----------------
SCAN_TIMEOUT_S = 8.0               # lama mencari wajah setelah PIR trigger
VOTE_FRAMES = 5                    # jumlah frame berturut-turut yang harus setuju
RESULT_HOLD_S = 3.0                # lama hasil ditampilkan sebelum kembali IDLE
MIN_FACE_SIZE = 36                 # piksel; di jarak 2-2,5 m (VGA) wajah hanya sekitar 40-60 px

ATTENDANCE_CSV = "data/attendance.csv"
SNAPSHOT_DIR = "data/snapshots"
STATUS_JSON = "data/status.json"   # status main.py, dibaca dashboard.py
STATUS_INTERVAL_S = 2.0

# ---------------- Dashboard online (Supabase) ----------------
SECRETS_TOML = ".streamlit/secrets.toml"   # url, key (baca), write_key (tulis, laptop saja)
UTC_OFFSET_HOURS = 7                       # WIB; server Streamlit Cloud memakai jam UTC

# ---------------- Model 1: wajah ----------------
SFACE_PATH = "data/face_recognition_sface_2021dec.onnx"
FACE_DATASET = "data/face_dataset.csv"
FACE_MODEL = "data/face_classifier.pkl"
FACE_METRICS = "data/face_metrics.json"
FACE_THRESHOLD = 0.65              # di bawah ini -> Unknown

# ---------------- Model 2: seragam ----------------
UNIFORM_DATASET = "data/uniform_dataset.csv"
UNIFORM_MODEL = "data/uniform_classifier.pkl"
UNIFORM_METRICS = "data/uniform_metrics.json"
UNIFORM_CLASSES = ["Lengkap", "Celana_Salah", "Baju_Salah"]
UNIFORM_OK = "Lengkap"
UNIFORM_THRESHOLD = 0.60           # di bawah ini -> frame diabaikan, scan dilanjutkan

# Zona badan relatif terhadap kotak wajah (x, y, w, h): (atas, bawah, lebar).
# atas & bawah dihitung dari y dalam satuan h; lebar dalam satuan w, rata tengah wajah.
# Mengubah zona berarti dataset seragam harus diambil ulang.
ROI_BAJU = (1.5, 3.0, 1.6)
ROI_CELANA = (4.2, 6.0, 1.2)
ROI_MIN_VISIBLE = 0.7              # minimal bagian zona yang harus masuk frame

# Warna LED per state (R, G, B) - output aktuator mengikuti hasil prediksi model
LED_COLORS = {
    "IDLE": (0, 0, 0),
    "SCANNING": (0, 0, 255),
    "PRESENT": (0, 255, 0),
    "ALREADY": (255, 120, 0),
    "UNKNOWN": (255, 0, 0),
    "BAD_UNIFORM": (255, 0, 0),
    "RETRY": (255, 0, 255),
    "NO_FACE": (255, 0, 255),
    "CAM_ERROR": (255, 255, 255),
}
