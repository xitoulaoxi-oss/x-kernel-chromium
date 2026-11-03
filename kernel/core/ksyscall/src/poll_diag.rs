// SPDX-License-Identifier: Apache-2.0
//! Default-off bounded ppoll arguments for a paused QMP snapshot.
//! Slots use root TID modulo 1024; dropped/colliding writes are counted.
use core::sync::atomic::{AtomicU64, Ordering};
use ktime_types::TimeSpan;
use linux_raw_sys::general::pollfd;

const SLOTS: usize = 1024;
const WORDS: usize = 16;
const MAX_FDS: usize = 8;
#[repr(C, align(64))]
pub struct PollDiagTable {
    pub header: [AtomicU64; 8],
    pub slots: [[AtomicU64; WORDS]; SLOTS],
}
#[used]
#[unsafe(no_mangle)]
pub static XK_POLL_DIAG: PollDiagTable = PollDiagTable {
    header: [AtomicU64::new(u64::from_le_bytes(*b"XKPOLL01")), AtomicU64::new(1),
        AtomicU64::new(SLOTS as u64), AtomicU64::new(WORDS as u64),
        AtomicU64::new(0), AtomicU64::new(0), AtomicU64::new(0), AtomicU64::new(0)],
    slots: [const { [const { AtomicU64::new(0) }; WORDS] }; SLOTS],
};
pub struct Guard { slot: usize, tid: u64, token: u64 }
fn lock(slot: &[AtomicU64; WORDS]) -> Option<u64> {
    let seq = slot[0].load(Ordering::Acquire);
    if seq & 1 != 0 || slot[0].compare_exchange(seq, seq.wrapping_add(1), Ordering::Acquire, Ordering::Relaxed).is_err() {
        XK_POLL_DIAG.header[4].fetch_add(1, Ordering::Relaxed);
        None
    } else { Some(seq) }
}
pub fn record(fds: &[pollfd], timeout: Option<TimeSpan>) -> Option<Guard> {
    let tid = u64::from(kprocess::current_user_tid());
    let index = tid as usize % SLOTS;
    let slot = &XK_POLL_DIAG.slots[index];
    let seq = lock(slot)?;
    let owner = slot[1].load(Ordering::Relaxed);
    if owner != 0 && owner != tid {
        XK_POLL_DIAG.header[4].fetch_add(1, Ordering::Relaxed);
        slot[0].store(seq.wrapping_add(2), Ordering::Release);
        return None;
    }
    let token = seq.wrapping_add(2);
    slot[1].store(tid, Ordering::Relaxed);
    slot[2].store(fds.len() as u64, Ordering::Relaxed);
    slot[3].store(timeout.map_or(u64::MAX, TimeSpan::as_nanos_u64_saturating), Ordering::Relaxed);
    for i in 0..MAX_FDS {
        let v = fds.get(i).map_or(u64::MAX, |f| (u64::from(f.events as u16) << 32) | u64::from(f.fd as u32));
        slot[4+i].store(v, Ordering::Relaxed);
    }
    slot[12].store(token, Ordering::Relaxed);
    slot[0].store(token, Ordering::Release);
    Some(Guard { slot: index, tid, token })
}
impl Drop for Guard {
    fn drop(&mut self) {
        let slot = &XK_POLL_DIAG.slots[self.slot];
        let Some(seq) = lock(slot) else { return; };
        if slot[1].load(Ordering::Relaxed) == self.tid && slot[12].load(Ordering::Relaxed) == self.token {
            slot[1].store(0, Ordering::Relaxed);
        }
        slot[0].store(seq.wrapping_add(2), Ordering::Release);
    }
}
