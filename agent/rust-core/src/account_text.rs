#[derive(Clone, Copy)]
pub struct Text {
    pub server: &'static str,
    pub approve: &'static str,
    pub unlinked: &'static str,
    pub forgot: &'static str,
    pub error: &'static str,
}

pub fn words(lang: &str) -> Text {
    let [server, approve, unlinked, forgot, error] = match lang {
        "uz" => [
            "Server",
            "Manzilni tekshiring va kodni shu sahifada tasdiqlang",
            "Qurilma akkauntdan uzildi.",
            "Lokal kalit o‘chirildi. Saytdan qurilmani ham uzing.",
            "Amal bajarilmadi. Tarmoq, qurilma va kalitlar omborini tekshiring. Qayta ulash uchun saytdan qurilmani uzing, so‘ng forget-local va link buyruqlarini bajaring.",
        ],
        "ru" => [
            "Сервер",
            "Проверьте адрес и подтвердите код на странице",
            "Устройство отключено.",
            "Локальный ключ удалён. Отключите устройство и на сайте.",
            "Проверьте сеть, устройство и хранилище ключей. Для повторного подключения отключите устройство на сайте, затем выполните forget-local и link.",
        ],
        "tr" => [
            "Sunucu",
            "Adresi kontrol edin ve kodu bu sayfada onaylayın",
            "Cihazın bağlantısı kaldırıldı.",
            "Yerel anahtar silindi. Cihazı siteden de kaldırın.",
            "Ağı, cihazı ve anahtar kasasını kontrol edin. Yeniden bağlamak için cihazı siteden kaldırıp forget-local ve link komutlarını çalıştırın.",
        ],
        "es" => [
            "Servidor",
            "Comprueba la dirección y confirma el código en esta página",
            "Dispositivo desvinculado.",
            "Se eliminó la clave local. Desvincula el dispositivo en la web.",
            "Comprueba la red, el dispositivo y el almacén de claves. Para volver a conectar, desvincula el dispositivo en la web y ejecuta forget-local y link.",
        ],
        "pt" => [
            "Servidor",
            "Verifique o endereço e confirme o código nesta página",
            "Dispositivo desconectado.",
            "Chave local removida. Desconecte o dispositivo também no site.",
            "Verifique a rede, o dispositivo e o cofre de chaves. Para reconectar, desconecte o dispositivo no site e execute forget-local e link.",
        ],
        "de" => [
            "Server",
            "Adresse prüfen und Code auf dieser Seite bestätigen",
            "Gerät getrennt.",
            "Lokaler Schlüssel gelöscht. Gerät auch auf der Website trennen.",
            "Netzwerk, Gerät und Schlüsselspeicher prüfen. Zum erneuten Verbinden das Gerät auf der Website trennen und forget-local und link ausführen.",
        ],
        "fr" => [
            "Serveur",
            "Vérifiez l’adresse et confirmez le code sur cette page",
            "Appareil dissocié.",
            "Clé locale supprimée. Dissociez aussi l’appareil sur le site.",
            "Vérifiez le réseau, l’appareil et le trousseau. Pour vous reconnecter, dissociez l’appareil sur le site puis exécutez forget-local et link.",
        ],
        _ => [
            "Server",
            "Check the address and approve the code on this page",
            "Device unlinked.",
            "Local key removed. Also unlink this device on the website.",
            "Check the network, device and key store. To reconnect, unlink the device on the website, then run forget-local and link.",
        ],
    };
    Text {
        server,
        approve,
        unlinked,
        forgot,
        error,
    }
}
