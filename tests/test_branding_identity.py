"""Testes automatizados de identidade visual EcoBi_LP, tokens, logo institucional e contraste WCAG 2.1 AA."""

from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Dict, Tuple

from fastapi.testclient import TestClient
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
TOKENS_PATH = ROOT / "frontend" / "tokens.css"
STYLES_PATH = ROOT / "frontend" / "styles.css"
INDEX_PATH = ROOT / "frontend" / "index.html"
APP_JS_PATH = ROOT / "frontend" / "app.js"
ONBOARDING_JS_PATH = ROOT / "frontend" / "onboarding.js"
LOGO_PATH = ROOT / "frontend" / "assets" / "branding" / "ecobi-logo.png"
FAVICON_PATH = ROOT / "frontend" / "favicon.svg"


def _extract_css_block(css: str, header_pattern: str) -> str:
    match = re.search(header_pattern, css)
    assert match is not None, f"Bloco CSS não encontrado para padrão: {header_pattern}"
    start = match.end()
    depth = 1
    idx = start
    while idx < len(css) and depth > 0:
        if css[idx] == "{":
            depth += 1
        elif css[idx] == "}":
            depth -= 1
        idx += 1
    return css[start : idx - 1]


def _parse_css_tokens(block: str) -> Dict[str, str]:
    return {
        m.group(1): m.group(2).strip()
        for m in re.finditer(r"(--[a-z0-9-]+)\s*:\s*([^;]+);", block, re.IGNORECASE)
    }


def _resolve_token(value: str, tokens: Dict[str, str], depth: int = 0) -> str:
    if depth > 6:
        return value
    m = re.fullmatch(r"var\((--[a-z0-9-]+)\)", value.strip(), re.IGNORECASE)
    if m and m.group(1) in tokens:
        return _resolve_token(tokens[m.group(1)], tokens, depth + 1)
    return value.strip()


def _parse_color(value: str) -> Tuple[float, float, float, float]:
    val = value.strip()
    m_hex = re.fullmatch(r"#([0-9a-f]{6})", val, re.IGNORECASE)
    if m_hex:
        h = m_hex.group(1)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0)
    m_rgb = re.fullmatch(
        r"rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)(?:\s*,\s*([\d.]+))?\s*\)",
        val,
        re.IGNORECASE,
    )
    if m_rgb:
        return (
            float(m_rgb.group(1)),
            float(m_rgb.group(2)),
            float(m_rgb.group(3)),
            float(m_rgb.group(4)) if m_rgb.group(4) is not None else 1.0,
        )
    raise AssertionError(f"Cor não suportada: {value}")


def _composite_over(fg: Tuple[float, float, float, float], bg: Tuple[float, float, float, float]) -> Tuple[float, float, float, float]:
    a = fg[3]
    return (
        fg[0] * a + bg[0] * (1.0 - a),
        fg[1] * a + bg[1] * (1.0 - a),
        fg[2] * a + bg[2] * (1.0 - a),
        1.0,
    )


def _relative_luminance(rgb: Tuple[float, float, float, float]) -> float:
    def lin(c: float) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(rgb[0]) + 0.7152 * lin(rgb[1]) + 0.0722 * lin(rgb[2])


def _contrast_ratio(c1: str, c2: str) -> float:
    l1 = _relative_luminance(_parse_color(c1))
    l2 = _relative_luminance(_parse_color(c2))
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


def _extract_chart_palettes() -> Dict[str, Dict[str, str]]:
    js_text = APP_JS_PATH.read_text(encoding="utf-8")
    start = js_text.index("const CHART_THEME_PALETTES =")
    eq = js_text.index("{", start)
    depth = 0
    end = eq
    while end < len(js_text):
        if js_text[end] == "{":
            depth += 1
        elif js_text[end] == "}":
            depth -= 1
            if depth == 0:
                end += 1
                break
        end += 1
    raw = js_text[eq:end]
    json_like = re.sub(r"([{\s,])([a-zA-Z0-9_]+)\s*:", r'\1"\2":', raw)
    json_like = re.sub(r",\s*([}\]])", r"\1", json_like)
    return json.loads(json_like)


