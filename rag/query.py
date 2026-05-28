"""
Interactive CLI for the Korter RAG pipeline.

Usage:
    python rag/query.py                      # interactive REPL
    python rag/query.py "ЖК до 30 млн тг"  # single question
"""

import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def main():
    # Lazy import so env is loaded first
    from rag.chain import build_chain

    chain = build_chain(k=6)
    print("Korter RAG — помощник по недвижимости Алматы")
    print("Введите вопрос или 'exit' для выхода.\n")

    if len(sys.argv) > 1:
        question = " ".join(sys.argv[1:])
        print(f"Вопрос: {question}\n")
        answer = chain.invoke(question)
        print(answer)
        return

    while True:
        try:
            question = input("Вы: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not question or question.lower() in ("exit", "quit", "выход"):
            break
        answer = chain.invoke(question)
        print(f"\nАссистент: {answer}\n")


if __name__ == "__main__":
    main()
