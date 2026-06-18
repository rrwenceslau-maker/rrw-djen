"""App Streamlit para consultar e analisar DJEN e DataJud."""

from __future__ import annotations

import os
from datetime import date, timedelta
from io import BytesIO

import pandas as pd
import plotly.express as px
import streamlit as st
from dateutil import parser as dateparser

import ai_analyzer
import datajud_client as dj
import djen_client as djen


st.set_page_config(
    page_title="DJEN + DataJud Analyzer",
    page_icon="⚖️",
    layout="wide",
)

# ---------- Estado ----------
if "djen_resultados" not in st.session_state:
    st.session_state.djen_resultados = []
if "datajud_processo" not in st.session_state:
    st.session_state.datajud_processo = None
if "datajud_movimentos" not in st.session_state:
    st.session_state.datajud_movimentos = []
if "datajud_lista" not in st.session_state:
    st.session_state.datajud_lista = []


# ---------- Sidebar ----------
with st.sidebar:
    st.title("⚖️ DJEN + DataJud")
    st.caption("Consulta e análise de publicações e processos do CNJ.")
    st.divider()

    st.subheader("🔑 Análise IA (Claude)")
    api_key_env = os.environ.get("ANTHROPIC_API_KEY", "")
    api_key = st.text_input(
        "Anthropic API Key",
        value=api_key_env,
        type="password",
        help="Necessária para a aba de Análise IA. Deixe vazio para desativar.",
    )
    modelo_ia = st.selectbox(
        "Modelo",
        options=[
            "claude-sonnet-4-6",
            "claude-opus-4-8",
            "claude-haiku-4-5-20251001",
        ],
        index=0,
    )

    st.divider()
    st.caption(
        "**Fontes:**\n"
        "- DJEN: `comunicaapi.pje.jus.br`\n"
        "- DataJud: `api-publica.datajud.cnj.jus.br`"
    )


tab_djen, tab_datajud, tab_ai = st.tabs(
    ["📨 DJEN — Publicações", "📂 DataJud — Processos", "🤖 Análise IA"]
)


# ============================================================
# TAB 1 — DJEN
# ============================================================
with tab_djen:
    st.header("Buscar publicações no DJEN")
    st.caption(
        "Diário de Justiça Eletrônico Nacional. Você pode combinar filtros: "
        "OAB+UF, número do processo ou nome da parte."
    )

    with st.form("form_djen"):
        c1, c2, c3 = st.columns([1, 1, 2])
        with c1:
            oab_num = st.text_input("Nº OAB", placeholder="ex.: 123456")
        with c2:
            oab_uf = st.selectbox("UF OAB", options=[""] + djen.UFS, index=0)
        with c3:
            numero_processo = st.text_input(
                "Número do processo (CNJ)",
                placeholder="0000000-00.0000.0.00.0000 (opcional)",
            )

        nome_parte = st.text_input("Nome da parte (opcional)")

        c4, c5, c6 = st.columns(3)
        with c4:
            data_inicio = st.date_input(
                "Data início",
                value=date.today() - timedelta(days=30),
            )
        with c5:
            data_fim = st.date_input("Data fim", value=date.today())
        with c6:
            max_paginas = st.number_input(
                "Máx. páginas (100 itens cada)",
                min_value=1, max_value=20, value=3,
            )

        sigla_tribunal = st.text_input(
            "Sigla do tribunal (opcional)",
            placeholder="ex.: TJSP, TRF3, TRT2",
        )

        submitted = st.form_submit_button("🔎 Buscar", type="primary")

    if submitted:
        if not any([oab_num, numero_processo, nome_parte]):
            st.error(
                "Informe ao menos um filtro: OAB, número do processo ou nome da parte."
            )
        else:
            with st.spinner("Consultando DJEN..."):
                try:
                    itens = djen.coletar_todas_paginas(
                        max_paginas=int(max_paginas),
                        itens_por_pagina=100,
                        numero_oab=oab_num or None,
                        uf_oab=oab_uf or None,
                        numero_processo=numero_processo or None,
                        nome_parte=nome_parte or None,
                        data_inicio=data_inicio,
                        data_fim=data_fim,
                        sigla_tribunal=sigla_tribunal or None,
                    )
                    normalizados = [djen.normalizar_publicacao(i) for i in itens]
                    st.session_state.djen_resultados = normalizados
                    st.success(f"{len(normalizados)} publicações encontradas.")
                except Exception as exc:
                    st.error(f"Erro ao consultar DJEN: {exc}")

    publicacoes = st.session_state.djen_resultados
    if publicacoes:
        df = pd.DataFrame(publicacoes)

        with st.expander("📊 Métricas", expanded=True):
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Total", len(df))
            m2.metric("Tribunais", df["tribunal"].nunique())
            m3.metric("Processos únicos", df["processo"].nunique())
            ult = df["data"].dropna().max() if "data" in df else None
            m4.metric("Última publicação", str(ult) if ult else "—")

            if "tribunal" in df:
                fig = px.bar(
                    df.groupby("tribunal").size().reset_index(name="qtd"),
                    x="tribunal", y="qtd",
                    title="Publicações por tribunal",
                )
                st.plotly_chart(fig, use_container_width=True)

        st.subheader("Resultados")
        df_view = df.drop(columns=["texto", "id"], errors="ignore")
        st.dataframe(df_view, use_container_width=True, height=320)

        # Download CSV
        csv_bytes = df.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            "⬇️ Baixar CSV",
            data=csv_bytes,
            file_name="djen_publicacoes.csv",
            mime="text/csv",
        )

        st.subheader("Ler publicação")
        idx = st.selectbox(
            "Selecione",
            options=range(len(publicacoes)),
            format_func=lambda i: (
                f"{publicacoes[i].get('data', '')} | "
                f"{publicacoes[i].get('tribunal', '')} | "
                f"{publicacoes[i].get('processo', '')} | "
                f"{(publicacoes[i].get('tipo') or '')[:40]}"
            ),
        )
        if idx is not None:
            p = publicacoes[idx]
            st.markdown(f"**Processo:** `{p.get('processo')}`")
            st.markdown(f"**Órgão:** {p.get('orgao')}")
            st.markdown(f"**Partes:** {p.get('partes')}")
            st.markdown(f"**Advogados:** {p.get('advogados')}")
            if p.get("link"):
                st.markdown(f"[🔗 Abrir no tribunal]({p['link']})")
            st.text_area("Texto", value=p.get("texto", ""), height=300)


