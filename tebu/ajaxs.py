from utils.utils import *
from app.decorators import *

import json

from django.http import JsonResponse, HttpResponse
from django.core import serializers
from django.core.serializers.json import DjangoJSONEncoder
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger

from django.db.models import Q, BooleanField, CharField, Value, Sum, F, Case, When, Exists, Prefetch, Count
from django.db.models.functions import Coalesce, Concat
from django.db.models.fields.files import ImageFieldFile
from django.forms.models import model_to_dict
from django.forms import modelformset_factory

from django_tables2 import RequestConfig

from django.template import RequestContext
from django.template.loader import render_to_string

from datetime import datetime, date
from django.views.generic import ListView

from django.utils.safestring import mark_safe
from django.contrib.postgres.search import SearchVector
from decimal import Decimal
from django.db import IntegrityError, transaction

#EMAIL VERIFICATION AND TOKEN
from django.contrib.sites.shortcuts import get_current_site
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.core.mail import EmailMessage

import hashlib
from uuid import uuid4
from rest_framework.authtoken.models import Token

from portfolio.models import *
from authentication.models import *
from portfolio.filters import *
from portfolio.forms import *

#Set Loggin
import logging
logger = logging.getLogger(__file__)

"""Query statistik untuk dashboard admin (TebuScan AI).

Semua angka di dashboard dihitung dari tabel RiwayatKlasifikasi.
View hanya memanggil fungsi-fungsi di sini, jadi view tetap pendek.
"""
import math
import zipfile
import zlib

from django.conf import settings
from django.db.models import Count, Q
from django.db.models.functions import ExtractMonth
from django.utils import timezone

from .models import RiwayatKlasifikasi

NAMA_BULAN = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun',
              'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des']
NAMA_BULAN_PANJANG = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
                      'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember']

# Harus sama dengan Penyakit.kode_label (class_names di model_info.json)
KODE_RUST = 'Rust'
KODE_MOSAIC = 'Mosaic'

# Intensitas (% sampel per bulan) di atas angka ini dianggap "waspada"
AMBANG_INTENSITAS = getattr(settings, 'DASHBOARD_AMBANG_INTENSITAS', 20)


BATAS_UKURAN_MB = getattr(settings, 'DATASET_MAX_MB', 5)
EKSTENSI_GAMBAR = ('.jpg', '.jpeg', '.png', '.webp')
MAKS_FILE_UPLOAD = 50
DATASET_PER_HALAMAN = 12
PILIHAN_PER_HALAMAN = (10, 25, 50, 100)   # kelipatan 3 supaya baris grid penuh
RIWAYAT_PER_HALAMAN = 10

# Batas upload ZIP (semua bisa diubah lewat settings.py)
ZIP_MAX_MB = getattr(settings, 'DATASET_ZIP_MAX_MB', 200)               # ukuran file ZIP
ZIP_MAX_TOTAL_MB = getattr(settings, 'DATASET_ZIP_MAX_TOTAL_MB', 1000)  # total isi setelah diekstrak
ZIP_MAKS_GAMBAR = getattr(settings, 'DATASET_ZIP_MAKS_GAMBAR', 2000)    # jumlah gambar per ZIP


def _inisial(nama):
    kata = (nama or '').split()
    return ''.join(k[0] for k in kata[:2]).upper() or 'A'


def konteks_dasar(request, title, menu=None):
    """Data yang dibutuhkan sidebar/topbar TebuScan di SEMUA halaman admin."""
    nama_lengkap = request.user.fullname
    return {
        'title': title,
        'menu': menu or [title],
        'time': timezone.localtime().time(),

        # data user (dipertahankan karena mungkin dipakai layout)
        'user': request.user,
        'user_profile': UserProfile.objects.filter(user=request.user).first(),
        'user_photo': UserPhoto.objects.get_by_user(user_id=request.user.id),
        'user_address': UserAddress.objects.get_by_user(user_id=request.user.id),
        'user_description': UserDescription.objects.filter(user_id=request.user.id).first(),
        'nama_lengkap': nama_lengkap,
        'inisial': _inisial(nama_lengkap),

        # pill status model CNN di topbar (ubah di settings.py bila model diganti)
        'model_cnn': getattr(settings, 'CNN_MODEL_INFO',
                             {'nama': 'MobileNetV2', 'akurasi': '95,01'}),
    }


