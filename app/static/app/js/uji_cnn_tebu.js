/* Uji CNN: pratinjau foto sebelum dikirim, drag & drop, cegah submit ganda */
document.addEventListener('DOMContentLoaded', function () {
    var input = document.getElementById('inputGambar');
    var zona = document.getElementById('dropzone');
    var img = document.getElementById('pratinjauLokal');
    var isi = document.getElementById('dropzoneIsi');
    var form = document.getElementById('formUji');
    var tombol = document.getElementById('tombolUji');
    if (!input) return;

    function tampilkan() {
        var f = input.files && input.files[0];
        if (!f || f.type.indexOf('image/') !== 0) return;
        img.src = URL.createObjectURL(f);
        img.classList.remove('d-none');
        isi.classList.add('d-none');
    }
    input.addEventListener('change', tampilkan);

    ['dragenter', 'dragover'].forEach(function (e) {
        zona.addEventListener(e, function (ev) { ev.preventDefault(); zona.classList.add('is-drag'); });
    });
    ['dragleave', 'drop'].forEach(function (e) {
        zona.addEventListener(e, function (ev) { ev.preventDefault(); zona.classList.remove('is-drag'); });
    });
    zona.addEventListener('drop', function (ev) {
        if (ev.dataTransfer && ev.dataTransfer.files.length) {
            input.files = ev.dataTransfer.files;
            tampilkan();
        }
    });

    form.addEventListener('submit', function () {
        tombol.disabled = true;
        tombol.querySelector('.label-normal').classList.add('d-none');
        tombol.querySelector('.label-loading').classList.remove('d-none');
    });
    window.addEventListener('pageshow', function () {   // tombol Back
        tombol.disabled = false;
        tombol.querySelector('.label-normal').classList.remove('d-none');
        tombol.querySelector('.label-loading').classList.add('d-none');
    });
});
