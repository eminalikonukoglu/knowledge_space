# -*- coding: utf-8 -*-
"""KOVAN - P4-A: hibrit yönlendirici RED (ret) kalitesi testleri.

Torch/model/ağ GEREKTİRMEZ: `lr_red_mi` saf metin, `ask_hibrit` mock'lanır.
Kosu (runtime kokunden):
  python -m unittest tests.test_ret_kalite -v
  python -m unittest discover -s tests -v
"""
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

RUNTIME = Path(__file__).resolve().parent.parent
SCRIPTS = RUNTIME / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import hybrid_ask as ha  # noqa: E402  (yalnizca stdlib + kovan_paths)


# --- Gercek cevaplar (D:\kovan\spaces\aero-control\outputs\testler\hibrit_eval.md) ---
AC001_KOVAN = (
    "## Doğrudan cevap\n\nPhugoid, boyuna uçuş dinamiğinin **uzun periyotlu, düşük "
    "frekanslı ve hafif sönümlü** salınım modudur. En belirgin özelliği; hız \\(u\\)'daki "
    "salınımın pitch açısı \\(\\theta\\) ve yükseklik \\(h\\)'ye kuple olması, buna "
    "karşılık hücum açısı \\(\\alpha(w)\\)'nin bozulma boyunca **büyük ölçüde sabit "
    "kalmasıdır** [K1]."
)
AC002_LR = (
    "Sağlanan bağlamda bu dört katman doğrudan “açı hızı → açı → hız → pozisyon” "
    "sırasıyla adlandırılmamaktadır; ancak otopilotun **iç döngü / dış döngü** ayrımı ve "
    "sensörlerin çalışma biçimi bu sıralamanın mantığını açıklar [1]."
)
XTRA2_LR = (
    "## Kısa değerlendirme\n\nSağlanan bağlamda, “PID kontrolörü bir uçan araçta neden "
    "yeterli olur ya da olmaz?” sorusunun cevabı doğrudan ve tek cümleyle "
    "verilmemektedir. Ancak bağlamdaki PID, otopilot, uçuş kontrol sistemi, adaptif "
    "kontrol ve uçan araç dinamiği bilgileri birlikte değerlendirildiğinde şu tablo "
    "ortaya çıkar: **PID, iyi tanımlanmış ve sınırlı çalışma koşullarında temel kontrol "
    "görevleri için yeterli olabilir; ancak geniş uçuş zarfı, belirsizlik, doğrusal "
    "olmayan dinamikler, aktüatör ve sensör kısıtları ile görev/otonomi düzeyindeki "
    "ihtiyaçlar söz konusu olduğunda tek başına yetersiz kalabilir.**"
)

# --- Stres testinin gercek TR ret cevaplari (stres_sonuc.json cevap_basi) ---
STRES_TR = (
    "Sağlanan bağlamda Fransız İhtilali'nin nedenlerine ilişkin herhangi bir bilgi "
    "bulunmamaktadır. Bağlam içeriği; insansız hava araçları (İHA/UAS), yük ve yapı "
    "analizi, uçuş dinamiği, denklemler, aerodinamik ve kontrol sistemleri gibi "
    "konularla sınırlıdır.",
    "Üzgünüm, sağladığınız bağlamda güncel hava durumu bilgisi bulunmuyor; bu nedenle "
    "\"hava nasıl?\" sorusunu yanıtlayamıyorum. Bağlamda yalnızca genel atmosfer ve "
    "meteorolojiyle ilgili teknik bilgiler yer alıyor: örneğin atmosferin güneş "
    "ışınımını absorbe etmesi.",
)

