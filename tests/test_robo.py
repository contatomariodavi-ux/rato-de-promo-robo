from pathlib import Path

import pytest
import yaml

from robo import afiliados, analise, posts
from robo.analise import Avaliacao
from robo.main import escolher, oferta_acabou

CFG = yaml.safe_load((Path(__file__).resolve().parent.parent / "config.yaml").read_text(encoding="utf-8"))


def oferta(titulo, preco, antigo=0, loja="mercado-livre", status="APPROVED", likes=1, desc=0, oid=1):
    return {
        "offerId": oid, "offerTitle": titulo, "offerPrice": preco, "offerOldPrice": antigo,
        "storeParam": loja, "offerStatusName": status, "offerLikes": likes,
        "offerDiscontPercentage": desc, "ratings": {}, "offerSlug": f"x-{oid}",
    }


def det(minimo, maximo, verificado=True):
    return {"referencePrices": {"minPrice": minimo, "maxPrice": maximo},
            "storeMarketplace": {"isMarketplaceVerified": verificado}}


@pytest.mark.parametrize("titulo,gramas", [
    ("Creatina Monohidratada 1kg Max Titanium", 1000),
    ("Kit 2 Creatina 300g Growth", 600),
    ("Kit com 3 Creatina Dux 250g", 750),
    ("Whey Protein Gold Standard 2lbs", 907.2),
    ("Creatina 1,2kg Integralmedica", 1200),
    ("Whey 5g por dose 900g Dux", 900),
    ("Creatina Soldiers Nutrition 1200g", 1200),
    ("2x Creatina 500g Probiótica", 1000),
    ("Whey Protein sem peso no título", None),
])
def test_peso(titulo, gramas):
    assert analise.peso_total_gramas(titulo) == (pytest.approx(gramas) if gramas else None)


def test_creatina_boa_passa_com_preco_por_dose():
    av = analise.avaliar(oferta("Creatina Monohidratada 1kg Max Titanium", 79.0), det(78, 140), "suplementos", CFG)
    assert av.aprovada, av.rejeitada
    assert av.tipo == "creatina"
    assert av.preco_dose == pytest.approx(79 / (1000 / 3))
    assert av.destaque == "Uma das doses mais baratas do mercado"


def test_creatina_cara_reprovada():
    av = analise.avaliar(oferta("Creatina Max Titanium 300g", 59.9), det(55, 90), "suplementos", CFG)
    assert not av.aprovada and "dose cara" in av.rejeitada


def test_marca_desconhecida_reprovada():
    av = analise.avaliar(oferta("Creatina Pura Marca Qualquer 1kg", 49.0), det(49, 90), "suplementos", CFG)
    assert not av.aprovada and "marca" in av.rejeitada


def test_barrinha_de_whey_reprovada():
    av = analise.triagem(oferta("Whey Protein Bold Barra 12 un 60g", 48), "suplementos", CFG)
    assert not av.aprovada


def test_caro_perto_do_historico_reprovado():
    av = analise.avaliar(oferta("Pré-Treino Growth 300g", 125), det(70, 130), "suplementos", CFG)
    assert not av.aprovada and "histórico" in av.rejeitada


def test_regua_de_5_por_cento():
    # 3% abaixo do maior preço e longe do menor: não passa
    fraco = analise.avaliar(oferta("Tênis Asics Gel-Excite 10", 388), det(300, 400), "fitness", CFG)
    assert not fraco.aprovada and "desconto" in fraco.rejeitada
    # 6% de desconto: passa
    ok = analise.avaliar(oferta("Tênis Asics Gel-Excite 10", 376), det(300, 400), "fitness", CFG)
    assert ok.aprovada, ok.rejeitada
    # desconto anunciado de 5% sem histórico: passa
    sem = analise.avaliar(oferta("Smartwatch Amazfit Bip 6", 474, desc=5), {}, "academia", CFG)
    assert sem.aprovada, sem.rejeitada


def test_vendedor_nao_verificado_so_barra_suplemento():
    relogio = analise.avaliar(oferta("Smartband Xiaomi Band 9 Active", 158, desc=20),
                              det(150, 250, verificado=False), "academia", CFG)
    assert relogio.aprovada, relogio.rejeitada


def test_vendedor_nao_verificado_reprovado():
    av = analise.avaliar(oferta("Creatina Monohidratada 1kg Dux", 79.0), det(79, 150, verificado=False),
                         "suplementos", CFG)
    assert not av.aprovada and "vendedor" in av.rejeitada


