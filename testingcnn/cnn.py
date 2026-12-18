"""Prediksi CNN langsung di dalam Django."""
import json
import threading
from pathlib import Path

import numpy as np
from PIL import Image

DIR = Path(__file__).resolve().parent / 'model_cnn'
INFO = json.loads((DIR / 'model_info.json').read_text(encoding='utf-8'))

_lock = threading.Lock()
_model = None


def _ambil_model():
    """Model dimuat sekali saja, saat pertama kali dipakai."""
    global _model
    if _model is None:
        import tensorflow as tf  # berat, jadi tidak diimpor saat Django start
        _model = tf.lite.Interpreter(model_path=str(DIR / 'sugarcane.tflite'))
        _model.allocate_tensors()
    return _model


def prediksi(file_gambar):
    """Kembalikan (probabilitas, threshold)."""
    file_gambar.seek(0)
    img = Image.open(file_gambar).convert('RGB')
    img = img.resize(tuple(INFO['img_size']), Image.NEAREST)
    x = np.asarray(img, dtype=np.float32)[None]  # normalisasi sudah ada di model

    with _lock:  # interpreter tidak aman dipakai bersamaan
        model = _ambil_model()
        masuk = model.get_input_details()[0]['index']
        keluar = model.get_output_details()[0]['index']
        hasil = []
        # Sama dengan predict.py: asli, flip kiri-kanan, flip atas-bawah
        for v in (x, x[:, :, ::-1], x[:, ::-1]):
            model.set_tensor(masuk, np.ascontiguousarray(v))
            model.invoke()
            hasil.append(model.get_tensor(keluar)[0])

    rata = np.mean(hasil, axis=0)
    probabilitas = {n: float(p) for n, p in zip(INFO['class_names'], rata)}
    file_gambar.seek(0)  # supaya file bisa disimpan utuh
    return probabilitas, INFO['threshold']
