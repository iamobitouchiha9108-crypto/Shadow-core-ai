# Shadow-core-ai

A personal, offline-first AI system built in a single Python file — featuring a from-scratch byte-level BPE tokenizer, a NumPy-only decoder-only Transformer with hand-written backpropagation + Adam optimizer, SQLite memory, deterministic tools, and a built-in web dashboard.

---

## Seeking Code Review, Bug Fixes & Contributions

This project is currently in active development and may contain **bugs, incomplete logic, or missing implementations**.

If you are a Python / ML / AI developer and spot anything broken, inefficient, or missing, **your help is highly appreciated!**

### How You Can Help:
- **Fix Bugs & Errors:** Identify and resolve runtime errors, math/backprop issues, or edge cases.
- **Complete Missing Code:** Fill in any incomplete functions, tool handlers, or voice/web features.
- **Optimize Performance:** Improve NumPy operations, training speed, or memory handling.
- **Code Review:** Suggest cleaner architecture or better practices while keeping it lightweight.

---

## Requirements

Only `numpy` is required: `pip install numpy`

## Quick Start

- Interactive chat: `python3 Shadow-core-ai.py`
- Web dashboard: `python3 Shadow-core-ai.py web`
- Train local model: `python3 Shadow-core-ai.py train data.jsonl`
- Check status: `python3 Shadow-core-ai.py status`

---

## How to Contribute

1. **Fork** this repository.
2. Fix the bugs or add the missing code.
3. Open a **Pull Request (PR)** with a brief explanation of your changes (or open an **Issue** to report a bug).

Every single fix and suggestion counts. Thank you for checking out **Shadow-core-ai**!
