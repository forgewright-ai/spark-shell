//! The calculator on Home's line (#a5-calculator): one function from text to an answer or a reason. A hand-written
//! parser of a small grammar over exact decimal numbers, never floats: digits, + - * / ^, parentheses, percent and
//! sqrt, with the language's decimal mark. It never runs anything. Every limit is checked before the work it guards:
//! the line's length, the parentheses' depth, the digits of a number and of an answer, the size of a power.
//!
//! Text that is not a sum (words, a lone number) gives nothing, so Home shows no row for it.

/// What a sum comes to: the answer as the person writes numbers, or why there is none.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Calc {
    Answer(String),
    Reason(String),
}

/// The longest line read as a sum.
pub const MAX_CHARS: usize = 200;
/// The most digits a number, a step on the way or an answer may have.
pub const MAX_DIGITS: u32 = 30;
/// The most parentheses open at once.
const MAX_DEPTH: usize = 32;
/// The places a division, a square root or a product keeps: 1/3 shows twelve and no more.
const PLACES: u32 = 12;

/// The sum on Home's line, read with `mark` as the decimal mark; none for text that is not a sum, or that is typed
/// to search (a date, a phone number, an address of digits and dots).
pub fn calc(text: &str, mark: char) -> Option<Calc> {
    if searched(text) {
        return None;
    }
    worked(text, mark, true)
}

/// The sum in `text`, whatever it looks like: the calc tool has no search to keep, so 100-25 is 75 there.
pub fn sum(text: &str, mark: char) -> Option<Calc> {
    worked(text, mark, false)
}

/// The sum worked out. On Home a number written wrong is a reason only beside an operator, or where it is one number
/// with a thousands mark (1,000): any other alone is no sum (192.0.2.249, a version, a dotted date), so no row
/// stands over what the words find.
fn worked(text: &str, mark: char, home: bool) -> Option<Calc> {
    let (tokens, bad) = tokens(text, mark)?;
    let operator = tokens.iter().any(Token::is_operator);
    if let Some(why) = bad {
        return (operator || !home || grouped(text.trim(), mark)).then_some(Calc::Reason(why));
    }
    if !operator {
        return None; // a lone number: no sum
    }
    if tokens
        .iter()
        .enumerate()
        .any(|(i, t)| *t == Token::Of && (i == 0 || tokens[i - 1] != Token::Percent))
    {
        return None; // "1 of 2": words; "of" follows a percent alone
    }
    if text.chars().count() > MAX_CHARS {
        return Some(Calc::Reason(tr("a sum is 200 characters at most")));
    }
    let mut p = Parser { tokens, at: 0, depth: 0 };
    let answer = p.expr().and_then(|(v, _)| match p.tokens.get(p.at) {
        None => Ok(v),
        Some(Token::Close) => Err(tr("a parenthesis closes nothing")),
        Some(_) => Err(tr("an operator is missing between two numbers")),
    });
    Some(match answer {
        Ok(v) => Calc::Answer(v.said(mark)),
        Err(why) => Calc::Reason(why),
    })
}

/// `spark-dialog calc`: the sum on stdin, its answer on stdout and 0; why there is none on stderr and 1. The MCP tool
/// calc runs it directly with the sum on its input, never through a shell. The point is the decimal mark: a model
/// writes numbers that way.
pub fn main() -> ! {
    use std::io::Read;
    let mut text = String::new();
    let read = std::io::stdin().take(MAX_CHARS as u64 * 4 + 1).read_to_string(&mut text);
    if read.is_err() || text.len() > MAX_CHARS * 4 {
        eprintln!("{}", tr("a sum is 200 characters at most"));
        std::process::exit(1);
    }
    match sum(text.trim(), '.') {
        Some(Calc::Answer(a)) => {
            println!("{a}");
            std::process::exit(0)
        }
        Some(Calc::Reason(why)) => eprintln!("{why}"),
        None => eprintln!("{}", tr("that is no sum: digits, + - * / ^, parentheses, percent and sqrt")),
    }
    std::process::exit(1)
}

/// Numbers joined by hyphens alone (2024-12-11, 555-1234), or three and more joined by slashes alone (12/11/2026):
/// a date or a phone number typed to search, never a sum, so Enter still opens what the words find. 1/3 is a sum.
/// So are numbers with a space between two of them and only spaces and hyphens among them (+1 555 123 4567), and
/// three and more joined by dots alone (+1.555.123.4567), a plus before them or not: none of these is a sum that
/// has an answer.
fn searched(text: &str) -> bool {
    let t = text.trim();
    let numbers = |p: &[&str]| p.iter().all(|w| !w.is_empty() && w.chars().all(|c| c.is_ascii_digit()));
    let hyphens: Vec<&str> = t.split('-').collect();
    let slashes: Vec<&str> = t.split('/').collect();
    let bare = t.strip_prefix('+').unwrap_or(t);
    let spaced: Vec<&str> = bare.split([' ', '-']).collect();
    let dotted: Vec<&str> = bare.split('.').collect();
    (hyphens.len() >= 2 && numbers(&hyphens))
        || (slashes.len() >= 3 && numbers(&slashes))
        || (bare.contains(' ') && numbers(&spaced))
        || (dotted.len() >= 3 && numbers(&dotted))
}

/// One number written with a thousands mark: one to three digits, then threes, and places after the decimal mark.
fn grouped(text: &str, mark: char) -> bool {
    let other = if mark == ',' { '.' } else { ',' };
    let digits = |w: &str| w.chars().all(|c| c.is_ascii_digit());
    let (whole, part) = text.split_once(mark).unwrap_or((text, ""));
    let mut groups = whole.split(other);
    let first = groups.next().unwrap_or("");
    let rest: Vec<&str> = groups.collect();
    (1..=3).contains(&first.len()) && digits(first) && !rest.is_empty() && rest.iter().all(|g| g.len() == 3 && digits(g)) && digits(part)
}

fn tr(msg: &str) -> String {
    spark_theme::lang::tr(msg)
}

#[derive(Clone, Debug, PartialEq)]
enum Token {
    Num(Dec),
    Plus,
    Minus,
    Times,
    Over,
    Power,
    Open,
    Close,
    Percent,
    Of,
    Sqrt,
}

