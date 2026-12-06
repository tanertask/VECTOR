# ARI CNC VECTOR 3.0 — Kullanım Kılavuzu

Doğal taş (mermer, granit, bazalt, andezit) CNC oyma işleri için görselden temiz vektör çizim
ve **DXF R2007 / mm** üretir. Takım yolu üretmez; DXF'i ArtCAM 2008'e aktarırsınız.

## 1. Kurulum (Windows 10/11)
1. Python **3.12 64-bit** kurun (python.org, "Add python.exe to PATH" işaretli).
2. `kur_ve_calistir.bat` dosyasına çift tıklayın. İlk çalıştırmada kütüphaneleri indirir
   (yalnızca ilk kurulumda internet gerekir). Sonra program açılır. Sonraki açılışlar çevrimdışıdır.
3. İsterseniz `build_exe.bat` ile tek dosya `dist\ARI_CNC_VECTOR.exe` üretin (aşağıdaki nota bakın).

## 2. Hızlı kullanım
1. **Görsel Aç…** → JPG/PNG/BMP/TIFF/WEBP seçin (tarama, fotoğraf, el çizimi, renkli motif).
2. **Çalışma alanı**: varsayılan 450 × 450 mm. Görselin en-boy oranı korunur, artan yer boş kalır, desen esnemez.
3. **Mod** seçin ve **▶ Vektörleştir**:
   - **Otomatik**: görseli analiz eder (fotoğraf mı, ince çizgi mi, dolu şekil mi) ve gerekçesini gösterir.
     Beğenmezseniz diğer modu seçip yeniden vektörleştirin.
   - **Merkez çizgisi (Centerline)**: kalın/çift kenarlı çizgiyi tek çizgiye indirger. Kavşaklarda parçalar ayrılır
     ve uçları aynı noktada buluşur.
   - **Kapalı kontur (Outline)**: şekillerin iç ve dış sınırlarını ayrı kapalı kontur yapar (Bézier eğrileri).
4. **Modları karşılaştır…**: aynı görseli iki moda + otomatiğe işler, yan yana gösterir, beğendiğinizi seçersiniz.
5. Önizlemede düzenleyin (aşağıda), **CNC kontrolü yap**, sonra **DXF Kaydet**.

### Ayarlar
| Ayar | Anlamı |
|---|---|
| Ön işleme | Otomatik / Otsu eşik / Uyarlanabilir eşik (gölgeli tarama) / Fotoğraf (GrabCut + kenar) |
| Eşik, Ters çevir | Çizgiler yanlış algılanıyorsa eşiği elle verin; açık renk çizgi üzerine koyu zeminde "Ters çevir" |
| Sadeleştirme | Büyütürseniz düğüm sayısı azalır (varsayılan 0,03 mm sapma) |
| Yumuşatma | Piksel kırıklarını giderir; köşeler korunur |
| En kısa çizgi / Leke | Bundan küçük parçalar silinir |
| Kısa dal budama | Centerline'daki kısa çıkıntılar (sakal) silinir |
| Konturu kapatma aralığı | Uç aralığı bundan küçük çizgiler kapatılır. Ayrı parçalar birbirine **yapıştırılmaz** |

## 3. Önizleme ve düzenleme
- **Yakınlaştır**: fare tekeri. **Kaydır**: orta fare tuşu (veya Kaydır aracı, H). **Sığdır**: F.
- **Seç (S)**: tıkla, Shift ile ekle, boş yerden sürükleyerek çerçeve çiz. **Sil**: Del. **Geri al / Yinele**: Ctrl+Z / Ctrl+Y (100 adım).
- **Düğüm (N)**: bir çizgi seçin, kırmızı noktaları sürükleyin; noktaları seçip **Düğüm sil**.
- **Böl (B)**: çizgi üzerinde tıklayın. Kapalı konturu tıklanan noktadan açar.
- **Birleştir**: seçili açık çizgileri uç uca bağlar (2 çizgi seçiliyse mesafe sınırı yoktur; fazlasında 2 mm).
- **Kapat / Aç**: seçili konturu kapatır / kapanış segmentini kaldırır.
- **Yumuşat / Sadeleştir**: seçili eğriyi yumuşatır (köşe korunur) / düğümlerini azaltır.
- **Kısa parça sil < X mm**: toplu temizlik.
- **Arka plan**: kaynak görseli soluk gösterir. **Son hal**: DXF'e gidecek çizimi siyah, arka plansız gösterir.

