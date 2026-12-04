import json, re, sys
sys.path.insert(0, ".")
from robo.promobit import Promobit
pb = Promobit(pausa=0.3)
achou = 0
for sc in ("calcados", "creatina", "smartwatch-smartband"):
    for o in pb.ofertas(sc):
        if o.get("storeParam") != "mercado-livre":
            continue
        print("=== ", o["offerTitle"][:60])
        print("offer keys:", sorted(o.keys()))
        st, det = pb.detalhes(o["offerSlug"])
        d = json.dumps(det or {}, ensure_ascii=False)
        print("det keys:", sorted((det or {}).keys()))
        for m in set(re.findall(r'https?://[^"\\ ]*(?:mercadoliv|mercadolib|meli)[^"\\ ]*', d))[:8] if False else list(set(re.findall(r'https?://[^"\\ ]*(?:mercadoliv|mercadolib|meli)[^"\\ ]*', d)))[:8]:
            print("  det url:", m[:200])
        print("  MLB in det:", list(set(re.findall(r"MLB-?\d{6,}", d)))[:5])
        for k in ("offerLink", "offerUrl", "storeLink", "link", "url", "offerStoreUrl"):
            if (det or {}).get(k): print("  det", k, str(det[k])[:200])
        u = pb.link_da_loja(o["offerId"], o.get("storeDomain", ""))
        print("  saida:", (u or "")[:220])
        if u:
            r = pb.s.get(u, allow_redirects=False, timeout=20)
            print("  social status", r.status_code, "loc", (r.headers.get("Location") or "")[:200])
            t = r.text or ""
            print("  len", len(t), "MLB:", list(dict.fromkeys(re.findall(r"MLB-?\d{6,}", t)))[:8])
            for pat in (r'"permalink":"([^"]+)"', r'<link rel="canonical" href="([^"]+)"', r'og:url" content="([^"]+)"',
                        r'(https://(?:www|produto)\.mercadolivre\.com\.br/[^"\\ <>]*MLB[^"\\ <>]*)'):
                mm = re.findall(pat, t)
                if mm: print("  ", pat[:25], [x[:180] for x in mm[:3]])
            r2 = pb.s.get(u, allow_redirects=True, timeout=20)
            print("  final:", r2.url[:220], r2.status_code)
        achou += 1
        if achou >= 3: sys.exit(0)
        break
