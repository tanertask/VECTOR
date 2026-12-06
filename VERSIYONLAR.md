# ARI CNC VECTOR — Sürüm geçmişi

Her düzenleme yeni bir sürüm numarası alır. Dosya adlarında da sürüm yer alır (ör. ARI_CNC_VECTOR_v3.1.4_portable.zip).

## v3.11.0 (15 iyileştirme: çizim akışı, yakalama, seçim, lazer modu)
- Kalıcı komut: çizgi, daire, dikdörtgen, yay, elips, yatay, dikey, çokgen ve Catline araçları tamamlandıktan sonra da aktif kalır. Esc ya da sağ tık (boşta) Seç'e döner.
- Space: her zaman Seç. Polyline/Catline çizilirken Space çizgiyi bitirir.
- Catline: merkezcil (centripetal) Catmull-Rom ile pürüzsüz, teğet bağlı eğri.
- Yatay ve Dikey çizgi komutları; Çokgen (kenar sayısı sorulur); daire ve elips önizlemesinde merkez işaretçisi.
- Kalıcı düzenleme: son çizilen şeklin tutamaçları, yeni çizim başlayana kadar görünür ve sürüklenebilir.
- OSNAP (F3): çizgi uç ve orta noktası, daire ve elips merkezi, eğri uçları yakalanır; yakalanan nokta mavi kare ile gösterilir.
- Yardımcı çizgiler (Kılavuz): açıkken tıklanan noktaya yatay ve dikey sonsuz kılavuz eklenir. Kılavuzlar DXF'e yazılmaz; "Kılavuzları sil" ile kaldırılır.
- Pencere seçimi: sağdan sola sürükleme (Crossing) sınıra değen nesneleri; soldan sağa (Window) tamamen içindekileri seçer.
- Canlı taşıma/kopyalama: temel nokta sonrası seçili nesnelerin hayaleti imleci izler.
- Sürükle-bırak: çizim alanı da dosya kabul eder (görsel, DXF, .ariv). Windows'ta doğrulanmadı.
- Vektörleştirme: mevcut çizimi silmez, sonucu ekler ve geri alınabilir.
- Lazer / CNC modu (aşama 1): "Renk Sınırlarını Tek Çizgi Olarak İşle" kutusu. Renk kümeleri (K-Means) arasındaki ortak sınır tek açık çizgi olarak çıkar. Renk kutucukları, K kaydırıcısı, birleştirme ve hariç tutma sonraki sürümde.
- Sayısal kutuların artır/azalt okları koyu temada görünür.

