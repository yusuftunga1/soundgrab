# SoundGrab v0.4

Yerel ses dönüştürücü. Yalnızca indirme izni olan içeriklerde kullanın.

YouTube video bağlantısını yazdığında veya yapıştırdığında kapak resmi, başlık,
kanal ve süre otomatik gösterilir. Video, Shorts, canlı yayın ve kısa paylaşım
bağlantıları desteklenir. YouTube süre bilgisi sağlamazsa kartta “Süre bilinmiyor”
yazar. Önizleme için YouTube erişimi gerekir.

**MP3 indir** düğmesine bastığında hazırlama, ses indirme ve MP3 dönüştürme
aşamaları görünür. YouTube dosya boyutunu sağladığında indirme yüzdesi gösterilir.
MP3 hazır olduğunda tarayıcı indirmeyi başlatır. Gerekirse **MP3 dosyasını kaydet**
bağlantısını kullanabilirsin.

## Windows

- Python 3.10+ ve FFmpeg kurun.
- Git for Windows kurun: https://git-scm.com/download/win
- `git clone https://github.com/yusuftunga1/soundgrab.git`
- `cd soundgrab` ve `BASLAT.bat` çalıştırın.
- http://127.0.0.1:5000 adresini açın.
- Güncellemek için sunucuyu durdurup `GUNCELLE.bat` çalıştırın. Yerel değişiklikler silinmez.

Depo gizlidir; GitHub oturumu gerekir. Uygulamayı doğrudan internete açmayın.

## Testler

`BASLAT.bat` ile bağımlılıklar kurulduktan sonra proje klasöründe
`.venv\Scripts\python.exe -m unittest discover -s tests -v` komutunu çalıştırın.
Testler YouTube'a bağlanmadan URL ve form doğrulamasını, önizleme yanıtlarını,
indirme ilerlemesini ve MP3 yanıtını kontrol eder.
