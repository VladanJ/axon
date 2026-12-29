# Looks right. Is it?

A tour of Axon in the browser: eight short programs that look right. You guess, then Axon answers with a proof, or with the input that breaks the program. Every program can be edited, and the last page is yours.

```sh
python3 tools/tour_page.py                      # builds showcase/tour/site (downloads z3 for browsers once, 6.5 MB)
python3 -m http.server -d showcase/tour/site    # then open http://localhost:8000
```

| File | What it is |
|---|---|
| [`programs/`](./programs) | The programs, with their mistakes and repairs |
| [`page.html`](./page.html) | The page and its texts |
| [`ask.py`](./ask.py) | One question to Axon and its answer in few words; the browser and the build tool both use it |
| [`worker.mjs`](./worker.mjs) | Starts Python (Pyodide), Axon and z3 in the browser |
| [`answers.json`](./answers.json) | Stored answers, shown while Axon is still loading |

The browser runs the same `axon*.py` files as the command line. `python3 tools/tour_page.py --check`, a step of the gate, fails if Axon no longer gives the stored answers.

There are no timers in the browser's Python, so the page stops Axon after 30 seconds without an answer. Pyodide itself comes from cdn.jsdelivr.net.
