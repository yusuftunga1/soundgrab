<div align="center">

# SoundGrab

**Windows’ta tarayıcıdan çalışan yerel YouTube ve Instagram ses ve video indirme aracı.**

![Sürüm v1.8](https://img.shields.io/badge/S%C3%BCr%C3%BCm-v1.8-d5f36a?style=for-the-badge)
![Platform Windows](https://img.shields.io/badge/Platform-Windows-0078D4?style=for-the-badge)
![Python 3.10 ve üzeri](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FFmpeg](https://img.shields.io/badge/FFmpeg-D%C3%B6n%C3%BC%C5%9Ft%C3%BCrme-007808?style=for-the-badge&logo=ffmpeg&logoColor=white)
[![MIT Lisansı](https://img.shields.io/badge/Lisans-MIT-d5f36a?style=for-the-badge)](LICENSE)

[Özellikler](#öne-çıkanlar) · [Kurulum](#windows-kurulumu) · [Gizlilik](#gizlilik-ve-yerel-veriler) · [Kullanım ve sorumluluk](#kullanım-ve-sorumluluk) · [Yapılacaklar](#yapılacaklar) · [Lisans](#lisans)

</div>

> [!IMPORTANT]
> Yalnızca geçerli mevzuat ve platform koşulları kapsamında indirme ve dönüştürme yetkisine sahip olduğunuz içerikleri kullanın. Ayrıntılar [Kullanım ve sorumluluk](#kullanım-ve-sorumluluk) bölümünde.

## Ekran görüntüsü

![SoundGrab v1.7 yerel arayüzü](docs/soundgrab.png)

## Öne çıkanlar

- **Video önizlemesi.** Bağlantı girilince başlık, kanal, kapak görseli ve varsa süre gösterilir. YouTube video, Shorts, canlı yayın ve kısa paylaşım bağlantıları tanınır.
- **Instagram.** Oturum açmadan erişilebilen Reel ve tek videolu gönderiler kaynak kalitesinde MP4 veya ses dosyası olarak indirilebilir.
- **Dört ses biçimi.** MP3, M4A (AAC), FLAC ve WAV. MP3 için 128, 192 veya 320 kbps seçilebilir. M4A, varsa kaynak AAC akışını kullanır.
- **MP4 video ve kalite seçimi.** Video sekmesi kaynakta sunulan MP4 kalitelerini, kare hızını ve varsa boyutu listeler. Seçilen kalite kullanılamazsa iş hata verir. Büyük videolar ve ZIP dosyaları için bilgisayarınızda yeterli disk alanı gerekir.
- **Büyük MP4 dosyaları.** Hazırlanan MP4 doğrudan geçici dosyadan sunulur veya seçilen klasöre yazılır. Desteklenen parçalı video akışlarında aynı anda üç parça indirilebilir.
- **Kapak fotoğrafı.** Kapağı JPG olarak ayrı kaydedin veya MP4 ile birlikte ZIP alın. Ses, video ve kapak işleri aynı kuyruğu kullanır.
- **Altyazı.** Video sekmesinde sunulan dillerden birini seçip altyazıyı ayrı `.srt` dosyası olarak kaydedin. Kaynağın otomatik oluşturduğu altyazılar etiketiyle gösterilir.
- **Toplu ses indirme.** Satır satır bağlantı ekleyin. Yinelenen videolar atlanır, geçersiz ve kuyruğa sığmayan satırlar alanda kalır.
- **Kuyruk yönetimi.** İşlenen dosya dahil en fazla beş iş. Bekleyen dosyaları öne alın veya sıradan çıkarın. Duraklatma, o anda işlenen dosyanın tamamlanmasına izin verir.
- **İlerleme ve yeniden bağlanma.** İndirme hızı ve tahmini kalan süre bilgi mevcutken gösterilir. Ses ve videoyu birleştirme, ZIP hazırlama ve klasöre yazma durumları ayrı görünür. Kısa kesintilerde aynı iş kontrol edilir. Sayfa yenilendiğinde o sekmedeki son iş geri görünür.
- **Hazır dosyalar.** Ses çıktısı en fazla 100 MiB olabilir. Hazır dosya beş dakika boyunca kaydedilebilir. Yüksek bit hızı veya kayıpsız biçime dönüştürme kaynak sesin kalitesini artırmaz.
- **Doğrudan klasöre indirme.** Windows’ta **Klasör seç** ile kayıt konumunu belirleyin. Hazırlanan dosyalar seçilen klasöre otomatik yazılır. Aynı adlı dosyalara numara eklenir.
- **Tek ZIP.** Kuyrukta hazır olan dosyaların tümünü **Hazır dosyaları ZIP olarak kaydet** ile tek arşivde alın. Bekleyen, başarısız veya süresi dolan dosyalar arşive girmez.

## Windows kurulumu

**Gereksinimler**

[Python 3.10 veya üzeri](https://www.python.org/downloads/), [Git for Windows](https://git-scm.com/download/win) ve PATH üzerinden erişilebilen [FFmpeg](https://ffmpeg.org/download.html).

```bat
git clone https://github.com/yusuftunga1/soundgrab.git
cd soundgrab
BASLAT.bat
```

Tarayıcıdan [SoundGrab’ı açın](http://127.0.0.1:5000/). Bir bağlantı girin, biçimi seçin ve indirme yetkisi kutusunu işaretleyin.

| Dosya | İşlev |
| --- | --- |
| `AC.bat` | Uygulamayı açar. Çalışan yerel oturumu kullanır ve güncelleme varsa onay ister. |
| `BASLAT.bat` | Python ortamını ve bağımlılıkları hazırlayıp sunucuyu başlatır. |
| `GUNCELLE.bat` | Temiz `main` dalını yerel değişiklikleri silmeden günceller. |

Sonraki açılışlar için `AC.bat` dosyasının masaüstü kısayolunu oluşturabilirsiniz. Elle güncellemek için önce sunucuyu kapatın. Betik otomasyonu için `BASLAT.bat --no-pause` ve `GUNCELLE.bat --no-pause` kullanılabilir.

Geçici dosyaları başka bir diskte tutmak için mevcut bir klasörün tam yolunu, örneğin `D:\SoundGrab-Temp`, proje klasöründeki `.soundgrab-temp-dir` dosyasına tek satır olarak yazıp SoundGrab’ı yeniden başlatın.
**Klasör seç** ile belirlenen son kayıt konumu yerel kurulumdaki `.soundgrab-output-dir` dosyasında saklanır.

## Gizlilik ve yerel veriler

SoundGrab reklam veya analiz takibi kullanmaz. Önizleme ve indirme sırasında cihazınız YouTube’a veya Instagram’a ve içerik sunucularına bağlanır. Bu hizmetler bağlantı bilgilerini kendi gizlilik koşullarına göre işleyebilir. [Google gizlilik politikası](https://policies.google.com/privacy?hl=tr)

**Gizlilik ve kullanım** bölümünden son bağlantıları ve bekleyen kuyruğu tarayıcıda saklamayı seçebilirsiniz. Geri yüklenen kuyruk duraklatılmış açılır ve sürdürmek için indirme yetkisini yeniden onaylamanız gerekir. Son indirmeyi yenileme sonrasında bulmak için rastgele iş kimliği sekme boyunca tutulur. **Yerel kayıtları sil** depolanan kayıtları temizler ve yeni kayıt oluşturmayı kapatır.

Sunucu yalnızca `127.0.0.1` adresinde çalışır ve indirme başlatan istekleri yerel sayfaya ait bir anahtarla doğrular. Uygulamayı doğrudan internete açmayın.

## Kullanım ve sorumluluk

İndirdiğiniz veya dönüştürdüğünüz içerikler için gerekli izinleri almak ve kullanımı yürürlükteki mevzuata, üçüncü taraf haklarına ve platform koşullarına uygun tutmak sizin sorumluluğunuzdadır. [YouTube kullanım koşulları](https://www.youtube.com/t/terms)

**Geliştirici, yürürlükteki hukukun izin verdiği ölçüde, kullanıcıların yetkisiz indirme, dönüştürme veya paylaşım eylemlerinden ve bunlardan doğan hak ihlallerinden sorumlu değildir.**

## Teknik yapı

| Bileşen | Teknoloji |
| --- | --- |
| Yerel sunucu | Python ve Flask |
| Video bilgisi ve ses akışı | yt-dlp |
| Ses dönüştürme | FFmpeg |
| Arayüz | HTML, CSS ve çerçevesiz JavaScript |

`BASLAT.bat` bağımlılıkları kurduktan sonra otomatik testleri proje klasöründe çalıştırabilirsiniz.

```bat
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Yapılacaklar

- [ ] Önizleme isteklerine yerel kaynak kontrolünü uygulamak ve otomatik test eklemek.
- [ ] Videonun seçilen başlangıç ve bitiş aralığını ayrı bir MP4 olarak kaydetmek.

## Lisans

SoundGrab kaynak kodu [MIT Lisansı](LICENSE) altında yayınlanır. İndirilen içeriklere ilişkin izinler için [Kullanım ve sorumluluk](#kullanım-ve-sorumluluk) bölümüne bakın.