impl Token {
    fn is_operator(&self) -> bool {
        !matches!(self, Token::Num(_) | Token::Open | Token::Close)
    }
}

/// The line as tokens: none when it holds a word that is not "of" or "sqrt", or a sign no sum has (it is words, not
/// a sum). Beside them, why a number in it is written wrong (the other mark between digits, a number too long); such
/// a number is left out of the tokens.
fn tokens(text: &str, mark: char) -> Option<(Vec<Token>, Option<String>)> {
    let other = if mark == ',' { '.' } else { ',' };
    let c: Vec<char> = text.chars().collect();
    let mut out = Vec::new();
    let mut i = 0;
    let mut bad = None;
    while i < c.len() {
        let ch = c[i];
        if ch.is_whitespace() {
            i += 1;
        } else if ch.is_ascii_digit() || ch == mark {
            let start = i;
            while i < c.len() && (c[i].is_ascii_digit() || c[i] == mark || c[i] == other) {
                i += 1;
            }
            let word: String = c[start..i].iter().collect();
            match number(&word, mark, other) {
                Ok(n) => out.push(Token::Num(n)),
                Err(why) => {
                    bad.get_or_insert(why);
                }
            }
        } else if ch.is_alphabetic() {
            let start = i;
            while i < c.len() && c[i].is_alphabetic() {
                i += 1;
            }
            let word: String = c[start..i].iter().collect::<String>().to_lowercase();
            match word.as_str() {
                "of" => out.push(Token::Of),
                "sqrt" => out.push(Token::Sqrt),
                _ => return None,
            }
        } else {
            out.push(match ch {
                '+' => Token::Plus,
                '-' | '\u{2212}' => Token::Minus,
                '*' | '\u{d7}' => Token::Times,
                '/' | '\u{f7}' => Token::Over,
                '^' => Token::Power,
                '(' => Token::Open,
                ')' => Token::Close,
                '%' => Token::Percent,
                _ => return None,
            });
            i += 1;
        }
    }
    Some((out, bad))
}

/// One number as typed: digits with at most one decimal mark; the other mark is a thousands mark, which the sum leaves out.
fn number(word: &str, mark: char, other: char) -> Result<Dec, String> {
    if word.contains(other) {
        return Err(tr("leave the thousands mark out"));
    }
    if word.matches(mark).count() > 1 || word == mark.to_string() {
        return Err(tr("a number has one decimal mark at most"));
    }
    let (whole, part) = word.split_once(mark).unwrap_or((word, ""));
    let digits = format!("{whole}{part}");
    let significant = digits.trim_start_matches('0');
    if significant.len() > MAX_DIGITS as usize || part.len() > MAX_DIGITS as usize {
        return Err(tr("a number has 30 digits at most"));
    }
    let coef: i128 = if digits.is_empty() {
        0
    } else {
        digits.parse().map_err(|_| tr("a number has 30 digits at most"))?
    };
    Ok(Dec::new(coef, part.len() as u32))
}

struct Parser {
    tokens: Vec<Token>,
    at: usize,
    depth: usize,
}

/// A value, and whether it was written as a percent on its own (50 + 10% adds a tenth of 50, as a pocket calculator does).
type Term = (Dec, bool);

impl Parser {
    fn peek(&self) -> Option<&Token> {
        self.tokens.get(self.at)
    }

    fn take(&mut self, t: &Token) -> bool {
        if self.peek() == Some(t) {
            self.at += 1;
            return true;
        }
        false
    }

    /// expr: a term, then + or - and a term, again and again. A term that is a percent alone is that share of the left.
    fn expr(&mut self) -> Result<Term, String> {
        let (mut left, mut alone) = self.term()?;
        loop {
            let minus = match self.peek() {
                Some(Token::Plus) => false,
                Some(Token::Minus) => true,
                _ => return Ok((left, alone)),
            };
            self.at += 1;
            let (right, percent) = self.term()?;
            let right = if percent { left.mul(&right)? } else { right };
            left = if minus { left.sub(&right)? } else { left.add(&right)? };
            alone = false;
        }
    }

    /// term: a power, then * or / and a power, again and again.
    fn term(&mut self) -> Result<Term, String> {
        let (mut left, mut alone) = self.power()?;
        loop {
            let over = match self.peek() {
                Some(Token::Times) => false,
                Some(Token::Over) => true,
                _ => return Ok((left, alone)),
            };
            self.at += 1;
            let (right, _) = self.power()?;
            left = if over { left.div(&right)? } else { left.mul(&right)? };
            alone = false;
        }
    }

    /// power: a unary, and at most one ^ with a whole number after it; a power of a power is refused. A minus before
    /// it is taken of the whole power, as it is written by hand: -2^2 is -4, and (-2)^2 is 4.
    fn power(&mut self) -> Result<Term, String> {
        if self.take(&Token::Minus) {
            let (v, alone) = self.power()?;
            return Ok((v.neg(), alone));
        }
        if self.take(&Token::Plus) {
            return self.power();
        }
        let (base, alone) = self.unary()?;
        if !self.take(&Token::Power) {
            return Ok((base, alone));
        }
        let (exponent, _) = self.unary()?;
        if self.peek() == Some(&Token::Power) {
            return Err(tr("no power of a power"));
        }
        Ok((base.pow(&exponent)?, false))
    }

    /// unary: - or sqrt before it, or a value with % after it, and "of" a value after that.
    fn unary(&mut self) -> Result<Term, String> {
        if self.take(&Token::Minus) {
            let (v, alone) = self.unary()?;
            return Ok((v.neg(), alone));
        }
        if self.take(&Token::Plus) {
            return self.unary();
        }
        if self.take(&Token::Sqrt) {
            let (v, _) = self.unary()?;
            return Ok((v.sqrt()?, false));
        }
        let v = self.primary()?;
        if !self.take(&Token::Percent) {
            return Ok((v, false));
        }
        let share = v.div(&Dec::new(100, 0))?;
        if self.take(&Token::Of) {
            let (of, _) = self.unary()?;
            return Ok((share.mul(&of)?, false));
        }
        Ok((share, true))
    }

