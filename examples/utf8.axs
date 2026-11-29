// UTF-8 (RFC 3629) encoder/decoder, rewritten in Axon. Verified against Python's str.encode/decode.
module utf8

// ---- encode: Unicode code points -> UTF-8 bytes ----
fn utf8_encode(s: Str) -> List<Int> { enc_codes(codes(s)) }

fn enc_codes(cps: List<Int>) -> List<Int> {
    if cps.len() == 0 { [] }
    else { cat(enc_one(cps[0]), enc_codes(cps.slice(1, cps.len()))) }
}

fn enc_one(cp: Int) -> List<Int> {
    if cp < 0x80 { [cp] }
    else if cp < 0x800 { [0xC0 | shr(cp, 6), 0x80 | (cp & 0x3F)] }
    else if cp < 0x10000 { [0xE0 | shr(cp, 12), 0x80 | (shr(cp, 6) & 0x3F), 0x80 | (cp & 0x3F)] }
    else { [0xF0 | shr(cp, 18), 0x80 | (shr(cp, 12) & 0x3F), 0x80 | (shr(cp, 6) & 0x3F), 0x80 | (cp & 0x3F)] }
}

// ---- decode: UTF-8 bytes -> Unicode code points (assumes valid input) ----
fn utf8_decode(bs: List<Int>) -> Str { text(dec_bytes(bs)) }

fn seq_len(b0: Int) -> Int {
    if b0 < 0x80 { 1 }
    else if b0 & 0xE0 == 0xC0 { 2 }
    else if b0 & 0xF0 == 0xE0 { 3 }
    else if b0 & 0xF8 == 0xF0 { 4 }
    else { 1 }  // invalid lead byte: treated as one byte (best-effort)
}

fn dec_bytes(bs: List<Int>) -> List<Int> {
    if bs.len() == 0 { [] }
    else {
        let n = if bs.len() >= seq_len(bs[0]) { seq_len(bs[0]) } else { 1 }
        cons(dec_one(bs, n), dec_bytes(bs.slice(n, bs.len())))
    }
}

fn dec_one(bs: List<Int>, n: Int) -> Int {
    if n == 1 { bs[0] & 0xFF }
    else if n == 2 { shl(bs[0] & 0x1F, 6) | (bs[1] & 0x3F) }
    else if n == 3 { shl(bs[0] & 0x0F, 12) | shl(bs[1] & 0x3F, 6) | (bs[2] & 0x3F) }
    else { shl(bs[0] & 0x07, 18) | shl(bs[1] & 0x3F, 12) | shl(bs[2] & 0x3F, 6) | (bs[3] & 0x3F) }
}

test encode_ascii: utf8_encode("hello") == [104, 101, 108, 108, 111]
test encode_2byte: utf8_encode("é") == [0xC3, 0xA9]
test encode_3byte: utf8_encode("€") == [0xE2, 0x82, 0xAC]
test encode_4byte: utf8_encode("😀") == [0xF0, 0x9F, 0x98, 0x80]
test decode_2byte: utf8_decode([0xC3, 0xA9]) == "é"
test decode_emoji: utf8_decode([0xF0, 0x9F, 0x98, 0x80]) == "😀"
test roundtrip: utf8_decode(utf8_encode("héllo wörld 😀")) == "héllo wörld 😀"
