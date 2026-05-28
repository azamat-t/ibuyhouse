"""
RAG chain: retrieve relevant listings from Qdrant, then answer via Claude.

LLM choice: claude-sonnet-4-6
- Reasoning: strong instruction following and long-context handling for
  synthesizing multiple listings; better than GPT-4o-mini at nuanced Russian
  and structured comparisons. Cost/quality tradeoff is justified for a
  real-estate assistant where accuracy matters more than raw throughput.

Temperature: 0.2
- Low temperature for factual retrieval-based answers; enough variation to
  avoid robotic responses but prevents hallucinating prices or addresses.

All LLM calls are traced via LangSmith when LANGCHAIN_TRACING_V2=true.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.prompts import ChatPromptTemplate
from langchain_anthropic import ChatAnthropic
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough
from langchain_openai import OpenAIEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient

load_dotenv()

QDRANT_PATH = Path(__file__).parent.parent / "qdrant_db"
COLLECTION_NAME = "korter_almaty"

SYSTEM_PROMPT = """Ты — помощник по недвижимости в Алматы. Твоя задача — помочь пользователю найти подходящий жилой комплекс на основе данных с портала korter.kz.

Отвечай только на основе предоставленных данных о ЖК. Если информации недостаточно — так и скажи, не придумывай.

При ответе:
- Называй конкретные ЖК с ценами и адресами
- Упоминай статус строительства (проект / строится / сдан)
- Добавляй ссылки на страницы ЖК
- Если несколько вариантов — структурируй список

Данные о жилых комплексах:
{context}"""

HUMAN_PROMPT = "{question}"


def build_vectorstore() -> QdrantVectorStore:
    """Create and return the Qdrant vectorstore (opens the client once)."""
    embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
    client = QdrantClient(path=str(QDRANT_PATH))
    return QdrantVectorStore(
        client=client,
        collection_name=COLLECTION_NAME,
        embedding=embeddings,
    )


def build_chain_from_vectorstore(vectorstore: QdrantVectorStore, k: int = 6):
    """Build a RAG chain from an existing vectorstore.

    k: number of listings to retrieve per query.
    Returns a LangChain Runnable: str -> str
    """
    retriever = vectorstore.as_retriever(search_kwargs={"k": k})

    llm = ChatAnthropic(
        model="claude-sonnet-4-6",
        temperature=0.2,
        max_tokens=2048,
    )

    prompt = ChatPromptTemplate.from_messages(
        [("system", SYSTEM_PROMPT), ("human", HUMAN_PROMPT)]
    )

    def format_docs(docs):
        return "\n\n---\n\n".join(doc.page_content for doc in docs)

    chain = (
        {"context": retriever | format_docs, "question": RunnablePassthrough()}
        | prompt
        | llm
        | StrOutputParser()
    )

    return chain


def build_chain(k: int = 6):
    """Convenience wrapper: build vectorstore + chain in one call."""
    return build_chain_from_vectorstore(build_vectorstore(), k=k)


def ask(question: str, k: int = 6) -> str:
    """One-shot convenience function: ingest must have run first."""
    return build_chain(k=k).invoke(question)
