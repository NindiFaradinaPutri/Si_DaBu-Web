/* Sidebar TebuScan: tandai menu aktif + buka/tutup di layar kecil */
document.addEventListener('DOMContentLoaded', function () {
    var sidebar = document.getElementById('tebuSidebar');
    if (!sidebar) return;

    // menu aktif = data-path terpanjang yang cocok dengan URL saat ini
    var path = window.location.pathname;
    var terbaik = null;
    sidebar.querySelectorAll('.nav-link-tebu').forEach(function (link) {
        var p = link.getAttribute('data-path');
        if (p && path.indexOf(p) === 0 && (!terbaik || p.length > terbaik.getAttribute('data-path').length)) {
            terbaik = link;
        }
    });
    if (terbaik) {
        terbaik.classList.add('active');
        terbaik.setAttribute('aria-current', 'page');
    }

    var tombol = document.getElementById('tebuSidebarToggle');
    var latar = document.getElementById('tebuSidebarBackdrop');
    if (tombol) tombol.addEventListener('click', function () { sidebar.classList.toggle('open'); });
    if (latar) latar.addEventListener('click', function () { sidebar.classList.remove('open'); });
});