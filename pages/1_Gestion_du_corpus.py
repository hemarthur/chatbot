from __future__ import annotations

import streamlit as st

from s8_assistant.config import load_settings
from s8_assistant.indexing import EmbeddingModelMismatch, IndexManager
from s8_assistant.ollama_client import OllamaClient, OllamaError

st.set_page_config(
    page_title="Gestion du corpus — Assistant S8",
    page_icon="📚",
    layout="wide",
)
st.title("Gestion locale du corpus")
st.caption("Documents, métadonnées et index documentaire local.")


@st.cache_resource
def corpus_services():
    settings = load_settings()
    ollama = OllamaClient(settings.ollama)
    manager = IndexManager(settings, ollama)
    return settings, ollama, manager


try:
    settings, ollama, manager = corpus_services()
except Exception as exc:
    st.error(f"Initialisation impossible : {exc}")
    st.stop()

catalog = manager.catalog
entries = catalog.discover()
st.info(
    f"Déposez les PDF, DOCX ou PPTX dans `{settings.documents_dir}`, "
    "puis actualisez l’index."
)

if entries:
    rows = []
    for relative, entry in sorted(entries.items()):
        rows.append(
            {
                "Fichier": relative,
                "État": entry.get("processing_status", "à_indexer"),
                "Passages": entry.get("passage_count", 0),
                "Année": entry.get("year") or "",
                "Cursus": entry.get("curriculum") or "",
                "Type": entry.get("document_type") or "",
                "Message": entry.get("message", ""),
            }
        )
    st.dataframe(rows, use_container_width=True, hide_index=True)

    present_files = [
        key for key, value in sorted(entries.items()) if value.get("present")
    ]
    if present_files:
        selected_file = st.selectbox(
            "Modifier les métadonnées d’un fichier", present_files
        )
        selected_entry = entries[selected_file]
        with st.form("catalog_metadata"):
            left, right = st.columns(2)
            year = left.text_input(
                "Année / campagne", selected_entry.get("year") or ""
            )
            curriculum = right.text_input(
                "Cursus", selected_entry.get("curriculum") or ""
            )
            document_type = left.text_input(
                "Type de document", selected_entry.get("document_type") or ""
            )
            status = right.text_input("Statut", selected_entry.get("status") or "")
            version = left.text_input("Version", selected_entry.get("version") or "")
            application = right.text_input(
                "Application d’origine", selected_entry.get("application") or ""
            )
            if st.form_submit_button("Enregistrer les métadonnées"):
                catalog.update_metadata(
                    selected_file,
                    {
                        "year": year,
                        "curriculum": curriculum,
                        "document_type": document_type,
                        "status": status,
                        "version": version,
                        "application": application,
                    },
                )
                st.success(
                    "Catalogue mis à jour. Actualisez l’index pour appliquer "
                    "ces métadonnées aux passages."
                )
                st.rerun()
else:
    st.warning("Aucun fichier détecté dans le dossier documentaire.")

st.subheader("Index documentaire")
st.metric("Passages actuellement indexés", manager.collection.count())
col_sync, col_rebuild = st.columns(2)

if col_sync.button("Actualiser l’index", type="primary", use_container_width=True):
    try:
        with st.spinner("Extraction et indexation locales…"):
            report = manager.sync()
        st.success(
            f"Terminé : {len(report.indexed)} indexé(s), "
            f"{len(report.unchanged)} inchangé(s), {len(report.removed)} retiré(s)."
        )
        if report.failed:
            st.error(
                "Échecs : "
                + " ; ".join(f"{key}: {value}" for key, value in report.failed.items())
            )
        st.cache_resource.clear()
        st.rerun()
    except EmbeddingModelMismatch as exc:
        st.error(str(exc))
    except OllamaError as exc:
        st.error(str(exc))

if col_rebuild.button("Reconstruire l’index", use_container_width=True):
    try:
        with st.spinner("Reconstruction complète…"):
            report = manager.rebuild()
        st.success(f"Index reconstruit : {len(report.indexed)} fichier(s).")
        st.cache_resource.clear()
        st.rerun()
    except OllamaError as exc:
        st.error(str(exc))
