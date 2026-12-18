/* Manajemen Pengendalian: isi modal konfirmasi hapus sesuai kartu yang diklik */
document.addEventListener('DOMContentLoaded', function () {
    var modal = document.getElementById('modalHapusPengendalian');
    if (!modal) return;

    modal.addEventListener('show.bs.modal', function (e) {
        var tombol = e.relatedTarget;
        if (!tombol) return;
        document.getElementById('formHapusPengendalian').action = tombol.getAttribute('data-url');
        document.getElementById('namaHapusPengendalian').textContent = tombol.getAttribute('data-nama');
    });
});