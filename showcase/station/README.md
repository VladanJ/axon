# Try to crash this station

Open [`index.html`](./index.html) in a browser. It is one file and needs no server.

| File | What it is |
|---|---|
| [`examples/station.axs`](../../examples/station.axs) | The program, its rules, and the trains that check it |
| [`first_try.axs`](./first_try.axs) | The first version: proved, tested, and wrong |
| [`page.html`](./page.html) | The page without its numbers |
| [`wasm/`](./wasm/) | A thin layer that passes numbers between the page and the crate that Axon writes |
| `index.html` | Built from all of these; do not edit it |

```sh
python3 axon.py prove examples/station.axs ask cancel passed arrived left quiet
python3 axon.py test  examples/station.axs          # also runs both models
python3 tools/station_mistakes.py                   # plants 170 mistakes, about a minute
python3 tools/station_page.py                       # builds index.html (cargo and the target wasm32-unknown-unknown)
```

It is a toy: every train stops at red, and every sensor works.
