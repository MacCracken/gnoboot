# 0002 — Try a new kernel once, recorded by renaming it on the ESP

**Status**: Accepted
**Date**: 2026-12-10

The file names and the rules agnos must follow are in
[`handoff-protocol.md` § 9](../standards/handoff-protocol.md). This record says why.

## Context

gnoboot 0.9.0 loads one path, `\boot\agnos`. AGNOS is about to build its own kernel and install it over that path. If
that kernel hangs, every later boot hangs too, and the repair needs another machine. 1.0.0 freezes the ESP paths gnoboot
reads, so the names have to be settled first.

Constraints that shaped the choice:

- gnoboot has boot services and the firmware's FAT driver. It has never written to the ESP, and it has no config parser.
- agnos renames only 8.3 names on FAT, within one directory, and refuses to rename onto an existing name. It calls no
  runtime services.
- After `ExitBootServices` gnoboot is gone. Nothing watches the kernel.
- `\boot\agnos` is also written from Linux by the image and install tools, so a file there must keep its meaning.

### What the sources say

| Source | What it does | What we took |
|---|---|---|
| FreeBSD `nextboot(8)`, `stand/lua/config.lua` | The loader reads `/boot/nextboot.conf`, applies it, then rewrites it to `nextboot_enable="NO"` before loading the kernel. A failed rewrite is ignored ("we won't do anything notable"), and the new kernel boots anyway. | Disable the one-shot **before** starting the kernel. Do not ignore a failed write. |
| UEFI 2.10 § 3.1.2, `BootNext` | Firmware deletes the variable before handing over, so a failed option is not retried. | The same order. |
| UEFI 2.10 § 13.5, `EFI_FILE_PROTOCOL` | `SetInfo` with a new `FileName` renames. It returns `EFI_ACCESS_DENIED` if the name exists, `EFI_WRITE_PROTECTED` on read-only media. Zero times mean "leave unchanged". `Flush` pushes to the device. | The mechanism. |
| ChromeOS disk format | Per kernel slot: priority, tries remaining, successful. The OS sets "successful". The firmware counts tries down before starting the kernel. | The booted system confirms, never the loader. |
| systemd-boot, `boot_entry_bump_counters` | Renames `foo+3` to `foo+2-1` with `SetInfo`, then `Flush`. It is the same call we need, and it runs on a great many machines. The caller discards an error and boots the entry anyway. | The mechanism. Not the error handling. |
| EDK2 `FatPkg/EnhancedFatDxe` | See below. | Three rules about order. |

Both loaders that write to disk start the new kernel even when the write failed. For a menu or a counter that is
reasonable. Here it would restart a hanging kernel on every power-up, which is the problem being solved.

### What EDK2's FAT driver does with a rename

Read from `Info.c`, `Flush.c`, `DirectoryManage.c` and `DiskCache.c`, and then seen under OVMF:

1. It marks the old directory entry deleted and writes a **new** entry. When the two share a sector, that is one sector
   write. When they do not, a power cut can leave both names, or neither.
2. It rejects a rename with `EFI_INVALID_PARAMETER` when a time field is invalid. agnos writes entries with a zero date,
   which `GetInfo` reports as month 0. Passing `GetInfo`'s answer straight back therefore fails for every file agnos
   creates.
3. After a write error the dirty cache page stays, every later call retries it, and **every later `Open`, `GetInfo` and
   `Read` on that volume fails**. A loader that tries the write first cannot then read the kernel it wants to fall back to.

## Decision

**The name is the state. gnoboot renames `\boot\agnos.new` to `\boot\agnos.try` before it starts it, and never starts a
file called `agnos.try`.** agnos renames it to `\boot\agnos` once it has come up.

At boot, in this order:

1. Read and check the kernel to go back to: `\boot\agnos`, or `\boot\agnos.old` if `agnos` is missing or fails the checks.
   It is now in memory.
2. Decide on a trial. If `agnos.try` exists, an earlier trial was never confirmed: no trial. Otherwise, if `agnos.new`
   exists, read and check it, and load it into place.
3. Record the trial: rename `agnos.new` to `agnos.try`, flush, and look for both names again. If any part of that fails,
   unload the new kernel and use the one from step 1.
4. Start the chosen kernel, with `flags` saying what was chosen.

That is one write per new kernel, it is the last thing gnoboot does with the ESP, and everything that can fail before it
has already been tried. gnoboot deletes nothing.

### The flags

- **`kernel_trial` (bit 3)** is required. `agnos.try` exists both while a trial runs and after one failed, so the old
  kernel cannot tell the two apart by looking. Without the flag it would confirm a kernel that never came up.
