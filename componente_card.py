import pandas as pd
import streamlit as st

import db
from tema import OPCOES_STATUS, badge_topo_html
from util_leads import SEM_BAIRRO, digitos_telefone, link_whatsapp


def _texto_valido(valor):
    """True só quando há um texto de verdade (filtra None/NaN/vazio)."""
    return bool(valor) and pd.notna(valor) and str(valor).strip() != ""


def tipo_telefone(telefone):
    """Classifica o telefone brasileiro em Celular (9 dígitos no número) ou
    Fixo (8 dígitos), sem alterar a lógica de link/rota já existente."""
    digitos = digitos_telefone(telefone)
    if len(digitos) == 13:  # 55 + DDD(2) + 9 dígitos
        return "Celular"
    if len(digitos) == 12:  # 55 + DDD(2) + 8 dígitos
        return "Fixo"
    return None


def _data_retorno_como_date(valor):
    if not valor:
        return None
    try:
        return pd.to_datetime(valor).date()
    except (ValueError, TypeError):
        return None


@st.dialog("Detalhes do lead")
def _abrir_detalhes(lead, modelo_mensagem):
    """Painel completo do CRM para um lead: decisor, status, retorno e
    notas — aberto sob demanda, para manter o card compacto na listagem."""
    lead_id = int(lead["id"])
    nome = lead["nome"] or "(sem nome)"
    status_atual = lead["status"] if lead["status"] in OPCOES_STATUS else "Novo"

    st.markdown(f"#### {nome}")
    if _texto_valido(lead["endereco"]):
        st.caption(lead["endereco"])

    mensagem_personalizada = str(modelo_mensagem).replace("{nome}", str(nome))
    link_wpp = link_whatsapp(lead["telefone"], mensagem_personalizada)
    col_wpp, col_site = st.columns(2)
    with col_wpp:
        if link_wpp:
            st.link_button("💬 WhatsApp", link_wpp, use_container_width=True)
    with col_site:
        if _texto_valido(lead["site"]):
            st.link_button("🌐 Site", lead["site"], use_container_width=True)

    with st.form(key=f"form_crm_{lead_id}"):
        decisor = st.text_input(
            "Decisor / Responsável",
            value=lead["decisor_nome"] or "",
            placeholder="ex: Dr. Carlos - Diretor",
        )
        status = st.selectbox(
            "Status", OPCOES_STATUS, index=OPCOES_STATUS.index(status_atual)
        )
        data_retorno = st.date_input(
            "Retorno (follow-up)", value=_data_retorno_como_date(lead["data_retorno"])
        )
        notas = st.text_area("Notas da conversa", value=lead["notas_crm"] or "", height=120)

        col_salvar, col_excluir = st.columns([3, 1])
        salvar = col_salvar.form_submit_button("💾 Salvar", use_container_width=True)
        excluir = col_excluir.form_submit_button("🗑️ Excluir", use_container_width=True)

    if salvar:
        db.update_lead_crm(
            lead_id, decisor, status,
            data_retorno.isoformat() if data_retorno else None,
            notas,
        )
        st.toast(f"{nome}: dados salvos no CRM.", icon="✅")
        st.rerun()

    if excluir:
        db.excluir_lead(lead_id)
        st.toast(f"{nome} excluído.", icon="🗑️")
        st.rerun()


def renderizar_card_lead(lead, modelo_mensagem):
    """Card compacto do lead: nome/nota/telefone/endereço + ações rápidas
    (WhatsApp, como chegar, abrir detalhes) e checkbox "Contactado"."""
    lead_id = int(lead["id"])
    nome = lead["nome"] or "(sem nome)"
    nota = lead["nota"]
    avaliacoes = lead["avaliacoes"]
    nota_txt = f"★ {nota:.1f}" if pd.notna(nota) else "★ --"
    if pd.notna(avaliacoes):
        nota_txt += f" · {int(avaliacoes)} avaliações"

    with st.container(border=True):
        col_nome, col_badge = st.columns([3, 1])
        with col_nome:
            st.markdown(f'<div class="lead-card-nome">{nome}</div>', unsafe_allow_html=True)
        with col_badge:
            st.markdown(badge_topo_html(lead["status"], lead["prioridade"]), unsafe_allow_html=True)

        st.markdown(f'<div class="lead-card-meta">{nota_txt}</div>', unsafe_allow_html=True)

        tipo_tel = tipo_telefone(lead["telefone"])
        if _texto_valido(lead["telefone"]):
            cor_tel = "#25D366" if tipo_tel == "Celular" else "#60A5FA"
            etiqueta = f" ({tipo_tel})" if tipo_tel else ""
            st.markdown(
                f'<div class="lead-card-meta" style="color:{cor_tel};">'
                f'📞 {lead["telefone"]}{etiqueta}</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown('<div class="lead-card-meta">📞 Sem telefone</div>', unsafe_allow_html=True)

        if _texto_valido(lead["endereco"]):
            st.markdown(f'<div class="lead-card-endereco">📍 {lead["endereco"]}</div>', unsafe_allow_html=True)

        mensagem_personalizada = str(modelo_mensagem).replace("{nome}", str(nome))
        link_wpp = link_whatsapp(lead["telefone"], mensagem_personalizada)

        col_wpp, col_rota, col_det, col_check = st.columns([2, 1, 1, 2])
        with col_wpp:
            if link_wpp:
                st.link_button("💬 Whats", link_wpp, use_container_width=True)
            else:
                st.button("💬 Whats", disabled=True, use_container_width=True, key=f"sem_tel_{lead_id}")
        with col_rota:
            if _texto_valido(lead["como_chegar"]):
                st.link_button("🧭", lead["como_chegar"], use_container_width=True, help="Como chegar")
            else:
                st.button("🧭", disabled=True, use_container_width=True, key=f"sem_rota_{lead_id}")
        with col_det:
            if st.button("ℹ️", use_container_width=True, key=f"detalhes_{lead_id}", help="Detalhes / editar CRM"):
                _abrir_detalhes(lead, modelo_mensagem)
        with col_check:
            contatado_atual = bool(lead["status"] and lead["status"] != "Novo")
            marcado = st.checkbox("Contactado", value=contatado_atual, key=f"contatado_{lead_id}")
            if marcado != contatado_atual:
                novo_status = "Em Contato" if marcado else "Novo"
                db.update_lead_crm(
                    lead_id, lead["decisor_nome"], novo_status,
                    lead["data_retorno"], lead["notas_crm"],
                )
                st.rerun()
