from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from authentication.models import UserData, Kelurahan


class BaseModel(models.Model):
    """Kolom waktu yang dipakai semua tabel."""
    creation_date = models.DateTimeField('dibuat', auto_now_add=True)
    update_date = models.DateTimeField('diubah', auto_now=True)

    class Meta:
        abstract = True


class Penyakit(BaseModel):
    nama_penyakit = models.CharField(max_length=100, unique=True)
    kode_label = models.CharField(
        max_length=30, unique=True,
        help_text='Harus persis sama dengan class_names di model_info.json: Rust / Mosaic')

    class Meta:
        db_table = 'penyakit'
        ordering = ['nama_penyakit']
        verbose_name_plural = 'penyakit'

    def __str__(self):
        return self.nama_penyakit


class Pengendalian(BaseModel):
    penyakit = models.ForeignKey(
        Penyakit, on_delete=models.CASCADE, related_name='pengendalian')
    deskripsi = models.TextField()
    penyebab = models.TextField()
    rekomendasi = models.TextField()
    gambar = models.ImageField(upload_to='pengendalian/', null=True, blank=True)

    class Meta:
        db_table = 'pengendalian'
        ordering = ['penyakit', 'id']
        verbose_name_plural = 'pengendalian'

    def __str__(self):
        return f'Pengendalian {self.penyakit}'


class Dataset(BaseModel):
    user = models.ForeignKey(
        UserData, on_delete=models.PROTECT, related_name='dataset')
    penyakit = models.ForeignKey(
        Penyakit, on_delete=models.PROTECT, related_name='dataset')
    gambar = models.ImageField(upload_to='dataset/%Y/%m/')

    class Meta:
        db_table = 'dataset'
        ordering = ['-creation_date']
        verbose_name_plural = 'dataset'

    def __str__(self):
        return f'Dataset #{self.pk} - {self.penyakit}'


def _koordinat(nilai):
    """Ubah input form ('' / None / teks angka) menjadi angka 6 desimal."""
    return None if nilai in (None, '') else round(float(nilai), 6)


class RiwayatQuerySet(models.QuerySet):
    def untuk_peta(self):
        return self.filter(
            penyakit__isnull=False,
            latitude__isnull=False,
            longitude__isnull=False)

    def simpan_prediksi(self, user, gambar, probabilitas, threshold,
                        latitude=None, longitude=None, **lainnya):
        """probabilitas = hasil CNN skala 0-1, mis. {'Mosaic': 0.08, 'Rust': 0.92}"""
        label, nilai = max(probabilitas.items(), key=lambda item: item[1])
        penyakit = None  # tetap kosong jika "Tidak yakin"
        if nilai >= threshold:
            # Kelas "Lainnya" tidak ada di tabel Penyakit, jadi ikut kosong
            penyakit = Penyakit.objects.filter(kode_label=label).first()

        latitude, longitude = _koordinat(latitude), _koordinat(longitude)
        if latitude is None or longitude is None:
            latitude = longitude = None

        return self.create(
            user=user,
            gambar=gambar,
            penyakit=penyakit,
            akurasi=round(float(nilai) * 100, 2),
            probabilitas={k: round(float(v) * 100, 2) for k, v in probabilitas.items()},
            latitude=latitude,
            longitude=longitude,
            **lainnya)


class RiwayatKlasifikasi(BaseModel):
    user = models.ForeignKey(
        UserData, on_delete=models.CASCADE, related_name='riwayat')
    penyakit = models.ForeignKey(
        Penyakit, on_delete=models.PROTECT, null=True, blank=True,
        related_name='riwayat', help_text='Kosong jika hasil "Tidak yakin"')
    gambar = models.ImageField(upload_to='klasifikasi/%Y/%m/')
    akurasi = models.DecimalField(
        'confidence (%)', max_digits=5, decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(100)])
    probabilitas = models.JSONField(default=dict, blank=True)
    lokasi = models.CharField(max_length=150, blank=True, default='')
    kelurahan = models.ForeignKey(
        Kelurahan, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='riwayat_klasifikasi')
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True,
        validators=[MinValueValidator(-90), MaxValueValidator(90)])
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True,
        validators=[MinValueValidator(-180), MaxValueValidator(180)])

    objects = RiwayatQuerySet.as_manager()

    class Meta:
        db_table = 'riwayat_klasifikasi'
        ordering = ['-creation_date']
        verbose_name_plural = 'riwayat klasifikasi'
        indexes = [
            models.Index(fields=['user', '-creation_date']),
            models.Index(fields=['penyakit', 'creation_date']),  # statistik dashboard
        ]
        constraints = [
            models.CheckConstraint(
                check=Q(akurasi__gte=0) & Q(akurasi__lte=100),
                name='akurasi_0_sampai_100'),
            # Koordinat harus lengkap berpasangan, atau kosong keduanya
            models.CheckConstraint(
                check=(
                    Q(latitude__isnull=True, longitude__isnull=True)
                    | Q(latitude__isnull=False, longitude__isnull=False,
                        latitude__gte=-90, latitude__lte=90,
                        longitude__gte=-180, longitude__lte=180)),
                name='koordinat_valid'),
        ]

    def __str__(self):
        return f'{self.kode_sampel} - {self.nama_hasil}'

    @property
    def kode_sampel(self):
        return f'Sampel #A-{self.pk or 0:04d}'

    @property
    def nama_hasil(self):
        return self.penyakit.nama_penyakit if self.penyakit else 'Tidak yakin'