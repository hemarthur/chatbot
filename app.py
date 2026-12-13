from __future__ import annotations

from dataclasses import asdict
from datetime import datetime

import streamlit as st

from s8_assistant.config import load_settings
from s8_assistant.conversations import ConversationStore
from s8_assistant.generation import AnswerGenerator
from s8_assistant.indexing import IndexManager
from s8_assistant.models import SearchResult
from s8_assistant.ollama_client import OllamaClient, OllamaError
from s8_assistant.retrieval import Retriever
from s8_assistant.source_access import document_mime_type, resolve_source_path

st.set_page_config(page_title="Assistant S8 académique", page_icon="🎓", layout="wide")
st.title("Assistant S8 académique")
st.caption("Prototype RAG local — les réponses sont fondées uniquement sur votre corpus.")


@st.cache_resource
def services():
    settings = load_settings()
    ollama = OllamaClient(settings.ollama)
    manager = IndexManager(settings, ollama)
    conversations = ConversationStore(settings.conversations_dir)
    return settings, ollama, manager, conversations


def result_to_dict(result: SearchResult) -> dict:
    return asdict(result)


def conversation_label(summary: dict) -> str:
    title = summary.get("title", "Nouvelle conversation")
    if len(title) > 46:
        title = title[:43].rstrip() + "…"
    try:
        date = datetime.fromisoformat(summary.get("updated_at", "")).strftime(
            "%d/%m/%Y"
        )
    except (TypeError, ValueError):
        date = "date inconnue"
    return f"{title} — {date}"


def show_sources(message: dict, widget_scope: str) -> None:
    cited = message.get("sources", [])
    retrieved = message.get("retrieved", [])
    with st.expander(
        f"Sources et extraits ({len(cited)} citation(s), {len(retrieved)} passage(s) récupéré(s))"
    ):
        if not cited:
            st.info("Aucun passage n’a été cité dans cette réponse.")
        for index, source in enumerate(cited, start=1):
            metadata = source.get("metadata", {})
            st.markdown(
                f"**{index}. {metadata.get('source_name', 'Document')} — "
                f"{metadata.get('locator', 'emplacement inconnu')}**"
            )
            details = [
                f"identifiant `{source.get('passage_id', '')}`",
                f"score {source.get('score', 0):.3f}",
            ]
            if metadata.get("year"):
                details.append(f"année {metadata['year']}")
            if metadata.get("curriculum"):
                details.append(f"cursus {metadata['curriculum']}")
            st.caption(" · ".join(details))
            document_path = resolve_source_path(
                settings.documents_dir, metadata.get("source_path")
            )
            if document_path:
                st.download_button(
                    "📄 Accéder au document",
                    data=document_path.read_bytes(),
                    file_name=document_path.name,
                    mime=document_mime_type(document_path),
                    key=(
                        f"source-{widget_scope}-{index}-"
                        f"{source.get('passage_id', document_path.name)}"
                    ),
                    help="Ouvre ou télécharge la copie locale du document source.",
                )
            else:
                st.caption("Le fichier source local n’est plus disponible.")
            st.text(source.get("text", ""))
        cited_ids = {item.get("passage_id") for item in cited}
        not_cited = [item for item in retrieved if item.get("passage_id") not in cited_ids]
        if not_cited:
            st.markdown("**Autres passages consultés, non cités**")
            for source in not_cited:
                metadata = source.get("metadata", {})
                st.caption(
                    f"{metadata.get('source_name', 'Document')} — "
                    f"{metadata.get('locator', 'emplacement inconnu')}"
                )


try:
    settings, ollama, manager, conversation_store = services()
except Exception as exc:
    st.error(f"Initialisation impossible : {exc}")
    st.stop()

catalog = manager.catalog
entries = catalog.discover()
indexed_count = manager.collection.count()
present_entries = [entry for entry in entries.values() if entry.get("present")]

if "conversation_id" not in st.session_state:
    st.session_state.conversation_id = conversation_store.create()
if "messages" not in st.session_state:
    st.session_state.messages = conversation_store.load(st.session_state.conversation_id)

conversation_summaries = [
    item
    for item in conversation_store.summaries()
    if item["message_count"] > 0 or item["id"] == st.session_state.conversation_id
]
summaries_by_id = {item["id"]: item for item in conversation_summaries}
conversation_ids = [item["id"] for item in conversation_summaries]
if st.session_state.conversation_id not in conversation_ids:
    conversation_ids.insert(0, st.session_state.conversation_id)
    summaries_by_id[st.session_state.conversation_id] = {
        "id": st.session_state.conversation_id,
        "title": "Nouvelle conversation",
        "updated_at": "",
        "message_count": 0,
    }
if st.session_state.get("history_picker") not in conversation_ids:
    st.session_state.history_picker = st.session_state.conversation_id

