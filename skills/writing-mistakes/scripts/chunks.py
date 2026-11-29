#!/usr/bin/env python3
"""Cut the corpus into chunk files, one per annotator.

  chunks/w_NNN.txt  messages the person typed (everything that is not a pasted dictation)
  chunks/s_NNN.txt  raw speech: what the person said before the dictation app rewrote it
  chunk_index.json  the chunk names and the word counts the rates are divided by

Usage: chunks.py --work DIR [--language en] [--chunk-chars 18000]
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import cap, read_jsonl, tokens  # noqa: E402


def flush(folder, prefix, blocks, limit):
    files, buf, size = [], [], 0
    for block in blocks:
        if buf and size + len(block) > limit:
            files.append(buf)
            buf, size = [], 0
        buf.append(block)
        size += len(block)
    if buf:
        files.append(buf)
    names = []
    for i, buf in enumerate(files):
        names.append(f"{prefix}_{i:03d}.txt")
        with open(os.path.join(folder, names[-1]), "w") as handle:
            handle.write("\n\n".join(buf) + "\n")
    return names


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", required=True)
    parser.add_argument("--language", default="en", help="code of the audited language, as the dictation app reports it")
    parser.add_argument("--chunk-chars", type=int, default=18000)
    args = parser.parse_args()

    folder = os.path.join(args.work, "chunks")
    os.makedirs(folder, exist_ok=True)
    for name in os.listdir(folder):
        os.remove(os.path.join(folder, name))

    written, written_words = [], 0
    for m in read_jsonl(os.path.join(args.work, "corpus.jsonl")):
        if m["input"] == "dictated":
            continue
        body = cap(m["text"])
        written_words += len(tokens(body))
        device = "phone" if m.get("device") == "mobile" else "desktop"
        written.append(f"### {m['id']} [{device}; {m['input']}]\n{body}")

    spoken, spoken_words = [], 0
    for d in read_jsonl(os.path.join(args.work, "speech.jsonl")):
        if (d.get("lang") or args.language) != args.language:
            continue
        body = cap(d["spoken"])
        spoken_words += len(tokens(body))
        spoken.append(f"### {d['id']}\n{body}")

    index = dict(w=flush(folder, "w", written, args.chunk_chars), s=flush(folder, "s", spoken, args.chunk_chars),
                 language=args.language)
    with open(os.path.join(args.work, "chunk_index.json"), "w") as handle:
        json.dump(index, handle)
    print(f"typed: {len(written)} messages, {written_words} words, {len(index['w'])} chunks")
    print(f"spoken: {len(spoken)} dictations, {spoken_words} words, {len(index['s'])} chunks")
    print("workflow args:", json.dumps(dict(written=len(index["w"]), spoken=len(index["s"]))))


if __name__ == "__main__":
    main()
