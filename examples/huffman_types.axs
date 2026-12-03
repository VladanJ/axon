module huffman_types

type Freq = Freq(sym: Int, count: Int)
type HNode = Leaf(sym: Int, freq: Int) | Branch(freq: Int, left: HNode, right: HNode)
type Code = Code(sym: Int, bits: Str)
type Cursor = Cursor(min: HNode, rest: List<HNode>)