# ---------------------------------------------------------
# MANAJEMEN DATASET
# ---------------------------------------------------------
def per_halaman_valid(nilai):
    """Jumlah baris per halaman: hanya 12 / 24 / 48 / 96 (default 12)."""
    nilai = str(nilai or '')
    return int(nilai) if nilai.isdigit() and int(nilai) in PILIHAN_PER_HALAMAN else DATASET_PER_HALAMAN


def daftar_dataset(penyakit_id=None, halaman=None, per_halaman=None):
    """Satu halaman gambar dataset (+ filter kelas), nomor halaman, dan data pill filter."""
    per_halaman = per_halaman_valid(per_halaman)
    qs = Dataset.objects.select_related('penyakit', 'user').order_by('-creation_date', '-pk')
    if penyakit_id:
        qs = qs.filter(penyakit_id=penyakit_id)

    paginator = Paginator(qs, per_halaman)
    page = paginator.get_page(halaman)
    for item in page:
        item.nama_file = os.path.basename(item.gambar.name)
        try:
            item.ukuran = item.gambar.size
        except (OSError, ValueError):   # file fisik hilang
            item.ukuran = None

    return {
        'page': page,
        'rentang_halaman': list(paginator.get_elided_page_range(page.number, on_each_side=1, on_ends=1)),
        'per_halaman': per_halaman,
        'pilihan_per_halaman': PILIHAN_PER_HALAMAN,
        'filter_pills': Penyakit.objects.annotate(jumlah=Count('dataset')).order_by('nama_penyakit'),
        'total_semua': Dataset.objects.count(),
    }


def _alasan_tolak(berkas, label=None):
    """Return pesan alasan jika file tidak boleh masuk dataset, atau None jika lolos."""
    label = label or berkas.name
    if os.path.splitext(berkas.name)[1].lower() not in EKSTENSI_GAMBAR:
        return f'{label}: format harus JPG, PNG, atau WEBP.'
    if berkas.size > BATAS_UKURAN_MB * 1024 * 1024:
        return f'{label}: ukuran melebihi {BATAS_UKURAN_MB} MB.'
    try:
        forms.ImageField().clean(berkas)  # cek isi file benar-benar gambar (Pillow)
    except ValidationError:
        return f'{label}: bukan file gambar yang valid.'
    return None


def simpan_dataset(user, penyakit, daftar_file):
    """Validasi lalu simpan tiap file. Return (jumlah_berhasil, [pesan_gagal])."""
    berhasil, gagal = 0, []

    for berkas in daftar_file:
        alasan = _alasan_tolak(berkas)
        if alasan:
            gagal.append(alasan)
            continue
        Dataset.objects.create(user=user, penyakit=penyakit, gambar=berkas)
        berhasil += 1

    return berhasil, gagal


# ---------------------------------------------------------
# UPLOAD ZIP (folder berisi gambar)
# ---------------------------------------------------------
def _norm(teks):
    """'Karat_Tebu ' -> 'karat tebu' supaya nama folder tidak harus persis sama."""
    return re.sub(r'[\s_\-]+', ' ', (teks or '').strip().lower())


def _peta_kelas():
    """Nama folder (kode_label atau nama_penyakit, dinormalisasi) -> objek Penyakit."""
    peta = {}
    for p in Penyakit.objects.all():
        peta.setdefault(_norm(p.kode_label), p)
        peta.setdefault(_norm(p.nama_penyakit), p)
    return peta


def _berkas_sistem(bagian):
    """File bawaan macOS/Windows di dalam ZIP (__MACOSX, .DS_Store, Thumbs.db, ._foto.jpg)."""
    return any(b.startswith('.') or b.lower() in ('__macosx', 'thumbs.db') for b in bagian)