def test_official_logo_png_and_favicon_assets_are_served(client: TestClient) -> None:
    assert LOGO_PATH.exists(), "Logo oficial ecobi-logo.png deve existir em frontend/assets/branding/"
    with Image.open(LOGO_PATH) as img:
        assert img.size == (400, 400)
        assert img.mode == "RGBA"
        transparent_pixels = sum(1 for _, _, _, a in img.getdata() if a < 20)
        assert transparent_pixels > 10000, "A logo PNG deve preservar fundo transparente."

    resp_logo = client.get("/static/assets/branding/ecobi-logo.png")
    assert resp_logo.status_code == 200
    assert resp_logo.headers["content-type"] == "image/png"
    with Image.open(io.BytesIO(resp_logo.content)) as served_img:
        assert served_img.size == (400, 400)

    resp_fav = client.get("/static/favicon.svg")
    assert resp_fav.status_code == 200
    assert "image/svg+xml" in resp_fav.headers["content-type"]
    fav_text = resp_fav.text
    assert "data:image/png;base64," in fav_text
    assert "#A0EBA5" not in fav_text

    resp_tokens = client.get("/static/tokens.css")
    assert resp_tokens.status_code == 200
    assert "--bg-primary: #FFFFFF;" in resp_tokens.text


def test_brand_logo_typography_and_identity_are_wired_in_html_and_onboarding(client: TestClient) -> None:
    resp_html = client.get("/")
    assert resp_html.status_code == 200
    html = resp_html.text

    assert "EcoBI Intelligence" in html
    assert "/static/assets/branding/ecobi-logo.png" in html
    assert "/static/favicon.svg" in html
    assert "/static/tokens.css?v=" in html
    assert "/static/styles.css?v=" in html
    assert 'content="#396D3C"' in html
    assert "family=Fustat" in html
    assert "Inter+Tight" in html
    assert "JetBrains+Mono" in html

    assert 'id="btn-toggle-sidebar"' in html
    assert 'id="modal-session"' in html
    assert "privacy-seal" not in html
    assert "100% Local · Zero Cloud AI" not in html
    assert "Zero Cloud AI" not in html
    assert html.count("/static/assets/branding/ecobi-logo.png") >= 4

    onboarding = ONBOARDING_JS_PATH.read_text(encoding="utf-8")
    assert onboarding.count("/static/assets/branding/ecobi-logo.png") == 3
    assert 'class="eco-tour-progress"' in onboarding
    assert "Bem-vindo ao EcoBI Intelligence" in onboarding


