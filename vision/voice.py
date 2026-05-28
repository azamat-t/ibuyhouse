"""
Voice query interface for the Korter real-estate agent.

Accepts an audio file (mp3/wav/m4a/ogg/webm), transcribes it with
OpenAI Whisper, then feeds the transcript to the LangGraph agent.

Why Whisper: it has strong Russian support, runs via the same OpenAI
API key already in use, and handles noisy/accented speech well.

Usage:
    python -m vision.voice query.mp3
    python -m vision.voice query.wav --k 6

Generate a test audio on macOS:
    say -v Milena "Какие ЖК уже сданы в Медеуском районе?" -o test_query.aiff
    ffmpeg -i test_query.aiff test_query.mp3   # or just use .aiff directly
"""

import sys
import uuid
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

SUPPORTED = {".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".wav", ".webm", ".ogg", ".aiff"}


def transcribe(audio_path: str | Path) -> str:
    """Transcribe an audio file to text using OpenAI Whisper.

    Args:
        audio_path: Path to an audio file.

    Returns:
        Transcribed text string (in the detected language).
    """
    from openai import OpenAI

    path = Path(audio_path)
    if not path.exists():
        raise FileNotFoundError(f"Audio file not found: {path}")
    if path.suffix.lower() not in SUPPORTED:
        raise ValueError(f"Unsupported format: {path.suffix}. Supported: {SUPPORTED}")

    client = OpenAI()
    with open(path, "rb") as f:
        transcript = client.audio.transcriptions.create(
            model="whisper-1",
            file=f,
            language="ru",  # hint for Russian; Whisper still auto-detects
        )
    return transcript.text


def voice_query(audio_path: str | Path, k: int = 6) -> str:
    """Transcribe audio and run the transcript through the RAG agent.

    Args:
        audio_path: Path to the audio file.
        k: Number of listings to retrieve (passed to the agent chain).

    Returns:
        Agent's answer as a string.
    """
    from rag.chain import build_chain

    text = transcribe(audio_path)
    print(f"Transcript: {text!r}")
    print()

    chain = build_chain(k=k)
    return chain.invoke(text)


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Voice query for Korter real-estate agent")
    parser.add_argument("audio_file", help="Path to audio file (mp3/wav/m4a/…)")
    parser.add_argument("--k", type=int, default=6, help="Number of listings to retrieve")
    parser.add_argument("--transcribe-only", action="store_true", help="Only transcribe, don't query")
    args = parser.parse_args()

    if args.transcribe_only:
        text = transcribe(args.audio_file)
        print(f"Transcript: {text}")
        return

    answer = voice_query(args.audio_file, k=args.k)
    print(f"Answer:\n{answer}")


if __name__ == "__main__":
    main()
