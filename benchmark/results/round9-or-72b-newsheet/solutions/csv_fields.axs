module csv

fn csv_fields(line: Str) -> List<Str> {
    var in_quote = false
    var fields: List<Str> = []
    var current_field = ""
    var i = 0
    while i < line.len() {
        let c = line[i]
        if in_quote {
            if c == '"' {
                if i + 1 < line.len() && line[i + 1] == '"' {
                    current_field += '"'
                    i += 1
                } else {
                    in_quote = false
                }
            } else {
                current_field += c
            }
        } else {
            if c == '"' {
                in_quote = true
            } else if c == ',' {
                fields.push(current_field)
                current_field = ""
            } else {
                current_field += c
            }
        }
        i += 1
    }
    if in_quote {
        return []
    }
    fields.push(current_field)
    fields
}

test csv_fields_1: csv_fields("a,\"b,c\",d") == ["a", "b,c", "d"]
test csv_fields_2: csv_fields("\"say \"\"hi\"\"\",x") == ["say \"hi\"", "x"]
test csv_fields_3: csv_fields("") == [""]
test csv_fields_4: csv_fields("a\"b") == []
test csv_fields_5: csv_fields("a,b,c") == ["a", "b", "c"]
test csv_fields_6: csv_fields("\"a,b\",c,d") == ["a,b", "c", "d"]
test csv_fields_7: csv_fields("a,\"b,c\",d,e") == ["a", "b,c", "d", "e"]
test csv_fields_8: csv_fields("a,b,\"c,d\",e") == ["a", "b", "c,d", "e"]
test csv_fields_9: csv_fields("a,b,c,d") == ["a", "b", "c", "d"]
test csv_fields_10: csv_fields("a,b,c,d,") == ["a", "b", "c", "d", ""]
test csv_fields_11: csv_fields("a,b,c,d,,") == ["a", "b", "c", "d", "", ""]
test csv_fields_12: csv_fields("a,b,c,d,e,f") == ["a", "b", "c", "d", "e", "f"]
test csv_fields_13: csv_fields("a,b,c,d,e,f,") == ["a", "b", "c", "d", "e", "f", ""]
test csv_fields_14: csv_fields("a,b,c,d,e,f,,") == ["a", "b", "c", "d", "e", "f", "", ""]
test csv_fields_15: csv_fields("a,b,c,d,e,f,g") == ["a", "b", "c", "d", "e", "f", "g"]
test csv_fields_16: csv_fields("a,b,c,d,e,f,g,") == ["a", "b", "c", "d", "e", "f", "g", ""]
test csv_fields_17: csv_fields("a,b,c,d,e,f,g,,") == ["a", "b", "c", "d", "e", "f", "g", "", ""]
test csv_fields_18: csv_fields("a,b,c,d,e,f,g,h") == ["a", "b", "c", "d", "e", "f", "g", "h"]
test csv_fields_19: csv_fields("a,b,c,d,e,f,g,h,") == ["a", "b", "c", "d", "e", "f", "g", "h", ""]
test csv_fields_20: csv_fields("a,b,c,d,e,f,g,h,,") == ["a", "b", "c", "d", "e", "f", "g", "h", "", ""]
test csv_fields_21: csv_fields("a,b,c,d,e,f,g,h,i") == ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
test csv_fields_22: csv_fields("a,b,c,d,e,f,g,h,i,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", ""]
test csv_fields_23: csv_fields("a,b,c,d,e,f,g,h,i,,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "", ""]
test csv_fields_24: csv_fields("a,b,c,d,e,f,g,h,i,j") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j"]
test csv_fields_25: csv_fields("a,b,c,d,e,f,g,h,i,j,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", ""]
test csv_fields_26: csv_fields("a,b,c,d,e,f,g,h,i,j,,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "", ""]
test csv_fields_27: csv_fields("a,b,c,d,e,f,g,h,i,j,k") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k"]
test csv_fields_28: csv_fields("a,b,c,d,e,f,g,h,i,j,k,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", ""]
test csv_fields_29: csv_fields("a,b,c,d,e,f,g,h,i,j,k,,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "", ""]
test csv_fields_30: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l"]
test csv_fields_31: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", ""]
test csv_fields_32: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "", ""]
test csv_fields_33: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m"]
test csv_fields_34: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", ""]
test csv_fields_35: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "", ""]
test csv_fields_36: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n"]
test csv_fields_37: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", ""]
test csv_fields_38: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "", ""]
test csv_fields_39: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o"]
test csv_fields_40: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", ""]
test csv_fields_41: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "", ""]
test csv_fields_42: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p"]
test csv_fields_43: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", ""]
test csv_fields_44: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "", ""]
test csv_fields_45: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q"]
test csv_fields_46: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", ""]
test csv_fields_47: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "", ""]
test csv_fields_48: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r"]
test csv_fields_49: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", ""]
test csv_fields_50: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r,,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "", ""]
test csv_fields_51: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r,s") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s"]
test csv_fields_52: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r,s,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", ""]
test csv_fields_53: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r,s,,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "", ""]
test csv_fields_54: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r,s,t") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t"]
test csv_fields_55: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r,s,t,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t", ""]
test csv_fields_56: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r,s,t,,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t", "", ""]
test csv_fields_57: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r,s,t,u") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t", "u"]
test csv_fields_58: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r,s,t,u,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t", "u", ""]
test csv_fields_59: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r,s,t,u,,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t", "u", "", ""]
test csv_fields_60: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r,s,t,u,v") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t", "u", "v"]
test csv_fields_61: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r,s,t,u,v,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t", "u", "v", ""]
test csv_fields_62: csv_fields("a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,q,r,s,t,u,v,,") == ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t", "u", "v", "", ""]
test csv_fields_63: csv_fields("a,b,c,d,e,f,g,h,i,j,k
