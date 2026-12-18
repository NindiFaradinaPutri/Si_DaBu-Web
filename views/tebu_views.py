from tebu.ajaxs import *
from tebu.models import *

# import eksplisit ditaruh SETELAH import bintang supaya tidak tertimpa
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode
from django.views.decorators.http import require_POST
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods
from django.views.decorators.http import require_http_methods as _rhm

from authentication.models import UserProfile, UserPhoto, UserAddress, UserDescription
from tebu.models import Dataset, Penyakit
from tebu.forms import *
from testingcnn.ajaxs import *


# ---------------------------------------------------------
# MANAJEMEN DATASET
# ---------------------------------------------------------
def _url_dataset(penyakit=None, halaman=None, per_halaman=None):
    """URL daftar dataset dengan filter/halaman/per-halaman (hanya angka yang diterima)."""
    params = {}
    if str(penyakit or '').isdigit():
        params['penyakit'] = penyakit
    if str(per_halaman or '').isdigit():
        params['per_page'] = per_halaman
    if str(halaman or '').isdigit():
        params['page'] = halaman
    url = reverse('dataset_list')
    return f'{url}?{urlencode(params)}' if params else url


@login_required(login_url='/admin/who-login/')
@admin_only
def dataset_list(request):
    penyakit_id = request.GET.get('penyakit', '')
    penyakit_id = int(penyakit_id) if penyakit_id.isdigit() else None

    context = konteks_dasar(request, 'Manajemen Dataset', ['Manajemen Dataset'])
    context.update(daftar_dataset(penyakit_id, request.GET.get('page'), request.GET.get('per_page')))
    context.update({
        'penyakit_aktif': penyakit_id,
        'batas_mb': BATAS_UKURAN_MB,
        'maks_file': MAKS_FILE_UPLOAD,
        'zip_max_mb': ZIP_MAX_MB,
        'zip_maks_gambar': ZIP_MAKS_GAMBAR,
    })
    return render(request, 'backend/dataset/dataset_list.html', context)


@login_required(login_url='/admin/who-login/')
@admin_only
@require_POST
def dataset_upload(request):
    pid = request.POST.get('penyakit', '')
    penyakit = Penyakit.objects.filter(pk=pid).first() if pid.isdigit() else None
    daftar_file = request.FILES.getlist('gambar')

    if not penyakit:
        messages.error(request, 'Pilih kelas penyakit terlebih dahulu.')
    elif not daftar_file:
        messages.error(request, 'Pilih minimal satu file gambar.')
    elif len(daftar_file) > MAKS_FILE_UPLOAD:
        messages.error(request, f'Maksimal {MAKS_FILE_UPLOAD} gambar sekali upload.')
    else:
        berhasil, gagal = simpan_dataset(request.user, penyakit, daftar_file)
        if berhasil:
            messages.success(
                request, f'{berhasil} gambar berhasil diunggah ke kelas {penyakit.nama_penyakit}.')
        for pesan in gagal[:5]:
            messages.warning(request, pesan)
        if len(gagal) > 5:
            messages.warning(request, f'Dan {len(gagal) - 5} file lain juga gagal diunggah.')

    return redirect(_url_dataset(penyakit.pk if penyakit else None))


@login_required(login_url='/admin/who-login/')
@admin_only
@require_POST
def dataset_upload_zip(request):
    """Upload satu file ZIP berisi gambar. Kelas dari nama folder ('auto') atau dipilih manual."""
    pilihan = request.POST.get('penyakit', 'auto')
    penyakit = None
    if pilihan != 'auto':
        penyakit = Penyakit.objects.filter(pk=pilihan).first() if pilihan.isdigit() else None
        if penyakit is None:
            messages.error(request, 'Kelas penyakit tidak valid.')
            return redirect(_url_dataset())

    berkas = request.FILES.get('zip')
    if not berkas:
        messages.error(request, 'Pilih file ZIP terlebih dahulu.')
    elif not berkas.name.lower().endswith('.zip'):
        messages.error(request, 'File harus berformat .zip.')
    elif berkas.size > ZIP_MAX_MB * 1024 * 1024:
        messages.error(request, f'Ukuran ZIP melebihi {ZIP_MAX_MB} MB.')
    else:
        hasil = simpan_dataset_zip(request.user, berkas, penyakit)
        total = sum(hasil['berhasil'].values())
        if total:
            rincian = ', '.join(f'{k}: {v}' for k, v in hasil['berhasil'].items())
            messages.success(request, f'{total} gambar dari ZIP berhasil diunggah ({rincian}).')
        elif not hasil['gagal']:
            messages.warning(request, 'Tidak ada gambar yang ditemukan di dalam ZIP.')
        for pesan in hasil['gagal'][:5]:
            messages.warning(request, pesan)
        if len(hasil['gagal']) > 5:
            messages.warning(request, f'Dan {len(hasil["gagal"]) - 5} masalah lain.')
        if hasil['dilewati']:
            messages.info(request, f'{hasil["dilewati"]} file non-gambar / berkas sistem dilewati.')

    return redirect(_url_dataset(penyakit.pk if penyakit else None))


@login_required(login_url='/admin/who-login/')
@admin_only
@require_POST
def dataset_delete(request):
    jumlah = hapus_dataset(request.POST.getlist('dipilih'))
    if jumlah:
        messages.success(request, f'{jumlah} gambar dataset berhasil dihapus.')
    else:
        messages.warning(request, 'Tidak ada gambar yang dipilih.')

    return redirect(_url_dataset(request.POST.get('f_penyakit'), request.POST.get('f_page'),
                                 request.POST.get('f_per')))