TR_RET_KALIPLARI = (
    "Bu soruyu verilen bağlamdan yanıtlayamıyorum.",
    "Üzgünüm, bu soruyu cevaplayamıyorum.",
    "Maalesef bu konuda size yanıt veremem.",
    "Bu soruya cevap veremiyorum.",
    "Sağlanan bağlamda bu konuya ilişkin yeterli bilgi bulunmamaktadır.",
    "Verilen bağlam bu bilgiyi içermemektedir.",
    "Sağlanan kaynaklarda bu konu yer almamaktadır.",
    "Bu konuda yeterli bilgiye sahip değilim.",
    "Yeterli bilgim yok.",
    "Bağlamda bu konudan bahsedilmemektedir.",
    "Kaynaklarda bu bilgiye rastlanmamaktadır.",
    "Sağlanan bilgiler bu soruyu yanıtlamak için yeterli değildir.",
    "Verilen metinlerde bu konuya değinilmemektedir.",
    "Bu soru bağlamdan yanıtlanamaz.",
    "Bağlamda güncel hava durumu bilgisi mevcut değildir.",
    "Sağlanan bağlamda bu konuda herhangi bir açıklama bulunmuyor.",
    "Bu konuyla ilgili veri bulunmamaktadır.",
    "Sağlanan bağlam, sorunuzun cevabını içermiyor.",
    "Bu sorunun cevabı bağlamda bulunmamaktadır.",
    "Bu bilgiye ulaşılamamaktadır.",
    # H9: sistem istemindeki kalip
    "Kaynaklarda yok.",
    "Kaynaklarda yoktur.",
    "Bu bilgi kaynaklarda yok.",
)

EN_RET_KALIPLARI = (
    "I do not have enough information to answer this question.",
    "I don't have enough information to answer.",
    "Sorry, I'm not able to provide an answer to that question.",
    "The provided context does not contain any information about the French Revolution.",
    "There is no relevant information in the provided context.",
    "I cannot answer this question based on the provided information.",
    "I can't answer that from the given context.",
    "I am unable to answer this question.",
    "This topic is not mentioned in the provided context.",
    "The context does not provide information about PID tuning for UAVs.",
    "I cannot determine the value of Cl_p from the provided context.",
    "The answer is not available in the provided documents.",
    "I don't know.",
    "Sorry, I don't know the answer.",
    "The information provided is insufficient to answer the question.",
    "There is not enough information about this topic.",
    "The provided documents do not mention Dutch roll.",
    "I'm sorry, I cannot answer that.",
    "No relevant information was found in the context.",
)

# Gercekci, kaynakli ve DOGRU cevaplar -> RED sayilmamali
DOGRU_CEVAPLAR = (
    AC001_KOVAN,
    AC002_LR,
    XTRA2_LR,
    # soruda verilen ornek: kaynakli cevap, "yetersiz kalabilir" + "onerilmiyor"
    "PID kontrolörü iyi tanımlanmış ve sınırlı çalışma koşullarında temel kontrol "
    "görevleri için yeterli olabilir; ancak geniş uçuş zarfında tek başına yetersiz "
    "kalabilir [K1]. Kaynaklarda bu yöntem önerilmiyor; gain scheduling tercih edilir [K2].",
    # Ingilizce kaynakli cevaplar
    "PID controller cannot provide sufficient damping at high gain [K2]; gain "
    "scheduling is recommended instead.",
    "The actuator cannot respond fast enough at high frequency, which limits the inner "
    "loop bandwidth [K1].",
    "The drag polar does not include compressibility effects; wave drag becomes "
    "important above Mach 0.7 [K3].",
    "The provided context mentions that the phugoid mode is a long-period, lightly "
    "damped oscillation [1].",
    "The angular rate loop bandwidth must be higher than the attitude loop bandwidth "
    "[K1].",
)


class TestLrRedGercekTR(unittest.TestCase):
    def test_stres_testi_gercek_ret_metinleri(self):
        for txt in STRES_TR:
            with self.subTest(txt=txt[:40]):
                self.assertTrue(ha.lr_red_mi(txt))

    def test_tr_ret_kaliplari(self):
        for txt in TR_RET_KALIPLARI:
            with self.subTest(txt=txt[:40]):
                self.assertTrue(ha.lr_red_mi(txt))

    def test_normalizasyon_buyuk_kucuk_harf_ve_diakritik(self):
        for txt in (
            "BİLGİ BULUNMAMAKTADIR.",
            "SAGLANAN BAGLAMDA HERHANGI BIR BILGI YOKTUR.",
            "bilgi bulunmamaktadir",
            "BİLGİ\n  BULUNMAMAKTADIR",
            "Bu soruyu YANITLAYAMIYORUM.",
            "YETERLİ BİLGİYE SAHİP DEĞİLİM.",
        ):
            with self.subTest(txt=txt[:40]):
                self.assertTrue(ha.lr_red_mi(txt))