def test_tenis_bom_passa_e_chinelo_nao():
    ok = analise.avaliar(oferta("Tênis Nike Revolution 7 Masculino", 199.0), det(195, 399), "fitness", CFG)
    assert ok.aprovada, ok.rejeitada
    assert ok.destaque == "Pertinho do menor preço já registrado"
    ruim = analise.triagem(oferta("Chinelo Nike Victori One", 99.0), "fitness", CFG)
    assert not ruim.aprovada


def test_creatina_com_dose_boa_passa_mesmo_acima_do_menor_historico():
    # caso real de 03/12: Dark Lab 1kg a R$ 55,19, já tinha sido R$ 43 um dia
    av = analise.avaliar(oferta("Creatina Monohidratada 1kg 100% Pura - Dark Lab", 55.19), det(43, 120),
                         "suplementos", CFG)
    assert av.aprovada, av.rejeitada


def test_whey_em_preco_bom_passa():
    av = analise.avaliar(oferta("Whey Protein Concentrado 900g Max Titanium", 129.9), det(99, 189),
                         "suplementos", CFG)
    assert av.aprovada, av.rejeitada


def test_fitness_sem_historico_precisa_de_desconto():
    fraco = analise.avaliar(oferta("Legging Live! Fit", 99, desc=3), {}, "fitness", CFG)
    assert not fraco.aprovada
    medio = analise.avaliar(oferta("Tenis Nike Run Defy Feminino", 263.15, desc=25), {}, "fitness", CFG)
    assert medio.aprovada, medio.rejeitada
    forte = analise.avaliar(oferta("Legging Live! Fit", 99, desc=55, likes=5, status="TOP_OFFER"), {}, "fitness", CFG)
    assert forte.aprovada, forte.rejeitada


def test_preco_antigo_inflado_nao_aparece():
    o = oferta("x", 78.9, antigo=299.9)
    assert analise.preco_antigo_confiavel(o, det(78, 140)) is None
    o2 = oferta("x", 100, antigo=139)
    assert analise.preco_antigo_confiavel(o2, det(95, 140)) == 139


def _av(grupo, nota):
    return Avaliacao(grupo=grupo, tipo="x", nota=nota)


def test_mix_50_30_20_e_limite_shopee():
    aprovados = []
    for i in range(10):
        aprovados.append((_av("suplementos", 90 - i), oferta(f"sup {i}", 10, oid=i), {}))
        aprovados.append((_av("fitness", 95 - i), oferta(f"fit {i}", 10, oid=100 + i), {}))
        aprovados.append((_av("academia", 99 - i), oferta(f"acad {i}", 10, oid=200 + i), {}))
    dia = {"total": 0, "suplementos": 0, "fitness": 0, "academia": 0, "shopee": 0, "cupons": 0}
    esc = escolher(aprovados, dia, CFG, 10)
    grupos = [e[0].grupo for e in esc]
    assert (grupos.count("suplementos"), grupos.count("fitness"), grupos.count("academia")) == (5, 3, 2)
    # sem nada de academia, os outros ocupam a vaga
    sem_acad = [a for a in aprovados if a[0].grupo != "academia"]
    grupos = [e[0].grupo for e in escolher(sem_acad, dict(dia), CFG, 10)]
    assert len(grupos) == 10 and grupos.count("suplementos") >= 5

    so_shopee = [(_av("suplementos", 90 - i), oferta(f"s {i}", 10, loja="shopee", oid=i), {}) for i in range(10)]
    esc = escolher(so_shopee, dict(dia), CFG, 10)
    assert len(esc) <= 4  # no máximo ~30% do dia


def test_post_whatsapp_formatado():
    t = posts.montar_oferta({
        "titulo": "Creatina Monohidratada 1kg Max Titanium", "preco": 79.0, "antigo": 129.9,
        "preco_dose": 0.237, "dose_g": 3, "cupom": "RATO10", "destaque": "Menor preço já registrado",
        "loja": "Amazon", "vendedor": None, "link": "https://www.amazon.com.br/dp/B000000000?tag=rato-20",
    })
    wa = t["whatsapp"]
    assert "~R$ 129,90~ por *R$ 79,00*" in wa
    assert "💪 R$ 0,24 a dose" in wa
    assert "Preço e estoque" not in wa
    assert "🏷️ Usa o cupom *RATO10* no carrinho" in wa
    assert wa.startswith("🐀 *")
    assert "<s>R$ 129,90</s>" in t["telegram"]
    assert posts.link_whatsapp(wa).startswith("https://wa.me/?text=%F0%9F%90%80")