def _halaman_pengendalian(request, form, edit_obj=None):
    context = konteks_dasar(request, 'Manajemen Pengendalian', ['Manajemen Pengendalian'])
    context.update(daftar_pengendalian())
    context.update({'form': form, 'edit_obj': edit_obj})
    return render(request, 'backend/pengendalian/pengendalian_list.html', context)


@login_required(login_url='/admin/who-login/')
@admin_only
@require_http_methods(['GET', 'POST'])
def pengendalian_list(request):
    """GET: daftar + form kosong. POST: tambah rekomendasi baru."""
    if request.method == 'POST':
        form = PengendalianForm(request.POST)
        if form.is_valid():
            item = form.save()
            messages.success(
                request, f'Rekomendasi {item.penyakit.nama_penyakit} berhasil ditambahkan.')
            return redirect('pengendalian_list')
    else:
        form = PengendalianForm()
    return _halaman_pengendalian(request, form)


@login_required(login_url='/admin/who-login/')
@admin_only
@require_http_methods(['GET', 'POST'])
def pengendalian_edit(request, pk):
    """GET: daftar + form terisi data yang diedit. POST: simpan perubahan."""
    item = get_object_or_404(Pengendalian, pk=pk)
    if request.method == 'POST':
        form = PengendalianForm(request.POST, instance=item)
        if form.is_valid():
            item = form.save()
            messages.success(
                request, f'Rekomendasi {item.penyakit.nama_penyakit} berhasil diperbarui.')
            return redirect('pengendalian_list')
    else:
        form = PengendalianForm(instance=item)
    return _halaman_pengendalian(request, form, edit_obj=item)


@login_required(login_url='/admin/who-login/')
@admin_only
@require_POST
def pengendalian_hapus(request, pk):
    item = get_object_or_404(Pengendalian, pk=pk)
    nama = item.penyakit.nama_penyakit
    hapus_pengendalian(item)
    messages.success(request, f'Rekomendasi {nama} berhasil dihapus.')
    return redirect('pengendalian_list')


def _penyakit_valid(nilai):
    nilai = nilai or ''
    return nilai if (nilai == 'tidak-yakin' or nilai.isdigit()) else ''


def _url_riwayat(q='', penyakit='', halaman=''):
    """URL daftar riwayat dengan pencarian/filter/halaman (nilai divalidasi)."""
    params = {}
    if (q or '').strip():
        params['q'] = q.strip()[:100]
    if _penyakit_valid(penyakit):
        params['penyakit'] = penyakit
    if str(halaman or '').isdigit():
        params['page'] = halaman
    url = reverse('riwayat_list')
    return f'{url}?{urlencode(params)}' if params else url


@login_required(login_url='/admin/who-login/')
@admin_only
def riwayat_list(request):
    q = request.GET.get('q', '').strip()[:100]
    penyakit = _penyakit_valid(request.GET.get('penyakit'))

    context = konteks_dasar(request, 'Riwayat Klasifikasi', ['Riwayat Klasifikasi'])
    context.update(daftar_riwayat(q, penyakit, request.GET.get('page')))
    context.update({'q': q, 'penyakit_aktif': penyakit})
    return render(request, 'backend/riwayat/riwayat_list.html', context)


@login_required(login_url='/admin/who-login/')
@admin_only
def riwayat_detail(request, pk):
    item = get_object_or_404(
        RiwayatKlasifikasi.objects.select_related('penyakit', 'kelurahan', 'user'), pk=pk)

    context = konteks_dasar(request, 'Detail Riwayat', ['Riwayat Klasifikasi', 'Detail'])
    context.update(detail_riwayat(item))
    return render(request, 'backend/riwayat/riwayat_detail.html', context)


@login_required(login_url='/admin/who-login/')
@admin_only
@require_POST
def riwayat_hapus(request):
    jumlah = hapus_riwayat(request.POST.getlist('dipilih'))
    if jumlah:
        messages.success(request, f'{jumlah} riwayat klasifikasi berhasil dihapus.')
    else:
        messages.warning(request, 'Tidak ada riwayat yang dipilih.')

    return redirect(_url_riwayat(
        request.POST.get('f_q', ''), request.POST.get('f_penyakit', ''),
        request.POST.get('f_page', '')))




@login_required(login_url='/admin/who-login/')
@admin_only
@_rhm(['GET', 'POST'])
def uji_cnn(request):
    context = konteks_dasar(request, 'Uji Model CNN', ['Uji Model CNN'])
    context['info_model'] = info_model()
    context['hasil'] = None
    context['error_model'] = ''

    if request.method == 'POST':
        form = UjiCnnForm(request.POST, request.FILES)
        if form.is_valid():
            cd = form.cleaned_data
            context['hasil'], context['error_model'] = jalankan_uji_cnn(
                cd['gambar'],
                simpan_oleh=request.user if cd['simpan'] else None,
                lokasi=cd['lokasi'], latitude=cd['latitude'], longitude=cd['longitude'])
        else:
            context['error_form'] = form.errors.get('gambar', ['Foto tidak valid.'])[0]

    return render(request, 'backend/ujicnn/uji_cnn.html', context)