## v3.10.0 (koyu tema, Kamera, sürükle-bırak, DXF Aç)
- Koyu tema: antrasit çalışma alanı (#24272C), koyu gri paneller (#1B1D21), ızgara (#343840), kenarlık (#2F333B). Metinler gri (#B8BDC6), ikincil metinler #8A909B. Renkler ari/gui/theme.py'de tek yerde.
- Normal çizgi mavi (#1A73E8), seçili çizgi kırmızı neon (#FF2A4D), kalın.
- Kamera menüsü ayrı: Sığdır, Yakınlaştır, Uzaklaştır, Kaydır. Görünüm: Cetvel, Izgara, Yakala, Arka Plan, Son Hal, Ölçü.
- Ctrl+O görsel ekler (çizimi silmez). Ctrl+Shift+O proje açar.
- DXF Aç: DXF içe aktarma (çizgi, polyline, yay, daire, elips, spline). Birim ($INSUNITS) ve Y ekseni dönüşümü uygulanır.
- Sürükle-bırak: görsel, DXF ve proje (.ariv) dosyaları pencereye bırakılarak açılır.
- Ölçü aracı canlı önizleme: mesafe (1. nokta sonrası), açı (köşe sonrası), alan (şekil üstünde) imleç hareketiyle gösterilir; ikinci nokta ya da tıklamayla sabitlenir.
- Kapsam dışı (sonraki sürüm): SVG/PDF desteği, OSNAP, ORTHO, katman yönetimi, pano.

## v3.9.0 (Böl ve Kır birleştirildi)
- Böl ve Kır tek komuttur: Düzenleme şeridinde "Böl". Seçim araçları şeridindeki ikinci Böl kaldırıldı.

## v3.8.1 (simge düzeltmesi)
- Komut simgeleri koyu temada görünmüyordu (sabit siyah renk). Simge rengi artık uygulamanın yazı rengini izliyor.

## v3.8.0 (menü çubuğu ve şeritler)
- Üstte menü çubuğu: Dosya, Düzenle, Görünüm, Kamera, Çizim, Analiz, Düzenleme komutları, Pencere, Yardım.
- Her menü başlığı, kendi komut şeritlerinin görünürlüğünü açıp kapatır.
- Komut şeritleri sürüklenebilir ve yüzebilir. Yerleri kaydedilir; Düzenle... yerine Pencere menüsündeki şerit ve panel anahtarları kullanılır.
- Alt panel: "Komut yardımı" (seçili komutun açıklaması) ve "CNC raporu / işlem günlüğü" sekmeleri.
- Durum çubuğu tek satır: seçili nesne, çalışma alanı, ölçek ve koordinat.
- Şerit düzeni yeni kayıt anahtarıyla saklanır; eski düzen kayıtları yok sayılır.

## v3.7.0 (kesme kenarları, kapalı şekilde kırpma, DXF spline)
- Kesme Kenarı (Düzenleme şeridi): seçili nesneler Kırp ve Uzat'ın sınırı olur. Boş seçimle sınır temizlenir. Sınır seçilmezse tüm çizgiler sınır sayılır.
- Kapalı şekilde Kırp: tıklanan yay iki kesişim arasında silinir, kalan yay açık çizgi olur. En az iki kesişim gerekir.
- DXF'te "Eğrileri SPLINE olarak yaz" seçeneği: her eğri tek SPLINE nesnesi (kübik Bézier ile birebir). Kapalı eğriler kapalı SPLINE olarak yazılır.
- Not: SPLINE çıktısı ArtCAM 2008'de test edilmedi. Açılmazsa kutuyu kapatıp klasik çıktıyı kullanın.

## v3.6.0 (düzenleme komutları - Modify, bölüm 2: tamamı)
- Kırp: tıklanan parçayı en yakın iki kesişim arasında siler. Birden çok kez uygulanır.
- Uzat: çizginin tıklanan ucunu en yakın sınıra kadar uzatır. Çizginin kimliği korunur.
- Yuvarla: iki çizginin köşesini girilen yarıçapta yayla birleştirir. Çizgiler teğet noktada kısalır.
- Pah: iki çizginin köşesini girilen mesafede düz bir çizgiyle keser.
- Esnet: taban ve hedef noktası; taban noktasına 10 mm'den yakın düğümler kayar.
- Sınırlar: Yuvarla ve Pah, iki çizginin uçlarında birleştiği köşelerde çalışır. Kırp ve Uzat'ta sınır, kesişen bir çizgi olmalıdır. Esnet penceresi 10 mm sabittir.
- Tüm Modify komutları artık çalışır; şeritte yakında komut kalmadı.

## v3.5.0 (düzenleme komutları - Modify, bölüm 1)
- Çalışan komutlar: Taşı, Kopyala (tekrarlı), Döndür (3 nokta), Ölçekle (referans uzunluk), Ayna (orijinal kalır), Öteleme (çizgi ve kapalı şekil, içe/dışa), Dizi (dikdörtgen: satır, sütun, aralık), Kır (tıklanan noktadan böl), Patlat (eğri segmentleri ve kenarlar ayrı parça).
- Eğriler dönüşümde yarıçapını ve düğüm yapısını korur.
- Düzeltme: Böl ve Kır, nesneyi listede kimlikle buluyor (önceden eşitlik karşılaştırması hata veriyordu).
- Kalan yakında komutlar: Kırp, Uzat, Yuvarla, Pah, Esnet (kesişim ve sınır hesabı gerektirir). Dizi polar türü de sonraki sürüme.

## v3.4.0 (ölçüm komutları)
- Görünüm şeridinde Ölçü düğmesi; yanındaki oktan Mesafe, Alan ya da Açı seçilir.
- Mesafe: iki nokta arası uzaklık ve Δx, Δy (mm).
- Alan: kapalı şeklin içine tıklayınca alan (mm²) ve çevre (mm). En küçük kapalı şekil seçilir.
- Açı: başlangıç, köşe, bitiş noktası; derece cinsinden.
- Ölçümler çizimi değiştirmez ve geri alma geçmişine girmez. Sonuç durum çubuğunda ve ekranda geçici görünür; Esc ile silinir.
- Kalan yakında komutlar: Modify grubunun 14 komutu.

## v3.3.0 (çizim komutları)
- Çizim şeridinde Çizgi, Daire, Dikdörtgen, Yay ve Elips komutları çalışıyor.
- Daire, yay ve elips Bézier eğrisi olarak üretilir (yarıçap sapması %0,03'ün altında).
- Her şeklin tamamlanması için gereken nokta sayısı: Çizgi ve Daire 2, Dikdörtgen 2, Yay 3, Elips 3.
- Esc veya Enter ile yarım kalan şekil iptal edilir. Her şekil geri alınabilir.
- Kalan yakında komutlar: Ölçü ve Modify grubunun 14 komutu.

## v3.2.0 (şerit / ribbon arayüzü)
- Komutlar sekmeli şeritte (Dosya, Düzenle, Çizim, Görünüm, Düzenleme (Modify), Kontur, Vektörleştirme, CNC, Pencere). Eski araç çubukları ve menü çubuğu kaldırıldı.
- Her komut yalnızca bir kez yer alır. Testle doğrulandı.
- Komut simgeleri (Tabler Icons, MIT lisansı; ari/gui/icons/LICENSE_TABLER.txt) ve küçük yazılar (7.5 pt).
- Düzenleme (Modify) grubu tek satırda.
- Grup başlığındaki tutamaçtan sürükleyerek grupları yer değiştirme; sekme düğmesine bırakınca sekme değiştirme.
- Düzen kaydedilir; Pencere > Düzeni Sıfırla ile varsayılana döner.
- Henüz yazılmamış 20 komut (Çizgi, Daire, Dikdörtgen, Yay, Elips, Ölçü, Modify'nin 14 komutu) devre dışı ve "yakında" ipucu ile görünür.

## v3.1.6 (sürüklenebilir araç şeritleri, tekil komutlar)
- Araç şeritleri sürüklenebilir ve yüzebilir; yerleri değiştirilebilir ve düzen kaydedilir.
- Her komut yalnızca bir yerde: araç şeritlerinde. Menülerde tekrar yok.
- Pencere > Araç çubuklarını sıfırla ile düzen varsayılana döner.
- Menü çubuğu: Dosya (Çıkış), Pencere (şerit ve panel görünürlüğü), Yardım.

## v3.1.5 (SketchUp benzeri arayüz düzeni)
- Üst menü çubuğu: Dosya, Düzenle, Görünüm, Çizim, Araçlar, Vektörleştirme, CNC, Pencere, Yardım.
- Çizim araçları (Seç, Düğüm, Böl, Kaydır, Polyline) solda dikey araç çubuğunda.
- Pencere menüsünden ayarlar ve rapor panelleri açılıp kapatılabiliyor.
- Vektörleştirme ve CNC işlemleri ilgili menülerden de erişilebiliyor.

## v3.1.4 (Bézier eğrileri)
- Çizgiler artık Bézier eğrisi: Polyline ile çizilen çizgiler ve vektörleştirme sonuçları eğri olarak oluşur.
- Düğüm aracında her düğümde yön tutamaçları (giden/gelen) görünür ve sürüklenebilir.
- Düğüm türleri: Keskin (köşe), Yumuşak (tutamaçlar doğrusal ve ters), Simetrik (eşit uzunluk, ters yön).
- Düğüm paneli: düğüm türü, yön (derece), giden ve gelen eğrilik yarıçapı (mm). Yarıçap 0 girilirse köşe olur.
- Menü Düzenle > Eğriye Çevir / Çizgiye Çevir.
- Eğri tutamaçları komşu segmentin üçte birini geçmez; eğri çizim sınırının dışına taşmaz.
- Proje dosyası (.ariv) eğri bilgisini saklar.

## v3.1.3 (portable paket)
- Sürüm numarası program başlığında ve Hakkında penceresinde gösteriliyor.
- Yeni dağıtım biçimi: portable klasör. Kurulum yok; ARI_CNC_VECTOR.bat ile açılır.
- Python ve kütüphaneler klasör içine kurulur (build_portable.bat, bir kez).

## v3.1.3 (portable paket)
- Sürüm numarası program başlığında ve Hakkında penceresinde gösteriliyor.
- Yeni dağıtım biçimi: portable klasör. Kurulum yok; ARI_CNC_VECTOR.bat ile açılır.
- Python ve kütüphaneler klasör içine kurulur (build_portable.bat, bir kez).

## v3.1.2
- Proje kaydet / aç (.ariv), Farklı Kaydet, kaydedilmemiş değişiklik uyarısı.
- Izgara (F7) ve yakalama (F9); ızgara aralığı ayarı.

## v3.1.1
- Çoklu çizgi (Polyline) komutu: tıkla = nokta, Space/Enter/sağ tık = bitir, Esc = iptal, Backspace = son nokta.

## v3.1.0
- Minimal menüler (Dosya, Düzenle, Görünüm, Yardım).
- Cetveller (mm), imleç koordinatı ve ölçek göstergesi.
- Adlandırılmış geri al / yinele ("Geri al: Sil" gibi).
- Tek tıkla yeni proje (Ctrl+N).

## v3.0.0
- İlk çalışan sürüm: görselden vektörleştirme (centerline, outline, fotoğraf, otomatik), düzenleme, CNC kontrolü, DXF R2007 çıktısı.
