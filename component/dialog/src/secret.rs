//! A secret typed by the person: a password, a PIN, a code. Its bytes are
//! kept in one place and overwritten with zeros when it is cleared, when a
//! character is taken off and when it is dropped. The login screen, the
//! lock and the dialog's masked fields hold what they are typed in one.

/// The most a password may be, in bytes: room is kept for it up front, so it is never moved.
pub const SECRET_MOST: usize = 255;

/// A password: its bytes are overwritten with zeros when it is cleared,
/// when a character is taken off and when it is dropped. It has no Debug
/// and no Display, so it cannot reach a log or an error by accident.
pub struct Secret {
    bytes: Vec<u8>,
    chars: usize,
}

impl Default for Secret {
    fn default() -> Self {
        Secret::new()
    }
}

impl Secret {
    pub fn new() -> Secret {
        Secret {
            bytes: Vec::with_capacity(SECRET_MOST + 4),
            chars: 0,
        }
    }
    /// A character on the end; false (nothing added) when it would pass SECRET_MOST.
    pub fn push(&mut self, c: char) -> bool {
        let mut b = [0u8; 4];
        let s = c.encode_utf8(&mut b);
        if self.bytes.len() + s.len() > SECRET_MOST {
            wipe(&mut b);
            return false;
        }
        self.bytes.extend_from_slice(s.as_bytes());
        wipe(&mut b);
        self.chars += 1;
        true
    }
    /// The last character off, its bytes zeroed.
    pub fn pop(&mut self) {
        let mut n = self.bytes.len();
        while n > 0 {
            n -= 1;
            if self.bytes[n] & 0xc0 != 0x80 {
                break;
            }
        }
        if self.bytes.len() > n {
            wipe(&mut self.bytes[n..]);
            self.bytes.truncate(n);
            self.chars -= 1;
        }
    }
    pub fn clear(&mut self) {
        wipe(&mut self.bytes);
        self.bytes.clear();
        self.chars = 0;
    }
    /// How many characters: the dots drawn.
    pub fn len(&self) -> usize {
        self.chars
    }
    pub fn is_empty(&self) -> bool {
        self.chars == 0
    }
    /// The bytes themselves, for the one message that carries them (and the tests).
    pub fn expose(&self) -> &[u8] {
        &self.bytes
    }
}

impl Drop for Secret {
    fn drop(&mut self) {
        self.clear();
    }
}

/// Zeros over the bytes, written so the compiler keeps them.
pub fn wipe(b: &mut [u8]) {
    for x in b.iter_mut() {
        unsafe { std::ptr::write_volatile(x, 0) };
    }
    std::sync::atomic::compiler_fence(std::sync::atomic::Ordering::SeqCst);
}


#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_secret_takes_characters_off_and_zeroes() {
        let mut p = Secret::new();
        for c in "p\u{e4}\"ss".chars() {
            assert!(p.push(c));
        }
        assert_eq!(p.len(), 5);
        p.pop();
        assert_eq!(p.expose(), "p\u{e4}\"s".as_bytes());
        p.pop();
        p.pop();
        assert_eq!(p.expose(), "p\u{e4}".as_bytes());
        let ptr = p.bytes.as_ptr();
        let cap = p.bytes.capacity();
        p.clear();
        assert!(p.is_empty());
        // the bytes that held the password are zeros now (the buffer was never moved)
        let raw = unsafe { std::slice::from_raw_parts(ptr, 3) };
        assert_eq!(raw, &[0, 0, 0]);
        assert_eq!(p.bytes.capacity(), cap);
    }

    #[test]
    fn the_secret_stops_at_its_size() {
        let mut p = Secret::new();
        for _ in 0..SECRET_MOST {
            assert!(p.push('a'));
        }
        assert!(!p.push('a'));
        assert_eq!(p.len(), SECRET_MOST);
    }

}