with st.sidebar:
    st.header("Conversation")
    if st.button("＋ Nouvelle conversation", use_container_width=True, type="primary"):
        new_conversation_id = conversation_store.create()
        st.session_state.conversation_id = new_conversation_id
        st.session_state.history_picker = new_conversation_id
        st.session_state.messages = []
        st.rerun()

    selected_conversation_id = st.selectbox(
        "Historique des conversations",
        conversation_ids,
        format_func=lambda item: conversation_label(summaries_by_id[item]),
        key="history_picker",
    )
    if selected_conversation_id != st.session_state.conversation_id:
        st.session_state.conversation_id = selected_conversation_id
        st.session_state.messages = conversation_store.load(selected_conversation_id)
        st.rerun()
    st.caption("Les conversations sont enregistrées uniquement sur cet ordinateur.")

    st.divider()
    st.header("Paramètres")

    with st.expander("État local", expanded=True):
        st.write(f"Modèle de conversation : `{settings.ollama.chat_model}`")
        st.write(f"Modèle d’embeddings : `{settings.ollama.embedding_model}`")
        st.write(f"Documents détectés : **{len(present_entries)}**")
        st.write(f"Passages indexés : **{indexed_count}**")
        if st.button("Tester Ollama", use_container_width=True):
            try:
                missing = ollama.check_required_models()
                if missing:
                    st.error("Modèle(s) manquant(s) : " + ", ".join(missing))
                else:
                    st.success("Ollama et les deux modèles sont disponibles.")
            except OllamaError as exc:
                st.error(str(exc))

    def catalog_values(field: str) -> list[str]:
        return sorted(
            {
                str(entry[field])
                for entry in present_entries
                if entry.get(field)
            }
        )

    with st.expander("Filtres du catalogue", expanded=True):
        selected_year = st.selectbox(
            "Année / campagne",
            [""] + catalog_values("year"),
            format_func=lambda value: value or "Toutes",
        )
        selected_curriculum = st.selectbox(
            "Cursus",
            [""] + catalog_values("curriculum"),
            format_func=lambda value: value or "Tous",
        )
        selected_document_type = st.selectbox(
            "Type de document",
            [""] + catalog_values("document_type"),
            format_func=lambda value: value or "Tous",
        )
        selected_status = st.selectbox(
            "Statut",
            [""] + catalog_values("status"),
            format_func=lambda value: value or "Tous",
        )

    with st.expander("Gestion du corpus", expanded=True):
        st.caption(f"Dossier local : `{settings.documents_dir}`")
        st.page_link(
            "pages/1_Gestion_du_corpus.py",
            label="Ouvrir la gestion du corpus",
            icon="📚",
            use_container_width=True,
        )

st.subheader("Conversation")
for message_index, message in enumerate(st.session_state.messages):
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message["role"] == "assistant":
            if message.get("warning"):
                st.warning(message["warning"])
            show_sources(message, f"history-{message_index}")

if not any(entry.get("present") and entry.get("supported") for entry in entries.values()):
    st.info(
        f"Le corpus est vide. Déposez des PDF, DOCX ou PPTX dans "
        f"`{settings.documents_dir}`, puis ouvrez la page « Gestion du corpus »."
    )
    st.page_link(
        "pages/1_Gestion_du_corpus.py",
        label="Ouvrir la gestion du corpus",
        icon="📚",
    )
elif indexed_count == 0:
    st.warning("Des fichiers sont présents, mais aucun passage n’est encore indexé.")

suggested_question = None
if not st.session_state.messages:
    st.subheader("Questions suggérées")
    suggestion_columns = st.columns(3)
    suggestions = [
        "Comment démissionner de mon vœu de S8 ?",
        "Quelle est la durée du S8 ?",
        "Où puis-je aller en S8 international ?",
    ]
    for index, suggestion in enumerate(suggestions):
        if suggestion_columns[index].button(
            suggestion,
            key=f"suggestion-{index}",
            use_container_width=True,
            disabled=indexed_count == 0,
        ):
            suggested_question = suggestion

typed_question = st.chat_input(
    "Posez une question sur le S8 académique", disabled=indexed_count == 0
)
question = suggested_question or typed_question
if question:
    user_message = {"role": "user", "content": question}
    st.session_state.messages.append(user_message)
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("Recherche dans les documents et rédaction locale…"):
            try:
                filters = {
                    "year": selected_year,
                    "curriculum": selected_curriculum,
                    "document_type": selected_document_type,
                    "status": selected_status,
                }
                results = Retriever(settings, ollama, manager.collection).search(question, filters)
                prior_history = [
                    {"role": item["role"], "content": item["content"]}
                    for item in st.session_state.messages[:-1]
                ]
                answer = AnswerGenerator(ollama).answer(question, results, prior_history)
                assistant_message = {
                    "role": "assistant",
                    "content": answer.text,
                    "sources": [result_to_dict(item) for item in answer.sources],
                    "retrieved": [result_to_dict(item) for item in answer.retrieved],
                    "warning": answer.warning,
                }
            except OllamaError as exc:
                assistant_message = {
                    "role": "assistant",
                    "content": f"Impossible d’interroger le modèle local : {exc}",
                    "sources": [],
                    "retrieved": [],
                    "warning": None,
                }
            st.markdown(assistant_message["content"])
            if assistant_message.get("warning"):
                st.warning(assistant_message["warning"])
            show_sources(
                assistant_message,
                f"current-{len(st.session_state.messages)}",
            )
            st.session_state.messages.append(assistant_message)
            conversation_store.save(st.session_state.conversation_id, st.session_state.messages)
            st.rerun()
