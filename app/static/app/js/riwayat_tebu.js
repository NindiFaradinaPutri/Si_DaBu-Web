/* Riwayat Klasifikasi: filter otomatis, hitung centang, aktifkan tombol Hapus */
document.addEventListener('DOMContentLoaded', function () {
    var filter = document.getElementById('filterPenyakit');
    if (filter) filter.addEventListener('change', function () { filter.form.submit(); });

    var kotak = document.querySelectorAll('.riwayat-check');
    var tombolHapus = document.getElementById('tombolHapus');
    var label = document.getElementById('jumlahDipilih');
    var jumlahModal = document.getElementById('jumlahHapusModal');

    function perbarui() {
        var n = 0;
        kotak.forEach(function (k) { if (k.checked) n++; });
        if (tombolHapus) tombolHapus.disabled = (n === 0);
        if (label) label.textContent = n ? '(' + n + ')' : '';
        if (jumlahModal) jumlahModal.textContent = n;
    }

    kotak.forEach(function (k) { k.addEventListener('change', perbarui); });
    window.addEventListener('pageshow', perbarui);   // tombol Back: centang bisa dipulihkan browser
    perbarui();
});