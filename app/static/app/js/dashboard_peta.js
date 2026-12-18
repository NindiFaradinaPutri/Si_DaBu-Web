/* Peta persebaran penyakit daun tebu (Leaflet).
   Data dari {{ peta_points|json_script:"peta-data" }}:
   [{nama, lat, lng, rust, mosaic}, ...] */
document.addEventListener('DOMContentLoaded', function () {
    var wadah = document.getElementById('petaTebu');
    var sumber = document.getElementById('peta-data');
    if (!wadah || !sumber || typeof L === 'undefined') return;

    var titik = JSON.parse(sumber.textContent);

    var peta = L.map(wadah, { scrollWheelZoom: false })
        .setView([-8.17, 113.70], 10);   // default: Kabupaten Jember

    // OSM menolak (403) permintaan tile tanpa header Referer. Django secara bawaan
    // mengirim "Referrer-Policy: same-origin", jadi Referer tidak ikut ke server OSM.
    // referrerPolicy 'origin' memperbaikinya khusus untuk permintaan tile ini.
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19,
        referrerPolicy: 'origin',
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
    }).addTo(peta);

    // badge dibuat dengan DOM + textContent agar nama lokasi aman dari XSS
    function badge(kelasDot, teks) {
        var el = document.createElement('div');
        el.className = 'map-pin-badge d-flex align-items-center gap-1 px-2 py-1 shadow-sm';
        var dot = document.createElement('span');
        dot.className = kelasDot;
        var label = document.createElement('span');
        label.textContent = teks;
        el.appendChild(dot);
        el.appendChild(label);
        return el;
    }

    var batas = [];
    titik.forEach(function (t) {
        var pin = document.createElement('div');
        pin.className = 'tebu-pin d-flex flex-column gap-1';

        var pertama = true;
        if (t.rust) {
            pin.appendChild(badge('status-dot-error',
                (pertama ? t.nama + ' • ' : '') + t.rust + ' Karat'));
            pertama = false;
        }
        if (t.mosaic) {
            pin.appendChild(badge('status-dot-success',
                (pertama ? t.nama + ' • ' : '') + t.mosaic + ' Mosaik'));
        }

        L.marker([t.lat, t.lng], {
            icon: L.divIcon({ html: pin, className: '', iconSize: null })
        }).addTo(peta);
        batas.push([t.lat, t.lng]);
    });

    if (batas.length) {
        peta.fitBounds(batas, { padding: [50, 50], maxZoom: 14 });
    }
});