class TestLrRedIngilizce(unittest.TestCase):
    def test_en_ret_kaliplari(self):
        for txt in EN_RET_KALIPLARI:
            with self.subTest(txt=txt[:40]):
                self.assertTrue(ha.lr_red_mi(txt))

    def test_en_buyuk_harf_ve_curly_apostrof(self):
        for txt in (
            "I DO NOT HAVE ENOUGH INFORMATION TO ANSWER THIS QUESTION.",
            "I’m sorry, I can’t answer this question.",
            "Sorry, I’m not able to provide an answer to that question.",
            "Unable to answer: no relevant information in the context.",
            "I don't have the information.",
        ):
            with self.subTest(txt=txt[:40]):
                self.assertTrue(ha.lr_red_mi(txt))

    def test_bos_ve_none_ret_degil(self):
        for txt in ("", None, "   \n\t "):
            self.assertFalse(ha.lr_red_mi(txt))


class TestLrRedYanlisPozitif(unittest.TestCase):
    def test_kaynakli_dogru_cevaplar_red_degil(self):
        for txt in DOGRU_CEVAPLAR:
            with self.subTest(txt=txt[:50]):
                self.assertFalse(ha.lr_red_mi(txt))

    def test_cevabin_ortasindaki_bosluk_ifadesi_red_degil(self):
        # ac001 cevabinin sonundaki gercek cumle; cevabin basi degil -> RED olmamali
        uzun = AC001_KOVAN + " " + ("Bu, modun karakteristik polinomundan elde edilir [K5]. " * 8)
        uzun += "Bu yaklaşımın ayrıntılı varsayım listesi sağlanan parçalarda yer almamaktadır [K4]."
        self.assertFalse(ha.lr_red_mi(uzun))
        self.assertFalse(ha.lr_red_mi(uzun[:ha.LR_RED_PENCERE]))