    /// primary: a number, or a sum in parentheses, as deep as MAX_DEPTH.
    fn primary(&mut self) -> Result<Dec, String> {
        match self.tokens.get(self.at).cloned() {
            Some(Token::Num(n)) => {
                self.at += 1;
                Ok(n)
            }
            Some(Token::Open) => {
                self.at += 1;
                self.depth += 1;
                if self.depth > MAX_DEPTH {
                    return Err(tr("too many parentheses inside each other"));
                }
                let (v, _) = self.expr()?;
                if !self.take(&Token::Close) {
                    return Err(tr("a parenthesis is not closed"));
                }
                self.depth -= 1;
                Ok(v)
            }
            Some(Token::Close) => Err(tr("a parenthesis closes nothing")),
            _ => Err(tr("a number is missing")),
        }
    }
}

/// An exact decimal: coef / 10^scale, at most PLACES places and MAX_DIGITS digits, trailing zeros taken off.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Dec {
    coef: i128,
    scale: u32,
}

fn ten(n: u32) -> Result<i128, String> {
    10i128.checked_pow(n).ok_or_else(too_large)
}

fn too_large() -> String {
    tr("the answer has more than 30 digits")
}

/// a * b in full, as its high and low 128 bits.
fn wide_mul(a: u128, b: u128) -> (u128, u128) {
    let (a1, a0) = (a >> 64, a & u64::MAX as u128);
    let (b1, b0) = (b >> 64, b & u64::MAX as u128);
    let (p00, p01, p10, p11) = (a0 * b0, a0 * b1, a1 * b0, a1 * b1);
    let mid = (p00 >> 64) + (p01 & u64::MAX as u128) + (p10 & u64::MAX as u128);
    let lo = (p00 & u64::MAX as u128) | (mid << 64);
    let hi = p11 + (p01 >> 64) + (p10 >> 64) + (mid >> 64);
    (hi, lo)
}

/// A 256-bit number divided by d (under 2^127): the quotient where it fits 128 bits, else none.
fn div_wide((hi, lo): (u128, u128), d: u128) -> Option<u128> {
    if hi >= d {
        return None;
    }
    let (mut rem, mut q) = (hi, 0u128);
    for i in (0..128).rev() {
        rem = (rem << 1) | ((lo >> i) & 1);
        q <<= 1;
        if rem >= d {
            rem -= d;
            q |= 1;
        }
    }
    Some(q)
}

/// A whole number of any size, its low 64 bits first and no zero on top: a power is worked in full, rounded once.
type Big = Vec<u64>;

fn big(n: u128) -> Big {
    let mut out = vec![n as u64, (n >> 64) as u64];
    while out.last() == Some(&0) {
        out.pop();
    }
    out
}

/// The number where it fits 128 bits.
fn small(n: &[u64]) -> Option<u128> {
    match *n {
        [] => Some(0),
        [a] => Some(a as u128),
        [a, b] => Some(a as u128 | (b as u128) << 64),
        _ => None,
    }
}

fn times(a: &[u64], b: &[u64]) -> Big {
    let mut out = vec![0u64; a.len() + b.len()];
    for (i, &x) in a.iter().enumerate() {
        let mut carry = 0u128;
        for (j, &y) in b.iter().enumerate() {
            let t = x as u128 * y as u128 + out[i + j] as u128 + carry;
            out[i + j] = t as u64;
            carry = t >> 64;
        }
        out[i + b.len()] = carry as u64;
    }
    while out.last() == Some(&0) {
        out.pop();
    }
    out
}

/// Whether a is more than b.
fn more(a: &[u64], b: &[u64]) -> bool {
    if a.len() != b.len() {
        return a.len() > b.len();
    }
    a.iter().rev().cmp(b.iter().rev()) == std::cmp::Ordering::Greater
}

/// 10^n.
fn tens(n: u32) -> Big {
    let mut out: Big = vec![1];
    for _ in 0..n / 19 {
        out = times(&out, &[10u64.pow(19)]);
    }
    times(&out, &[10u64.pow(n % 19)])
}

/// n / 10^places, its whole part.
fn cut(n: &mut Big, places: u32) {
    let steps = (0..places / 19).map(|_| 10u64.pow(19)).chain([10u64.pow(places % 19)]);
    for d in steps {
        let mut rem = 0u128;
        for limb in n.iter_mut().rev() {
            let t = rem << 64 | *limb as u128;
            *limb = (t / d as u128) as u64;
            rem = t % d as u128;
        }
        while n.last() == Some(&0) {
            n.pop();
        }
    }
}

fn plus(a: &[u64], b: &[u64]) -> Big {
    let mut out = Vec::with_capacity(a.len().max(b.len()) + 1);
    let mut carry = 0u128;
    for i in 0..a.len().max(b.len()) {
        let t = *a.get(i).unwrap_or(&0) as u128 + *b.get(i).unwrap_or(&0) as u128 + carry;
        out.push(t as u64);
        carry = t >> 64;
    }
    if carry > 0 {
        out.push(carry as u64);
    }
    out
}

/// a - b, where a is no less than b.
fn less(a: &[u64], b: &[u64]) -> Big {
    let mut out = Vec::with_capacity(a.len());
    let mut borrow = false;
    for (i, &x) in a.iter().enumerate() {
        let (t, under) = x.overflowing_sub(*b.get(i).unwrap_or(&0));
        let (t, again) = t.overflowing_sub(borrow as u64);
        out.push(t);
        borrow = under || again;
    }
    while out.last() == Some(&0) {
        out.pop();
    }
    out
}

/// n / d, its whole part (d under 2^127), a bit at a time.
fn over(n: &[u64], d: u128) -> Big {
    let mut q = vec![0u64; n.len()];
    let mut rem = 0u128;
    for bit in (0..n.len() * 64).rev() {
        rem = rem << 1 | (n[bit / 64] >> (bit % 64) & 1) as u128;
        if rem >= d {
            rem -= d;
            q[bit / 64] |= 1 << (bit % 64);
        }
    }
    while q.last() == Some(&0) {
        q.pop();
    }
    q
}

