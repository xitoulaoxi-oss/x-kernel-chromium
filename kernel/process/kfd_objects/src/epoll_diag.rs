// SPDX-License-Identifier: Apache-2.0
//! Default-off bounded epoll control/ready event table (x11-wait-followup/03).
//!
//! Each record is nine u64 words.  Sequence word 0 is odd while a writer owns
//! the slot and even when the record is complete.  Writers use a short
//! best-effort global CAS lock: an IRQ or worker that loses the race drops the
//! event and increments the conflict counter instead of silently overwriting a
//! slot.  No allocation or serial I/O is performed on the hot path.
use core::sync::atomic::{AtomicBool, AtomicU64, Ordering};

use kprocess::AsThread;

const SLOTS: usize = 2048;
const WORDS: usize = 9;
const TID_KERNEL: u64 = u32::MAX as u64;
pub const CTL_ADD: u64 = 1;
pub const CTL_MOD: u64 = 2;
pub const CTL_DEL: u64 = 3;
pub const QUEUE: u64 = 4;
pub const WAKE: u64 = 5;
pub const CONSUME: u64 = 6;
pub const CTX_USER: u64 = 1;
pub const CTX_KERNEL: u64 = 2;

#[repr(C, align(64))]
pub struct EpollDiagTable {
    pub header: [AtomicU64; 8],
    pub entries: [[AtomicU64; WORDS]; SLOTS],
}

#[used]
#[unsafe(no_mangle)]
pub static XK_EPOLL_DIAG: EpollDiagTable = EpollDiagTable {
    header: [
        AtomicU64::new(u64::from_le_bytes(*b"XKEPOL03")),
        AtomicU64::new(3),
        AtomicU64::new(SLOTS as u64),
        AtomicU64::new(WORDS as u64),
        AtomicU64::new(0),
        AtomicU64::new(0),
        AtomicU64::new(0),
        AtomicU64::new(0),
    ],
    entries: [const { [const { AtomicU64::new(0) }; WORDS] }; SLOTS],
};

/// Registration-state snapshot, separate from the bounded event ring.
///
/// The event ring keeps only the newest 2048 events, so startup registrations
/// are evicted before a reader can observe them.  This table instead holds the
/// current committed state per `(epoll instance, fd, file)` key: the record is
/// rewritten in place on every control success/rollback, so it answers "is this
/// interest registered now, with which mask and how many live source
/// registrations" rather than "what calls happened".
const REG_SLOTS: usize = 512;
const REG_WORDS: usize = 12;
const REG_PROBE_MAX: usize = 24;

/// `add()` installed the interest and its poll-source registration.
pub const REG_REGISTERED: u64 = 1;
/// `modify()` committed a new mask and re-registered.
pub const REG_MODIFIED: u64 = 2;
/// `delete()` removed the interest; the slot stays as a tombstone.
pub const REG_DELETED: u64 = 3;
/// `add()`/`modify()` failed and restored the previous state.
pub const REG_ROLLED_BACK: u64 = 4;
/// `add()` was rejected before touching the interest table.
pub const REG_REJECTED: u64 = 5;

#[repr(C, align(64))]
pub struct EpollRegTable {
    pub header: [AtomicU64; 8],
    pub entries: [[AtomicU64; REG_WORDS]; REG_SLOTS],
}

#[used]
#[unsafe(no_mangle)]
pub static XK_EPOLL_REG: EpollRegTable = EpollRegTable {
    header: [
        AtomicU64::new(u64::from_le_bytes(*b"XKEPOL04")),
        AtomicU64::new(4),
        AtomicU64::new(REG_SLOTS as u64),
        AtomicU64::new(REG_WORDS as u64),
        // writes / probe_exhausted / writer_conflicts / reserved
        AtomicU64::new(0),
        AtomicU64::new(0),
        AtomicU64::new(0),
        AtomicU64::new(0),
    ],
    entries: [const { [const { AtomicU64::new(0) }; REG_WORDS] }; REG_SLOTS],
};

static REG_WRITER_BUSY: AtomicBool = AtomicBool::new(false);
static NEXT_EPOLL_SERIAL: AtomicU64 = AtomicU64::new(1);

/// Returns a process-lifetime unique serial for an epoll instance.
///
/// The instance `id` is the object pointer, so a freed and reallocated epoll can
/// reuse it.  Readers must pair the pointer with this serial before claiming two
/// records describe the same instance lifetime.
pub fn next_instance_serial() -> u64 {
    NEXT_EPOLL_SERIAL.fetch_add(1, Ordering::Relaxed)
}

fn registration_hash(epoll_id: u64, fd: i32, file_id: u64) -> usize {
    // Fold the three key words once, then apply a splitmix64 finalizer so
    // neighbouring fd values do not pile into the same bucket.
    let mut x = epoll_id.wrapping_mul(0x9e37_79b9_7f4a_7c15)
        ^ u64::from(fd as u32).wrapping_mul(0xbf58_476d_1ce4_e5b9)
        ^ file_id.wrapping_mul(0x94d0_49bb_1331_11eb);
    x ^= x >> 30;
    x = x.wrapping_mul(0xbf58_476d_1ce4_e5b9);
    x ^= x >> 27;
    x = x.wrapping_mul(0x94d0_49bb_1331_11eb);
    (x ^ (x >> 31)) as usize
}

