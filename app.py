"""
Streamlit web frontend for the Korter Almaty real-estate assistant.

Run:
    streamlit run app.py

Tabs:
  1. Chat        — RAG pipeline Q&A with conversation history
  2. Market      — Aggregate statistics from 242 listings (charts + metrics)
  3. Voice       — Upload audio → Whisper STT → RAG pipeline
"""

import json
import os
import statistics
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).parent
LISTINGS_PATH = ROOT / "korter_listings.json"

st.set_page_config(
    page_title="Korter Almaty — Поиск новостроек",
    page_icon=None,
    layout="wide",
)

# ── Cached resources ──────────────────────────────────────────────────────────

@st.cache_resource(show_spinner="Подключение к базе данных Qdrant...")
def get_rag_chain(k: int):
    from rag.chain import build_chain
    return build_chain(k=k)


@st.cache_data
def load_listings() -> list[dict]:
    with open(LISTINGS_PATH, encoding="utf-8") as f:
        return json.load(f)


# ── Sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.title("Korter Almaty")
    st.caption("242 новостройки · korter.kz")
    st.divider()

    k = st.slider("Глубина поиска (k)", min_value=1, max_value=15, value=6,
                  help="Количество документов, извлекаемых из Qdrant. "
                       "k=6 оптимально по результатам A/B эксперимента.")

    st.divider()
    st.markdown("**Примеры запросов**")
    EXAMPLES = [
        "ЖК до 20 млн, уже сданные",
        "Новостройки в Бостандыкском районе",
        "Что строит BAZIS-A?",
        "Сравни Mereke и Medeu City",
        "Самые дорогие ЖК Алматы",
        "ЖК с горным видом",
        "Сколько ЖК на стадии проекта?",
    ]
    for ex in EXAMPLES:
        if st.button(ex, use_container_width=True, key=f"ex_{ex}"):
            st.session_state.pending_query = ex

    st.divider()
    if st.button("Очистить историю чата", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.caption("LLM: claude-sonnet-4-6 · temp=0.2\n"
               "Embeddings: text-embedding-3-small\n"
               "VectorDB: Qdrant (local)")

# ── Tabs ──────────────────────────────────────────────────────────────────────

tab_chat, tab_stats, tab_voice = st.tabs(["Чат", "Статистика рынка", "Голосовой запрос"])


# ════════════════════════════════════════════════════════════
# Tab 1 — Chat
# ════════════════════════════════════════════════════════════

with tab_chat:
    st.subheader("Помощник по недвижимости Алматы")
    st.caption("Задайте вопрос на русском или английском. Ответы основаны на данных korter.kz.")

    if "messages" not in st.session_state:
        st.session_state.messages = []

    # Render existing conversation
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # Determine query: typed input OR example button click
    typed = st.chat_input("Ваш вопрос…")
    query = typed or st.session_state.pop("pending_query", None)

    if query:
        st.session_state.messages.append({"role": "user", "content": query})
        with st.chat_message("user"):
            st.markdown(query)

        with st.chat_message("assistant"):
            with st.spinner("Ищу подходящие ЖК…"):
                chain = get_rag_chain(k)
                answer = chain.invoke(query)
            st.markdown(answer)

        st.session_state.messages.append({"role": "assistant", "content": answer})
        st.rerun()


# ════════════════════════════════════════════════════════════
# Tab 2 — Market Stats
# ════════════════════════════════════════════════════════════

with tab_stats:
    st.subheader("Рынок новостроек Алматы")
    st.caption("Данные scraped с korter.kz · 242 объекта")

    listings = load_listings()

    # ── Top metrics ──
    total = len(listings)
    ready    = sum(1 for l in listings if l.get("constructionStatus") == "ready")
    building = sum(1 for l in listings if l.get("constructionStatus") == "construction")
    project  = sum(1 for l in listings if l.get("constructionStatus") == "project")
    on_sale  = sum(1 for l in listings if l.get("salesStatus") == "available")
    with_price = [l["minPrice"] for l in listings if l.get("minPrice")]

    cols = st.columns(5)
    cols[0].metric("Всего ЖК", total)
    cols[1].metric("Сдано", ready, f"{ready*100//total}%")
    cols[2].metric("Строится", building, f"{building*100//total}%")
    cols[3].metric("Проект", project)
    cols[4].metric("В продаже", on_sale)

    st.divider()

    # ── Charts row ──
    col_l, col_r = st.columns(2)

    with col_l:
        st.markdown("#### По статусу строительства")
        df_status = pd.DataFrame({
            "Статус": ["Сдан", "Строится", "Проект"],
            "Количество": [ready, building, project],
        }).set_index("Статус")
        st.bar_chart(df_status)

    with col_r:
        st.markdown("#### По районам (топ-10)")
        district_counts: dict[str, int] = {}
        for l in listings:
            d = l.get("subLocalityNominative") or "Другое / пригород"
            district_counts[d] = district_counts.get(d, 0) + 1
        top = sorted(district_counts.items(), key=lambda x: -x[1])[:10]
        df_dist = pd.DataFrame(top, columns=["Район", "ЖК"]).set_index("Район")
        st.bar_chart(df_dist)

    st.divider()

    # ── Price distribution ──
    st.markdown("#### Ценовое распределение")

    if with_price:
        prices_sorted = sorted(with_price)
        n = len(prices_sorted)
        brackets = [
            ("до 20 млн",  0,           20_000_000),
            ("20–40 млн",  20_000_001,  40_000_000),
            ("40–80 млн",  40_000_001,  80_000_000),
            ("80–150 млн", 80_000_001, 150_000_000),
            ("150 млн+",  150_000_001, 9_999_999_999),
        ]
        rows = []
        for label, lo, hi in brackets:
            count = sum(1 for p in prices_sorted if lo <= p <= hi)
            rows.append({"Ценовой диапазон": label, "Количество ЖК": count})
        st.bar_chart(pd.DataFrame(rows).set_index("Ценовой диапазон"))

        p25 = prices_sorted[int(0.25 * n)]
        med = int(statistics.median(prices_sorted))
        p75 = prices_sorted[int(0.75 * n)]

        pcols = st.columns(4)
        pcols[0].metric("Минимум",         f"{prices_sorted[0]/1_000_000:.1f} млн ₸")
        pcols[1].metric("25-й перцентиль", f"{p25/1_000_000:.0f} млн ₸")
        pcols[2].metric("Медиана",         f"{med/1_000_000:.0f} млн ₸")
        pcols[3].metric("Максимум",        f"{prices_sorted[-1]/1_000_000_000:.2f} млрд ₸")

    st.divider()

    # ── Top cheapest / most expensive ──
    col_cheap, col_exp = st.columns(2)

    with col_cheap:
        st.markdown("#### Самые доступные ЖК")
        cheap = sorted(
            [l for l in listings if l.get("minPrice")],
            key=lambda x: x["minPrice"]
        )[:8]
        rows_cheap = []
        for l in cheap:
            rows_cheap.append({
                "ЖК": l.get("name", "—"),
                "Цена от (млн ₸)": round(l["minPrice"] / 1_000_000, 1),
                "Статус": {"ready": "Сдан", "construction": "Строится", "project": "Проект"}.get(
                    l.get("constructionStatus"), "—"
                ),
            })
        st.dataframe(pd.DataFrame(rows_cheap), hide_index=True, use_container_width=True)

    with col_exp:
        st.markdown("#### Самые дорогие ЖК")
        expensive = sorted(
            [l for l in listings if l.get("minPrice")],
            key=lambda x: -x["minPrice"]
        )[:8]
        rows_exp = []
        for l in expensive:
            price = l["minPrice"]
            label = f"{price/1_000_000_000:.2f} млрд" if price >= 1_000_000_000 else f"{price/1_000_000:.0f} млн"
            rows_exp.append({
                "ЖК": l.get("name", "—"),
                "Цена от": label + " ₸",
                "Район": l.get("subLocalityNominative") or "—",
            })
        st.dataframe(pd.DataFrame(rows_exp), hide_index=True, use_container_width=True)


# ════════════════════════════════════════════════════════════
# Tab 3 — Voice Query
# ════════════════════════════════════════════════════════════

with tab_voice:
    st.subheader("Голосовой запрос")
    st.write(
        "Загрузите аудиофайл с вопросом на русском языке. "
        "Речь будет распознана через **OpenAI Whisper** и передана в RAG-пайплайн."
    )

    st.info(
        "Сгенерировать тестовый аудиофайл на macOS:\n\n"
        "```bash\n"
        'say -v Milena "Какие ЖК уже сданы в Медеуском районе?" -o query.aiff\n'
        "```"
    )

    uploaded = st.file_uploader(
        "Аудиофайл",
        type=["mp3", "wav", "m4a", "ogg", "webm", "aiff", "mp4"],
        help="Поддерживаемые форматы: mp3, wav, m4a, ogg, webm, aiff",
    )

    k_voice = st.slider("Глубина поиска (k)", 1, 15, 6, key="k_voice")

    if uploaded:
        st.audio(uploaded)
        if st.button("Распознать и найти", type="primary"):
            suffix = Path(uploaded.name).suffix or ".mp3"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(uploaded.getvalue())
                tmp_path = tmp.name

            try:
                with st.spinner("Распознавание речи (Whisper)…"):
                    from vision.voice import transcribe
                    transcript = transcribe(tmp_path)

                st.success(f"Распознанный текст: **{transcript}**")

                with st.spinner("Поиск ЖК…"):
                    chain = get_rag_chain(k_voice)
                    answer = chain.invoke(transcript)

                st.markdown("### Ответ")
                st.markdown(answer)

            except Exception as e:
                st.error(f"Ошибка: {e}")
            finally:
                os.unlink(tmp_path)