/// n / 10, and the digit that falls off.
fn tenth(n: &mut Big) -> u64 {
    let mut rem = 0u128;
    for limb in n.iter_mut().rev() {
        let t = rem << 64 | *limb as u128;
        *limb = (t / 10) as u64;
        rem = t % 10;
    }
    while n.last() == Some(&0) {
        n.pop();
    }
    rem as u64
}

/// A number worked in full, `scale` places in it, as an answer: rounded to PLACES places once (half away from zero),
/// the zeros taken off its end, and refused only if what is left is past MAX_DIGITS digits.
fn settled(mut n: Big, mut scale: u32, minus: bool) -> Result<Dec, String> {
    if scale > PLACES {
        cut(&mut n, scale - PLACES - 1);
        if tenth(&mut n) >= 5 {
            n = plus(&n, &[1]);
        }
        scale = PLACES;
    }
    while scale > 0 && !n.is_empty() {
        let mut less = n.clone();
        if tenth(&mut less) != 0 {
            break;
        }
        (n, scale) = (less, scale - 1);
    }
    let coef = small(&n).and_then(|c| i128::try_from(c).ok()).ok_or_else(too_large)?;
    Dec::kept(if minus { -coef } else { coef }, scale)
}

/// The digits of a whole number (0 has one).
fn digits(n: i128) -> u32 {
    if n == 0 {
        1
    } else {
        n.unsigned_abs().ilog10() + 1
    }
}

impl Dec {
    fn new(coef: i128, scale: u32) -> Dec {
        let mut d = Dec { coef, scale };
        while d.scale > 0 && d.coef % 10 == 0 {
            d.coef /= 10;
            d.scale -= 1;
        }
        d
    }

    /// Rounded to PLACES places (half away from zero), and refused past MAX_DIGITS digits.
    fn kept(coef: i128, scale: u32) -> Result<Dec, String> {
        let (mut coef, mut scale) = (coef, scale);
        if scale > PLACES + 38 {
            // a cut past 10^38, which i128 cannot hold: the coef is under half of it, so it rounds to 0 (#200)
            return Ok(Dec::new(0, 0));
        }
        if scale > PLACES {
            let cut = ten(scale - PLACES)?;
            let half = cut / 2;
            let pushed = if coef >= 0 { coef.checked_add(half) } else { coef.checked_sub(half) };
            coef = pushed.ok_or_else(too_large)? / cut;
            scale = PLACES;
        }
        let d = Dec::new(coef, scale);
        if digits(d.coef) > MAX_DIGITS {
            return Err(too_large());
        }
        Ok(d)
    }

    /// Both at one scale, for adding and comparing.
    fn aligned(&self, other: &Dec) -> Result<(i128, i128, u32), String> {
        let scale = self.scale.max(other.scale);
        let a = self.coef.checked_mul(ten(scale - self.scale)?).ok_or_else(too_large)?;
        let b = other.coef.checked_mul(ten(scale - other.scale)?).ok_or_else(too_large)?;
        Ok((a, b, scale))
    }

    fn add(&self, other: &Dec) -> Result<Dec, String> {
        if let Ok((a, b, scale)) = self.aligned(other) {
            if let Some(sum) = a.checked_add(b) {
                return Dec::kept(sum, scale);
            }
        }
        // a long number and one of many places: past 128 bits at one scale, so added in full and rounded once
        let scale = self.scale.max(other.scale);
        let full = |d: &Dec| times(&big(d.coef.unsigned_abs()), &tens(scale - d.scale));
        let (a, b) = (full(self), full(other));
        if (self.coef < 0) == (other.coef < 0) {
            settled(plus(&a, &b), scale, self.coef < 0)
        } else if more(&b, &a) {
            settled(less(&b, &a), scale, other.coef < 0)
        } else {
            settled(less(&a, &b), scale, self.coef < 0)
        }
    }

    fn sub(&self, other: &Dec) -> Result<Dec, String> {
        self.add(&other.neg())
    }

    /// The number with its sign turned: within MAX_DIGITS digits, far from the type's edge, so it cannot overflow.
    fn neg(&self) -> Dec {
        Dec {
            coef: -self.coef,
            scale: self.scale,
        }
    }

    fn mul(&self, other: &Dec) -> Result<Dec, String> {
        let scale = self.scale + other.scale;
        if let Some(coef) = self.coef.checked_mul(other.coef) {
            return Dec::kept(coef, scale);
        }
        // two long decimals: the product is rounded, never the numbers it is of. Its 256 bits divided down to
        // PLACES places first; only an answer still past MAX_DIGITS digits is too large (red's calculator card)
        if scale <= PLACES {
            return Err(too_large());
        }
        let (mut hi, mut lo) = wide_mul(self.coef.unsigned_abs(), other.coef.unsigned_abs());
        // a cut past 10^38 is made in two: cut down first, then rounded; floor((floor(x / a) + h) / b) is the rounded
        // x / ab when h is half of b, so nothing is rounded twice (#200)
        let mut places = scale - PLACES;
        if places > 38 {
            let first = 10u128.checked_pow(places - 38).ok_or_else(too_large)?;
            (hi, lo) = (hi / first, div_wide((hi % first, lo), first).ok_or_else(too_large)?);
            places = 38;
        }
        let cut = 10u128.pow(places);
        let (lo, carry) = lo.overflowing_add(cut / 2);
        let q = div_wide((hi + carry as u128, lo), cut).ok_or_else(too_large)?;
        let q = i128::try_from(q).map_err(|_| too_large())?;
        Dec::kept(if (self.coef < 0) != (other.coef < 0) { -q } else { q }, PLACES)
    }

    /// The quotient to PLACES places, rounded.
    fn div(&self, other: &Dec) -> Result<Dec, String> {
        if other.coef == 0 {
            return Err(tr("a number cannot be divided by zero"));
        }
        // self/other = (a / b) * 10^(other.scale - self.scale); worked at PLACES + 1 places, then rounded
        let places = PLACES + 1;
        let shift = places as i64 + other.scale as i64 - self.scale as i64;
        // a long dividend scaled up is past 128 bits, and so is a long answer at PLACES + 1 places: worked in full
        let (a, b) = (self.coef.unsigned_abs(), other.coef.unsigned_abs());
        let q = if shift >= 0 {
            over(&times(&big(a), &tens(shift as u32)), b)
        } else {
            // a / (b * 10^k) is (a / 10^k) / b in whole numbers
            big(a / 10u128.pow((-shift) as u32) / b)
        };
        settled(q, places, (self.coef < 0) != (other.coef < 0))
    }

