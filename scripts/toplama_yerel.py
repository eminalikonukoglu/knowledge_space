# -*- coding: utf-8 -*-
"""Kaynak aramalarının iş parçacığına özel ayarları: sorgu başına sonuç sayısı ve hata tutumu.

Arama işlevlerinin imzası `ara(sorgu, getir)` olduğundan ayar iş parçacığında taşınır; tek soru araştırması
varsayılanla (10 sonuç, hatalı kaynak sessizce atlanır), toplu araştırma 50 sonuç ve katı hatayla çalışır.
"""
import threading

SORGU_BASINA = 10
_y = threading.local()


def ayarla(adet: int = SORGU_BASINA, kati: bool = False) -> None:
    _y.adet, _y.kati = int(adet), bool(kati)


def adet(en_cok: int = 100) -> int:
    return max(1, min(getattr(_y, "adet", SORGU_BASINA), en_cok))


def kati() -> bool:
    """True: kaynak hatası yutulmaz (toplu araştırma sorguyu sonra yeniden dener)."""
    return getattr(_y, "kati", False)