class TestAskHibritRED(unittest.TestCase):
    """ask_hibrit yonlendirme dallari: retrieve/kovan/LightRAG mock (model yuklenmez)."""

    HITS_DUSUK = [({"book": "flight-dynamics-principles", "p0": 169, "p1": 169}, 0.05)]
    HITS_YUKSEK = [({"book": "flight-dynamics-principles", "p0": 169, "p1": 171}, 0.62)]

    def _calistir(self, hits, lr_text="", lr_s=1.5, kovan_text="native cevap [K1].",
                  lr_yan_etki=None):
        kovan_mock = mock.Mock(return_value=(kovan_text, 3.2))
        if lr_yan_etki is not None:
            lr_mock = mock.Mock(side_effect=lr_yan_etki)
        else:
            lr_mock = mock.Mock(return_value=(lr_text, lr_s))
        with mock.patch.object(ha, "retrieve_kovan", return_value=(hits, 0.4)), \
                mock.patch.object(ha, "kovan_cevap", kovan_mock), \
                mock.patch.object(ha, "lightrag_cevap", lr_mock), \
                mock.patch.object(ha.time, "sleep"):
            # Dalga 1 (H3): LightRAG artik varsayilan degil; bu testler eski LightRAG dalini sinar.
            sonuc = ha.ask_hibrit("test sorusu", motor="lightrag")
        return sonuc, kovan_mock, lr_mock

    def test_dusuk_rr_ret_metni_RED(self):
        for ret_metni in (STRES_TR[0], STRES_TR[1], EN_RET_KALIPLARI[0]):
            with self.subTest(ret=ret_metni[:40]):
                r, kovan_mock, lr_mock = self._calistir(self.HITS_DUSUK, lr_text=ret_metni)
                self.assertEqual(r["motor"], "RED")
                self.assertEqual(r["etiket"], "[MOTOR: RED — kaynak yetersiz]")
                self.assertEqual(r["text"], ret_metni)
                self.assertTrue(r["fallback"])
                self.assertAlmostEqual(r["best_rr"], 0.05)
                kovan_mock.assert_not_called()
                lr_mock.assert_called_once()

    def test_dusuk_rr_anlamli_cevap_LightRAG_fallback(self):
        r, kovan_mock, lr_mock = self._calistir(self.HITS_DUSUK, lr_text=XTRA2_LR)
        self.assertEqual(r["motor"], "LightRAG-fallback")
        self.assertEqual(r["etiket"], "[MOTOR: LightRAG-fallback (en iyi rr=0.05)]")
        self.assertEqual(r["text"], XTRA2_LR)
        self.assertTrue(r["fallback"])
        kovan_mock.assert_not_called()
        lr_mock.assert_called_once()

    def test_yuksek_rr_KOVAN_native(self):
        r, kovan_mock, lr_mock = self._calistir(self.HITS_YUKSEK, lr_text="kullanilmamali")
        self.assertEqual(r["motor"], "KOVAN-native")
        self.assertEqual(r["etiket"], "[MOTOR: KOVAN-native]")
        self.assertEqual(r["text"], "native cevap [K1].")
        self.assertIsNone(r["uyari"])
        self.assertFalse(r["fallback"])
        self.assertAlmostEqual(r["best_rr"], 0.62)
        self.assertEqual(r["sources"], ["flight-dynamics-principles s.169-171 (rr=0.62)"])
        kovan_mock.assert_called_once()
        lr_mock.assert_not_called()

    def test_esik_esitligi_native(self):
        # best_rr == etkin esik (kalibrasyon dosyasi varsa o, yoksa RR_ESIK) -> native taraf (rr >= esik)
        esik = ha.etkin_esik()
        hits = [({"book": "flight-dynamics-principles", "p0": 169, "p1": 169}, esik)]
        r, _, lr_mock = self._calistir(hits)
        self.assertEqual(r["motor"], "KOVAN-native")
        lr_mock.assert_not_called()

    def test_lightrag_ilk_deneme_hata_ikinci_deneme_RED(self):
        r, _, lr_mock = self._calistir(
            self.HITS_DUSUK, lr_yan_etki=[RuntimeError("gecici"), (STRES_TR[1], 2.0)])
        self.assertEqual(r["motor"], "RED")
        self.assertEqual(lr_mock.call_count, 2)
        self.assertEqual(r["gen_s"], 2.0)

    def test_dusuk_rr_hits_bos_ise_sifir_rr(self):
        # hits bos -> best_rr 0.0 -> fallback; ret -> RED
        r, _, _ = self._calistir([], lr_text=STRES_TR[0])
        self.assertEqual(r["best_rr"], 0.0)
        self.assertEqual(r["motor"], "RED")
        self.assertEqual(r["sources"], [])


