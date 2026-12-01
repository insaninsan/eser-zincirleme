"""Üretim İspatı Krita eklentisi: çizim sürecini imzalı adımlar olarak zincire kaydeder.

Krita bu paketi Python eklentisi olarak yükler (uretim_ispati.desktop). Panel:
Ayarlar > Paneller > Üretim İspatı.
"""
try:
    from krita import DockWidgetFactory, DockWidgetFactoryBase, Krita
except ImportError:  # Krita dışında (testler): sadece kayit / kontrol modülleri kullanılır
    Krita = None

if Krita is not None:
    from .docker import UretimIspatiDocker

    Krita.instance().addDockWidgetFactory(
        DockWidgetFactory("uretim_ispati_docker", DockWidgetFactoryBase.DockRight, UretimIspatiDocker))
