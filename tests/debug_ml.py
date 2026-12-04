import re, sys, json
sys.path.insert(0, ".")
from robo.promobit import Promobit
pb = Promobit(pausa=0.3)
n = 0
for sc in ("creatina", "calcados", "smartwatch-smartband"):
    for o in pb.ofertas(sc):
        if o.get("storeParam") != "mercado-livre":
            continue
        u = pb.link_da_loja(o["offerId"], o.get("storeDomain", ""))
        r = pb.s.get(u, allow_redirects=True, timeout=20)
        t = r.text
        print("\n===", o["offerTitle"][:60], "R$", o["offerPrice"], "| status", r.status_code, "len", len(t), "| final", r.url[:60])
        print("MLB ids:", list(dict.fromkeys(re.findall(r"MLB-?\d{6,}", t)))[:10])
        for pat in (r'"permalink":"([^"]+)"', r'"url":"(https?:[^"]*mercadoliv[^"]*)"', r'(https?:\\?/\\?/(?:www|produto|articulo)\.mercadoliv[^"\s<>]*MLB[^"\s<>]*)',
                    r'"item_id":"([^"]+)"', r'"id":"(MLB\d+)"', r'"product_id":"([^"]+)"', r'"price":\{?[^}]{0,80}', r'"title":"([^"]{10,90})"'):
            mm = list(dict.fromkeys(re.findall(pat, t)))
            if mm: print("  ", pat[:30], "→", [x[:160] for x in mm[:4]])
        i = t.find("MLB")
        if i > 0: print("  CTX:", t[max(0,i-300):i+300].replace("\n"," "))
        n += 1
        break