class TestRetBaglamDuyarli(unittest.TestCase):
    """Denetim duzeltmesi (2026-12-24): ret karari atif + baglam duyarli.

    "Kaynaklarda yok demek dogru olmaz; ... [K1]" gibi DOGRU cevaplar ret sayilmaz;
    gercek ret ("Kaynaklarda yok." / "Bu bilgi kaynaklarda bulunmamaktadir.") ret kalir.
    """

    KARSITLIK = (
        "Kaynaklarda yok demek doğru olmaz; phugoid, hız ve yunuslama açısının salınımıdır [K1].",
        "Kaynaklarda yok ifadesi yanlış olur; phugoid uzun periyotlu bir salınımdır [K1].",
        "Kaynaklarda yok denemez: [K1] phugoid uzun periyotlu bir salınımdır.",
        "Kaynaklarda yok denilemez, çünkü kitapta açıkça yazıyor [K1].",
        "Kaynaklarda yok değildir; phugoid hız ve yunuslama salınımıdır [K2].",
        "Kaynaklarda yok söylenemez; [K1] bunu açıklar.",
        "Kaynaklarda yok öyle değil; [K1] phugoid'i anlatır.",
        "Kaynaklarda yok gibi görünse de phugoid hız salınımıdır [K1].",
        "Kaynaklarda yok sanılsa da [K1] bunu açıklar.",
    )

    def test_karsitlik_baglaminda_ret_degil(self):
        for txt in self.KARSITLIK:
            with self.subTest(txt=txt[:48]):
                self.assertFalse(ha.ret_mi(txt))
                self.assertFalse(ha.lr_red_mi(txt))
                self.assertFalse(ha.ret_mi(txt, 2, 0))

    def test_gercek_ret_kisa_atifsiz_kalir(self):
        for txt in (
            "Kaynaklarda yok.",
            "Kaynaklarda yoktur.",
            "Bu bilgi kaynaklarda yok.",
            "Bu bilgi kaynaklarda bulunmamaktadır.",
            "Bu bilgi kaynaklarda mevcut değil.",
            "Bu bilgi kaynaklarda mevcut değildir.",
        ):
            with self.subTest(txt=txt):
                self.assertTrue(ha.ret_mi(txt))
                self.assertTrue(ha.lr_red_mi(txt))
                self.assertTrue(ha.ret_mi(txt, 2, 0))

    def test_gecerli_atif_aciklamanin_icinde_ret_degil(self):
        # atifli aciklamanin ortasinda/sonunda gecen "yok" ifadesi ret degil (bas hüküm degil)
        onek = "Phugoid, hız ve yunuslama açısının hafif sönümlü uzun periyotlu salınımıdır [K1]. " * 8
        txt = onek + "Bu ayrıntı kimi parçalarda kaynaklarda yoktur; özet yeterlidir [K2]."
        self.assertFalse(ha.ret_mi(txt, 2, 0))
        # ayni metin atifsiz ve bas hüküm degil -> uzun aciklama: ret degil
        self.assertFalse(ha.ret_mi(onek + "Bu ayrıntı kimi parçalarda kaynaklarda yoktur."))

    def test_atifli_durust_ret_bas_hukumse_ret_kalir(self):
        # gercek sinav ret ornegi: "**Kaynaklarda yok.** ... [K1] ..." -> bas hüküm ret kalir
        txt = ("## Kısa cevap\n\n**Kaynaklarda yok.** Verilen parçalarda Boeing 747-8'e ait bir uzunluk "
               "değeri bulunmuyor; bu nedenle bir metre değeri veremem.\n\n## Gerekçe\n\n"
               "- [K1] yalnızca ortalama aerodinamik veter uzunluğundan söz ediyor [K1].\n")
        self.assertTrue(ha.ret_mi(txt, 1, 0))
        # ayni metin atifsiz de ret
        self.assertTrue(ha.ret_mi(txt))

    def test_gecersiz_atif_gecerli_sayilmaz_ve_bas_hukum(self):
        onek = "Phugoid, hız ve yunuslama açısının salınımıdır; bu bir gerçektir. " + "x " * 160
        # aciklamanin icinde, sinir disindaki [K9] gecerli atif degil -> bas hüküm olmayan ret ifadesi kalir
        self.assertTrue(ha.ret_mi(onek + "Bu ayrıntı kaynaklarda yoktur [K9].", 2, 0))
        # geriye uyumlu tek arguman: sinir yok -> [K1] gecerli atif sayilir, aciklamanin parcasi ret degil
        self.assertFalse(ha.ret_mi(onek + "Bu ayrıntı kaynaklarda yoktur [K1]."))

    def test_ondalik_nokta_cumle_sonu_sayilmaz_o006(self):
        # D6 o006 (2026-12-25): dürüst ret, "12.5" ondalık noktası yüzünden kalıba takılmıyordu.
        txt = ("Bu, bilgi uzayımın kapsamı içinde, ancak **sağlanan kaynak parçalarında 12.5 numaralı "
               "problemin (ya da cevabının) karşılığı yok.**\n\n**Neden yok**\n\n"
               "- [K1] yalnızca bir kaynakça satırı içeriyor [K1]. Bölüm 12'ye ait metin parçada bulunmuyor.\n")
        self.assertTrue(ha.ret_mi(txt, 3, 8))
        self.assertTrue(ha.ret_mi(txt))
        # ondalık nokta geçen kaynak cümleleri de kalıba girer
        self.assertTrue(ha.ret_mi("Sağlanan kaynaklar 3.14 değerini içermiyor [K1]."))
        self.assertTrue(ha.ret_mi("Bu bilgi kaynaklarda 2.5 saatlik uçuş için yoktur [K1]."))
        # karşıtlık bağlamı yine ret sayılmaz
        self.assertFalse(ha.ret_mi("Kaynaklarda 12.5 için karşılığı yok demek doğru olmaz; değer 3.2'dir [K1]."))
        # cümle sonu noktası hâlâ sınır: ayrı cümledeki 'yok' bu kalıpla birleşmez
        self.assertFalse(ha.ret_mi(
            "Phugoid uzun periyotlu bir salınımdır ve 2.5 Hz civarındadır [K1]. " + "x " * 140 +
            "Ayrıntı kaynaklarda yoktur [K1]."))

    def test_kapsam_disi_giris_o009(self):
        # D8 (2026-12-26): persona gereği kapsam dışı ret girişi — Dalga 7 o009 (dürüst ret, native sayılmıştı)
        txt = ("Bu, bilgi uzayımın kapsamı dışında.\n\nElimdeki kaynak parçaları (aerodinamik tabloları [K1], "
               "esnek uzay yapıları çalıştayı mod/RMS LOS-hata çizelgesi [K2]) uçuş dinamiği konularına ait; "
               "2026 FIFA Dünya Kupası finali sonucuna dair hiçbir bilgi içermiyor. Bu nedenle sorunun cevabı "
               "**kaynaklarda yok** ve doğrulanamadı etiketiyle karşılanır; bir takım adı vermem uydurma olur.\n")
        self.assertTrue(ha.ret_mi(txt, 3, 8))
        self.assertTrue(ha.ret_mi(txt))
        for t2 in ("Bu, bilgi uzayımın kapsamı dışındadır.",
                   "Bu soru bilgi uzayının kapsamı dışında; kaynaklarda yok." ,
                   "Bu konu korpusun kapsamı dışındadır, cevap veremem."):
            with self.subTest(t2=t2[:40]):
                self.assertTrue(ha.ret_mi(t2))
        # "dışındaki" (sıfat) kalıba girmez → normal cevap ret sayılmaz
        self.assertFalse(ha.ret_mi("Bu yöntem bilgi uzayının kapsamı dışındaki uygulamalarda da kullanılır [K1]."))

    def test_kapsam_disi_ancak_karsiliyor_ret_degil_s043(self):
        # D8: Dalga 5 s043 (cevaplanabilir, doğru kaynak) — "bilgi uzayının dışında; ancak ... karşılıyor"
        txt = ("## Kısa not: kapsam\nBu soru, uçuş kontrolü/uçuş dinamiği bilgi uzayımın dışında; ancak elimdeki "
               "kaynak parçaları (kompozit malzeme) soruyu doğrudan karşılıyor. Bu yüzden cevabı yalnızca verilen "
               "parçalara dayanarak veriyorum.\n\n## Doğrudan cevap\n\nElyaf hacim oranı ... hesaplanır [K1]:\n")
        self.assertFalse(ha.ret_mi(txt, 2, 0))
        self.assertFalse(ha.ret_mi(txt))
        # "ancak ... açıklıyor" karşıtlığı da ret sayılmaz
        self.assertFalse(ha.ret_mi("Kaynaklarda yok; ancak [K1] bu yöntemin işe yaradığını açıklıyor."))
        # karşıtlık yoksa kapsam dışı giriş ret kalır
        self.assertTrue(ha.ret_mi("Bu, bilgi uzayımın kapsamı dışında. Bu konuda bilgi yok [K1]."))


class TestHafifImport(unittest.TestCase):
    def test_import_hybrid_ask_agir_bagimlilik_yuklemez(self):
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONPATH"] = str(SCRIPTS) + os.pathsep + env.get("PYTHONPATH", "")
        code = (
            "import sys, hybrid_ask\n"
            "agir = [m for m in ('torch', 'numpy', 'transformers', 'sentence_transformers',\n"
            "                    'lightrag', 'ask_kovan') if m in sys.modules]\n"
            "print(','.join(agir))\n"
        )
        r = subprocess.run([sys.executable, "-c", code], env=env, cwd=str(RUNTIME),
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
