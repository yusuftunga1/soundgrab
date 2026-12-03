# SoundGrab v1.0

Yerel ses dönüştürücü. Yalnızca indirme izni olan içeriklerde kullanın.

YouTube video bağlantısını yazdığında veya yapıştırdığında kapak resmi, başlık,
kanal ve süre otomatik gösterilir. Video, Shorts, canlı yayın ve kısa paylaşım
bağlantıları desteklenir. YouTube süre bilgisi sağlamazsa kartta “Süre bilinmiyor”
yazar. Önizleme için YouTube erişimi gerekir.

Ses biçimi olarak MP3, M4A, FLAC veya WAV seçebilirsin. MP3 için 128, 192 ve
320 kbps seçenekleri bulunur. M4A, varsa YouTube'un AAC ses akışını kullanır.
FLAC ve WAV kaynak sesin kalitesini artırmaz ve daha büyük dosyalar oluşturabilir.
Çıktı dosyası en fazla 100 MiB olabilir.

İndirmeyi başlattığında hazırlama, ses indirme ve dönüştürme aşamaları görünür.
YouTube dosya boyutunu sağladığında indirme yüzdesi gösterilir. Dosya hazır
olduğunda tarayıcı indirmeyi başlatır. Gerekirse **dosyayı kaydet** bağlantısını
kullanabilirsin.

Son beş bağlantı tarayıcıda saklanır. **Son bağlantılar** bölümünden bir
bağlantıyı yeniden forma yükleyebilir veya geçmişi temizleyebilirsin. Sunucu
bir indirmenin başarısız olduğunu bildirirse aynı ayarlarla **Tekrar dene**
düğmesini kullanabilirsin.

İlk dosya hazırlanırken **Sıraya ekle** ile başka bağlantılar ekleyebilirsin.
Sırada, işlenen dosya dahil en fazla beş indirme bulunabilir. Her dosya eklerken
seçtiğin biçimi ve kaliteyi kullanır. Bekleyen bağlantılar sıradan çıkarılabilir.
Kuyruk açık sekmede çalışır. Bekleyen ya da çalışan dosya varken sayfadan
ayrılmaya çalışırsan tarayıcı onay isteyebilir.
**Duraklat** sıradaki dosyanın başlamasını bekletir. O anda işlenen dosya
tamamlanır. **Sürdür** ile devam edebilir ve **Yukarı taşı** ile bekleyen bir
dosyayı bir sıra öne alabilirsin.

**Birden fazla bağlantı ekle** bölümüne her satıra bir YouTube bağlantısı
gelecek şekilde liste yapıştırabilirsin. Aynı videonun listede yinelenen
bağlantıları atlanır. Hatalı satırlar ve kuyruğa sığmayan bağlantılar listede
kalır. Eklenen bağlantıların tümü seçili ses ayarlarıyla işlenir.

## Windows

- Python 3.10+ ve FFmpeg kurun.
- Git for Windows kurun: https://git-scm.com/download/win
- `git clone https://github.com/yusuftunga1/soundgrab.git`
- `cd soundgrab` ve `BASLAT.bat` çalıştırın.
- http://127.0.0.1:5000 adresini açın.
- Güncellemek için sunucuyu durdurup `GUNCELLE.bat` çalıştırın. Yerel değişiklikler silinmez.
- Otomasyon için `BASLAT.bat --no-pause` ve `GUNCELLE.bat --no-pause` komutları kullanılabilir.

Depo gizlidir; GitHub oturumu gerekir. Uygulamayı doğrudan internete açmayın.

## Testler

`BASLAT.bat` ile bağımlılıklar kurulduktan sonra proje klasöründe
`.venv\Scripts\python.exe -m unittest discover -s tests -v` komutunu çalıştırın.
Testler YouTube'a bağlanmadan URL ve form doğrulamasını, önizleme yanıtlarını,
indirme ilerlemesini ve ses biçimlerinin yanıtlarını kontrol eder.
