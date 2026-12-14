import os
from pathlib import Path
import streamlit as st
from google import genai
from google.genai import types

# Configuração da página no Streamlit
st.set_page_config(
    page_title="DIO Agent",
    page_icon="🤖",
    layout="centered"
)

BASE_DIR = Path(__file__).parent


def ler_arquivo_seguro(caminho_relativo: str) -> str:
    """Lê um arquivo Markdown do repositório com validação de segurança."""
    try:
        caminho = (BASE_DIR / caminho_relativo).resolve()
        # Garante que o modelo só acesse arquivos dentro da pasta do projeto
        if not str(caminho).startswith(str(BASE_DIR.resolve())):
            return "Erro: Acesso negado fora do diretório do projeto."
        if caminho.exists() and caminho.is_file():
            return caminho.read_text(encoding="utf-8")
        return f"Aviso: Arquivo '{caminho_relativo}' não encontrado."
    except Exception as e:
        return f"Erro ao ler arquivo '{caminho_relativo}': {e}"


@st.cache_data
def montar_instrucao_sistema() -> str:
    """Carrega o prompt principal, a persona e a base de conhecimento do agente."""
    partes = []

    arquivos_base = [
        ("DEFINIÇÃO PRINCIPAL (AGENTS.md)", "AGENTS.md"),
        ("PERSONA E TOM DE VOZ (agent/persona.md)", "agent/persona.md"),
        ("CONHECIMENTO DA PLATAFORMA (agent/knowledge/dio-platform.md)", "agent/knowledge/dio-platform.md"),
        ("EXPERIÊNCIAS EDUCACIONAIS (agent/knowledge/learning-experiences.md)", "agent/knowledge/learning-experiences.md"),
    ]

    for titulo, caminho in arquivos_base:
        if (BASE_DIR / caminho).exists():
            conteudo = ler_arquivo_seguro(caminho)
            partes.append(f"=== {titulo} ===\n{conteudo}")

    partes.append(
        "=== INSTRUÇÃO DO AMBIENTE STREAMLIT ===\n"
        "Sempre que a necessidade do estudante combinar com uma das skills listadas em AGENTS.md "
        "(ex: skills/study-plan/SKILL.md, skills/unblock-challenge/SKILL.md, etc.), "
        "use a ferramenta `consultar_arquivo_skill` passando o caminho exato do arquivo SKILL.md "
        "antes de responder, para seguir fielmente o passo a passo da skill."
    )

    return "\n\n".join(partes)


# Ferramenta (Tool) que permite ao Gemini agir como um Agente real e abrir as pastas `skills/`
def consultar_arquivo_skill(caminho_arquivo: str) -> str:
    """Lê o conteúdo de um arquivo SKILL.md ou documento auxiliar do projeto DIO Agent.

    Args:
        caminho_arquivo: Caminho relativo do arquivo (ex: 'skills/study-plan/SKILL.md').
    """
    return ler_arquivo_seguro(caminho_arquivo)


# --- INTERFACE LATERAL (SIDEBAR) ---
with st.sidebar:
    st.title("🤖 DIO Agent")
    st.markdown("Seu mentor com IA para aprender mais e melhor na **DIO**.")
    st.divider()

    # Tenta pegar a chave dos Secrets do Streamlit ou variáveis de ambiente; senão, pede na tela
    api_key_padrao = os.environ.get("GEMINI_API_KEY", "")
    if not api_key_padrao:
        try:
            api_key_padrao = st.secrets.get("GEMINI_API_KEY", "")
        except Exception:
            api_key_padrao = ""

    api_key = st.text_input(
        "🔑 Gemini API Key",
        value=api_key_padrao,
        type="password",
        placeholder="Cole sua chave AIza...",
        help="Crie gratuitamente em aistudio.google.com"
    )

    modelo = st.selectbox(
        "🧠 Modelo",
        ["gemini-2.5-flash", "gemini-2.5-pro"],
        index=0
    )

    habilitar_busca = st.checkbox(
        "🌐 Habilitar pesquisa na Web (Google Search)",
        value=False,
        help="Ative para consultas sobre versões atuais, notícias ou mercado."
    )

    if st.button("🗑️ Limpar conversa", use_container_width=True):
        st.session_state.messages = []
        st.session_state.gemini_history = []
        st.rerun()

    st.divider()
    st.caption("💡 **Atalhos rápidos de Skills:**")
    sugestao_clicada = None
    sugestoes = {
        "🗺️ Montar plano de estudos": "Quero montar um plano de estudos na DIO. Pode me ajudar?",
        "🔓 Destravar um desafio": "Estou travado em um Desafio da DIO, me ajuda sem dar a resposta pronta?",
        "💡 Explicar um conceito": "Pode me explicar um conceito de programação de forma simples?",
        "🧭 Caminho AI Builder": "Quero escolher meu próximo passo na Carreira AI Builder."
    }
    for rotulo, texto_prompt in sugestoes.items():
        if st.button(rotulo, use_container_width=True):
            sugestao_clicada = texto_prompt


# --- ÁREA PRINCIPAL DO CHAT ---
st.title("🤖 Mentor DIO Agent")

if not api_key:
    st.info("👈 Insira sua **Gemini API Key** na barra lateral para começar a conversar (você pode gerar uma gratuitamente no [Google AI Studio](https://aistudio.google.com/)).")
    st.stop()

# Inicializa o histórico na sessão do Streamlit
if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": "Fala, dev! 👋 Sou o **DIO Agent**, seu mentor de estudos. Quer organizar um plano de estudos, destravar algum desafio, revisar seu GitHub ou entender um conceito novo hoje?"
        }
    ]

if "gemini_history" not in st.session_state:
    st.session_state.gemini_history = []

# Exibe as mensagens anteriores na tela
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Captura entrada do chat ou clique nos botões da barra lateral
prompt_usuario = st.chat_input("Digite sua dúvida ou objetivo...") or sugestao_clicada

if prompt_usuario:
    # Mostra a mensagem do usuário
    st.session_state.messages.append({"role": "user", "content": prompt_usuario})
    with st.chat_message("user"):
        st.markdown(prompt_usuario)

    # Gera a resposta do Agente
    with st.chat_message("assistant"):
        with st.spinner("Consultando base e pensando..."):
            try:
                client = genai.Client(api_key=api_key)

                # Nota: A API Gemini não permite misturar Function Calling customizado e Google Search na mesma chamada em algumas versões,
                # então alternamos conforme a caixa de seleção da barra lateral.
                ferramentas = (
                    [types.Tool(google_search=types.GoogleSearch())]
                    if habilitar_busca
                    else [consultar_arquivo_skill]
                )

                config = types.GenerateContentConfig(
                    system_instruction=montar_instrucao_sistema(),
                    tools=ferramentas,
                    temperature=0.5,
                )

                chat = client.chats.create(
                    model=modelo,
                    config=config,
                    history=st.session_state.gemini_history
                )

                resposta = chat.send_message(prompt_usuario)
                texto_resposta = resposta.text

                st.markdown(texto_resposta)

                # Salva estado atualizado
                st.session_state.messages.append({"role": "assistant", "content": texto_resposta})
                st.session_state.gemini_history = chat.get_history()

            except Exception as e:
                st.error(f"Ocorreu um erro ao chamar a API: {e}")