# ============================================================
# TAB 2 — DataJud
# ============================================================
with tab_datajud:
    st.header("Consultar processo no DataJud")
    st.caption(
        "API pública do CNJ. Selecione o tribunal e informe o número CNJ ou "
        "busque por nome de parte."
    )

    tribunal_label = st.selectbox(
        "Tribunal", options=sorted(dj.TRIBUNAIS.keys()),
        index=sorted(dj.TRIBUNAIS.keys()).index("TJSP - São Paulo"),
    )
    alias = dj.TRIBUNAIS[tribunal_label]

    sub_proc, sub_parte = st.tabs(["Por número CNJ", "Por nome de parte"])

    with sub_proc:
        numero_cnj = st.text_input(
            "Número do processo",
            placeholder="0000000-00.0000.0.00.0000",
            key="dj_numero",
        )
        if st.button("🔍 Consultar processo", type="primary", key="btn_dj_proc"):
            try:
                with st.spinner("Consultando DataJud..."):
                    res = dj.consultar_processo(alias, numero_cnj)
                hits = res.get("hits", {}).get("hits", [])
                if not hits:
                    st.warning("Nenhum processo encontrado nesse tribunal.")
                    st.session_state.datajud_processo = None
                    st.session_state.datajud_movimentos = []
                else:
                    hit = hits[0]
                    st.session_state.datajud_processo = dj.extrair_processo(hit)
                    st.session_state.datajud_movimentos = dj.extrair_movimentos(hit)
                    st.success("Processo encontrado.")
            except Exception as exc:
                st.error(f"Erro DataJud: {exc}")

    with sub_parte:
        nome_parte_dj = st.text_input("Nome (busca por frase exata)", key="dj_parte")
        if st.button("🔍 Buscar por parte", key="btn_dj_parte"):
            try:
                with st.spinner("Consultando DataJud..."):
                    res = dj.buscar_por_parte(alias, nome_parte_dj, tamanho=50)
                hits = res.get("hits", {}).get("hits", [])
                if not hits:
                    st.warning(
                        "Nenhum processo. A busca por parte depende da indexação "
                        "do tribunal — alguns não expõem esse campo."
                    )
                    st.session_state.datajud_lista = []
                else:
                    lista = [dj.extrair_processo(h) for h in hits]
                    st.session_state.datajud_lista = lista
                    st.success(f"{len(lista)} processos encontrados.")
            except Exception as exc:
                st.error(f"Erro DataJud: {exc}")

    # ---------- Processo carregado ----------
    proc = st.session_state.datajud_processo
    if proc:
        st.divider()
        st.subheader(f"📄 Processo {proc['numero_processo']}")

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Tribunal", proc.get("tribunal") or "—")
        c2.metric("Grau", proc.get("grau") or "—")
        c3.metric("Movimentos", proc.get("qtd_movimentos") or 0)
        c4.metric("Classe", proc.get("classe_nome") or "—")

        st.markdown(f"**Órgão julgador:** {proc.get('orgao_julgador')}")
        st.markdown(f"**Assuntos:** {proc.get('assuntos')}")
        st.markdown(f"**Ajuizado em:** {proc.get('data_ajuizamento')}")
        st.markdown(f"**Última atualização:** {proc.get('data_ultima_atualizacao')}")

        movs = st.session_state.datajud_movimentos
        if movs:
            df_movs = pd.DataFrame(movs)
            df_movs["data_parsed"] = df_movs["data"].apply(
                lambda v: dateparser.parse(v) if v else None
            )
            df_movs = df_movs.sort_values("data_parsed")

            # Timeline
            df_chart = df_movs.dropna(subset=["data_parsed"]).copy()
            if not df_chart.empty:
                df_chart["ano_mes"] = df_chart["data_parsed"].dt.to_period("M").astype(str)
                fig_timeline = px.scatter(
                    df_chart,
                    x="data_parsed", y="nome",
                    hover_data=["codigo", "complementos"],
                    title="Linha do tempo dos movimentos",
                    height=480,
                )
                fig_timeline.update_traces(marker={"size": 10})
                st.plotly_chart(fig_timeline, use_container_width=True)

                fig_freq = px.histogram(
                    df_chart, x="ano_mes",
                    title="Movimentos por mês",
                )
                st.plotly_chart(fig_freq, use_container_width=True)

            st.subheader("Movimentos")
            st.dataframe(
                df_movs.drop(columns=["data_parsed"], errors="ignore"),
                use_container_width=True,
                height=320,
            )

    # ---------- Lista de processos por parte ----------
    lista = st.session_state.datajud_lista
    if lista:
        st.divider()
        st.subheader(f"📚 Processos encontrados ({len(lista)})")
        df_lista = pd.DataFrame(lista).drop(columns=["movimentos"], errors="ignore")
        st.dataframe(df_lista, use_container_width=True, height=400)
        st.download_button(
            "⬇️ Baixar CSV",
            data=df_lista.to_csv(index=False).encode("utf-8-sig"),
            file_name="datajud_processos.csv",
            mime="text/csv",
        )


