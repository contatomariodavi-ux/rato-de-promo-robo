"""Troca o link da oferta pelo link de afiliado do Rato de Promo.

- Amazon: automático (tag de associado no link limpo do produto).
- Shopee: automático se a API de afiliados estiver liberada (APP ID + SECRET).
- Mercado Livre: automático. O ML não tem API de link de afiliado, mas o link
  dele carrega o teu matt_tool e matt_word; o robô descobre os dois abrindo o
  teu link genérico (config.yaml › link_padrao) e cola no link de cada produto.
  Se não conseguir, volta pro jeito manual (botão pra você gerar no app).
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl, quote_plus, unquote, urlencode, urljoin, urlsplit, urlunsplit

import requests

_ASIN = re.compile(r"/(?:dp|gp/product|gp/aw/d|product)/([A-Z0-9]{10})(?:[/?]|$)")
SHOPEE_API = "https://open-api.affiliate.shopee.com.br/graphql"


@dataclass
class Link:
    url: str | None          # link de afiliado pronto (None = precisa gerar na mão)
    abrir: str | None = None  # link pra você abrir o produto e gerar o seu
    manual: bool = False


def link_amazon(url: str, tag: str | None) -> Link:
    m = _ASIN.search(url or "")
    if not m:
        return Link(None, url, manual=True)
    limpo = f"https://www.amazon.com.br/dp/{m.group(1)}"
    if not tag:
        return Link(None, limpo, manual=True)
    return Link(f"{limpo}?tag={tag}")


def link_shopee(url: str, app_id: str | None, secret: str | None) -> Link:
    if not (app_id and secret and url):
        return Link(None, url, manual=True)
    url_seguro = url.replace("\\", "").replace('"', "")
    consulta = (
        'mutation{generateShortLink(input:{originUrl:"%s",subIds:["ratodepromo"]}){shortLink}}'
        % url_seguro
    )
    corpo = json.dumps({"query": consulta}, separators=(",", ":"))
    ts = str(int(time.time()))
    assinatura = hashlib.sha256(f"{app_id}{ts}{corpo}{secret}".encode()).hexdigest()
    cab = {
        "Content-Type": "application/json",
        "Authorization": f"SHA256 Credential={app_id}, Timestamp={ts}, Signature={assinatura}",
    }
    try:
        r = requests.post(SHOPEE_API, data=corpo, headers=cab, timeout=20)
        dados = r.json()
        curto = (((dados or {}).get("data") or {}).get("generateShortLink") or {}).get("shortLink")
        if curto:
            return Link(curto)
        print(f"  ! Shopee não gerou link: {str(dados)[:200]}")
    except (requests.RequestException, ValueError) as e:
        print(f"  ! erro na API da Shopee: {e}")
    return Link(None, url, manual=True)


# Parâmetros do link do ML que dizem QUAL anúncio/variação abrir (o resto é rastreio e sai).
_ML_MANTER = ("pdp_filters", "item_id", "variation", "attributes", "quantity")
_ML_PRODUTO = re.compile(r"MLB-?\d{6,}", re.I)
ENCURTADORES = ("amzn.to", "a.co/", "meli.la", "mercadolivre.com/sec/", "mercadolibre.com/sec/")


def matt_da_url(url: str | None) -> dict | None:
    """Pega matt_tool e matt_word de uma URL do ML (na query ou depois do #)."""
    if not url:
        return None
    partes = urlsplit(url)
    achados = dict(parse_qsl(partes.query)) | dict(parse_qsl(partes.fragment))
    tool, word = (achados.get("matt_tool") or "").strip(), (achados.get("matt_word") or "").strip()
    if tool and word:
        return {"matt_tool": tool, "matt_word": word}
    return None


def descobrir_matt_ml(link_padrao: str | None, sessao=None, saltos: int = 6) -> dict | None:
    """Abre o teu link de afiliado do ML (meli.la/...) e segue os redirecionamentos até achar o matt."""
    if not link_padrao:
        return None
    sessao = sessao or requests.Session()
    url = link_padrao
    for _ in range(saltos):
        achou = matt_da_url(url)
        if achou:
            return achou
        try:
            r = sessao.get(url, allow_redirects=False, timeout=20)
        except requests.RequestException as e:
            print(f"  ! não consegui abrir o link do ML: {e}")
            return None
        destino = r.headers.get("Location")
        if not destino:
            # alguns encurtadores redirecionam pelo HTML
            m = re.search(r"matt_tool=(\w+)[^\"'<>\s]*?matt_word=([\w.-]+)|matt_word=([\w.-]+)[^\"'<>\s]*?matt_tool=(\w+)",
                          r.text or "")
            if m:
                tool = m.group(1) or m.group(4)
                word = m.group(2) or m.group(3)
                return {"matt_tool": tool, "matt_word": word}
            return None
        url = urljoin(url, destino)
    return matt_da_url(url)


_DEEPLINK = re.compile(r"adj\.st/[^\"\s<>]*?[?&]url=([^\"&\s<>]+)")
_TITULO_OG = re.compile(r'og:title" content="([^"]+)"')
_PRECO = re.compile(r"\s-\s*R\$\s?([\d.]+(?:,\d{1,2})?)\s*$")
_PALAVRA = re.compile(r"[a-z0-9]{3,}")
_VAZIAS = {"com", "sem", "para", "por", "the", "and", "original", "unidade", "unidades", "sabor"}


def _palavras(texto: str) -> set[str]:
    import unicodedata
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return {w for w in _PALAVRA.findall(t) if w not in _VAZIAS}


def parecidos(a: str, b: str) -> float:
    """Quanto do nome `a` aparece no nome `b` (0 a 1)."""
    pa = _palavras(a)
    return len(pa & _palavras(b)) / len(pa) if pa else 0.0


def ler_pagina_social_ml(html: str) -> tuple[str | None, float | None, str]:
    """A página /social/... do ML (link de afiliado de quem postou a oferta) traz o produto principal
    e várias recomendações. Devolve (link_do_produto_principal, preco_atual, nome); o link só vem se o
    endereço bater com o nome do produto da página (senão é recomendação, e o robô não arrisca)."""
    t = (html or "").replace("\\u002F", "/").replace("\\u0026", "&").replace("&amp;", "&")
    titulo, preco = "", None
    m = _TITULO_OG.search(t)
    if m:
        titulo = m.group(1)
        p = _PRECO.search(titulo)
        if p:
            try:
                preco = float(p.group(1).replace(".", "").replace(",", "."))
            except ValueError:
                preco = None
            titulo = titulo[:p.start()]
    alvo = _palavras(titulo)
    melhor, nota_melhor = None, 0.0
    for bruto in dict.fromkeys(_DEEPLINK.findall(t)):
        url = unquote(bruto)
        if not eh_produto_ml(url) or not alvo:
            continue
        nota = len(alvo & _palavras(urlsplit(url).path.replace("-", " "))) / len(alvo)
        if nota > nota_melhor:
            melhor, nota_melhor = url, nota
    return (melhor if nota_melhor >= 0.5 else None), preco, titulo.strip()


def eh_produto_ml(url: str | None) -> bool:
    if not url:
        return False
    partes = urlsplit(url)
    host = partes.netloc.lower()
    if not ("mercadolivre" in host or "mercadolibre" in host):
        return False
    if "/social/" in partes.path or "/sec/" in partes.path:
        return False
    return bool(_ML_PRODUTO.search(partes.path) or _ML_PRODUTO.search(partes.query))


def montar_link_ml(url: str, matt: dict) -> str:
    """Link limpo do produto (sem o rastreio de quem postou) com o nosso matt_tool/matt_word."""
    partes = urlsplit(url)
    manter = [(k, v) for k, v in parse_qsl(partes.query) if k in _ML_MANTER]
    manter += [("matt_tool", matt["matt_tool"]), ("matt_word", matt["matt_word"])]
    return urlunsplit((partes.scheme or "https", partes.netloc, partes.path, urlencode(manter), ""))


def link_mercado_livre(url_oferta: str | None, titulo: str, matt: dict | None = None) -> Link:
    if matt and eh_produto_ml(url_oferta):
        return Link(montar_link_ml(url_oferta, matt))
    busca = "https://lista.mercadolivre.com.br/" + quote_plus(titulo[:60]).replace("+", "-")
    return Link(None, url_oferta or busca, manual=True)


def gerar(loja: str, url_saida: str | None, titulo: str, segredos: dict, matt_ml: dict | None = None) -> Link:
    if loja == "amazon":
        return link_amazon(url_saida or "", segredos.get("AMAZON_TAG"))
    if loja == "shopee":
        return link_shopee(url_saida or "", segredos.get("SHOPEE_APP_ID"), segredos.get("SHOPEE_SECRET"))
    if loja == "mercado-livre":
        return link_mercado_livre(url_saida, titulo, matt_ml)
    return Link(None, url_saida, manual=True)
