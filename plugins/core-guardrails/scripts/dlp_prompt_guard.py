#!/usr/bin/env python3
"""UserPromptSubmit: block prompts containing secrets. Security guard: fails closed."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as c  # noqa: E402

PATTERNS = [
    ("Anthropic API key", r"sk-ant-[A-Za-z0-9_\-]{16,}"),
    ("AWS access key", r"\bAKIA[0-9A-Z]{16}\b"),
    ("GitHub token", r"\bghp_[A-Za-z0-9]{30,}"),
    ("GitHub fine-grained token", r"\bgithub_pat_[A-Za-z0-9_]{22,}"),
    ("Stripe live key", r"\bsk_live_[A-Za-z0-9]{16,}"),
    ("private key block", r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----"),
    ("JWT", r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"),
]


def block_prompt(reason):
    c.block(reason, suppressOriginalPrompt=True)


def main():
    data = c.read_input()
    prompt = data.get("prompt")
    if not isinstance(prompt, str):
        return
    kinds = [name for name, pat in PATTERNS if re.search(pat, prompt)]
    if kinds:
        block_prompt("Prompt blocked: possible secret detected (%s). Remove it and describe the value "
                     "instead; keys belong in ~/.config/claude-api/." % ", ".join(kinds))


if __name__ == "__main__":
    c.run_main(main, True, block_prompt)