# ============================================================
# TAB 3 — Análise IA
# ============================================================
with tab_ai:
    st.header("Análise jurídica com Claude")
    st.caption(
        "Use os dados carregados nas outras abas. A IA identifica prazos, "
        "urgência e sugere ações."
    )

    if not api_key:
        st.warning(
            "Informe sua **Anthropic API Key** na barra lateral para usar esta aba."
        )
    else:
        modo = st.radio(
            "O que analisar?",
            options=[
                "Publicações do DJEN (resumo + prazos)",
                "Processo do DataJud (diagnóstico)",
            ],
        )

        if modo.startswith("Publicações"):
            pubs = st.session_state.djen_resultados
            if not pubs:
                st.info("Nenhuma publicação carregada. Vá na aba DJEN primeiro.")
            else:
                max_n = st.slider(
                    "Quantas publicações enviar",
                    min_value=1, max_value=min(50, len(pubs)),
                    value=min(10, len(pubs)),
                )
                if st.button("🧠 Analisar", type="primary"):
                    with st.spinner(f"Analisando {max_n} publicações com {modelo_ia}..."):
                        try:
                            md = ai_analyzer.analisar_publicacoes(
                                pubs, api_key=api_key,
                                modelo=modelo_ia, max_publicacoes=max_n,
                            )
                            st.markdown(md)
                            st.download_button(
                                "⬇️ Baixar análise (Markdown)",
                                data=md.encode("utf-8"),
                                file_name="analise_djen.md",
                                mime="text/markdown",
                            )
                        except Exception as exc:
                            st.error(f"Erro na análise: {exc}")
        else:
            proc = st.session_state.datajud_processo
            movs = st.session_state.datajud_movimentos
            if not proc:
                st.info(
                    "Nenhum processo carregado. Vá na aba DataJud e consulte "
                    "um processo primeiro."
                )
            else:
                st.markdown(f"Processo selecionado: `{proc['numero_processo']}`")
                if st.button("🧠 Diagnosticar processo", type="primary"):
                    with st.spinner(f"Analisando com {modelo_ia}..."):
                        try:
                            md = ai_analyzer.analisar_processo(
                                proc, movs, api_key=api_key, modelo=modelo_ia,
                            )
                            st.markdown(md)
                            st.download_button(
                                "⬇️ Baixar diagnóstico (Markdown)",
                                data=md.encode("utf-8"),
                                file_name=f"diagnostico_{proc['numero_processo']}.md",
                                mime="text/markdown",
                            )
                        except Exception as exc:
                            st.error(f"Erro na análise: {exc}")