def simpan_dataset_zip(user, berkas_zip, penyakit=None):
    """Baca ZIP berisi gambar lalu simpan ke Dataset.

    penyakit=None  -> kelas ditentukan dari nama folder (mis. Rust/foto1.jpg).
    penyakit=objek -> semua gambar masuk ke kelas itu, nama folder diabaikan.

    Keamanan: tidak ada file yang diekstrak ke disk berdasarkan path dari ZIP (hanya
    nama file-nya yang dipakai, jadi aman dari zip-slip), ukuran dibatasi per gambar dan
    total (aman dari zip-bomb), dan isi tiap file dicek ulang dengan Pillow.

    Return {'berhasil': {nama_kelas: jumlah}, 'gagal': [pesan], 'dilewati': jumlah}.
    """
    hasil = {'berhasil': {}, 'gagal': [], 'dilewati': 0}
    peta = {} if penyakit else _peta_kelas()
    batas_gambar = BATAS_UKURAN_MB * 1024 * 1024
    sisa_total = ZIP_MAX_TOTAL_MB * 1024 * 1024
    folder_asing = {}   # folder yang tidak cocok dengan kelas mana pun -> jumlah gambar
    gagal = []
    diterima = 0

    try:
        arsip = zipfile.ZipFile(berkas_zip)
    except zipfile.BadZipFile:
        hasil['gagal'].append('File bukan ZIP yang valid atau rusak.')
        return hasil

    with arsip:
        for info in arsip.infolist():
            if info.is_dir():
                continue

            path = info.filename.replace('\\', '/')
            bagian = [b for b in path.split('/') if b]
            nama = bagian[-1] if bagian else ''

            if (not nama or _berkas_sistem(bagian)
                    or os.path.splitext(nama)[1].lower() not in EKSTENSI_GAMBAR):
                hasil['dilewati'] += 1
                continue

            kelas = penyakit
            if kelas is None:  # cari dari nama folder, dimulai dari folder terdekat
                kelas = next((peta[_norm(f)] for f in reversed(bagian[:-1])
                              if _norm(f) in peta), None)
                if kelas is None:
                    folder = '/'.join(bagian[:-1]) or '(tanpa folder)'
                    folder_asing[folder] = folder_asing.get(folder, 0) + 1
                    continue

            if diterima >= ZIP_MAKS_GAMBAR:
                gagal.append(f'Dihentikan: ZIP berisi lebih dari {ZIP_MAKS_GAMBAR} gambar.')
                break
            if info.flag_bits & 0x1:
                gagal.append(f'{path}: dilindungi password.')
                continue
            if info.file_size > batas_gambar:
                gagal.append(f'{path}: ukuran melebihi {BATAS_UKURAN_MB} MB.')
                continue

            try:
                with arsip.open(info) as f:
                    data = f.read(batas_gambar + 1)   # baca terbatas, tidak percaya header
            except (RuntimeError, NotImplementedError, EOFError, OSError,
                    zipfile.BadZipFile, zlib.error):
                gagal.append(f'{path}: gagal dibaca (rusak atau metode kompresi tidak didukung).')
                continue

            if len(data) > batas_gambar:
                gagal.append(f'{path}: ukuran melebihi {BATAS_UKURAN_MB} MB.')
                continue
            sisa_total -= len(data)
            if sisa_total < 0:
                gagal.append(f'Dihentikan: total isi ZIP melebihi {ZIP_MAX_TOTAL_MB} MB.')
                break

            berkas = ContentFile(data, name=nama)  # hanya nama file, path folder dibuang
            alasan = _alasan_tolak(berkas, label=path)
            if alasan:
                gagal.append(alasan)
                continue

            Dataset.objects.create(user=user, penyakit=kelas, gambar=berkas)
            hasil['berhasil'][kelas.nama_penyakit] = hasil['berhasil'].get(kelas.nama_penyakit, 0) + 1
            diterima += 1

    hasil['gagal'] = [
        f'Folder "{folder}" tidak cocok dengan kelas mana pun ({n} gambar dilewati).'
        for folder, n in folder_asing.items()
    ] + gagal
    return hasil


def hapus_dataset(daftar_id):
    """Hapus baris dataset beserta file gambarnya. Return jumlah yang dihapus."""
    ids = [int(i) for i in daftar_id if str(i).isdigit()]
    jumlah = 0
    with transaction.atomic():
        for item in Dataset.objects.filter(pk__in=ids):
            storage, nama = item.gambar.storage, item.gambar.name
            item.delete()
            # file dihapus setelah transaksi sukses (Django tidak menghapus file otomatis)
            transaction.on_commit(lambda s=storage, n=nama: s.delete(n))
            jumlah += 1
    return jumlah



def _persen(bagian, total):
    return round(bagian / total * 100, 1) if total else 0


def _tinggi(nilai, maksimum):
    """Tinggi bar dalam persen. Nilai kecil tapi > 0 tetap terlihat (min 1%)."""
    if not nilai:
        return 0
    return max(round(nilai / maksimum * 100, 1), 1)