    /// A whole power, its size bounded before it is worked out; a negative one divides.
    fn pow(&self, exponent: &Dec) -> Result<Dec, String> {
        if exponent.scale != 0 {
            return Err(tr("a power takes a whole number"));
        }
        let n = exponent.coef.unsigned_abs();
        let whole = (self.coef / ten(self.scale)?).unsigned_abs();
        // the answer's digits are about the base's whole digits times the power: bounded before any work
        if n > 128 || (whole > 1 && (whole.ilog10() as u128 + 1) * n > MAX_DIGITS as u128 + 1) {
            return Err(tr("the power is too large"));
        }
        // worked in full and rounded once: a product rounded at every step loses a small base (0.5^-50)
        let base = big(self.coef.unsigned_abs());
        let mut full: Big = vec![1];
        for _ in 0..n {
            full = times(&full, &base);
        }
        let minus = self.coef < 0 && n % 2 == 1;
        let scale = self.scale * n as u32;
        if exponent.coef >= 0 {
            return settled(full, scale, minus);
        }
        if full.is_empty() {
            return Err(tr("a number cannot be divided by zero"));
        }
        // 1 / (full / 10^scale) at PLACES + 1 places: the largest q with q * full no more than 10^(scale + PLACES + 1),
        // found a bit at a time; an answer of 30 digits has 43 there, under 2^192
        let top = tens(scale + PLACES + 1);
        let fits = |q: &[u64]| !more(&times(q, &full), &top);
        if fits(&[0, 0, 0, 1]) {
            return Err(too_large());
        }
        let mut q = [0u64; 3];
        for bit in (0..192).rev() {
            q[bit / 64] |= 1 << (bit % 64);
            if !fits(&q) {
                q[bit / 64] &= !(1 << (bit % 64));
            }
        }
        let mut q = q.to_vec();
        while q.last() == Some(&0) {
            q.pop();
        }
        settled(q, PLACES + 1, minus)
    }

    /// The square root to PLACES places (rounded down).
    fn sqrt(&self) -> Result<Dec, String> {
        if self.coef < 0 {
            return Err(tr("a number below zero has no square root"));
        }
        // sqrt(coef / 10^scale) = sqrt(coef * 10^(2*PLACES - scale)) / 10^PLACES
        let up = 2 * PLACES as i64 - self.scale as i64;
        // the number scaled up is past 128 bits from 15 digits on: the root is taken of all 256
        let wide = if up >= 0 {
            wide_mul(self.coef.unsigned_abs(), 10u128.pow(up as u32))
        } else {
            (0, (self.coef / ten((-up) as u32)?).unsigned_abs())
        };
        Dec::kept(i128::try_from(wide_sqrt(wide)).map_err(|_| too_large())?, PLACES)
    }

    /// As the person reads it: the sign, the whole part, the language's mark and the places.
    fn said(&self, mark: char) -> String {
        let sign = if self.coef < 0 { "-" } else { "" };
        let s = self.coef.unsigned_abs().to_string();
        let scale = self.scale as usize;
        if scale == 0 {
            return format!("{sign}{s}");
        }
        let padded = format!("{s:0>width$}", width = scale + 1);
        let (whole, part) = padded.split_at(padded.len() - scale);
        format!("{sign}{whole}{mark}{part}")
    }
}

/// The whole square root of a 256-bit number, a bit at a time from the top: the largest r whose square is no more.
fn wide_sqrt(n: (u128, u128)) -> u128 {
    let mut r = 0u128;
    for bit in (0..128).rev() {
        let t = r | 1 << bit;
        if wide_mul(t, t) <= n {
            r = t;
        }
    }
    r
}

#[cfg(test)]
mod tests {
    use super::*;

    fn answer(text: &str) -> Option<String> {
        match calc(text, '.') {
            Some(Calc::Answer(a)) => Some(a),
            _ => None,
        }
    }

    fn reason(text: &str) -> Option<String> {
        match calc(text, '.') {
            Some(Calc::Reason(r)) => Some(r),
            _ => None,
        }
    }

    #[test]
    fn the_specs_examples() {
        assert_eq!(answer("12*7").as_deref(), Some("84"));
        // the product rounded, never its numbers: two long decimals past the 128 bits a product is worked in
        assert_eq!(
            answer("1.234567890123456789012345 * 9.876543210987654321098765").as_deref(),
            Some("12.193263113702")
        );
        assert_eq!(
            answer("-1.234567890123456789012345 * 9.876543210987654321098765").as_deref(),
            Some("-12.193263113702")
        );
        assert!(
            reason(&format!("{} * {}", "9".repeat(30), "9".repeat(30))).is_some(),
            "an answer past 30 digits still is one"
        );
        // a percent (purple's line 80): taken off the number before it, as a pocket calculator does; in parentheses
        // it is a number of its own
        assert_eq!(answer("100 - 10%").as_deref(), Some("90"));
        assert_eq!(answer("100 - (10%)").as_deref(), Some("99.9"));
        assert_eq!(answer("1200 / 12").as_deref(), Some("100"));
        assert_eq!(answer("(3 + 4) * 2").as_deref(), Some("14"));
        assert_eq!(answer("15% of 80").as_deref(), Some("12"));
        assert_eq!(answer("2^10").as_deref(), Some("1024"));
        assert_eq!(answer("50 + 10%").as_deref(), Some("55"));
        assert_eq!(answer("50 - 10%").as_deref(), Some("45"));
        assert_eq!(answer("sqrt 2").as_deref(), Some("1.414213562373"));
        assert_eq!(answer("sqrt(16) + 1").as_deref(), Some("5"));
    }

