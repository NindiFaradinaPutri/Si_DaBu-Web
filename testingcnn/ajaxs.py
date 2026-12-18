# =========================================================
# TAMBAHAN untuk tebu/ajaxs.py: Uji Model CNN
# Hasil uji TIDAK disimpan ke RiwayatKlasifikasi (dashboard tidak terpengaruh)
# dan foto tidak disimpan ke disk.
# =========================================================
import base64
import io

from django import forms
from django.conf import settings
from PIL import Image

from .models import Penyakit, RiwayatKlasifikasi

UJI_CNN_MAX_MB = getattr(settings, 'UJI_CNN_MAX_MB', 8)


class UjiCnnForm(forms.Form):
    gambar = forms.ImageField(
        error_messages={'required': 'Pilih foto daun tebu terlebih dahulu.',
                        'invalid_image': 'File bukan gambar yang valid (gunakan JPG, PNG, atau WEBP).'})

    def clean_gambar(self):
        berkas = self.cleaned_data['gambar']
        if berkas.size > UJI_CNN_MAX_MB * 1024 * 1024:
            raise forms.ValidationError(f'Ukuran foto maksimal {UJI_CNN_MAX_MB} MB.')
        return berkas

    simpan = forms.BooleanField(required=False)
    lokasi = forms.CharField(required=False, max_length=150)
    latitude = forms.FloatField(required=False, min_value=-90, max_value=90)
    longitude = forms.FloatField(required=False, min_value=-180, max_value=180)


def info_model():
    """Isi model_info.json (kelas, ukuran gambar, threshold) atau None bila tidak terbaca."""
    try:
        from .cnn import INFO
        return INFO
    except Exception:
        return None


def _pratinjau(berkas, sisi=640):
    """Gambar dikecilkan lalu di-encode ulang jadi JPEG (data URI), tanpa menyimpan file."""
    berkas.seek(0)
    img = Image.open(berkas).convert('RGB')
    img.thumbnail((sisi, sisi))
    buf = io.BytesIO()
    img.save(buf, 'JPEG', quality=85)
    berkas.seek(0)
    return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()


def jalankan_uji_cnn(berkas, simpan_oleh=None, lokasi='', latitude=None, longitude=None):
    """
    Jalankan CNN pada satu foto. Return (hasil, error_teks).
    simpan_oleh: user -> hasil juga disimpan ke RiwayatKlasifikasi (tampil di dashboard & riwayat).
    hasil: dict siap tampil, error_teks: pesan ramah bila model gagal dimuat/dijalankan.
    """
    try:
        from .cnn import prediksi
        probabilitas, threshold = prediksi(berkas)
        pratinjau = _pratinjau(berkas)
    except FileNotFoundError:
        return None, 'File model CNN (sugarcane.tflite / model_info.json) tidak ditemukan di folder model_cnn.'
    except ModuleNotFoundError as e:
        if (e.name or '').endswith('.cnn'):
            return None, (f'File cnn.py tidak ditemukan ({e.name}). Salin cnn.py dan folder model_cnn/ '
                          'ke folder app yang sama dengan ajaxs.py.')
        return None, (f'Library model gagal dimuat: {e.__class__.__name__}: {e}. '
                      'Pasang di virtualenv yang dipakai runserver, lalu restart.')
    except ImportError as e:
        # tampilkan penyebab asli (paket hilang, DLL Windows gagal, numpy/pandas bentrok, dll.)
        return None, (f'Library model gagal dimuat: {e.__class__.__name__}: {e}. '
                      'Pasang di virtualenv yang dipakai runserver, lalu restart.')
    except Exception as e:  # model rusak, gambar tak terbaca, dll.
        return None, f'Model gagal memproses foto ini ({e.__class__.__name__}).'

    riwayat = None
    if simpan_oleh is not None:
        try:
            riwayat = RiwayatKlasifikasi.objects.simpan_prediksi(
                user=simpan_oleh, gambar=berkas, probabilitas=probabilitas, threshold=threshold,
                latitude=latitude, longitude=longitude, lokasi=(lokasi or '').strip())
        except Exception as e:
            return None, f'Prediksi berhasil, tetapi gagal menyimpan ke riwayat ({e.__class__.__name__}).'

    nama = {p.kode_label.lower(): p.nama_penyakit for p in Penyakit.objects.all()}
    urut = sorted(probabilitas.items(), key=lambda x: -x[1])

    kelas = []
    for i, (label, nilai) in enumerate(urut):
        persen = round(nilai * 100, 2)
        kelas.append({
            'label': label,
            'nama': nama.get(label.lower(), label),
            'persen': persen,
            'lebar': max(0.0, min(100.0, persen)),
            'utama': i == 0,
        })

    teratas = kelas[0]
    yakin = urut[0][1] >= threshold
    hasil = {
        'pratinjau': pratinjau,
        'kelas': kelas,
        'teratas': teratas,
        'yakin': yakin,
        'threshold_persen': round(threshold * 100, 2),
        'ukuran_asli': f'{berkas.image.width}×{berkas.image.height}' if hasattr(berkas, 'image') else '',
        'nama_berkas': berkas.name,
        'riwayat_id': riwayat.pk if riwayat else None,
    }
    return hasil, ''