- **`kernel_fallback` (bit 4)** says that `\boot\agnos` is missing or refused, so `agnos.old` is the kernel to go back to.
  It decides which file the confirm may replace.

The issue's proposal had no second flag, and it has a hole. Cut the power between the two renames of a confirm, and
`agnos` is missing. Install another kernel, confirm it, and the first step deletes `agnos.old`, the only good kernel. Cut
the power there and only `agnos.try` is left, which nothing starts. A throwaway model written for this decision, which
tried every order of install, trial, confirm and repair with a cut after every step, found that state. With the two flags
it found no state that does not boot, including when `\boot\agnos` is damaged.

A third bit was added on 2026-12-11, after agnos had built its half: **`trial_capable` (bit 5)**, set on every boot. An
older gnoboot leaves `agnos.new` alone and says nothing, so an installer reported success for a kernel that nobody would
ever try. The bit lets it refuse instead. A version number in `boot_info` would have said more, but the kernel would then
have to know which versions can do what.

### What stays the same

With only `\boot\agnos` on the ESP, gnoboot loads it as before. The struct's magic, version, size and offsets do not
change: three reserved `flags` bits gain a meaning, and the spec already tells a consumer to ignore bits it does not know.

Two things do differ on an ordinary boot. The kernel file is now read whole and then copied into place, instead of being
read segment by segment, because step 1 needs it in memory. And a line saying which file is loading comes before the
banner.

## Consequences

**Positive**

- A kernel that hangs, faults or resets is started once. The next power-up is the old kernel, with nothing to fix first.
- A refused candidate (truncated, not an ELF) stays `agnos.new`, so its name says the loader refused it. One that was
  started and never confirmed is `agnos.try`.
- Tools that write `\boot\agnos` from Linux keep working.
- Nothing is stored in the firmware, so a disk moved to another machine takes its state with it.

**Negative**

- gnoboot now writes to the ESP, through a firmware driver whose behaviour on real machines is not known to us. A driver
  that reports success and does not write would give the new kernel another trial on every boot. gnoboot looks for both
  names after the rename, but it can only see what the driver shows it. This needs real hardware.
- **A kernel that hangs is not noticed until someone resets the machine.** The firmware watchdog ends at
  `ExitBootServices`.
- A kernel without the confirm code is tried once and then set aside, even if it works. That includes every agnos released
  so far.
- agnos has a sequence to get right, and it is longer than two renames.

**Neutral**

- `\boot\initramfs` and `\boot\cmdline` are shared by all the kernels. A kernel that needs a different one is out of scope.
- If the ESP is full and its directory is too, EDK2 removes the old name and then cannot write the new one. The candidate
  is lost, its clusters are left for `fsck.fat` to reclaim, and the old kernel boots.

## Alternatives considered

- **`BootNext`.** One-shot by specification, but it selects a boot entry, not a kernel. It would need a second `Boot####`
  entry, a gnoboot that reads its load options, and an agnos that calls `SetVariable`. Removable media has no boot entry.
- **gnoboot's own UEFI variable**, as systemd-boot has. It would work, and gnoboot could delete it before starting the
  kernel. Rejected because agnos would need runtime services to set it, and because the state would live in the firmware
  while the files live on the disk.
- **A marker file**, as `nextboot.conf`. Two things to keep in step, the marker and the kernel it speaks of. A rename
  cannot disagree with itself.
- **A tries counter in the file name**, as systemd-boot. `+` is not legal in an 8.3 name, and agnos cannot rename long
  names. One try is what was asked for.
- **Tries and success bits in the GPT**, as ChromeOS. Needs a partition per kernel, and rewriting both GPT headers at boot.
- **Two equal slots, `agnos.a` and `agnos.b`.** Needs a marker for the active one, and gives `\boot\agnos` a new meaning.
- **Try the write first, read the old kernel only if needed.** Simpler and shorter. After a write error EDK2 will not read
  the old kernel either, so one bad block on a stick that still reads would stop the machine booting.
- **Start `agnos.try` again when nothing else is left.** It might save a machine with no good kernel. It also turns "a new
  kernel is started at most once" into "usually". The confirm sequence never leaves that state, and a machine in it needs
  its operator anyway.
- **Let gnoboot delete a stale `agnos.try` so a newer `agnos.new` can run.** After a cut inside the rename the two names
  can point at the same clusters, and deleting one would free the other's. The installer deletes both, before it writes.
- **Skip the trial flag and compare files.** The kernel would have to prove which file it came from.