    #[test]
    fn exact_for_money_and_twelve_places() {
        assert_eq!(answer("0.1 + 0.2").as_deref(), Some("0.3"));
        assert_eq!(answer("1/3").as_deref(), Some("0.333333333333"));
        assert_eq!(answer("2/3").as_deref(), Some("0.666666666667"));
        assert_eq!(answer("-7 / 2").as_deref(), Some("-3.5"));
        assert_eq!(answer("2^-2").as_deref(), Some("0.25"));
        assert_eq!(answer("19.99 * 3").as_deref(), Some("59.97"));
        assert_eq!(answer("10 - 3").as_deref(), Some("7"), "spaced, a hyphen is a minus");
        // a product near the edge of the number type: rounded with a checked step, never a wrapped sign (red on #198)
        match calc("1.3043817825332782212 * 1.3043817825332782212", '.') {
            Some(Calc::Answer(a)) => assert_eq!(a, "1.701411834605"),
            Some(Calc::Reason(_)) => {}
            None => panic!("a sum"),
        }
    }

    /// A small product of two long decimals is rounded to its twelve places, never refused for digits it drops (#200).
    #[test]
    fn a_small_product_of_long_decimals_is_an_answer() {
        let tiny = format!("0.{}1", "0".repeat(29));
        assert_eq!(answer(&format!("{tiny} * {tiny}")).as_deref(), Some("0"));
        assert_eq!(answer(&format!("-{tiny} * {tiny}")).as_deref(), Some("0"));
        let nines = format!("0.{}", "9".repeat(30));
        assert_eq!(answer(&format!("{nines} * {nines}")).as_deref(), Some("1"));
        let long = "0.123456789012345678901234567891";
        assert_eq!(answer(&format!("{long} * {long}")).as_deref(), Some("0.015241578753"));
        assert_eq!(answer(&format!("-{long} * {long}")).as_deref(), Some("-0.015241578753"));
    }

    #[test]
    fn a_wrong_sum_says_why_and_shows_no_answer() {
        assert_eq!(reason("5 / 0").as_deref(), Some("a number cannot be divided by zero"));
        assert_eq!(reason("9^9^9").as_deref(), Some("no power of a power"));
        assert_eq!(reason("(3 + 4").as_deref(), Some("a parenthesis is not closed"));
        assert_eq!(reason("3 + 4)").as_deref(), Some("a parenthesis closes nothing"));
        assert_eq!(reason("5 +").as_deref(), Some("a number is missing"));
        assert_eq!(reason("2^0.5").as_deref(), Some("a power takes a whole number"));
        assert_eq!(reason("99^99").as_deref(), Some("the power is too large"));
        assert_eq!(reason("sqrt -4").as_deref(), Some("a number below zero has no square root"));
        assert_eq!(reason("1,000 + 1").as_deref(), Some("leave the thousands mark out"));
        assert_eq!(reason("1,000").as_deref(), Some("leave the thousands mark out"));
        assert!(reason(&format!("{} * 2", "9".repeat(31))).is_some(), "a number past 30 digits");
        assert!(
            reason(&format!("{} * {}", "9".repeat(20), "9".repeat(20))).is_some(),
            "an answer past 30 digits is a reason, never rounded"
        );
    }

    #[test]
    fn words_and_a_lone_number_are_no_sum() {
        for text in [
            "",
            "2024",
            "firefox",
            "notes 12",
            "what is 2+2",
            "1e9 + 1",
            "os.system(1)",
            "__import__('os')",
            "$(rm -rf /)",
            "2 + x",
            "2024-12-11",
            "555-1234",
            "12/11/2026",
            "1 of 2",
        ] {
            assert_eq!(calc(text, '.'), None, "{text:?}");
        }
    }

    #[test]
    fn the_languages_decimal_mark() {
        assert_eq!(calc("1,5 * 2", ','), Some(Calc::Answer("3".into())));
        assert_eq!(calc("1/4", ','), Some(Calc::Answer("0,25".into())));
        assert_eq!(calc("1.000 + 1", ','), Some(Calc::Reason("leave the thousands mark out".into())));
    }

    /// A power is worked in full and rounded once (December review, dialog-rest-1): a small base no longer sticks at
    /// the twelfth place.
    #[test]
    fn a_power_is_rounded_once() {
        for (sum, want) in [
            ("0.5^-50", "1125899906842624"),
            ("0.5^50", "0"),
            ("0.5^40", "0.000000000001"),
            ("0.5^39", "0.000000000002"),
            ("0.1^-13", "10000000000000"),
            ("0.1^12", "0.000000000001"),
            ("0.1^13", "0"),
            ("1.1^100", "13780.61233982227"),
            ("1.5^64", "186140372879.473421546741"),
            ("1.01^-128", "0.27981059554"),
            ("0.9^-128", "719380.715991926535"),
            ("0.999^128", "0.879797032764"),
            ("1.000000000001^128", "1.000000000128"),
            ("(-0.5)^3", "-0.125"),
            ("(-0.5)^-3", "-8"),
            ("(-2)^-2", "0.25"),
            ("3^-3", "0.037037037037"),
            ("7^-1", "0.142857142857"),
            ("2^-2", "0.25"),
            ("2^31", "2147483648"),
            ("0^0", "1"),
            ("0^5", "0"),
            ("5^0", "1"),
            ("1^128", "1"),
            ("12.5^2", "156.25"),
            ("10000000000000.0000001^2", "100000000000000000002000000"),
            ("0.1^-29", "100000000000000000000000000000"),
            ("0.5^-99", "633825300114114700748351602688"),
            ("(-0.5)^-99", "-633825300114114700748351602688"),
            ("0.999999999999^-1", "1.000000000001"),
            ("0.2^-41", "45474735088646411895751953125"),
        ] {
            assert_eq!(answer(sum).as_deref(), Some(want), "{sum}");
        }
        // a round up that carries past 64 bits, and past 128
        let ones = u64::MAX as u128;
        assert_eq!(settled(big(ones * 10 + 5), PLACES + 1, false), Ok(Dec::new(ones as i128 + 1, PLACES)));
        assert_eq!(settled(big(ones * 10 + 4), PLACES + 1, true), Ok(Dec::new(-(ones as i128), PLACES)));
        let wide = (1u128 << 90) - 1;
        assert_eq!(settled(big(wide * 10 + 9), PLACES + 1, false), Ok(Dec::new(1 << 90, PLACES)));
        assert_eq!(reason("0^-1").as_deref(), Some("a number cannot be divided by zero"));
        assert_eq!(reason("0.1^-30").as_deref(), Some("the answer has more than 30 digits"));
        assert_eq!(reason("0.5^-100").as_deref(), Some("the answer has more than 30 digits"));
        assert_eq!(reason("0.1^-31").as_deref(), Some("the answer has more than 30 digits"));
        assert_eq!(reason("0.5^-128").as_deref(), Some("the answer has more than 30 digits"));
        assert_eq!(reason("1.5^128").as_deref(), Some("the answer has more than 30 digits"));
        assert_eq!(reason("2^32").as_deref(), Some("the power is too large"));
        assert_eq!(reason("2^129").as_deref(), Some("the power is too large"));
    }