## 4. CNC geometri kontrolü (uç çapı varsayılan 2 mm)
İki ayrı değerlendirme yapılır ve raporda ayrı başlıklarda verilir:
- **Geometrik uygunluk**: neredeyse kapalı ama açık kontur, üst üste binen/tekrar eden çizgi, kendini kesen çizgi, çizgi-çizgi kesişimi.
- **Takım yolu uygunluğu**: 2 mm uca sığmayan şekiller, uç erişemeyen dar bölgeler, çizgiler arası mesafenin uç çapından küçük olduğu yerler (takım yolu çakışma riski).

> Çizgilerin birbirine en az 2 mm uzak olması **şart değildir**; takım yolu bulguları *bilgilendirmedir*, hata değildir.
> Rapordaki bir bulguya çift tıklarsanız o noktaya gider ve ilgili çizgileri seçer.

**Çift / üst üste çizgileri bul**: belirttiğiniz mesafe içinde (varsayılan 0,5 mm) aynı hattı tekrar eden *kısa* çizgileri seçer; Del ile silersiniz.
**Otomatik temizle**: çok kısa parçaları ve tekrar eden çizgileri siler.

## 5. DXF kaydetme
- Kayıt öncesi otomatik son kontrol penceresi çıkar.
- Varsayılan dosya adı: `YYYYMMDD_HHMMSS.dxf` (bilgisayarın yerel saati), örn. `20261204_143025.dxf`. İstediğiniz adı yazabilirsiniz.
- Aynı isimli dosyanın üzerine **yazılmaz**; `_1`, `_2` eklenir.
- Çıktı: DXF **R2007 (AC1021)**, birim **mm**, sol-alt köşe (0,0), tüm çizim `ARI_CIZIM` katmanında, LWPOLYLINE/LINE.
  Kayıttan sonra dosya yeniden okunup sürüm, birim ve boyut doğrulanır.
- ArtCAM 2008 R2007'yi açmazsa "DXF R2000" seçeneğiyle kaydedin.
- "Çalışma alanı çerçevesi" seçeneği, 450×450 sınırını ayrı bir katmana ekler (ArtCAM'de sınır kontrolü için; kesime dahil etmeyin).

## 6. Sorun giderme
- **Çizgiler yok/çok az**: Eşiği elle verin, "Ters çevir"i deneyin, gölgeli taramada "Uyarlanabilir eşik".
- **Fazla kıllı/sakallı centerline**: "Kısa dal budama"yı artırın.
- **Fotoğraf**: Fotoğrafta sonuç sanatsal çizim değil, kenar çizimidir; sonra elle temizleyin.
- Program açılmazsa: `kur_ve_calistir.bat` penceresindeki hata mesajını not edin.

## 7. Bézier eğrileri (v3.1.4)
- Polyline ve vektörleştirme sonucu çizgiler eğridir. Düz çizgi istiyorsanız Düzenle > Çizgiye Çevir.
- Düğüm aracında (N) bir çizgi seçin: düğümler kare, tutamaçlar mavi noktadır. Tutamacı sürükleyerek eğriyi değiştirin.
- Sağ paneldeki "Düğüm ve eğrilik" bölümünde tek bir düğüm seçiliyken:
  - Düğüm türü: Keskin (tutamaçlar bağımsız), Yumuşak (tutamaçlar doğrusal ve ters), Simetrik (eşit uzunluk).
  - Yön: giden tutamacın açısı (derece).
  - Yarıçap (giden / gelen): eğrilik yarıçapı mm cinsinden. 0 girilirse o taraf köşe olur.
- Ctrl+Z ile her düzenleme geri alınabilir.