def intensitas_bulanan(tahun):
    """12 bulan: jumlah sampel dan persen Rust / Mosaic terhadap total sampel bulan itu."""
    baris = (
        RiwayatKlasifikasi.objects
        .filter(creation_date__year=tahun)
        .annotate(bulan=ExtractMonth('creation_date'))
        .values('bulan')
        .annotate(
            total=Count('id'),
            rust=Count('id', filter=Q(penyakit__kode_label__iexact=KODE_RUST)),
            mosaic=Count('id', filter=Q(penyakit__kode_label__iexact=KODE_MOSAIC)),
        )
        .order_by('bulan')
    )
    per_bulan = {b['bulan']: b for b in baris}

    seri = []
    for no in range(1, 13):
        data = per_bulan.get(no, {})
        total = data.get('total', 0)
        rust = data.get('rust', 0)
        mosaic = data.get('mosaic', 0)
        seri.append({
            'label': NAMA_BULAN[no - 1],
            'nama': NAMA_BULAN_PANJANG[no - 1],
            'total': total,
            'rust_jumlah': rust,
            'mosaic_jumlah': mosaic,
            'rust': _persen(rust, total),
            'mosaic': _persen(mosaic, total),
        })
    return seri


def data_grafik(seri):
    """Tambahkan tinggi bar + label sumbu-Y (5 tick, kelipatan 5) ke seri bulanan."""
    puncak = max((max(b['rust'], b['mosaic']) for b in seri), default=0)
    sumbu_maks = max(20, math.ceil(puncak / 20) * 20)

    for b in seri:
        b['rust_tinggi'] = _tinggi(b['rust'], sumbu_maks)
        b['mosaic_tinggi'] = _tinggi(b['mosaic'], sumbu_maks)

    return {
        'bulan': seri,
        'tick_y': [int(sumbu_maks * i / 4) for i in (4, 3, 2, 1, 0)],
    }


def kpi_penyakit(seri, kunci):
    """Intensitas puncak satu penyakit (kunci = 'rust' / 'mosaic') sepanjang tahun."""
    nilai = [b[kunci] for b in seri]
    puncak = max(nilai)
    if puncak <= 0:
        return {'ada_data': False, 'nilai': 0, 'bulan': '',
                'waspada': False, 'ambang': AMBANG_INTENSITAS}

    return {
        'ada_data': True,
        'nilai': puncak,
        'bulan': seri[nilai.index(puncak)]['nama'],
        'waspada': puncak >= AMBANG_INTENSITAS,
        'ambang': AMBANG_INTENSITAS,
    }


def kpi_total():
    """Total seluruh sampel + perbandingan bulan ini vs bulan lalu."""
    sekarang = timezone.localtime()
    tahun, bulan = sekarang.year, sekarang.month
    tahun_lalu, bulan_lalu = (tahun, bulan - 1) if bulan > 1 else (tahun - 1, 12)

    semua = RiwayatKlasifikasi.objects
    bulan_ini = semua.filter(creation_date__year=tahun, creation_date__month=bulan).count()
    sebelumnya = semua.filter(
        creation_date__year=tahun_lalu, creation_date__month=bulan_lalu).count()

    if sebelumnya:
        selisih = round((bulan_ini - sebelumnya) / sebelumnya * 100)
        keterangan = f'{selisih:+d}% bulan ini'
    elif bulan_ini:
        keterangan = 'Baru mulai bulan ini'
    else:
        keterangan = 'Belum ada data bulan ini'

    return {
        'total': f'{semua.count():,}'.replace(',', '.'),  # 1248 -> 1.248
        'keterangan': keterangan,
    }


def titik_peta():
    """Titik koordinat hasil klasifikasi, digabung per lokasi (kelurahan / teks lokasi /
    koordinat dibulatkan) supaya peta tidak penuh ribuan pin."""
    baris = (
        RiwayatKlasifikasi.objects.untuk_peta()
        .values('latitude', 'longitude', 'penyakit__kode_label',
                'kelurahan__nama_kelurahan', 'lokasi')
    )

    kelompok = {}
    for b in baris:
        lat, lng = float(b['latitude']), float(b['longitude'])
        nama = b['kelurahan__nama_kelurahan'] or b['lokasi'] or f'{lat:.3f}, {lng:.3f}'
        item = kelompok.setdefault(nama, {
            'nama': nama, 'lat_total': 0.0, 'lng_total': 0.0,
            'sampel': 0, 'rust': 0, 'mosaic': 0})
        item['lat_total'] += lat
        item['lng_total'] += lng
        item['sampel'] += 1
        if (b['penyakit__kode_label'] or '').lower() == KODE_RUST.lower():
            item['rust'] += 1
        elif (b['penyakit__kode_label'] or '').lower() == KODE_MOSAIC.lower():
            item['mosaic'] += 1

    hasil = [{
        'nama': k['nama'],
        'lat': round(k['lat_total'] / k['sampel'], 6),
        'lng': round(k['lng_total'] / k['sampel'], 6),
        'rust': k['rust'],
        'mosaic': k['mosaic'],
    } for k in kelompok.values() if k['rust'] or k['mosaic']]

    hasil.sort(key=lambda k: k['rust'] + k['mosaic'], reverse=True)
    return hasil[:300]


