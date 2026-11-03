// SPDX-License-Identifier: Apache-2.0
//! Default-off bounded epoll control/ready event table (x11-wait-followup/03).
//!
//! Each record is eight u64 words.  Sequence word 0 is odd while a writer owns
//! the slot and even when the record is complete; a paused reader rejects odd
//! slots.  No allocation or serial I/O is performed on the hot path.
use core::sync::atomic::{AtomicU64, Ordering};

const SLOTS: usize = 2048;
const WORDS: usize = 8;
pub const CTL_ADD: u64 = 1;
pub const CTL_MOD: u64 = 2;
pub const CTL_DEL: u64 = 3;
pub const QUEUE: u64 = 4;
pub const WAKE: u64 = 5;
pub const CONSUME: u64 = 6;

#[repr(C, align(64))]
pub struct EpollDiagTable {
    pub header: [AtomicU64; 8],
    pub entries: [[AtomicU64; WORDS]; SLOTS],
}

#[used]
#[unsafe(no_mangle)]
pub static XK_EPOLL_DIAG: EpollDiagTable = EpollDiagTable {
    header: [
        AtomicU64::new(u64::from_le_bytes(*b"XKEPOL01")),
        AtomicU64::new(1),
        AtomicU64::new(SLOTS as u64),
        AtomicU64::new(WORDS as u64),
        AtomicU64::new(0),
        AtomicU64::new(0),
        AtomicU64::new(0),
        AtomicU64::new(0),
    ],
    entries: [const { [const { AtomicU64::new(0) }; WORDS] }; SLOTS],
};

fn next_seq() -> u64 {
    XK_EPOLL_DIAG.header[4].fetch_add(1, Ordering::Relaxed)
}

/// Records one event.  `events` is the interest/ready mask; `flags` carries
/// EPOLLET/EPOLLONESHOT and the low bit of `kind` distinguishes ctl/ready.
pub fn record(kind: u64, epoll_id: u64, fd: i32, file_id: u64, events: u32, flags: u32) {
    let seq = next_seq();
    let slot = &XK_EPOLL_DIAG.entries[(seq as usize) % SLOTS];
    slot[0].store(seq.wrapping_mul(2).wrapping_add(1), Ordering::Relaxed);
    slot[1].store(kind, Ordering::Relaxed);
    slot[2].store(epoll_id, Ordering::Relaxed);
    slot[3].store(u64::from(fd as u32), Ordering::Relaxed);
    slot[4].store(file_id, Ordering::Relaxed);
    slot[5].store(
        u64::from(events) | (u64::from(flags) << 32),
        Ordering::Relaxed,
    );
    slot[6].store(khal::time::now_ticks().as_raw(), Ordering::Relaxed);
    slot[7].store(
        (u64::from(kprocess::current_user_tid()) << 32)
            | u64::from(khal::percpu::this_cpu_id().as_usize() as u32),
        Ordering::Relaxed,
    );
    slot[0].store(seq.wrapping_mul(2).wrapping_add(2), Ordering::Release);
    if seq >= SLOTS as u64 {
        XK_EPOLL_DIAG.header[5].fetch_add(1, Ordering::Relaxed);
    }
}
