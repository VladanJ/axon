// SHA-256 (FIPS 180-4), rewritten in Axon. Verified against Python's hashlib.sha256.
module sha256

fn mask32(x: Int) -> Int { x & 0xffffffff }
fn rotr(x: Int, n: Int) -> Int { (shr(x, n) | shl(x, 32 - n)) & 0xffffffff }

fn codes(s: Str) -> List<Int> {
    if s.len() == 0 { [] } else { cons(s[0].code(), codes(s.slice(1, s.len()))) }
}

fn h0() -> List<Int> { [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19] }

fn k(i: Int) -> Int {
    let t = [0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
             0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
             0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
             0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
             0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
             0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
             0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
             0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2]
    t[i]
}

// ---- message padding: append 0x80, zeros, then the 64-bit bit-length (big-endian) ----
fn sha256(bytes: List<Int>) -> List<Int> { compress(pad(bytes, bytes.len() * 8), h0()) }

fn pad(bytes: List<Int>, bitlen: Int) -> List<Int> {
    pad2(push(bytes, 0x80), bitlen)
}

fn pad2(bytes: List<Int>, bitlen: Int) -> List<Int> {
    if bytes.len() % 64 == 56 { cat(bytes, len_bytes(bitlen)) }
    else { pad2(push(bytes, 0), bitlen) }
}

fn len_bytes(n: Int) -> List<Int> {
    [shr(n, 56) & 0xff, shr(n, 48) & 0xff, shr(n, 40) & 0xff, shr(n, 32) & 0xff,
     shr(n, 24) & 0xff, shr(n, 16) & 0xff, shr(n, 8) & 0xff, n & 0xff]
}

// ---- compression ----
fn compress(padded: List<Int>, state: List<Int>) -> List<Int> {
    if padded.len() == 0 { state }
    else { compress(padded.slice(64, padded.len()), round_block(words(padded.slice(0, 64)), state)) }
}

// expand the 16 words of a block into 64 words
fn words(block: List<Int>) -> List<Int> { words_hi(block_to_words(block, 0)) }

fn block_to_words(block: List<Int>, i: Int) -> List<Int> {
    if i >= block.len() { [] }
    else { cons((shl(block[i], 24) | shl(block[i+1], 16) | shl(block[i+2], 8) | block[i+3]), block_to_words(block, i + 4)) }
}

fn words_hi(w: List<Int>) -> List<Int> {
    if w.len() >= 64 { w }
    else {
        let s0 = rotr(w[w.len() - 15], 7) ^ rotr(w[w.len() - 15], 18) ^ shr(w[w.len() - 15], 3)
        let s1 = rotr(w[w.len() - 2], 17) ^ rotr(w[w.len() - 2], 19) ^ shr(w[w.len() - 2], 10)
        words_hi(push(w, mask32(s1 + w[w.len() - 7] + s0 + w[w.len() - 16])))
    }
}

// 64 rounds over the 64-word schedule, updating the 8-word state
fn round_block(w: List<Int>, state: List<Int>) -> List<Int> { add(state, rounds(w, 0, state)) }

fn rounds(w: List<Int>, i: Int, s: List<Int>) -> List<Int> {
    if i >= 64 { s }
    else {
        let a = s[0]; let b = s[1]; let c = s[2]; let d = s[3]
        let e = s[4]; let f = s[5]; let g = s[6]; let h = s[7]
        let s1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25)
        let ch = (e & f) ^ ((~e) & g)
        let temp1 = mask32(h + s1 + ch + k(i) + w[i])
        let s0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22)
        let maj = (a & b) ^ (a & c) ^ (b & c)
        let temp2 = mask32(s0 + maj)
        rounds(w, i + 1, [mask32(temp1 + temp2), a, b, c, mask32(d + temp1), e, f, g])
    }
}

fn add(s: List<Int>, state: List<Int>) -> List<Int> {
    [mask32(s[0] + state[0]), mask32(s[1] + state[1]), mask32(s[2] + state[2]), mask32(s[3] + state[3]),
     mask32(s[4] + state[4]), mask32(s[5] + state[5]), mask32(s[6] + state[6]), mask32(s[7] + state[7])]
}

test empty: sha256([]) == [0xe3b0c442, 0x98fc1c14, 0x9afbf4c8, 0x996fb924, 0x27ae41e4, 0x649b934c, 0xa495991b, 0x7852b855]
test abc: sha256(codes("abc")) == [0xba7816bf, 0x8f01cfea, 0x414140de, 0x5dae2223, 0xb00361a3, 0x96177a9c, 0xb410ff61, 0xf20015ad]
test two_block: sha256(codes("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq")) == [0x248d6a61, 0xd20638b8, 0xe5c02693, 0x0c3e6039, 0xa33ce459, 0x64ff2167, 0xf6ecedd4, 0x19db06c1]
