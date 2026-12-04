# Atlas Delta — PriconneRe-TL

**Atlas Delta** adalah companion tool untuk `AtlasTools` lama. Fungsinya memindahkan hanya sprite yang sudah diterjemahkan dari atlas lama ke atlas dump terbaru, menggunakan metadata terbaru. Tool ini tidak menggantikan atau mengubah `AtlasTools.exe` yang lama.

Source Python dan pengujiannya dibundel di `AtlasDelta.pyz` (zipapp). Anda dapat mengekstraknya dengan 7-Zip atau perintah `python -m zipfile -e AtlasDelta.pyz source`. GitHub Actions juga mengekstrak paket ini, menjalankan tes, lalu membangun executable Windows `AtlasDelta.exe`.

## Mengapa menggunakan delta

Unity atlas terdiri dari satu gambar besar dan metadata JSON (`mSprites`). Setelah game update, posisi dan susunan sprite dapat berubah. Karena itu, memakai PNG atlas lama bersama koordinat lama dapat membuat gambar kecil tampil salah.

Atlas Delta selalu memulai dari **PNG atlas mentah terbaru**, lalu menempelkan crop dari atlas terjemahan lama hanya untuk sprite yang dipilih. Sprite lain—termasuk sprite baru yang disisipkan oleh update game—tetap berasal dari dump terbaru. Setelah itu, metadata JSON terbaru disalin ke folder output.

## Folder yang digunakan

Default mengikuti struktur repository:

- Atlas terjemahan lama: `src/BepInEx/Translation/en/Other/atlases`
- Dump atlas terbaru: `src/BepInEx/Translation/en/Texture/Atlas`
- Output/plugin atlas: `src/BepInEx/Translation/en/Other/atlases`
- Dump atlas mentah versi sebelumnya: opsional, bila Anda menyimpan backup folder `Texture/Atlas` sebelum update

Setiap atlas memerlukan pasangan file seperti berikut:

```text
AtlasCommon [OLDHASH].png   # atlas lama yang sudah berisi terjemahan
AtlasCommon.json            # metadata atlas lama

AtlasCommon [NEWHASH].png   # dump mentah terbaru
AtlasCommon.json            # metadata atlas terbaru (di folder dump baru)
```

PNG dan JSON harus berasal dari generasi dump yang sama. Koordinat sprite dibaca sebagai koordinat Unity dengan origin di kiri-bawah.

## Cara menjalankan

1. Install Python 3.10 atau lebih baru untuk Windows.
2. Jalankan `run_atlas_delta.bat`. Launcher akan memasang Pillow jika belum tersedia.
3. Periksa folder sumber dan output. Folder dump atlas lama bersifat opsional, tetapi sangat membantu untuk identifikasi terjemahan pada pemakaian pertama.
4. Klik **Scan / Compare**. Atlas dicocokkan berdasarkan nama atlas, sprite dicocokkan berdasarkan nama dalam metadata, bukan berdasarkan posisi packing.
5. Periksa baris `SOURCE CHANGED` dan `UNCLASSIFIED DIFF` memakai preview tiga panel. Pilih hanya sprite yang memang berisi teks/gambar yang sudah Anda terjemahkan. Jangan memilih semua sprite yang berbeda.
6. Sprite `AUTO SAFE` otomatis dipilih berdasarkan manifest. Tombol **Select AUTO SAFE** dapat digunakan untuk memilih ulang seluruh sprite aman.
7. Klik **Generate selected**. Output PNG akan menggunakan nama/hash dari dump terbaru dan JSON akan disalin dari dump terbaru.

## Arti status

| Status | Arti | Default |
|---|---|---|
| `AUTO SAFE` | Terdaftar sebagai sprite terjemahan dan pixel sumber serta dimensinya tidak berubah sejak baseline terakhir | Dipilih |
| `SOURCE CHANGED` | Sprite yang pernah diterjemahkan mengalami perubahan pixel sumber | Perlu inspeksi, tidak dipilih |
| `UNCLASSIFIED DIFF` | Crop lama berbeda dari dump terbaru, tetapi belum diketahui apakah perbedaan itu terjemahan atau perubahan game | Perlu inspeksi, tidak dipilih |
| `SIZE CHANGED` | Lebar/tinggi sprite berubah | Diblokir; tidak di-copy atau di-resize otomatis |
| `UNCHANGED` | Tidak ditemukan perubahan terjemahan | Tidak dipilih |
| `NEW SPRITE` | Sprite hanya ditemukan pada metadata terbaru | Otomatis tetap menggunakan gambar dump terbaru |

## Manifest dan keamanan

Setelah generate, file `.atlas_delta_manifest.json` menyimpan nama sprite yang dipilih, dimensi, dan hash pixel dari gambar sumber. Pada update berikutnya, data ini memungkinkan sprite terjemahan yang sumbernya tidak berubah untuk dipindahkan secara otomatis. Sprite yang sumbernya berubah akan ditandai untuk inspeksi lagi.

Tool tidak me-resize sprite yang dimensinya berubah. Perbedaan yang belum terklasifikasi tidak pernah otomatis diperlakukan sebagai terjemahan. Sprite yang sumbernya berubah juga tidak otomatis dibawa; periksa preview dan pilih secara eksplisit hanya jika terjemahan lama masih cocok.

Sebelum mengganti atlas, PNG/JSON lama disalin ke `_AtlasDeltaBackup/<timestamp>/` apabila backup diaktifkan. File PNG dengan hash lama untuk atlas yang sama baru dipensiunkan setelah output baru berhasil ditulis. Sprite baru dan sprite yang tidak dipilih selalu berasal dari dump terbaru. File `AtlasTools` lama tidak disentuh.

## Batasan

- Pencocokan sprite memakai `(name, occurrence)` dalam `mSprites`. Nama sprite duplikat tetap dipertahankan berdasarkan urutan kemunculan; jika game mengubah urutan nama duplikat, periksa baris tersebut dengan teliti.
- Tool mengharapkan satu PNG untuk setiap nama atlas pada setiap folder input. Beberapa file PNG dengan nama atlas dasar yang sama dianggap ambigu dan akan menghentikan scan.
- Pada pemakaian pertama tanpa dump atlas mentah lama, perbedaan yang belum terklasifikasi perlu dipilih manual. Ini disengaja agar aset baru dari game tidak keliru dianggap sebagai terjemahan.
- Tool hanya mengolah pasangan PNG/JSON atlas. Tool tidak melakukan dump asset dari game atau mengubah Unity bundle.