    /// The calc tool reads a sum Home keeps as a search (December review, dialog-rest-2).
    #[test]
    fn the_tool_reads_what_home_searches() {
        for (text, want) in [
            ("100-25", "75"),
            ("2024-1999", "25"),
            ("7-2-1", "4"),
            ("12/4/2", "1.5"),
            ("2024-12-11", "2001"),
            ("12*7", "84"),
        ] {
            assert_eq!(sum(text, '.'), Some(Calc::Answer(want.into())), "{text}");
        }
        for text in ["100-25", "7-2-1", "12/4/2", "2024-12-11"] {
            assert_eq!(calc(text, '.'), None, "Home searches {text}");
        }
        assert_eq!(sum("2024", '.'), None);
        assert_eq!(sum("firefox", '.'), None);
        assert_eq!(sum("5/0", '.'), Some(Calc::Reason("a number cannot be divided by zero".into())));
    }

    /// The root of a long number (December review, dialog-rest-4): 15 digits and more are no longer refused.
    #[test]
    fn the_root_of_a_long_number() {
        for (sum, want) in [
            ("sqrt 10000000000000000", "100000000"),
            ("sqrt 1000000000000000", "31622776.601683793319"),
            ("sqrt 100000000000000000000000000000", "316227766016837.933199889354"),
            ("sqrt 999999999999999999999999999999", "999999999999999.999999999999"),
            ("sqrt 123456789012345678", "351364182.882014424028"),
            ("sqrt 170141183460469", "13043817.825332773329"),
            ("sqrt 2", "1.414213562373"),
            ("sqrt 0.25", "0.5"),
            ("sqrt 0", "0"),
            ("sqrt 0.0000000000000000000000001", "0"),
            ("sqrt 152415787532388367501905199875", "390404645889861.776247630479"),
            ("sqrt 0.000000000000000000000001", "0.000000000001"),
            ("sqrt 16", "4"),
            ("sqrt(16) + 1", "5"),
        ] {
            assert_eq!(answer(sum).as_deref(), Some(want), "{sum}");
        }
        assert_eq!(reason("sqrt -4").as_deref(), Some("a number below zero has no square root"));
    }

    /// A long number divided, or added to one of many places (December review, dialog-rest-5): an answer that fits
    /// 30 digits is given, rounded once; none where it does not fit.
    #[test]
    fn long_numbers_divide_and_add() {
        for (sum, want) in [
            ("10000000000000000000000000000 / 2", Some("5000000000000000000000000000")),
            ("-10000000000000000000000000000 / 2", Some("-5000000000000000000000000000")),
            ("10000000000000000000000000000 / -2", Some("-5000000000000000000000000000")),
            ("100000000000000000000000000000 / 3", None),
            ("999999999999999999999999999999 / 3", Some("333333333333333333333333333333")),
            ("100000000000000000000000000000 / 4", Some("25000000000000000000000000000")),
            ("5 / 0.00000000000000000000000000005", Some("100000000000000000000000000000")),
            ("1 / 0.000000000000000000000000000001", None),
            ("0.000000000000000000000000000001 / 100000000000000000000000000000", Some("0")),
            ("123456789012345678901234567890 / 1234567890", Some("100000000010000000001")),
            ("123456789012345678901234567890 / 0.00000000000000000000000000001", None),
            ("999999999999999999999999999999 / 7", Some("142857142857142857142857142857")),
            ("1 / 3", Some("0.333333333333")),
            ("-2 / 3", Some("-0.666666666667")),
            ("10000000000000000000000000 / 0.3", None),
            ("0.123456789012345678901234567891 / 0.000000000000000000000000000007", None),
            ("100000000000000000 / 8", Some("12500000000000000")),
            ("123456789012345678 / 1000", Some("123456789012345.678")),
            ("0.000000000000000000000000000005 / 0.00000000000000001", Some("0.000000000001")),
            ("-7 / 2", Some("-3.5")),
            ("1 / 0.000000000001", Some("1000000000000")),
            ("100000000000 + 0.000000000000000000000000000001", Some("100000000000")),
            ("100000000000000000000000000000 + 0.0000000000001", Some("100000000000000000000000000000")),
            ("100000000000000000000000000 + 0.0000000000005", None),
            ("1000000000 + 0.000000000000500000000000000001", Some("1000000000.000000000001")),
            ("1000000000 - 0.000000000000500000000000000001", Some("999999999.999999999999")),
            ("-1000000000 + 0.000000000000499999999999999999", Some("-1000000000")),
            ("-1000000000 - 0.000000000000500000000000000001", Some("-1000000000.000000000001")),
            ("-1000000000 + 0.000000000000500000000000000001", Some("-999999999.999999999999")),
            ("0.000000000000000000000000000001 + 123456789012345678", Some("123456789012345678")),
            ("99999999999999999999 + 0.999999999999999999999999999999", Some("100000000000000000000")),
            (
                "100000000000000000000000000000 - 0.000000000000000000000000000001",
                Some("100000000000000000000000000000"),
            ),
            ("999999999999999999999999999999 + 0.0000000000004", Some("999999999999999999999999999999")),
            ("999999999999999999999999999999 + 0.0000000000005", None),
            ("0.0000000000004 + 0.0000000000004", Some("0.000000000001")),
            ("0.1 + 0.2", Some("0.3")),
            ("1000000000 - 999999999.999999999999499999999", Some("0.000000000001")),
            ("999999999.999999999999499999999 - 1000000000", Some("-0.000000000001")),
            ("1000000000 - 999999999.999999999999500000001", Some("0")),
            ("99999999999999999999999999999 + 0.9999999999995", Some("100000000000000000000000000000")),
            ("99999999999999999999999999999 + 0.9999999999994", None),
            ("-99999999999999999999999999999 - 0.9999999999995", Some("-100000000000000000000000000000")),
            ("0.9999999999995 - 100000000000000000000000000000", None),
            ("0.000000000000000000000000000001 - 0.000000000000000000000000000001", Some("0")),
            ("999999999999999999999999999999 + 999999999999999999999999999999", None),
            ("999999999999999999999999999999 - 999999999999999999999999999998", Some("1")),
        ] {
            assert_eq!(answer(sum).as_deref(), want, "{sum}");
            if want.is_none() {
                assert_eq!(reason(sum).as_deref(), Some("the answer has more than 30 digits"), "{sum}");
            }
        }
    }

