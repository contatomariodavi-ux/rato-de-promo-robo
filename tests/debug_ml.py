import re, sys, json
sys.path.insert(0, ".")
import requests
from robo.promobit import Promobit
pb = Promobit(pausa=0.3)
for o in pb.ofertas("creatina"):
    if o.get("storeParam") == "mercado-livre":
        st, det = pb.detalhes(o["offerSlug"])
        print("aliasUrl:", (det or {}).get("aliasUrl"), "| instr:", str((det or {}).get("offerInstructions"))[:200])
        u = pb.link_da_loja(o["offerId"], o.get("storeDomain", ""))
        r = pb.s.get(u, allow_redirects=True, timeout=20)
        print("SOCIAL HTML:", r.text[:1200])
        break
DESK = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
        "Accept-Language": "pt-BR,pt;q=0.9", "Accept": "text/html,application/xhtml+xml"}
for url in ("https://lista.mercadolivre.com.br/creatina_Discount_5-100_NoIndex_True",
            "https://lista.mercadolivre.com.br/tenis-corrida",
            "https://www.mercadolivre.com.br/ofertas?category=MLB1276",
            "https://www.mercadolivre.com.br/ofertas"):
    try:
        r = requests.get(url, headers=DESK, timeout=25)
    except Exception as e:
        print(url, "ERRO", e); continue
    t = r.text
    print("\n###", url, r.status_code, len(t), r.url[:120])
    links = list(dict.fromkeys(re.findall(r'https://(?:www|produto)\.mercadolivre\.com\.br/[^"\\ <>]*?MLB-?\d{6,}[^"\\ <>#]*', t)))
    print("links:", len(links)); [print("  ", l[:170]) for l in links[:4]]
    print("price markers:", t.count("andes-money-amount__fraction"), "poly:", t.count("poly-card"), "discount:", len(re.findall(r"\d+% OFF", t)))
    i = t.find("poly-card")
    if i > 0: print("SAMPLE:", re.sub(r"\s+", " ", t[i:i+2500])[:2500])
    if r.status_code != 200 or not links: print("HEAD:", re.sub(r"\s+", " ", t[:600]))
