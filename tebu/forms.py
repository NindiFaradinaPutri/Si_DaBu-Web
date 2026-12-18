# =========================================================
# TAMBAHAN untuk tebu/ajaxs.py: Manajemen Pengendalian
# (taruh di bawah tambahan dataset; import ganda tidak masalah)
# =========================================================
from django import forms
from django.db import transaction

from .models import Pengendalian, Penyakit


class PengendalianForm(forms.ModelForm):
    """Form rekomendasi penanganan. Penyebab boleh kosong (mis. untuk 'Daun Sehat')."""

    class Meta:
        model = Pengendalian
        fields = ['penyakit', 'deskripsi', 'penyebab', 'rekomendasi']
        widgets = {
            'penyakit': forms.Select(attrs={'class': 'form-select form-select-tebu'}),
            'deskripsi': forms.Textarea(attrs={
                'rows': 3, 'class': 'form-control form-control-tebu',
                'placeholder': 'Jelaskan ciri-ciri penyakit secara singkat'}),
            'penyebab': forms.Textarea(attrs={
                'rows': 2, 'class': 'form-control form-control-tebu',
                'placeholder': 'Jamur, bakteri, virus, dll'}),
            'rekomendasi': forms.Textarea(attrs={
                'rows': 3, 'class': 'form-control form-control-tebu',
                'placeholder': 'Langkah penanganan yang disarankan'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['penyebab'].required = False
        pilihan = self.fields['penyakit']
        pilihan.empty_label = 'Pilih penyakit...'
        pilihan.queryset = Penyakit.objects.order_by('nama_penyakit')
        pilihan.label_from_instance = lambda p: f'{p.nama_penyakit} ({p.kode_label})'


def daftar_pengendalian():
    """Semua rekomendasi (urut nama penyakit) + jumlahnya untuk pill 'N Data Tersimpan'."""
    items = list(Pengendalian.objects.select_related('penyakit'))
    return {'items': items, 'total_data': len(items)}


def hapus_pengendalian(item):
    """Hapus rekomendasi beserta file gambarnya (kalau ada)."""
    storage, nama = item.gambar.storage, item.gambar.name
    with transaction.atomic():
        item.delete()
        if nama:  # file dihapus setelah transaksi sukses
            transaction.on_commit(lambda: storage.delete(nama))