from django import forms
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from .cnn import prediksi
from .models import RiwayatKlasifikasi


class UploadForm(forms.Form):
    gambar = forms.ImageField()
    latitude = forms.FloatField(required=False, min_value=-90, max_value=90)
    longitude = forms.FloatField(required=False, min_value=-180, max_value=180)


@login_required
@require_POST
def klasifikasi(request):
    form = UploadForm(request.POST, request.FILES)
    if not form.is_valid():
        return JsonResponse({'error': form.errors}, status=400)

    gambar = form.cleaned_data['gambar']
    probabilitas, threshold = prediksi(gambar)

    riwayat = RiwayatKlasifikasi.objects.simpan_prediksi(
        user=request.user,
        gambar=gambar,
        probabilitas=probabilitas,
        threshold=threshold,
        latitude=form.cleaned_data['latitude'],
        longitude=form.cleaned_data['longitude'])

    pengendalian = []
    if riwayat.penyakit:
        pengendalian = list(riwayat.penyakit.pengendalian.values(
            'deskripsi', 'penyebab', 'rekomendasi'))

    return JsonResponse({
        'id': riwayat.pk,
        'hasil': riwayat.nama_hasil,
        'akurasi': riwayat.akurasi,
        'pengendalian': pengendalian})
