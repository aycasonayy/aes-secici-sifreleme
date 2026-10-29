
# Ders ve Araştırma Notları

## Simetrik Şifreleme

Simetrik şifreleme, verilerin şifrelenmesi ve şifresinin çözülmesi için aynı gizli anahtarın kullanıldığı kriptografik bir yöntemdir. Gönderici ve alıcının aynı anahtara sahip olması gerekir. Simetrik algoritmalar genellikle yüksek işlem hızları nedeniyle büyük miktarda verinin şifrelenmesinde tercih edilir.

Simetrik şifrelemenin temel avantajı, asimetrik şifrelemeye kıyasla daha hızlı çalışmasıdır. Ancak anahtarın güvenli biçimde saklanması ve paylaşılması önemlidir. Anahtarın yetkisiz kişilerin eline geçmesi, şifrelenmiş verilerin gizliliğini tehlikeye atabilir.

Projemizde görüntülerin tamamını şifrelemek yerine yalnızca yüz, plaka veya kişisel bilgi içeren bölgeleri şifrelemek için simetrik şifreleme kullanılmaktadır.

## AES Temelleri

AES (Advanced Encryption Standard), günümüzde yaygın olarak kullanılan simetrik blok şifreleme algoritmalarından biridir. AES, verileri 128 bitlik (16 bayt) bloklar üzerinde işler ve 128, 192 veya 256 bit uzunluğunda anahtarları destekler.

AES algoritması, veriler üzerinde birden fazla dönüşüm gerçekleştirir. Bu işlemler arasında bayt değiştirme (SubBytes), satır kaydırma (ShiftRows), sütun karıştırma (MixColumns) ve tur anahtarı ekleme (AddRoundKey) bulunur.

AES-256, 256 bitlik anahtar kullanır ve toplam 14 şifreleme turundan oluşur. Anahtar uzunluğunun artması, kaba kuvvet saldırılarına karşı anahtar uzayını büyütür.

Bu projede AES-256 tercih edilmiştir. Ancak AES tek başına görüntülerin nasıl şifreleneceğini belirlemez. Bunun için ayrıca bir çalışma modu seçilmesi gerekir.

## Çalışma Modları (ECB, CBC, CTR, GCM)

AES bir blok şifreleme algoritmasıdır. Çalışma modları ise birden fazla veri bloğunun nasıl işleneceğini belirler.

### ECB (Electronic Codebook)

ECB modunda her veri bloğu aynı anahtarla birbirinden bağımsız şekilde şifrelenir. Aynı açık veri blokları aynı şifreli blokları oluşturduğu için verideki tekrar eden örüntüler gizlenmeyebilir.

Özellikle görüntülerde benzer piksel örüntüleri bulunduğundan ECB kullanıldığında görüntünün bazı yapısal özellikleri şifrelenmiş hâlde de anlaşılabilir.

Bu nedenle ECB, projemizde güvenli görüntü şifreleme yöntemi olarak tercih edilmemiştir.

### CBC (Cipher Block Chaining)

CBC modunda her açık veri bloğu, şifrelenmeden önce bir önceki şifreli blokla XOR işlemine tabi tutulur. İlk blok için bir başlangıç vektörü (IV) kullanılır.

Bu yöntem ECB'deki tekrar eden blok sorununu azaltır. Ancak CBC modu tek başına verinin bütünlüğünü veya değiştirilmediğini garanti etmez. Güvenli kullanım için ayrıca kimlik doğrulama mekanizması gerekir.

### CTR (Counter)

CTR modunda AES, sayaç değerlerini şifreleyerek bir anahtar akışı üretir. Bu akış açık veriyle XOR işlemine tabi tutularak şifreli veri elde edilir.

CTR, verinin uzunluğuna uygun biçimde çalışabilir ve blokların bağımsız işlenmesini sağlar. Ancak tek başına bütünlük doğrulaması sağlamaz. Ayrıca aynı anahtar altında sayaç/nonce değerlerinin yeniden kullanılması güvenlik açısından tehlikelidir.

### GCM (Galois/Counter Mode)

