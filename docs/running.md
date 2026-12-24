# Other ways to run Hearsay

[Back to the README](../README.md), which has the usual way. These commands assume you have done that first.

## With Docker

This is optional. It replaces the Python setup above.

```sh
docker build -t hearsay .
docker run --rm -p 127.0.0.1:8000:8000 hearsay    # then open http://127.0.0.1:8000
docker run --rm hearsay test                      # the 60 cases
```

Keep the `127.0.0.1:` in front of the port. There is no login, and without it other computers on your network could reach
the server.

## With your own agents

While the server runs, any MCP client on this computer can connect to `http://127.0.0.1:8000/mcp`. In Claude Code:

```sh
claude mcp add --transport http hearsay http://127.0.0.1:8000/mcp
```

Your agents then share one record with the web pages: whatever they file or claim shows up there, and anything that needs
a person waits under Decisions. The tools are `evidence_kinds`, `recall`, `file_document`, `propose` and `check_order`.

## As a web page with no server

```sh
.venv/bin/python -m hearsay site demo-site
.venv/bin/python -m http.server -d demo-site    # then open http://127.0.0.1:8000
```

To put it online with GitHub Pages, choose "GitHub Actions" under Settings > Pages, then run "Publish the demo" from the
Actions tab. Visitors download about 7 MB the first time, most of it from cdn.jsdelivr.net.

## With an AI reader

```sh
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
.venv/bin/python -m hearsay serve --reader ai     # notes added on the pages are read by the model
.venv/bin/python -m hearsay demo --reader ai
.venv/bin/python -m hearsay test --reader ai
```

With `serve` and `demo`, the model acts as the agent: it gets the note and the memories the agent recalled, and says which
of them changed its mind. With `test` it only reads the notes, so that the four setups are compared on the same readings.

This costs money, and the text of each note and recalled memory goes to Anthropic. The test makes 114 short requests to
Claude Opus 5.6, one per different note. That model keeps requests for 30 days, so use invented notes only.

## On Meko

```sh
cp .env.example .env        # add your Meko API key and a long random signing key
.venv/bin/python -m hearsay demo --live
.venv/bin/python -m hearsay serve --live        # the web pages on the same records
```

One run uses about 7 searches and 15 conversation turns, and prints the exact count. Meko Cloud's free allowance doesn't
renew, so use the offline demo or your own Meko for everyday work.

**Your own Meko** is free and needs no account. [Meko's installer](https://github.com/yugabyte/meko) works on Linux and
Apple Silicon Macs:

```sh
curl -fsSL https://mekodata.ai/install.sh | sh
meko token                  # use this as MEKO_API_KEY in .env, and set MEKO_URL=http://127.0.0.1:7777/mcp
```

To check Hearsay against it, on its own test datapacks:

```sh
MEKO_TEST_URL=http://127.0.0.1:7777/mcp MEKO_TEST_KEY="$(meko token)" .venv/bin/python -m pytest tests/test_real_meko.py
```
