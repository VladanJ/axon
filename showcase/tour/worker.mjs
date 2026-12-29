// Axon in a browser: Python (Pyodide), the files of Axon as they are in the repository, and z3.
const at = f => new URL(f, import.meta.url).href
const BIG = {'z3/libz3.wasm': 9097893}
let py, total = 0, got = 0

async function load(f) {
  const r = await fetch(at(f)); if (!r.ok) throw Error(f + ': ' + r.status)
  if (!BIG[f]) return new Uint8Array(await r.arrayBuffer())
  const out = new Uint8Array(BIG[f]); let n = 0
  for (const read = r.body.getReader(); ;) { const {done, value} = await read.read(); if (done) break; out.set(value, n); n += value.length; got = n; postMessage({kind: 'progress', part: n / BIG[f]}) }
  return out
}
async function start() {
  const {files, pyodide} = await (await fetch(at('files.json'))).json()
  const [{loadPyodide}, ...data] = await Promise.all([import(pyodide + 'pyodide.mjs'), ...files.map(load)])
  py = await loadPyodide({indexURL: pyodide})
  py.FS.mkdirTree('/axon/z3/lib')
  files.forEach((f, i) => py.FS.writeFile('/axon/' + (f === 'z3/libz3.wasm' ? 'z3/lib/libz3.so' : f), data[i]))
  py.runPython(`
import os, signal, sys
sys.path.insert(0, '/axon'); os.chdir('/axon')
# There are no timers here. The page stops this worker if an answer takes too long.
if not hasattr(signal, 'SIGALRM'): signal.SIGALRM = 14
if not hasattr(signal, 'ITIMER_REAL'): signal.ITIMER_REAL = 0
signal.signal = lambda *a: None
signal.setitimer = lambda *a: (0.0, 0.0)
import json, ask
def answer(what, text, before):
    open('program.axs', 'w').write(text)
    if before: open('before.axs', 'w').write(before)
    return ask.rust('program.axs') if what == 'rust' else json.dumps(ask.ask('program.axs', 'before.axs' if before else None))
`)
  py.globals.get('answer')('ask', 'fn f(n: Int) -> Int requires n < 9 ensures result < 10 { n + 1 }', '') // so that the first real answer is fast
  postMessage({kind: 'ready'})
}
const started = start().catch(e => postMessage({kind: 'failed', why: String(e).slice(0, 300)}))
onmessage = async ({data: {id, what, text, before}}) => {
  await started
  if (!py) return
  try { postMessage({kind: 'answer', id, text: py.globals.get('answer')(what, text, before || '')}) }
  catch (e) { postMessage({kind: 'answer', id, broken: String(e).trim().split('\n').pop()}) }
}