    /// A minus before a power is taken of the whole power (December review, dialog-rest-6).
    #[test]
    fn a_minus_before_a_power() {
        for (sum, want) in [
            ("-2^2", "-4"),
            ("-3^2", "-9"),
            ("(-3)^2", "9"),
            ("0 - 3^2", "-9"),
            ("2 * -3^2", "-18"),
            ("5 - -3^2", "14"),
            ("--2^2", "4"),
            ("+-3^2", "-9"),
            ("-+3^2", "-9"),
            ("-2^3", "-8"),
            ("(-2)^3", "-8"),
            ("-2^-2", "-0.25"),
            ("2^-2", "0.25"),
            ("-(2 + 1)^2", "-9"),
            ("-sqrt 16", "-4"),
            ("-7 / 2", "-3.5"),
            ("-5 + 3", "-2"),
            ("100 + -10%", "90"),
            ("-50%", "-0.5"),
        ] {
            assert_eq!(answer(sum).as_deref(), Some(want), "{sum}");
        }
        assert_eq!(reason("-2^2^2").as_deref(), Some("no power of a power"));
        assert_eq!(reason("sqrt -4").as_deref(), Some("a number below zero has no square root"));
    }

    /// Text that is no sum shows no reason on Home (December review, dialog-rest-7): an address, a version, a dotted
    /// date, a phone number. A sum written wrong still says why, and the tool says why for a lone number too.
    #[test]
    fn text_that_is_no_sum_shows_no_reason() {
        for text in [
            "192.0.2.249",
            "203.0.113.7",
            "0.231.9",
            "1,00",
            "1,0000",
            "1,000,00",
            "1234,000",
            "1.000.5",
            "+1 555 123 4567",
            "555 123 4567",
            "+55 11 91234-5678",
            "11 91234-5678",
            "+1.555.123.4567",
            "12 34",
        ] {
            assert_eq!(calc(text, '.'), None, "{text:?}");
        }
        for text in ["19.12.2026", "0.231.9", "192.0.2.249", "1.00", "+19.12.2026", "+1 555 123 4567"] {
            assert_eq!(calc(text, ','), None, "{text:?} with a comma for the mark");
        }
        for (sum, want) in [
            ("10 - 3", "7"),
            ("5 -3", "2"),
            ("5 - 3", "2"),
            ("1.5-2", "-0.5"),
            ("1.5 - 2", "-0.5"),
            ("+5 - 3", "2"),
            ("1.5 + 2.5", "4"),
            ("0.5 * 3", "1.5"),
            ("1/3", "0.333333333333"),
        ] {
            assert_eq!(answer(sum).as_deref(), Some(want), "{sum}");
        }
        assert_eq!(reason("1,000 + 1").as_deref(), Some("leave the thousands mark out"));
        assert_eq!(reason("1.2.3 + 1").as_deref(), Some("a number has one decimal mark at most"));
        assert_eq!(reason("192.0.2.249 - 192.0.2.1").as_deref(), Some("a number has one decimal mark at most"));
        assert_eq!(reason("1 + 2 3").as_deref(), Some("an operator is missing between two numbers"));
        assert_eq!(calc("1.000 + 1", ','), Some(Calc::Reason("leave the thousands mark out".into())));
        // one number with a thousands mark still says why, as before
        for text in ["1,000", "1,000,000", "12,345.67", "999,999"] {
            assert_eq!(reason(text).as_deref(), Some("leave the thousands mark out"), "{text}");
        }
        assert_eq!(calc("1.000", ','), Some(Calc::Reason("leave the thousands mark out".into())));
        assert_eq!(calc("1.234.567,89", ','), Some(Calc::Reason("leave the thousands mark out".into())));
        assert_eq!(sum("1,000", '.'), Some(Calc::Reason("leave the thousands mark out".into())));
        assert_eq!(sum("192.0.2.249", '.'), Some(Calc::Reason("a number has one decimal mark at most".into())));
    }

    /// A thousand hostile lines: none runs anything (nothing here can), none shows an answer, each is done in a tenth
    /// of a second.
    #[test]
    fn a_thousand_hostile_lines() {
        let mut lines = Vec::new();
        for i in 0..1000usize {
            lines.push(match i % 8 {
                0 => format!("{}1{}", "(".repeat(33 + i % 100), ")".repeat(33 + i % 100)),
                1 => format!("{} + 1", "9".repeat(31 + i % 150)),
                2 => format!("__import__('os').system('{i}')"),
                3 => format!("eval({i}*{i})"),
                4 => format!("9^9^{i}"),
                5 => "1+".repeat(100 + i % 50),
                6 => format!("({i} / 0)"),
                _ => format!("$(echo {i}) ; rm"),
            });
        }
        for line in &lines {
            let t0 = std::time::Instant::now();
            let got = calc(line, '.');
            assert!(t0.elapsed() < std::time::Duration::from_millis(100), "{line:.40}");
            assert!(!matches!(got, Some(Calc::Answer(_))), "{line:.40} gave {got:?}");
        }
    }
}