GCM, CTR tabanlı şifrelemeyi veri bütünlüğü ve kimlik doğrulamasıyla birleştiren AEAD (Authenticated Encryption with Associated Data) çalışma modudur.

GCM şifreleme sonucunda şifreli veriyle birlikte bir doğrulama etiketi (authentication tag) oluşturulur. Şifreli veri, nonce veya doğrulanan ek bilgiler değiştirilirse çözme işlemi başarısız olur.

Projemizde AES-256-GCM kullanılmasının temel nedeni, hassas görüntü bölgelerinin gizliliğini korurken aynı zamanda değiştirilip değiştirilmediklerini kontrol edebilmesidir.

## Nonce/IV

Nonce (number used once), kriptografik işlemlerde tekrar kullanılmaması gereken bir değerdir. IV (initialization vector) ise bazı çalışma modlarında şifreleme işlemini başlatmak için kullanılan değerdir. Nonce ve IV kavramları ilişkili olsa da her algoritmada tamamen aynı anlama gelmez.

AES-GCM için yaygın olarak 96 bitlik (12 bayt) nonce kullanılır.

Aynı anahtar ile aynı nonce değerinin tekrar kullanılması GCM'nin gizlilik ve bütünlük garantilerini ciddi biçimde zayıflatabilir. Bu nedenle nonce benzersizliği önemlidir.

Projemizde her şifrelenen görüntü bölgesi için ayrı ve rastgele 12 baytlık nonce üretilmektedir.

Nonce gizli tutulması gereken bir değer değildir. Şifre çözme sırasında tekrar kullanılacağı için metadata içerisinde saklanabilir.

## AAD

AAD (Additional Authenticated Data), şifrelenmeyen ancak doğrulama etiketine dahil edilerek bütünlüğü korunan ek bilgilerdir.

AAD kullanıldığında bu bilgiler açık biçimde kalır; fakat şifreleme sırasında kullanılan AAD ile çözme sırasında kullanılan AAD'nin aynı olması gerekir.

Örneğin bir görüntüde şifrelenen bölgenin koordinatları veya görüntünün boyutları AAD olarak kullanılabilir. Böylece şifreli bir bölgenin farklı bir konuma taşınması veya ilgili bilgilerin değiştirilmesi doğrulama hatasına yol açabilir.

Projemizde şifrelenen bölgenin koordinatları ve görüntü boyutları AAD olarak kullanılmaktadır.

Bu sayede yalnızca piksel verilerinin değil, şifreli bölgeyle ilişkili konumsal bilgilerin de doğrulanması amaçlanmaktadır.

## Anahtar Türetme (PBKDF2)

Kullanıcıların belirlediği parolalar genellikle AES tarafından doğrudan kullanılabilecek uzunlukta ve rastgelelikte değildir.

PBKDF2 (Password-Based Key Derivation Function 2), kullanıcı parolasından belirli uzunlukta kriptografik anahtar türetmek için kullanılan bir yöntemdir.

PBKDF2 işlemi sırasında parola, salt değeri, yineleme (iteration) sayısı ve HMAC tabanlı bir sözde rastgele fonksiyon kullanılır.

Salt, aynı parolaya sahip kullanıcıların aynı anahtarı üretmesini önlemeye yardımcı olan rastgele bir değerdir. Gizli olması gerekmez ancak her yeni türetme işlemi için uygun şekilde üretilmelidir.

Yineleme sayısının yüksek tutulması, parola tahminine dayalı saldırıların maliyetini artırır. Bununla birlikte güçlü bir kullanıcı parolası seçilmesi de önemlidir.

Projemizde PBKDF2-HMAC-SHA256 kullanılmaktadır. Mevcut şifreleme çekirdeğinde 600.000 yineleme sonucunda 32 baytlık (256 bit) AES anahtarı türetilmektedir.

Şifre çözme sırasında aynı salt ve yineleme sayısıyla kullanıcı parolasından anahtar yeniden türetilir. Yanlış parola kullanıldığında farklı anahtar elde edilir ve AES-GCM doğrulaması başarısız olur.
