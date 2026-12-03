// Huffman coding (v0.54): a binary min-heap priority queue + a recursive Huffman tree, rewritten
// in Axon. The heap invariant (parent freq <= children freq) is checked in a unit test; the codes'
// optimality is verified against a Python heapq reference.
module huffman

import huffman_types


fn node_freq(n: huffman_types.HNode) -> Int { match n { huffman_types.Leaf(_, f) => f, huffman_types.Branch(f, _, _) => f } }

// ---- binary min-heap over List<huffman_types.HNode> (children at 2i+1, 2i+2) ----
fn swap(h: List<huffman_types.HNode>, i: Int, j: Int) -> List<huffman_types.HNode> {
    let a = h[i]
    let b = h[j]
    set(set(h, i, b), j, a)
}

fn sift_up(h: List<huffman_types.HNode>, i: Int) -> List<huffman_types.HNode> {
    if i == 0 { h }
    else {
        let p = (i - 1) / 2
        if node_freq(h[i]) < node_freq(h[p]) { sift_up(swap(h, i, p), p) }
        else { h }
    }
}

fn heap_push(h: List<huffman_types.HNode>, n: huffman_types.HNode) -> List<huffman_types.HNode> { sift_up(push(h, n), h.len()) }

fn sift_down(h: List<huffman_types.HNode>, i: Int) -> List<huffman_types.HNode> {
    let l = 2 * i + 1
    if l >= h.len() { h }
    else {
        let r = 2 * i + 2
        let m = if r < h.len() && node_freq(h[r]) < node_freq(h[l]) { r } else { l }
        if node_freq(h[m]) < node_freq(h[i]) { sift_down(swap(h, i, m), m) }
        else { h }
    }
}

fn heap_pop(h: List<huffman_types.HNode>) -> huffman_types.Cursor
requires h.len() > 0
{
    if h.len() == 1 { huffman_types.Cursor(h[0], []) }
    else { huffman_types.Cursor(h[0], sift_down(cons(h[h.len() - 1], h.slice(1, h.len() - 1)), 0)) }
}

// ---- Huffman ----
fn build_heap(freqs: List<huffman_types.Freq>) -> List<huffman_types.HNode> {
    if freqs.len() == 0 { [] }
    else { match freqs[0] { huffman_types.Freq(s, c) => heap_push(build_heap(freqs.slice(1, freqs.len())), huffman_types.Leaf(s, c)) } }
}

fn build_tree(h: List<huffman_types.HNode>) -> huffman_types.HNode {
    if h.len() == 1 { h[0] }
    else {
        match heap_pop(h) {
            huffman_types.Cursor(a, h1) => match heap_pop(h1) {
                huffman_types.Cursor(b, h2) => build_tree(heap_push(h2, huffman_types.Branch(node_freq(a) + node_freq(b), a, b))),
            },
        }
    }
}

fn codes(n: huffman_types.HNode, prefix: Str) -> List<huffman_types.Code> {
    match n {
        huffman_types.Leaf(sym, _) => [huffman_types.Code(sym, prefix)],
        huffman_types.Branch(_, l, r) => cat(codes(l, prefix + "0"), codes(r, prefix + "1")),
    }
}

fn huffman_codes(freqs: List<huffman_types.Freq>) -> List<huffman_types.Code> {
    let heap = build_heap(freqs)
    if heap.len() == 0 { [] }
    else { codes(build_tree(heap), "") }
}

fn find_len(cs: List<huffman_types.Code>, sym: Int) -> Int {
    if cs.len() == 0 { 0 }
    else { match cs[0] { huffman_types.Code(s, bits) => if s == sym { bits.len() } else { find_len(cs.slice(1, cs.len()), sym) } } }
}

fn total_bits(freqs: List<huffman_types.Freq>) -> Int
requires freqs.all(|f| match f { huffman_types.Freq(s, c) => c >= -1000000000 && c <= 1000000000 })
{ total_bits_loop(freqs, huffman_codes(freqs)) }

fn total_bits_loop(freqs: List<huffman_types.Freq>, cs: List<huffman_types.Code>) -> Int {
    if freqs.len() == 0 { 0 }
    else { match freqs[0] { huffman_types.Freq(s, c) => c * find_len(cs, s) + total_bits_loop(freqs.slice(1, freqs.len()), cs) } }
}

fn heap_ok(h: List<huffman_types.HNode>, i: Int) -> Bool
requires i >= 0 && i <= h.len()
{
    let l = 2 * i + 1
    if l >= h.len() { true }
    else {
        let r = 2 * i + 2
        let m = if r < h.len() && node_freq(h[r]) < node_freq(h[l]) { r } else { l }
        if node_freq(h[m]) < node_freq(h[i]) { false }
        else if r < h.len() { heap_ok(h, l) && heap_ok(h, r) }
        else { heap_ok(h, l) }
    }
}

fn is_prefix_free(cs: List<huffman_types.Code>) -> Bool {
    if cs.len() == 0 { true }
    else { match cs[0] { huffman_types.Code(_, bits) => no_prefix(bits, cs.slice(1, cs.len())) && is_prefix_free(cs.slice(1, cs.len())) } }
}

fn no_prefix(bits: Str, rest: List<huffman_types.Code>) -> Bool {
    if rest.len() == 0 { true }
    else { match rest[0] { huffman_types.Code(_, b) => (bits != b && !b.starts_with(bits) && !bits.starts_with(b)) && no_prefix(bits, rest.slice(1, rest.len())) } }
}

test single_symbol: huffman_codes([huffman_types.Freq(5, 9)]) == [huffman_types.Code(5, "")]
test two_symbols: total_bits([huffman_types.Freq(1, 3), huffman_types.Freq(2, 2)]) == 5
test three_symbols: total_bits([huffman_types.Freq(1, 3), huffman_types.Freq(2, 2), huffman_types.Freq(3, 1)]) == 9
test prefix_code: is_prefix_free(huffman_codes([huffman_types.Freq(1, 5), huffman_types.Freq(2, 4), huffman_types.Freq(3, 3), huffman_types.Freq(4, 2), huffman_types.Freq(5, 1)])) == true
test heap_invariant: heap_ok(build_heap([huffman_types.Freq(1, 5), huffman_types.Freq(2, 4), huffman_types.Freq(3, 3), huffman_types.Freq(4, 2), huffman_types.Freq(5, 1), huffman_types.Freq(6, 7), huffman_types.Freq(7, 1)]), 0) == true
