//! Prototype per-frame user-mapping counts for the PSS slice.
//!
//! Diagnostic only: counts successful present-PTE installs and removals so a
//! controlled shared-page workload can be checked. It is not the final PSS
//! denominator and it excludes kernel aliases by construction.

use crate::PageSize;
use alloc::format;
use alloc::string::String;
use core::sync::atomic::{AtomicU32, Ordering};

/// Covers 4 GiB of physical address space at 4 KiB granularity.
const MAX_FRAMES: usize = 1 << 20;

static COUNTS: [AtomicU32; MAX_FRAMES] = [const { AtomicU32::new(0) }; MAX_FRAMES];

fn pages(size: PageSize) -> usize {
    (size as usize) >> 12
}

/// Records one successful present mapping of every 4 KiB frame in the range.
pub fn add(paddr: usize, size: PageSize) {
    let base = paddr >> 12;
    for i in 0..pages(size) {
        if let Some(counter) = COUNTS.get(base + i) {
            counter.fetch_add(1, Ordering::Relaxed);
        }
    }
}

/// Records one removed present mapping; saturates instead of underflowing.
pub fn sub(paddr: usize, size: PageSize) {
    let base = paddr >> 12;
    for i in 0..pages(size) {
        if let Some(counter) = COUNTS.get(base + i) {
            let _ = counter.fetch_update(Ordering::Relaxed, Ordering::Relaxed, |v| {
                Some(v.saturating_sub(1))
            });
        }
    }
}

/// Returns (count==1, count==2, count>=3, total mappings).
pub fn histogram() -> (u64, u64, u64, u64) {
    let mut one = 0u64;
    let mut two = 0u64;
    let mut three = 0u64;
    let mut total = 0u64;
    for counter in &COUNTS {
        match counter.load(Ordering::Relaxed) {
            0 => {}
            1 => one += 1,
            2 => two += 1,
            v => {
                three += 1;
                total += u64::from(v);
            }
        }
    }
    total += one + two * 2;
    (one, two, three, total)
}

/// Bounded diagnostic report: histogram plus up to 64 frames with count >= 2.
pub fn report() -> String {
    let (one, two, three, total) = histogram();
    let mut out = format!(
        "tracked_frames=1048576 count1={one} count2={two} count3plus={three} total_mappings={total}\n"
    );
    out.push_str("frames_with_shared_pages:\n");
    let mut shown = 0;
    for (index, counter) in COUNTS.iter().enumerate() {
        let value = counter.load(Ordering::Relaxed);
        if value >= 2 {
            out.push_str(&format!("pfn={index} count={value}\n"));
            shown += 1;
            if shown >= 64 {
                break;
            }
        }
    }
    out
}
