// Unproved glue (Rust dialect) round the proved rules in ../src/lib.rt. One question per stdin line, one answer per line:
// v <when> <reply> <gone,..|-> <time:reply,..|->              -> one digit per decision, 1 = the guess may be shown it
// l <locked> <opened> <0 lock, 1 open>                        -> allowed locked opened
// e <cases|->                                                 -> sure and right since the last miss, earned
// a <off> <kind> <subject> <can act> <sure> <on> <cases|->    -> 0 ask, 1 ask and say its pick, 2 go
// cases: two digits each, 00 to 31 = held back 16, would have acted 8, right 4, always-yes right 2, last 7 days 1. Anything odd: "bad"
use std::io::Read;

fn numbers(s: &str) -> Option<Vec<u64>> {
    if s == "-" { return Some(Vec::new()); }
    s.split(',').map(|x| x.parse().ok()).collect()
}

fn cases(s: &str) -> Option<Vec<(bool, bool, bool, bool, bool)>> {
    if s == "-" { return Some(Vec::new()); }
    let d = s.as_bytes();
    if d.len() % 2 != 0 { return None; }
    let mut out = Vec::new();
    for i in 0..d.len() / 2 {
        let (a, b) = (d[2 * i], d[2 * i + 1]);
        if a < 48 || a > 51 || b < 48 || b > 57 { return None; }
        let n = (a - 48) * 10 + (b - 48);
        if n > 31 { return None; }
        out.push((n & 16 != 0, n & 8 != 0, n & 4 != 0, n & 2 != 0, n & 1 != 0));
    }
    Some(out)
}

fn flag(s: &str) -> Option<bool> {
    if s == "0" { Some(false) } else if s == "1" { Some(true) } else { None }
}

fn reply(w: &[&str]) -> Option<String> {
    if w.len() == 5 && w[0] == "v" {
        let mut past = Vec::new();
        if w[4] != "-" {
            for x in w[4].split(',') {
                let (t, r) = x.split_once(':')?;
                past.push((t.parse::<u64>().ok()?, r.parse::<u64>().ok()?));
            }
        }
        let gone = numbers(w[3])?;
        let mut s = String::from("=");
        for x in eye::visible(w[1].parse().ok()?, w[2].parse().ok()?, &past, &gone) { s.push(if x { '1' } else { '0' }); }
        return Some(s);
    }
    if w.len() == 4 && w[0] == "l" {
        let r = eye::log_step(flag(w[1])?, flag(w[2])?, flag(w[3])?);
        return Some(format!("{} {} {}", r.0 as u8, r.1 as u8, r.2 as u8));
    }
    if w.len() == 2 && w[0] == "e" {
        let c = cases(w[1])?;
        return Some(format!("{} {}", eye::since_miss(&c), eye::earned(&c) as u8));
    }
    if w.len() == 8 && w[0] == "a" {
        return Some(eye::answer(flag(w[1])?, w[2].parse().ok()?, w[3].parse().ok()?, flag(w[4])?, w[5].parse().ok()?, flag(w[6])?, &cases(w[7])?).to_string());
    }
    None
}

fn main() {
    let mut text = String::new();
    std::io::stdin().read_to_string(&mut text).unwrap();
    let mut out = String::new();
    for line in text.lines() {
        let w: Vec<&str> = line.split_whitespace().collect();
        out.push_str(&reply(&w).unwrap_or("bad".to_string()));
        out.push('\n');
    }
    print!("{}", out);
}
