#!/bin/sh
# Üretim İspatı Krita eklentisini kullanıcının Krita eklenti klasörüne kopyalar.
# Sonra Krita'da: Ayarlar > Krita'yı Yapılandır > Python Eklenti Yöneticisi > "Üretim İspatı"
# kutusunu işaretle, Krita'yı yeniden başlat; panel: Ayarlar > Paneller > Üretim İspatı.
set -e
cd "$(dirname "$0")"
case "$(uname)" in
  Darwin) DEST="$HOME/Library/Application Support/krita/pykrita" ;;
  *) DEST="${XDG_DATA_HOME:-$HOME/.local/share}/krita/pykrita" ;;
esac
mkdir -p "$DEST"
rm -rf "$DEST/uretim_ispati"
cp -R uretim_ispati "$DEST/uretim_ispati"
find "$DEST/uretim_ispati" -name "__pycache__" -type d -prune -exec rm -r {} +
cp uretim_ispati.desktop "$DEST/"
echo "Kuruldu: $DEST"
echo "Krita'da: Ayarlar > Krita'yı Yapılandır > Python Eklenti Yöneticisi > Üretim İspatı'nı işaretle ve Krita'yı yeniden başlat."