/// Commits one control-path registration state into the snapshot table.
///
/// `reg_count` is the number of live poll-source registrations owned by the
/// interest at commit time, which distinguishes "waiter installed" from "ready
/// now, no waiter".  `is_in_queue` records ready-queue membership.  The call is
/// task context (under the epoll control lock), allocation free and
/// non-blocking: a losing writer counts a conflict and drops the update instead
/// of stalling the control path.
#[allow(clippy::too_many_arguments)]
pub fn record_registration(
    state: u64,
    epoll_id: u64,
    instance_serial: u64,
    fd: i32,
    file_id: u64,
    events: u32,
    flags: u32,
    reg_generation: u64,
    reg_count: u64,
    is_in_queue: bool,
) {
    if REG_WRITER_BUSY
        .compare_exchange(false, true, Ordering::Acquire, Ordering::Relaxed)
        .is_err()
    {
        XK_EPOLL_REG.header[6].fetch_add(1, Ordering::Relaxed);
        return;
    }
    let fd_word = u64::from(fd as u32);
    let base = registration_hash(epoll_id, fd, file_id) % REG_SLOTS;
    let mut chosen = None;
    for step in 0..REG_PROBE_MAX {
        let index = (base + step) % REG_SLOTS;
        let entry = &XK_EPOLL_REG.entries[index];
        if entry[0].load(Ordering::Relaxed) == 0 {
            chosen = Some(index);
            break;
        }
        // Only the key fields are compared, and only this writer mutates them.
        if entry[2].load(Ordering::Relaxed) == epoll_id
            && entry[4].load(Ordering::Relaxed) == fd_word
            && entry[5].load(Ordering::Relaxed) == file_id
        {
            chosen = Some(index);
            break;
        }
    }
    let Some(index) = chosen else {
        XK_EPOLL_REG.header[5].fetch_add(1, Ordering::Relaxed);
        REG_WRITER_BUSY.store(false, Ordering::Release);
        return;
    };
    let seq = XK_EPOLL_REG.header[4]
        .fetch_add(1, Ordering::Relaxed)
        .wrapping_add(1);
    let entry = &XK_EPOLL_REG.entries[index];
    entry[0].store(seq.wrapping_mul(2).wrapping_add(1), Ordering::Relaxed);
    entry[1].store(state, Ordering::Relaxed);
    entry[2].store(epoll_id, Ordering::Relaxed);
    entry[3].store(instance_serial, Ordering::Relaxed);
    entry[4].store(fd_word, Ordering::Relaxed);
    entry[5].store(file_id, Ordering::Relaxed);
    entry[6].store(
        u64::from(events) | (u64::from(flags) << 32),
        Ordering::Relaxed,
    );
    entry[7].store(reg_generation, Ordering::Relaxed);
    entry[8].store(reg_count, Ordering::Relaxed);
    let (tid, pid, ctx) = current_identity();
    let cpu = khal::percpu::this_cpu_id().as_usize() as u64;
    entry[9].store(
        (u64::from(is_in_queue) << 32) | (ctx << 16) | (cpu & 0xffff),
        Ordering::Relaxed,
    );
    entry[10].store((tid << 32) | (pid & 0xffff_ffff), Ordering::Relaxed);
    entry[11].store(khal::time::now_ticks().as_raw(), Ordering::Relaxed);
    entry[0].store(seq.wrapping_mul(2).wrapping_add(2), Ordering::Release);
    REG_WRITER_BUSY.store(false, Ordering::Release);
}

static WRITER_BUSY: AtomicBool = AtomicBool::new(false);

fn current_identity() -> (u64, u64, u64) {
    // Kernel workers and IRQ callbacks must not call current_user_tid(): it
    // dereferences a user runtime and panics for a kernel task.
    let task = ktask::current();
    match task.try_as_thread() {
        Some(thread) => (u64::from(thread.tid()), u64::from(thread.pid()), CTX_USER),
        None => (TID_KERNEL, 0, CTX_KERNEL),
    }
}

/// Records one event.  `events` is the interest/ready mask; `flags` carries
/// EPOLLET/EPOLLONESHOT.  The lock is non-blocking: contention is counted in
/// header[6] and the event is dropped, so a paused or interrupted writer cannot
/// deadlock an IRQ path.
pub fn record(kind: u64, epoll_id: u64, fd: i32, file_id: u64, events: u32, flags: u32) {
    if WRITER_BUSY
        .compare_exchange(false, true, Ordering::Acquire, Ordering::Relaxed)
        .is_err()
    {
        XK_EPOLL_DIAG.header[6].fetch_add(1, Ordering::Relaxed);
        return;
    }
    let seq = XK_EPOLL_DIAG.header[4].fetch_add(1, Ordering::Relaxed);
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
    let (tid, pid, ctx) = current_identity();
    let cpu = khal::percpu::this_cpu_id().as_usize() as u64;
    slot[7].store(
        (tid << 32) | (ctx << 16) | (cpu & 0xffff),
        Ordering::Relaxed,
    );
    slot[8].store(pid, Ordering::Relaxed);
    slot[0].store(seq.wrapping_mul(2).wrapping_add(2), Ordering::Release);
    if seq >= SLOTS as u64 {
        XK_EPOLL_DIAG.header[5].fetch_add(1, Ordering::Relaxed);
    }
    WRITER_BUSY.store(false, Ordering::Release);
}
