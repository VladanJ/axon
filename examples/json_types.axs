module json_types

type Json = JNull | JBool(v: Bool) | JInt(v: Int) | JStr(v: Str) | JList(items: List<Json>) | JObj(pairs: List<Pair>)
type Pair = P(key: Str, val: Json)
type Read = R(val: Json, next: Int)