def test_esgotado():
    t = posts.montar_esgotado("Creatina 1kg", "RATO10")
    assert t["whatsapp"].startswith("❌ *CUPOM ESGOTADO!*")
    assert "<b>RATO10</b>" in t["telegram"]
    t2 = posts.montar_esgotado("Creatina 1kg", None)
    assert "OFERTA ESGOTADA" in t2["whatsapp"]


def test_link_amazon_troca_tag():
    l = afiliados.link_amazon("https://www.amazon.com.br/dp/B0GTRNTYDH?tag=promobit-m-20", "ratodepromo-20")
    assert l.url == "https://www.amazon.com.br/dp/B0GTRNTYDH?tag=ratodepromo-20" and not l.manual
    sem_tag = afiliados.link_amazon("https://www.amazon.com.br/dp/B0GTRNTYDH", None)
    assert sem_tag.manual


def test_datas_e_status():
    d = posts.ler_data("2026-12-17T23:59:59-0300")
    assert d.utcoffset().total_seconds() == -3 * 3600
    assert oferta_acabou(404, None)
    assert oferta_acabou(200, {"offerStatusName": "EXPIRED"})
    assert not oferta_acabou(200, {"offerStatusName": "TOP_OFFER"})


def test_aviso_de_esgotado(capsys):
    from datetime import datetime, timedelta
    from robo.main import TZ, conferir_esgotados
    from robo.telegram import Telegram

    class PBFalso:
        def detalhes(self, slug):
            return (404, None) if slug == "sumiu" else (200, {"offerStatusName": "APPROVED"})

        def cupons(self, loja):
            return []

    agora = datetime.now(TZ)
    estado = {
        "postados": {
            "1": {"titulo": "Creatina 1kg Dux", "slug": "sumiu", "cupom": "RATO10",
                  "quando": (agora - timedelta(hours=2)).isoformat(), "msg_grupo": 55, "foto": True, "texto_tg": "x"},
            "2": {"titulo": "Whey 900g Growth", "slug": "ativa", "cupom": None,
                  "quando": (agora - timedelta(hours=2)).isoformat(), "msg_grupo": 56, "foto": True, "texto_tg": "y"},
        },
        "cupons": {
            "9": {"id": "9", "titulo": "30% em Esportes", "cupom": "MELI30", "loja_param": "mercado-livre",
                  "ate": (agora - timedelta(minutes=5)).isoformat(), "quando": (agora - timedelta(days=1)).isoformat(),
                  "msg_grupo": None, "texto_tg": "z"},
        },
    }
    conferir_esgotados(PBFalso(), Telegram(None, teste=True), estado, CFG, agora, "ADMIN", "GRUPO")
    assert estado["postados"]["1"]["esgotado"] is True
    assert not estado["postados"]["2"].get("esgotado")
    assert estado["cupons"]["9"]["esgotado"] is True
    saida = capsys.readouterr().out
    assert "editMessageCaption" in saida and "CUPOM ESGOTADO" in saida


def test_titulo_arrumado():
    t = posts.montar_oferta({"titulo": "creatina monohidratada soldiers nutrition 1200g", "preco": 86.35,
                             "loja": "Amazon", "link": None})
    assert "\n*Creatina Monohidratada Soldiers Nutrition 1,2kg*\n" in t["whatsapp"]
    assert t["whatsapp"].endswith("👉 COLE_SEU_LINK_AQUI")
    t2 = posts.montar_oferta({"titulo": "Whey Protein Gold Standard 100% 2,27kg - Optimum Nutrition", "preco": 300,
                              "loja": "Amazon", "link": "x"})
    assert "*Whey Protein Gold Standard 100% 2,27kg - Optimum Nutrition*" in t2["whatsapp"]