def _siapkan_item(r):
    """Tambahkan atribut tampilan: gaya warna dan teks lokasi."""
    kode = (r.penyakit.kode_label if r.penyakit else '').lower()
    if r.penyakit is None:
        r.gaya = 'ragu'          # hasil "Tidak yakin"
    elif kode == 'rust':
        r.gaya = 'error'
    elif kode == 'mosaic':
        r.gaya = 'primary'
    else:
        r.gaya = 'success'       # kelas lain, mis. daun sehat

    if r.lokasi:
        r.lokasi_teks = r.lokasi
    elif r.kelurahan_id:
        r.lokasi_teks = r.kelurahan.nama_kelurahan
    elif r.latitude is not None and r.longitude is not None:
        r.lokasi_teks = f'{r.latitude:.5f}, {r.longitude:.5f}'
    else:
        r.lokasi_teks = 'Lokasi tidak tersedia'
    return r


def daftar_riwayat(q='', penyakit='', halaman=None):
    """Satu halaman riwayat. penyakit: '' (semua) / id penyakit / 'tidak-yakin'."""
    qs = RiwayatKlasifikasi.objects.select_related('penyakit', 'kelurahan', 'user')

    q = (q or '').strip()
    if q:
        kondisi = (Q(lokasi__icontains=q)
                   | Q(kelurahan__nama_kelurahan__icontains=q)
                   | Q(penyakit__nama_penyakit__icontains=q))
        kode = _POLA_KODE.fullmatch(q)
        if kode and len(kode.group(1)) <= 9:
            kondisi |= Q(pk=int(kode.group(1)))
        if len(q) >= 3 and q.lower() in 'tidak yakin':
            kondisi |= Q(penyakit__isnull=True)
        qs = qs.filter(kondisi)

    if penyakit == 'tidak-yakin':
        qs = qs.filter(penyakit__isnull=True)
    elif str(penyakit).isdigit():
        qs = qs.filter(penyakit_id=int(penyakit))

    page = Paginator(qs, RIWAYAT_PER_HALAMAN).get_page(halaman)
    for r in page:
        _siapkan_item(r)

    return {'page': page, 'filter_penyakit': Penyakit.objects.order_by('nama_penyakit')}


def _probabilitas(r):
    """Probabilitas per kelas (persen), terbesar dulu, dengan nama penyakit yang ramah."""
    data = r.probabilitas if isinstance(r.probabilitas, dict) else {}
    nama = {p.kode_label.lower(): p.nama_penyakit for p in Penyakit.objects.all()}
    hasil = []
    for kunci, nilai in data.items():
        try:
            nilai = float(nilai)
        except (TypeError, ValueError):
            continue
        hasil.append({
            'label': nama.get(str(kunci).lower(), str(kunci)),
            'nilai': round(nilai, 1),
            'lebar': max(0.0, min(100.0, nilai)),
        })
    return sorted(hasil, key=lambda x: -x['nilai'])


def detail_riwayat(r):
    """Data tambahan untuk halaman detail satu riwayat."""
    _siapkan_item(r)
    peta_url = ''
    if r.latitude is not None and r.longitude is not None:
        peta_url = (f'https://www.openstreetmap.org/?mlat={r.latitude}&mlon={r.longitude}'
                    f'#map=16/{r.latitude}/{r.longitude}')
    return {
        'r': r,
        'probabilitas_list': _probabilitas(r),
        'pengendalian_list': list(r.penyakit.pengendalian.all()) if r.penyakit else [],
        'peta_url': peta_url,
    }


def hapus_riwayat(daftar_id):
    """Hapus riwayat terpilih beserta file fotonya. Return jumlah yang dihapus."""
    ids = [int(i) for i in daftar_id if str(i).isdigit()]
    jumlah = 0
    with transaction.atomic():
        for r in RiwayatKlasifikasi.objects.filter(pk__in=ids):
            storage, nama = r.gambar.storage, r.gambar.name
            r.delete()
            if nama:  # file dihapus setelah transaksi sukses
                transaction.on_commit(lambda s=storage, n=nama: s.delete(n))
            jumlah += 1
    return jumlah