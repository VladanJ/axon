// base64 (RFC 4648) encode + decode, rewritten in Axon. Verified against Python's base64.
module base64

fn alpha() -> Str { "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/" }
fn b64_char(i: Int) -> Str { alpha()[i] }
fn b64_val(c: Str) -> Int { b64_val_loop(c, 0) }
fn b64_val_loop(c: Str, i: Int) -> Int {
    if i >= 64 { -1 }
    else if alpha()[i] == c { i }
    else { b64_val_loop(c, i + 1) }
}

fn codes(s: Str) -> List<Int> { if s.len() == 0 { [] } else { cons(s[0].code(), codes(s.slice(1, s.len()))) } }

// ---- encode ----
fn b64_encode(bytes: List<Int>) -> Str { enc_triples(bytes) }

fn enc_triples(bs: List<Int>) -> Str {
    if bs.len() == 0 { "" }
    else if bs.len() == 1 { enc1(bs[0] & 255) }
    else if bs.len() == 2 { enc2(bs[0] & 255, bs[1] & 255) }
    else { enc3(bs[0] & 255, bs[1] & 255, bs[2] & 255) + enc_triples(bs.slice(3, bs.len())) }
}

fn enc3(b0: Int, b1: Int, b2: Int) -> Str {
    b64_char(shr(b0, 2)) + b64_char((shl(b0 & 3, 4)) | shr(b1, 4)) + b64_char(shl(b1 & 15, 2) | shr(b2, 6)) + b64_char(b2 & 63)
}

fn enc2(b0: Int, b1: Int) -> Str {
    b64_char(shr(b0, 2)) + b64_char(shl(b0 & 3, 4) | shr(b1, 4)) + b64_char(shl(b1 & 15, 2)) + "="
}

fn enc1(b0: Int) -> Str {
    b64_char(shr(b0, 2)) + b64_char(shl(b0 & 3, 4)) + "=="
}

// ---- decode ----
fn b64_decode(s: Str) -> List<Int> { dec_chars(s) }

fn dec_chars(s: Str) -> List<Int> {
    // strip padding, then decode 4 chars at a time
    let t = strip_pad(s)
    dec_quads(t)
}

fn strip_pad(s: Str) -> Str {
    if s.len() == 0 { "" }
    else if s[s.len() - 1] == "=" { strip_pad(s.slice(0, s.len() - 1)) }
    else { s }
}

fn dec_quads(s: Str) -> List<Int> {
    if s.len() == 0 { [] }
    else if s.len() == 1 { [] }
    else if s.len() == 2 { dec2(b64_val(s[0]), b64_val(s[1])) }
    else if s.len() == 3 { dec3(b64_val(s[0]), b64_val(s[1]), b64_val(s[2])) }
    else { cat(dec4(b64_val(s[0]), b64_val(s[1]), b64_val(s[2]), b64_val(s[3])), dec_quads(s.slice(4, s.len()))) }
}

fn dec4(v0: Int, v1: Int, v2: Int, v3: Int) -> List<Int> {
    [shl(v0, 2) | shr(v1, 4), shl(v1 & 15, 4) | shr(v2, 2), shl(v2 & 3, 6) | v3]
}

fn dec3(v0: Int, v1: Int, v2: Int) -> List<Int> {
    [shl(v0, 2) | shr(v1, 4), shl(v1 & 15, 4) | shr(v2, 2)]
}

fn dec2(v0: Int, v1: Int) -> List<Int> {
    [shl(v0, 2) | shr(v1, 4)]
}

test encode_hello: b64_encode(codes("hello")) == "aGVsbG8="
test encode_hi: b64_encode(codes("hi")) == "aGk="
test encode_fox: b64_encode(codes("The quick brown fox jumps over the lazy dog")) == "VGhlIHF1aWNrIGJyb3duIGZveCBqdW1wcyBvdmVyIHRoZSBsYXp5IGRvZw=="
test decode_hello: b64_decode("aGVsbG8=") == codes("hello")
test roundtrip_fox: b64_decode(b64_encode(codes("hello world"))) == codes("hello world")
