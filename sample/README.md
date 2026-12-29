Made-up chats: Mara and her kite shop do not exist. `make.py` writes `chats/`; `answers.json` holds the model's stored answers so the demo and tests run without an account.

If you change a prompt or the chats, record the answers again (about 700,000 tokens): run `EYE_HOME=/tmp/kites bin/eye start --yes --compare --name Mara --chats sample/chats --since 2026-01-01`, then merge `/tmp/kites/cache/*.json` into `answers.json` by file name.
