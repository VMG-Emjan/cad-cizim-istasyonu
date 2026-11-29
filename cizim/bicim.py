"""Türkçe büyük/küçük harf. Python upper()/lower() 'İ/ı' için yanlıştır."""

def kucuk(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


def buyuk(s):
    return s.replace("i", "İ").replace("ı", "I").upper()


def sade(s):
    """Karşılaştırma anahtarı: küçük harf + Türkçe harfler ASCII karşılığına."""
    return kucuk(s).translate(str.maketrans("çğıöşü", "cgiosu"))