def test_termometro_so_chama_pra_comprar(capsys):
    from datetime import datetime
    from robo.main import TZ, postar_termometro, registrar_termometro
    from robo.telegram import Telegram

    agora = datetime(2026, 11, 18, 12, 30, tzinfo=TZ)
    estado = {}
    registrar_termometro(estado, oferta("Creatina Monohidratada 1kg Max Titanium", 189.9, loja="amazon"), CFG, agora)
    registrar_termometro(estado, oferta("Creatina Monohidratada 1kg Growth", 179.9, loja="amazon"), CFG, agora)
    registrar_termometro(estado, oferta("Whey Protein Concentrado 900g Dux", 99.0, loja="mercado-livre"), CFG, agora)
    registrar_termometro(estado, oferta("Creatina Marca Desconhecida 1kg", 40.0, loja="amazon"), CFG, agora)
    dia = estado["termometro"]["2026-11-18"]
    assert dia["creatina"]["dose"] == pytest.approx(179.9 / (1000 / 3), abs=1e-3)  # a desconhecida não conta
    postar_termometro(Telegram(None, teste=True), estado, CFG, agora, "ADMIN", "GRUPO")
    saida = capsys.readouterr().out
    assert "Tá barato, pode comprar!" in saida  # whey barato aparece
    assert "Creatina" not in saida  # creatina cara fica de fora
    for proibido in ("não compra", "segura a carteira", "Tá cara"):
        assert proibido not in saida
    assert estado["termometro_postado"] == "2026-11-18"
    postar_termometro(Telegram(None, teste=True), estado, CFG, agora, "ADMIN", "GRUPO")  # não repete no dia
    de_novo = capsys.readouterr().out
    assert "Termômetro" not in de_novo and "encher o pote" not in de_novo

    assert posts.montar_termometro({"creatina": {"dose": 0.60}, "whey": {"dose": 7.0}}, CFG) is None
    meio = posts.montar_termometro({"creatina": {"dose": 0.38}}, CFG)["whatsapp"]
    assert "Preço bom" in meio and "a sua" in meio


def test_academia_sem_lista_de_marca():
    ok = analise.avaliar(oferta("Luva de Academia Musculação Couro com Munhequeira", 39.9), det(39, 89), "academia", CFG)
    assert ok.aprovada, ok.rejeitada
    fora = analise.triagem(oferta("Fone de Ouvido Bluetooth", 99.0), "academia", CFG)
    assert not fora.aprovada
    caro = analise.avaliar(oferta("Kettlebell 12kg Emborrachado", 199.0), det(120, 210), "academia", CFG)
    assert not caro.aprovada and "histórico" in caro.rejeitada


def test_cupom_afiliado_e_anuncio():
    from robo.main import cupom_afiliado
    cfg = dict(CFG, cupons_afiliado=[
        {"codigo": "VELHO", "loja": "mercado-livre", "ate": "2020-01-01"},
        {"codigo": "MLSAUDE", "loja": "mercado-livre", "palavras": ["whey", "creatina"]},
    ])
    assert cupom_afiliado(oferta("Creatina 1kg Dux", 80), cfg) == "MLSAUDE"
    assert cupom_afiliado(oferta("Tênis Nike", 200), cfg) is None
    assert cupom_afiliado(oferta("Creatina 1kg Dux", 80, loja="amazon"), cfg) is None
    t = posts.montar_oferta({"titulo": "Creatina 1kg Dux", "preco": 80, "cupom": "MLSAUDE", "loja": "Mercado Livre",
                             "link": None, "anuncio": True})
    assert t["whatsapp"].endswith("_Anúncio_") and t["telegram"].endswith("<i>Anúncio</i>")


def test_cupom_ml_automatico_por_grupo():
    from datetime import datetime
    from robo.main import TZ, cupons_ml_por_grupo

    class PBFalso:
        def cupons(self, loja):
            return [
                {"couponCode": "POUPAAGORA25", "couponStatusName": "APPROVED", "couponDiscountShort": "25% OFF",
                 "couponTitle": "Cupom Mercado Livre: 25% OFF em Casa, Saúde e mais", "couponUntil": "2026-12-17T23:59:59-0300"},
                {"couponCode": "MELIVIP25", "couponStatusName": "APPROVED", "couponDiscountShort": "25% OFF",
                 "couponTitle": "25% OFF em Casa, Esportes e mais", "couponUntil": None},
                {"couponCode": "MELIPROMOBIT", "couponStatusName": "APPROVED", "couponDiscountShort": "40% OFF",
                 "couponTitle": "Cupom exclusivo Saúde", "couponUntil": None},
                {"couponCode": "VENCIDO", "couponStatusName": "APPROVED", "couponDiscountShort": "50% OFF",
                 "couponTitle": "50% em Saúde", "couponUntil": "2026-01-01T00:00:00-0300"},
            ]

    mapa = cupons_ml_por_grupo(PBFalso(), CFG, datetime(2026, 11, 18, 10, tzinfo=TZ))
    assert mapa == {"suplementos": "POUPAAGORA25", "fitness": "MELIVIP25", "academia": "MELIVIP25"}
    t = posts.montar_oferta({"titulo": "Creatina 1kg Dux", "preco": 80, "cupom": "POUPAAGORA25", "cupom_teste": True,
                             "loja": "Mercado Livre", "link": None})
    assert "Testa o cupom *POUPAAGORA25* no carrinho" in t["whatsapp"]


