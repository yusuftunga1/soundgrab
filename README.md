# SoundGrab v1.3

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

Son beş bağlantı isteğe bağlı olarak tarayıcıda saklanır. **Son bağlantılar** bölümünden bir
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

Bağlantı kısa süreli kesilirse tarayıcı aynı indirme işini tekrar kontrol
eder. Sayfayı yenilediğinde o sekmedeki son iş varsa tekrar görünür. Geri
gelen hazır dosyayı **Dosyayı kaydet** ile alabilirsin. Hazır dosyalar
beş dakika tutulur. Dosya alanı dolarsa sıra yer açılmasını bekler.

**Gizlilik ve kullanım** bölümünde bekleyen kuyruğu bu tarayıcıda saklamayı
açabilirsin. Yalnızca bekleyen bağlantılar ve ses ayarları saklanır. Kuyruk
yeniden açıldığında duraklatılmış gelir. İndirme yetkisini yeniden onaylayıp
**Sürdür** düğmesine basman gerekir.

SoundGrab çerez veya analiz takibi kullanmaz. Video bilgisi, kapak görseli ve
indirme için YouTube ile içerik sunucularına bağlanır. Geçmiş ve bekleyen kuyruk
tarayıcı depolamasında tutulabilir. **Yerel kayıtları sil** bu kayıtları siler ve
yeni kayıt oluşturmayı kapatır. Yalnızca geçerli mevzuat ve
[YouTube koşulları](https://www.youtube.com/t/terms) kapsamında izin verilen
içerikleri indirin.
İndirme başlatan istekler SoundGrab sayfasının yerel doğrulama anahtarını
taşır. Başka sitelerden gelen indirme istekleri reddedilir.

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
- Sonraki açılışlarda `AC.bat` dosyasını kullanabilirsiniz. Dosyaya sağ
  tıklayıp masaüstüne kısayol gönderebilirsiniz. Çalışan yerel SoundGrab
  oturumu tarayıcıda açılır. Güncelleme varsa uygulanmadan önce sorulur.
- Güncellemek için sunucuyu durdurup `GUNCELLE.bat` çalıştırın. Yerel değişiklikler silinmez.
- Otomasyon için `BASLAT.bat --no-pause` ve `GUNCELLE.bat --no-pause` komutları kullanılabilir.

Depo gizlidir; GitHub oturumu gerekir. Uygulamayı doğrudan internete açmayın.

## Testler

`BASLAT.bat` ile bağımlılıklar kurulduktan sonra proje klasöründe
`.venv\Scripts\python.exe -m unittest discover -s tests -v` komutunu çalıştırın.
Testler YouTube'a bağlanmadan URL ve form doğrulamasını, önizleme yanıtlarını,
indirme ilerlemesini ve ses biçimlerinin yanıtlarını kontrol eder.