def test_tokens_styles_and_chart_palettes_match_ecobi_lp_and_wcag_aa() -> None:
    tokens_css = TOKENS_PATH.read_text(encoding="utf-8")
    css = STYLES_PATH.read_text(encoding="utf-8")
    app_js = APP_JS_PATH.read_text(encoding="utf-8")

    # Nenhum token legado da antiga paleta deve permanecer ativo
    for stale in ("#193A33", "#111214", "#15171A", "#191B1E", "#25282D", "#F7F8F3", "#DCE5DB", "#101A16", "#14211B"):
        assert stale not in tokens_css, f"Cor legada {stale} presente em frontend/tokens.css"
        assert stale not in css, f"Cor legada {stale} presente em frontend/styles.css"
        assert stale not in app_js, f"Cor legada {stale} presente em frontend/app.js"

    # Contratos preservados para testes de overflow e onboarding
    assert "#view-quality #form-canonical-mapping .table-responsive { position: relative; }" in css
    assert ".table-responsive { overflow-x: auto;" in css
    assert ".eco-tour-panel {" in css and "height: 228px;" in css
    assert "object-fit: contain;" in css
    assert "var(--font-display)" in css
    assert "var(--font-body)" in css
    assert "var(--font-mono)" in css

    light_block = _extract_css_block(tokens_css, r":root,\s*html\[data-theme=\"light\"\],\s*\[data-theme=\"light\"\]\s*\{")
    dark_block = _extract_css_block(tokens_css, r"html\[data-theme=\"dark\"\],\s*\[data-theme=\"dark\"\]\s*\{")
    light = _parse_css_tokens(light_block)
    dark = _parse_css_tokens(dark_block)

    # Light Mode EcoBi_LP
    assert _resolve_token(light["--brand-gold"], light).upper() == "#F2C230"
    assert _resolve_token(light["--brand-green"], light).upper() == "#396D3C"
    assert _resolve_token(light["--bg-primary"], light).upper() == "#FFFFFF"
    assert _resolve_token(light["--bg-secondary"], light).upper() == "#F6F7F5"
    assert _resolve_token(light["--bg-elevated"], light).upper() == "#F1F3EF"
    assert _resolve_token(light["--bg-muted"], light).upper() == "#F4F6F3"
    assert _resolve_token(light["--text-primary"], light).upper() == "#122117"
    assert _resolve_token(light["--text-secondary"], light).upper() == "#4A594F"
    assert _resolve_token(light["--text-muted"], light).upper() == "#6E7D73"
    assert _resolve_token(light["--accent-primary"], light).upper() == "#396D3C"
    assert _resolve_token(light["--accent-primary-hover"], light).upper() == "#2E5931"
    assert _resolve_token(light["--accent-secondary"], light).upper() == "#1E7B68"
    assert _resolve_token(light["--cta-bg"], light).upper() == "#F2C230"
    assert _resolve_token(light["--cta-hover"], light).upper() == "#E3B322"
    assert _resolve_token(light["--cta-text"], light).upper() == "#122117"

    # Dark Mode EcoBi_LP
    assert _resolve_token(dark["--color-app-background"], dark).upper() == "#101522"
    assert _resolve_token(dark["--color-sidebar"], dark).upper() == "#141A2C"
    assert _resolve_token(dark["--color-surface"], dark).upper() == "#1A2132"
    assert _resolve_token(dark["--color-card-hover"], dark).upper() == "#252E43"
    assert _resolve_token(dark["--color-muted"], dark).upper() == "#20283A"
    assert _resolve_token(dark["--chart-surface"], dark).upper() == "#131A29"
    assert _resolve_token(dark["--chart-surface-border"], dark).upper() == "#2C374F"
    assert _resolve_token(dark["--color-text-primary"], dark).upper() == "#E4E9F5"
    assert _resolve_token(dark["--color-text-secondary"], dark).upper() == "#B1BAD0"
    assert _resolve_token(dark["--color-text-muted"], dark).upper() == "#8491A7"
    assert _resolve_token(dark["--color-border"], dark).upper() == "#30394D"
    assert _resolve_token(dark["--color-input-border"], dark).upper() == "#3C4660"
    assert _resolve_token(dark["--accent-primary"], dark).upper() == "#F2C230"
    assert _resolve_token(dark["--accent-primary-hover"], dark).upper() == "#FFD65A"
    assert _resolve_token(dark["--cta-bg"], dark).upper() == "#F2C230"
    assert _resolve_token(dark["--cta-hover"], dark).upper() == "#FFD65A"
    assert _resolve_token(dark["--cta-text"], dark).upper() == "#101522"

    # Navegação ativa usa destaque suave em amarelo EcoBI sem borda/faixa lateral
    assert "--app-nav-active-indicator" not in tokens_css
    assert "--app-nav-active-indicator" not in css
    assert "inset 3px" not in tokens_css
    assert "inset 3px" not in css
    assert "privacy-seal" not in css
    assert _resolve_token(light["--app-nav-active-bg"], light).upper() == "#000000"
    assert _resolve_token(light["--app-nav-active-text"], light).upper() == "#FFFFFF"
    assert _resolve_token(light["--app-nav-active-icon"], light).upper() == "#FFFFFF"
    assert dark["--app-nav-active-bg"] == "rgba(242, 194, 48, 0.14)"
    assert _resolve_token(dark["--app-nav-active-text"], dark).upper() == "#F2C230"
    assert _resolve_token(dark["--app-nav-active-icon"], dark).upper() == "#F2C230"
    assert "var(--app-nav-active-bg)" in css
    assert "var(--app-nav-active-text)" in css
    assert "var(--app-nav-active-icon)" in css

    # Contraste WCAG 2.1 AA (>= 4.5:1)
    l_bg = _resolve_token(light["--bg-primary"], light)
    l_sec = _resolve_token(light["--bg-secondary"], light)
    l_side = _resolve_token(light["--app-sidebar"], light)
    l_elev = _resolve_token(light["--bg-elevated"], light)
    l_tp = _resolve_token(light["--text-primary"], light)
    l_ts = _resolve_token(light["--text-secondary"], light)
    assert _contrast_ratio(l_tp, l_bg) >= 4.5
    assert _contrast_ratio(l_tp, l_sec) >= 4.5
    assert _contrast_ratio(l_tp, l_elev) >= 4.5
    assert _contrast_ratio(l_ts, l_bg) >= 4.5
    assert _contrast_ratio(l_ts, l_sec) >= 4.5
    assert _contrast_ratio(l_ts, l_elev) >= 4.5
    assert _contrast_ratio("#122117", "#F2C230") >= 4.5
    assert _contrast_ratio("#122117", "#E3B322") >= 4.5
    assert _contrast_ratio("#FFFFFF", "#396D3C") >= 4.5
    l_nav_blend = _composite_over(_parse_color(light["--app-nav-active-bg"]), _parse_color(l_side))
    l_nav_hex = f"#{int(l_nav_blend[0]):02X}{int(l_nav_blend[1]):02X}{int(l_nav_blend[2]):02X}"
    assert _contrast_ratio(_resolve_token(light["--app-nav-active-text"], light), l_nav_hex) >= 4.5

    d_bg = _resolve_token(dark["--bg-primary"], dark)
    d_side = _resolve_token(dark["--app-sidebar"], dark)
    d_card = _resolve_token(dark["--bg-card"], dark)
    d_elev = _resolve_token(dark["--bg-elevated"], dark)
    d_tp = _resolve_token(dark["--text-primary"], dark)
    d_ts = _resolve_token(dark["--text-secondary"], dark)
    d_tm = _resolve_token(dark["--text-muted"], dark)
    assert _contrast_ratio(d_tp, d_bg) >= 4.5
    assert _contrast_ratio(d_tp, d_side) >= 4.5
    assert _contrast_ratio(d_tp, d_card) >= 4.5
    assert _contrast_ratio(d_tp, d_elev) >= 4.5
    assert _contrast_ratio(d_ts, d_bg) >= 4.5
    assert _contrast_ratio(d_ts, d_side) >= 4.5
    assert _contrast_ratio(d_ts, d_card) >= 4.5
    assert _contrast_ratio(d_ts, d_elev) >= 4.5
    assert _contrast_ratio(d_tm, d_bg) >= 4.5
    assert _contrast_ratio(d_tm, d_card) >= 4.5
    assert _contrast_ratio("#101522", "#F2C230") >= 4.5
    assert _contrast_ratio("#101522", "#FFD65A") >= 4.5
    d_nav_blend = _composite_over(_parse_color(dark["--app-nav-active-bg"]), _parse_color(d_side))
    d_nav_hex = f"#{int(d_nav_blend[0]):02X}{int(d_nav_blend[1]):02X}{int(d_nav_blend[2]):02X}"
    assert _contrast_ratio(_resolve_token(dark["--app-nav-active-text"], dark), d_nav_hex) >= 4.5

    # Sincronia entre CHART_THEME_PALETTES e tokens.css + contraste dos gráficos
    palettes = _extract_chart_palettes()
    for mode_name, p, t in [("light", palettes["light"], light), ("dark", palettes["dark"], dark)]:
        assert p["surfaceBg"].upper() == _resolve_token(t["--chart-surface"], t).upper()
        assert p["historyLine"].upper() == _resolve_token(t["--chart-series-history"], t).upper()
        assert p["forecastLine"].upper() == _resolve_token(t["--chart-series-forecast"], t).upper()
        assert p["baselineLine"].upper() == _resolve_token(t["--chart-series-baseline"], t).upper()
        assert p["legendText"].upper() == _resolve_token(t["--text-primary"], t).upper()

        surface = p["surfaceBg"]
        card = _resolve_token(t["--bg-card"], t)
        assert _contrast_ratio(p["axisText"], surface) >= 4.5, f"{mode_name} axisText"
        assert _contrast_ratio(p["splitText"], p["splitBg"]) >= 4.5, f"{mode_name} splitText"
        assert _contrast_ratio(p["legendText"], card) >= 4.5, f"{mode_name} legendText"
        assert _contrast_ratio(p["historyLine"], surface) >= 3.0, f"{mode_name} historyLine"
        assert _contrast_ratio(p["forecastLine"], surface) >= 3.0, f"{mode_name} forecastLine"
        assert _contrast_ratio(p["baselineLine"], surface) >= 3.0, f"{mode_name} baselineLine"
        assert _contrast_ratio(p["splitLine"], surface) >= 3.0, f"{mode_name} splitLine"

        ci_rgb = _parse_color(p["ciFill"])
        ci_rgb = (ci_rgb[0], ci_rgb[1], ci_rgb[2], float(p["ciFillOpacity"]))
        ci_blend = _composite_over(ci_rgb, _parse_color(surface))
        ci_hex = f"#{int(ci_blend[0]):02X}{int(ci_blend[1]):02X}{int(ci_blend[2]):02X}"
        assert _contrast_ratio(p["forecastLine"], ci_hex) >= 3.0, f"{mode_name} forecast on CI"
        assert _contrast_ratio(p["baselineLine"], ci_hex) >= 3.0, f"{mode_name} baseline on CI"