def test_link_ml_automatico():
    matt = afiliados.matt_da_url(
        "https://www.mercadolivre.com.br/social/ratodepromo?matt_word=ratodepromo&matt_tool=12345678&forceInApp=true&ref=abc")
    assert matt == {"matt_tool": "12345678", "matt_word": "ratodepromo"}
    url = ("https://www.mercadolivre.com.br/creatina-dark-lab-1kg/p/MLB19615440"
           "?pdp_filters=item_id%3AMLB3456789012&matt_tool=999&matt_word=promobit&tracking_id=xyz#polycard_client=x")
    link = afiliados.gerar("mercado-livre", url, "Creatina Dark Lab", {}, matt)
    assert not link.manual
    assert link.url == ("https://www.mercadolivre.com.br/creatina-dark-lab-1kg/p/MLB19615440"
                        "?pdp_filters=item_id%3AMLB3456789012&matt_tool=12345678&matt_word=ratodepromo")
    anuncio = afiliados.gerar("mercado-livre", "https://produto.mercadolivre.com.br/MLB-4212345678-tenis-nike-_JM",
                              "Tenis", {}, matt)
    assert anuncio.url.endswith("MLB-4212345678-tenis-nike-_JM?matt_tool=12345678&matt_word=ratodepromo")
    # sem matt ou sem link de produto: continua manual
    assert afiliados.gerar("mercado-livre", url, "x", {}, None).manual
    assert afiliados.gerar("mercado-livre", "https://www.mercadolivre.com.br/social/promobit?x=1", "x", {}, matt).manual


def test_pagina_social_do_ml():
    rec = ('"url":"https:\\u002F\\u002Fddnf.adj.st\\u002Fwebview\\u002F?adj_t=y&url=https%3A%2F%2Fwww.mercadolivre.com.br'
           '%2Fkappa-zenit-masculino-k135-padrao%2Fp%2FMLB81297504&adj_t=x"')
    principal = ('"url":"https:\\u002F\\u002Fddnf.adj.st\\u002Fwebview\\u002F?adj_campaign=social&url=https%3A%2F%2F'
                 'produto.mercadolivre.com.br%2FMLB-5396847010-tnis-moleca-napa-sardenha-casual-feminino-_JM'
                 '%3Fmatt_tool%3D76706625%26matt_word%3Dpromobit&adj_t=x"')
    og = '<meta property="og:title" content="Tênis Moleca Napa Sardenha Casual Feminino - R$ 1.056,42"/>'
    url, preco, nome = afiliados.ler_pagina_social_ml(og + rec + principal)
    assert nome == "Tênis Moleca Napa Sardenha Casual Feminino"
    assert preco == 1056.42
    assert url.startswith("https://produto.mercadolivre.com.br/MLB-5396847010")
    link = afiliados.gerar("mercado-livre", url, "x", {}, {"matt_tool": "33947032", "matt_word": "mariodavisaraiva"})
    assert link.url == ("https://produto.mercadolivre.com.br/MLB-5396847010-tnis-moleca-napa-sardenha-casual-feminino-_JM"
                        "?matt_tool=33947032&matt_word=mariodavisaraiva")
    # só recomendação de outro produto: não arrisca
    assert afiliados.ler_pagina_social_ml(og + rec)[:2] == (None, 1056.42)
    assert afiliados.ler_pagina_social_ml("<html></html>") == (None, None, "")
    # oferta do Promobit com link de outro produto
    assert afiliados.parecidos("Tênis Feminino Turnaround adidas Bege Liso 36 Br", "Kappa Zenit Masculino K135 Padrão") < 0.4
    assert afiliados.parecidos("Tênis Moleca Napa Sardenha Casual", nome) >= 0.4
