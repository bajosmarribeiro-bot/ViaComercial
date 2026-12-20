import streamlit as st

from tema import APP_NAME, LOGO_ICON, imagem_base64


def exigir_login():
    """Mostra uma tela de login e bloqueia o resto do app até o usuário
    digitar o usuário/senha corretos (guardados em .streamlit/secrets.toml,
    que nunca vai pro GitHub)."""
    if st.session_state.get("autenticado"):
        return

    logo_b64 = imagem_base64(LOGO_ICON)
    st.markdown(
        '<div style="max-width:380px; margin:80px auto 0;">'
        '<div style="text-align:center; margin-bottom:20px;">'
        f'<img src="data:image/png;base64,{logo_b64}" style="height:68px; margin-bottom:10px;">'
        f'<div style="font-weight:700; color:var(--cor-texto); font-size:1.2rem;">{APP_NAME}</div>'
        '<div style="color:var(--cor-texto-secundario); font-size:0.85rem;">Acesso restrito</div>'
        "</div></div>",
        unsafe_allow_html=True,
    )

    col_esq, col_meio, col_dir = st.columns([1, 1.3, 1])
    with col_meio:
        with st.form("form_login"):
            usuario = st.text_input("Usuário")
            senha = st.text_input("Senha", type="password")
            entrar = st.form_submit_button("Entrar", type="primary", use_container_width=True)

        if entrar:
            usuario_correto = st.secrets.get("auth_usuario", "")
            senha_correta = st.secrets.get("auth_senha", "")
            if usuario == usuario_correto and senha == senha_correta:
                st.session_state["autenticado"] = True
                st.rerun()
            else:
                st.error("Usuário ou senha incorretos.")

    st.stop()


def botao_sair():
    if st.button("🚪 Sair", use_container_width=True):
        st.session_state["autenticado"] = False
        st.rerun()
