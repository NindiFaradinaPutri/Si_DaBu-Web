/* Manajemen Dataset: pilih gambar -> hitung, tandai kartu, aktifkan tombol Hapus; jumlah per halaman */
document.addEventListener('DOMContentLoaded', function () {
    var kotak = document.querySelectorAll('.dataset-check');
    var label = document.getElementById('jumlahDipilih');
    var tombolHapus = document.getElementById('tombolHapus');
    var jumlahModal = document.getElementById('jumlahHapusModal');

    function perbarui() {
        var n = 0;
        kotak.forEach(function (k) {
            var kartu = k.closest('.dataset-card');
            var ikon = kartu.querySelector('[data-check-icon]');
            kartu.classList.toggle('selected', k.checked);
            if (ikon) ikon.classList.toggle('d-none', !k.checked);
            if (k.checked) n++;
        });
        if (label) label.textContent = n + ' item dipilih';
        if (tombolHapus) tombolHapus.disabled = (n === 0);
        if (jumlahModal) jumlahModal.textContent = n;
    }

    // ganti jumlah per halaman -> kirim form (otomatis kembali ke halaman 1)
    var pilih = document.getElementById('pilihPerHalaman');
    if (pilih) pilih.addEventListener('change', function () { pilih.form.submit(); });

    // form upload: cegah klik ganda & beri tanda sedang memproses (ZIP besar bisa makan waktu)
    document.querySelectorAll('form[data-cegah-ganda]').forEach(function (form) {
        form.addEventListener('submit', function () {
            var tombol = form.querySelector('button[type="submit"]');
            if (!tombol) return;
            var teks = tombol.querySelector('span');
            if (teks) teks.textContent = 'Memproses…';
            setTimeout(function () { tombol.disabled = true; }, 0);
        });
    });

    kotak.forEach(function (k) { k.addEventListener('change', perbarui); });
    window.addEventListener('pageshow', perbarui);   // tombol Back: centang bisa dipulihkan browser
    perbarui();
});